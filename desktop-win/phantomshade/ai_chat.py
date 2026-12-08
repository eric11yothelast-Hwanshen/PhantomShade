"""Optional BYOK AI Assistant & Floating Chat backend (#45, #46).

Policies enforced:
- Zero default cloud endpoints: AI chat is completely opt-in; disabled by default.
- Endpoint & API key stored in `%LOCALAPPDATA%/PhantomShade/ai_byok.json`
  (NEVER in `config.json`, NEVER in git, NEVER in diagnostics export).
- API key encrypted via Windows DPAPI (`CryptProtectData` / `CryptUnprotectData`) on win32,
  and locally obfuscated with `0600` permissions on POSIX dev/CI hosts so plaintext keys
  are never written to disk.
- Shared thread-safe session state & streaming SSE client consumed by both
  `ui/pages/assistant.js` (#45) and `ui/floating_chat.html` (#46).
"""
from __future__ import annotations

import base64
import copy
import ctypes
import hashlib
import json
import logging
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable

from .config import data_dir

log = logging.getLogger(__name__)

DEFAULT_BYOK_CONFIG: dict[str, Any] = {
    "enabled": False,
    "provider": "none",
    "endpoint": "",
    "model": "",
    "systemPrompt": "",
    "temperature": 0.7,
    "apiKeyProtected": "",
    "apiKeyScheme": "none",
}

PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "openai_compat": {
        "id": "openai_compat",
        "name": "OpenAI-Compatible",
        "endpoint": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "requiresKey": True,
    },
    "deepseek": {
        "id": "deepseek",
        "name": "DeepSeek",
        "endpoint": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "requiresKey": True,
    },
    "mistral": {
        "id": "mistral",
        "name": "Mistral",
        "endpoint": "https://api.mistral.ai/v1",
        "model": "mistral-small-latest",
        "requiresKey": True,
    },
    "ollama": {
        "id": "ollama",
        "name": "Ollama (Local)",
        "endpoint": "http://127.0.0.1:11434/v1",
        "model": "llama3.2",
        "requiresKey": False,
    },
}

FLOATING_CHAT_SIZES: dict[str, tuple[int, int]] = {
    "small": (320, 420),
    "medium": (420, 560),
    "large": (560, 720),
}

MAX_CHAT_HISTORY = 100
_SENSITIVE_KEY_RE = re.compile(
    r"(key|secret|token|auth|password|passwd|dpapi|protected|credential)",
    re.IGNORECASE,
)
_URL_QUERY_SECRET_RE = re.compile(r"([?&](?:api_?key|key|token|secret)=)([^&\s]+)", re.IGNORECASE)


def byok_config_path() -> Path:
    return data_dir() / "ai_byok.json"


def chat_history_path() -> Path:
    return data_dir() / "ai_chat_history.json"


def floating_chat_prefs_path() -> Path:
    return data_dir() / "ai_chat_ui.json"


# ── Windows DPAPI CryptProtectData / CryptUnprotectData ──────────

class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi_protect(raw: bytes, *, crypt32_mod: Any = None, kernel32_mod: Any = None) -> bytes:
    """Encrypt bytes using Windows DPAPI CryptProtectData (current user scope)."""
    if not raw:
        return b""
    if crypt32_mod is None or kernel32_mod is None:
        if sys.platform != "win32":
            raise RuntimeError("Windows DPAPI is only available on win32")
        crypt32_mod = ctypes.windll.crypt32
        kernel32_mod = ctypes.windll.kernel32

    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()

    # CRYPTPROTECT_UI_FORBIDDEN = 0x1
    ok = crypt32_mod.CryptProtectData(
        ctypes.byref(in_blob),
        "PhantomShade-BYOK",
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32_mod.LocalFree(out_blob.pbData)


def _dpapi_unprotect(blob: bytes, *, crypt32_mod: Any = None, kernel32_mod: Any = None) -> bytes:
    """Decrypt bytes using Windows DPAPI CryptUnprotectData."""
    if not blob:
        return b""
    if crypt32_mod is None or kernel32_mod is None:
        if sys.platform != "win32":
            raise RuntimeError("Windows DPAPI is only available on win32")
        crypt32_mod = ctypes.windll.crypt32
        kernel32_mod = ctypes.windll.kernel32

    buf = ctypes.create_string_buffer(blob, len(blob))
    in_blob = DATA_BLOB(len(blob), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = DATA_BLOB()

    ok = crypt32_mod.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32_mod.LocalFree(out_blob.pbData)


def _local_obf_key() -> bytes:
    seed = f"PhantomShade-BYOK:{os.environ.get('USER', os.environ.get('USERNAME', 'local'))}:{Path.home()}"
    return hashlib.sha256(seed.encode("utf-8")).digest()


def _xor_stream(raw: bytes, key: bytes) -> bytes:
    out = bytearray(len(raw))
    klen = len(key)
    for i, b in enumerate(raw):
        out[i] = b ^ key[i % klen]
    return bytes(out)


def protect_secret(
    plaintext: str,
    *,
    protect_fn: Callable[[bytes], bytes] | None = None,
) -> tuple[str, str]:
    """Protect an API key returning `(base64_ciphertext, scheme)`."""
    raw = str(plaintext or "").encode("utf-8")
    if not raw:
        return "", "none"

    if protect_fn is not None:
        cipher = protect_fn(raw)
        return base64.b64encode(cipher).decode("ascii"), "dpapi"

    if sys.platform == "win32":
        try:
            cipher = _dpapi_protect(raw)
            return base64.b64encode(cipher).decode("ascii"), "dpapi"
        except Exception:
            log.warning("DPAPI CryptProtectData failed; falling back to local obfuscation", exc_info=True)

    salt = os.urandom(8)
    mask = hashlib.sha256(_local_obf_key() + salt).digest()
    xored = _xor_stream(raw, mask)
    return base64.b64encode(salt + xored).decode("ascii"), "local_obf"


def unprotect_secret(
    encoded: str,
    scheme: str,
    *,
    unprotect_fn: Callable[[bytes], bytes] | None = None,
) -> str:
    """Recover plaintext API key from `(encoded, scheme)`."""
    enc = str(encoded or "").strip()
    if not enc or scheme == "none":
        return ""
    try:
        blob = base64.b64decode(enc.encode("ascii"))
    except Exception:
        return ""

    if scheme == "dpapi":
        try:
            fn = unprotect_fn if unprotect_fn is not None else _dpapi_unprotect
            return fn(blob).decode("utf-8", errors="replace")
        except Exception:
            log.debug("DPAPI CryptUnprotectData failed", exc_info=True)
            return ""

    if scheme == "local_obf":
        if len(blob) < 9:
            return ""
        salt, payload = blob[:8], blob[8:]
        mask = hashlib.sha256(_local_obf_key() + salt).digest()
        return _xor_stream(payload, mask).decode("utf-8", errors="replace")

    return ""


def mask_api_key(raw: str) -> str:
    """Return a masked display representation of an API key (never exposes raw secret)."""
    s = str(raw or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:3]}...{s[-4:]}"


def redact_byok_dict(data: Any) -> Any:
    """Deep-copy and redact any sensitive BYOK fields or secret query strings."""
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            ks = str(k)
            if _SENSITIVE_KEY_RE.search(ks) and ks not in ("hasApiKey", "maskedApiKey", "apiKeyScheme"):
                out[k] = "***REDACTED***" if v else ""
            else:
                out[k] = redact_byok_dict(v)
        return out
    if isinstance(data, list):
        return [redact_byok_dict(x) for x in data]
    if isinstance(data, str):
        return _URL_QUERY_SECRET_RE.sub(r"\1***REDACTED***", data)
    return data


def _atomic_write_json(path: Path, payload: Any, *, mode_private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        if mode_private and os.name == "posix":
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


class ByokStore:
    """Thread-safe BYOK config storage in %LOCALAPPDATA%/PhantomShade/ai_byok.json."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        protect_fn: Callable[[bytes], bytes] | None = None,
        unprotect_fn: Callable[[bytes], bytes] | None = None,
    ) -> None:
        self._path = path
        self._protect_fn = protect_fn
        self._unprotect_fn = unprotect_fn
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path if self._path is not None else byok_config_path()

    def load_raw(self) -> dict[str, Any]:
        with self._lock:
            cfg = copy.deepcopy(DEFAULT_BYOK_CONFIG)
            p = self.path
            if p.is_file():
                try:
                    loaded = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        for k in cfg:
                            if k in loaded:
                                cfg[k] = loaded[k]
                except Exception:
                    log.debug("ai_byok.json load failed, using defaults", exc_info=True)
            return cfg

    def get_api_key(self) -> str:
        raw = self.load_raw()
        return unprotect_secret(
            str(raw.get("apiKeyProtected") or ""),
            str(raw.get("apiKeyScheme") or "none"),
            unprotect_fn=self._unprotect_fn,
        )

    def is_configured(self, raw: dict[str, Any] | None = None) -> bool:
        cfg = raw if raw is not None else self.load_raw()
        if not bool(cfg.get("enabled")):
            return False
        endpoint = str(cfg.get("endpoint") or "").strip()
        if not _is_valid_http_url(endpoint):
            return False
        provider = str(cfg.get("provider") or "none").strip().lower()
        if provider == "none":
            return False
        if provider != "ollama":
            key = unprotect_secret(
                str(cfg.get("apiKeyProtected") or ""),
                str(cfg.get("apiKeyScheme") or "none"),
                unprotect_fn=self._unprotect_fn,
            )
            if not key.strip():
                return False
        return True

    def get_public_config(self) -> dict[str, Any]:
        """Return safe config for UI consumption (never exposes raw API key or ciphertext)."""
        raw = self.load_raw()
        key = self.get_api_key()
        return {
            "enabled": bool(raw.get("enabled", False)),
            "provider": str(raw.get("provider") or "none"),
            "endpoint": str(raw.get("endpoint") or ""),
            "model": str(raw.get("model") or ""),
            "systemPrompt": str(raw.get("systemPrompt") or ""),
            "temperature": _clamp_temp(raw.get("temperature", 0.7)),
            "hasApiKey": bool(key),
            "maskedApiKey": mask_api_key(key),
            "apiKeyScheme": str(raw.get("apiKeyScheme") or "none"),
            "configured": self.is_configured(raw),
            "storagePath": str(self.path),
        }

    def save_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("patch must be an object")
        with self._lock:
            cur = self.load_raw()

            if "provider" in patch:
                prov = str(patch.get("provider") or "none").strip().lower()
                if prov not in ("none", *PROVIDER_PRESETS.keys()):
                    prov = "openai_compat"
                cur["provider"] = prov

            if "endpoint" in patch:
                ep = str(patch.get("endpoint") or "").strip()
                if ep and not _is_valid_http_url(ep):
                    raise ValueError("Endpoint must start with http:// or https://")
                cur["endpoint"] = ep

            if "model" in patch:
                cur["model"] = str(patch.get("model") or "").strip()[:160]

            if "systemPrompt" in patch:
                cur["systemPrompt"] = str(patch.get("systemPrompt") or "")[:4000]

            if "temperature" in patch:
                cur["temperature"] = _clamp_temp(patch.get("temperature"))

            if "enabled" in patch:
                cur["enabled"] = bool(patch.get("enabled"))

            # Only replace stored key if user supplied a non-empty `apiKey` (or explicit clearApiKey)
            if patch.get("clearApiKey"):
                cur["apiKeyProtected"] = ""
                cur["apiKeyScheme"] = "none"
            elif "apiKey" in patch:
                new_key = str(patch.get("apiKey") or "").strip()
                if new_key and "***" not in new_key and "..." not in new_key:
                    enc, scheme = protect_secret(new_key, protect_fn=self._protect_fn)
                    cur["apiKeyProtected"] = enc
                    cur["apiKeyScheme"] = scheme
                elif new_key == "" and bool(patch.get("replaceEmptyKey", False)):
                    cur["apiKeyProtected"] = ""
                    cur["apiKeyScheme"] = "none"

            # Auto-fill preset model/endpoint if provider selected without explicit values
            prov = cur.get("provider", "none")
            if prov in PROVIDER_PRESETS:
                preset = PROVIDER_PRESETS[prov]
                if not cur.get("endpoint"):
                    cur["endpoint"] = preset["endpoint"]
                if not cur.get("model"):
                    cur["model"] = preset["model"]

            _atomic_write_json(self.path, cur, mode_private=True)
            return self.get_public_config()

    def clear_api_key(self) -> dict[str, Any]:
        return self.save_config({"clearApiKey": True, "enabled": False})


def _is_valid_http_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _clamp_temp(val: Any) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.7
    return round(max(0.0, min(2.0, f)), 2)


# ── Floating Chat Size Preferences (#46) ─────────────────────────

def normalize_floating_size(size: str | None) -> str:
    s = str(size or "medium").strip().lower()
    return s if s in FLOATING_CHAT_SIZES else "medium"


def load_floating_chat_prefs(path: Path | None = None) -> dict[str, Any]:
    p = path if path is not None else floating_chat_prefs_path()
    size = "medium"
    if p.is_file():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                size = normalize_floating_size(loaded.get("size"))
        except Exception:
            pass
    w, h = FLOATING_CHAT_SIZES[size]
    return {"size": size, "width": w, "height": h, "presets": {k: list(v) for k, v in FLOATING_CHAT_SIZES.items()}}


def save_floating_chat_prefs(size: str, path: Path | None = None) -> dict[str, Any]:
    norm = normalize_floating_size(size)
    p = path if path is not None else floating_chat_prefs_path()
    _atomic_write_json(p, {"size": norm})
    return load_floating_chat_prefs(p)


# ── OpenAI-Compatible URL & SSE Stream Parsing ───────────────────

def normalize_chat_completions_url(endpoint: str) -> str:
    ep = str(endpoint or "").strip().rstrip("/")
    if not ep:
        return ""
    if ep.endswith("/chat/completions"):
        return ep
    if ep.endswith("/v1") or re.search(r"/v\d+$", ep):
        return ep + "/chat/completions"
    return ep + "/v1/chat/completions"


def normalize_models_url(endpoint: str) -> str:
    ep = str(endpoint or "").strip().rstrip("/")
    if not ep:
        return ""
    if ep.endswith("/chat/completions"):
        return ep[: -len("/chat/completions")] + "/models"
    if ep.endswith("/models"):
        return ep
    if ep.endswith("/v1") or re.search(r"/v\d+$", ep):
        return ep + "/models"
    return ep + "/v1/models"


def parse_sse_chunk(line: str) -> tuple[str, bool]:
    """Parse one SSE line from an OpenAI-compatible stream.

    Returns `(delta_text, is_done)`.
    """
    raw = str(line or "").strip()
    if not raw or raw.startswith(":"):
        return "", False
    if raw.startswith("data:"):
        raw = raw[5:].strip()
    if not raw:
        return "", False
    if raw == "[DONE]":
        return "", True
    try:
        obj = json.loads(raw)
    except Exception:
        return "", False
    if not isinstance(obj, dict):
        return "", False

    # Check standard OpenAI stream format
    choices = obj.get("choices")
    if isinstance(choices, list) and choices:
        c0 = choices[0] if isinstance(choices[0], dict) else {}
        delta = c0.get("delta")
        if isinstance(delta, dict) and isinstance(delta.get("content"), str):
            return delta["content"], False
        msg = c0.get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            return msg["content"], c0.get("finish_reason") is not None
        if c0.get("finish_reason") is not None:
            return "", True

    # Native Ollama fallback JSON line {"message":{"content":"..."}, "done": false}
    msg_obj = obj.get("message")
    if isinstance(msg_obj, dict) and isinstance(msg_obj.get("content"), str):
        return msg_obj["content"], bool(obj.get("done", False))
    if isinstance(obj.get("response"), str):
        return obj["response"], bool(obj.get("done", False))

    return "", False


class AiChatSession:
    """Shared stateful AI conversation + streaming worker for main & floating views."""

    def __init__(
        self,
        byok_store: ByokStore | None = None,
        history_path: Path | None = None,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
    ) -> None:
        self.byok = byok_store if byok_store is not None else ByokStore()
        self._history_path = history_path
        self._urlopen_fn = urlopen_fn
        self._lock = threading.RLock()
        self._messages: list[dict[str, Any]] | None = None
        self._version = 1
        self._streaming = False
        self._active_stream_id = ""
        self._last_error = ""
        self._cancel_event = threading.Event()
        self._stream_thread: threading.Thread | None = None

    @property
    def history_path(self) -> Path:
        return self._history_path if self._history_path is not None else chat_history_path()

    def _ensure_loaded_locked(self) -> list[dict[str, Any]]:
        if self._messages is not None:
            return self._messages
        p = self.history_path
        loaded: list[dict[str, Any]] = []
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    for m in raw[-MAX_CHAT_HISTORY:]:
                        if isinstance(m, dict) and m.get("role") in ("user", "assistant", "system"):
                            loaded.append({
                                "id": str(m.get("id") or uuid.uuid4().hex[:10]),
                                "role": str(m.get("role")),
                                "content": str(m.get("content") or ""),
                                "ts": int(m.get("ts") or 0),
                                "status": str(m.get("status") or "done"),
                                "error": str(m.get("error") or ""),
                                "model": str(m.get("model") or ""),
                            })
            except Exception:
                log.debug("ai_chat_history load failed", exc_info=True)
        self._messages = loaded
        return self._messages

    def _persist_locked(self) -> None:
        msgs = self._ensure_loaded_locked()
        clipped = msgs[-MAX_CHAT_HISTORY:]
        self._messages = clipped
        try:
            _atomic_write_json(self.history_path, clipped)
        except Exception:
            log.debug("ai_chat_history save failed", exc_info=True)

    def _bump_locked(self) -> None:
        self._version += 1

    def get_state(self, since_version: int = 0) -> dict[str, Any]:
        pub_cfg = self.byok.get_public_config()
        with self._lock:
            msgs = copy.deepcopy(self._ensure_loaded_locked())
            return {
                "version": self._version,
                "unchanged": int(since_version or 0) == self._version,
                "configured": bool(pub_cfg["configured"]),
                "streaming": self._streaming,
                "activeStreamId": self._active_stream_id,
                "lastError": self._last_error,
                "config": pub_cfg,
                "messages": msgs,
            }

    def clear_history(self) -> bool:
        with self._lock:
            self._cancel_event.set()
            self._streaming = False
            self._active_stream_id = ""
            self._last_error = ""
            self._messages = []
            self._bump_locked()
            self._persist_locked()
        return True

    def cancel_stream(self) -> bool:
        with self._lock:
            if not self._streaming:
                return False
            self._cancel_event.set()
            return True

    def send_message(
        self,
        user_text: str,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        wait_for_completion: bool = False,
    ) -> dict[str, Any]:
        text = str(user_text or "").strip()
        if not text:
            return {"ok": False, "error": "EMPTY_MESSAGE"}

        raw_cfg = self.byok.load_raw()
        if not self.byok.is_configured(raw_cfg):
            return {"ok": False, "error": "BYOK_NOT_CONFIGURED"}

        api_key = self.byok.get_api_key()
        endpoint = str(raw_cfg.get("endpoint") or "").strip()
        model = str(raw_cfg.get("model") or "").strip() or PROVIDER_PRESETS.get(
            str(raw_cfg.get("provider") or ""), {}
        ).get("model", "gpt-4o-mini")
        system_prompt = str(raw_cfg.get("systemPrompt") or "").strip()
        temperature = _clamp_temp(raw_cfg.get("temperature", 0.7))

        with self._lock:
            if self._streaming:
                return {"ok": False, "error": "STREAM_IN_PROGRESS"}
            msgs = self._ensure_loaded_locked()
            now_ms = int(time.time() * 1000)
            user_msg = {
                "id": uuid.uuid4().hex[:10],
                "role": "user",
                "content": text,
                "ts": now_ms,
                "status": "done",
                "error": "",
                "model": "",
            }
            asst_id = uuid.uuid4().hex[:10]
            asst_msg = {
                "id": asst_id,
                "role": "assistant",
                "content": "",
                "ts": now_ms + 1,
                "status": "streaming",
                "error": "",
                "model": model,
            }
            msgs.append(user_msg)
            msgs.append(asst_msg)
            self._streaming = True
            self._active_stream_id = asst_id
            self._last_error = ""
            self._cancel_event.clear()
            self._bump_locked()
            self._persist_locked()

            # Build OpenAI messages window (last 16 non-error messages)
            context_msgs: list[dict[str, str]] = []
            if system_prompt:
                context_msgs.append({"role": "system", "content": system_prompt})
            for m in msgs[:-1]:
                if m["role"] in ("user", "assistant") and m["content"] and m["status"] != "error":
                    context_msgs.append({"role": m["role"], "content": m["content"]})
            context_msgs = context_msgs[-17:]

        opener = urlopen_fn or self._urlopen_fn or urllib.request.urlopen

        def worker() -> None:
            self._run_completion(
                asst_id=asst_id,
                endpoint=endpoint,
                model=model,
                temperature=temperature,
                api_key=api_key,
                context_msgs=context_msgs,
                opener=opener,
            )

        t = threading.Thread(target=worker, daemon=True, name="phantom-ai-stream")
        self._stream_thread = t
        t.start()
        if wait_for_completion:
            t.join(timeout=15.0)
        return {"ok": True, "messageId": asst_id, "state": self.get_state()}

    def retry_last(
        self,
        *,
        urlopen_fn: Callable[..., Any] | None = None,
        wait_for_completion: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if self._streaming:
                return {"ok": False, "error": "STREAM_IN_PROGRESS"}
            msgs = self._ensure_loaded_locked()
            last_user_text = ""
            # Drop trailing failed/empty assistant placeholder if present
            if msgs and msgs[-1]["role"] == "assistant" and msgs[-1]["status"] in ("error", "cancelled"):
                msgs.pop()
            if msgs and msgs[-1]["role"] == "user":
                last_user_text = msgs.pop()["content"]
            if not last_user_text:
                return {"ok": False, "error": "NOTHING_TO_RETRY"}
            self._bump_locked()
            self._persist_locked()
        return self.send_message(
            last_user_text,
            urlopen_fn=urlopen_fn,
            wait_for_completion=wait_for_completion,
        )

    def _update_assistant_msg(self, asst_id: str, *, delta: str = "", status: str | None = None, error: str = "") -> None:
        with self._lock:
            msgs = self._ensure_loaded_locked()
            target = next((m for m in reversed(msgs) if m["id"] == asst_id), None)
            if target is not None:
                if delta:
                    target["content"] += delta
                if status is not None:
                    target["status"] = status
                if error:
                    target["error"] = error
            if status in ("done", "error", "cancelled"):
                self._streaming = False
                self._active_stream_id = ""
                if error:
                    self._last_error = error
                self._persist_locked()
            self._bump_locked()

    def _run_completion(
        self,
        *,
        asst_id: str,
        endpoint: str,
        model: str,
        temperature: float,
        api_key: str,
        context_msgs: list[dict[str, str]],
        opener: Callable[..., Any],
    ) -> None:
        url = normalize_chat_completions_url(endpoint)
        body = json.dumps(
            {
                "model": model,
                "messages": context_msgs,
                "temperature": temperature,
                "stream": True,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "text/event-stream, application/json",
            "User-Agent": "PhantomShade-BYOK/0.8",
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with opener(req, timeout=45) as resp:
                ctype = ""
                hdrs = getattr(resp, "headers", None)
                if hdrs is not None and hasattr(hdrs, "get"):
                    ctype = str(hdrs.get("Content-Type") or "").lower()

                # Non-streaming JSON response fallback
                if "application/json" in ctype and "text/event-stream" not in ctype:
                    raw_text = resp.read().decode("utf-8", errors="replace")
                    obj = json.loads(raw_text)
                    content = ""
                    choices = obj.get("choices") if isinstance(obj, dict) else None
                    if isinstance(choices, list) and choices:
                        c0 = choices[0] if isinstance(choices[0], dict) else {}
                        msg_d = c0.get("message") if isinstance(c0.get("message"), dict) else {}
                        content = str(msg_d.get("content") or c0.get("text") or "")
                    elif isinstance(obj, dict) and isinstance(obj.get("message"), dict):
                        content = str(obj["message"].get("content") or "")
                    self._update_assistant_msg(asst_id, delta=content, status="done")
                    return

                raw_lines: list[str] = []
                got_sse_delta = False
                for raw_line in resp:
                    if self._cancel_event.is_set():
                        self._update_assistant_msg(asst_id, status="cancelled")
                        return
                    line = (
                        raw_line.decode("utf-8", errors="replace")
                        if isinstance(raw_line, (bytes, bytearray))
                        else str(raw_line)
                    )
                    raw_lines.append(line)
                    delta, is_done = parse_sse_chunk(line)
                    if delta:
                        got_sse_delta = True
                        self._update_assistant_msg(asst_id, delta=delta)
                    if is_done:
                        break

                if not got_sse_delta and raw_lines:
                    # Fallback if server sent single JSON body without JSON Content-Type header
                    joined = "".join(raw_lines).strip()
                    if joined.startswith("{"):
                        try:
                            obj = json.loads(joined)
                            choices = obj.get("choices") if isinstance(obj, dict) else None
                            if isinstance(choices, list) and choices:
                                msg_d = choices[0].get("message") or {}
                                content = str(msg_d.get("content") or "")
                                if content:
                                    self._update_assistant_msg(asst_id, delta=content)
                        except Exception:
                            pass

                final_status = "cancelled" if self._cancel_event.is_set() else "done"
                self._update_assistant_msg(asst_id, status=final_status)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:240]
            except Exception:
                pass
            err_msg = f"HTTP {exc.code}: {detail or exc.reason}"
            err_msg = _URL_QUERY_SECRET_RE.sub(r"\1***REDACTED***", err_msg)
            log.warning("BYOK chat HTTP error (%s): %s", exc.code, url)
            self._update_assistant_msg(asst_id, status="error", error=err_msg)
        except Exception as exc:  # noqa: BLE001
            err_msg = _URL_QUERY_SECRET_RE.sub(r"\1***REDACTED***", str(exc) or exc.__class__.__name__)
            log.warning("BYOK chat request failed: %s", err_msg)
            self._update_assistant_msg(asst_id, status="error", error=err_msg)

    def test_connection(self, *, urlopen_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
        raw_cfg = self.byok.load_raw()
        endpoint = str(raw_cfg.get("endpoint") or "").strip()
        if not _is_valid_http_url(endpoint):
            return {"ok": False, "error": "Invalid endpoint URL"}
        api_key = self.byok.get_api_key()
        provider = str(raw_cfg.get("provider") or "none").lower()
        if provider != "ollama" and not api_key:
            return {"ok": False, "error": "API key is required"}

        url = normalize_models_url(endpoint)
        headers = {"User-Agent": "PhantomShade-BYOK/0.8"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        opener = urlopen_fn or self._urlopen_fn or urllib.request.urlopen
        t0 = time.monotonic()
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with opener(req, timeout=6) as resp:
                status = getattr(resp, "status", 200)
                latency_ms = int((time.monotonic() - t0) * 1000)
                return {"ok": 200 <= int(status) < 300, "status": int(status), "latencyMs": latency_ms}
        except urllib.error.HTTPError as exc:
            return {"ok": False, "status": exc.code, "error": f"HTTP {exc.code}: {exc.reason}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}
