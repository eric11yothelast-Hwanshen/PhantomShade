"""Custom Macro Studio, Alias Correction Table, Voice History, and macros.sync (#35, #36, #37).

Persists:
- %LOCALAPPDATA%/PhantomShade/macros.json  -> {"macros": [...], "aliases": {...}}
- %LOCALAPPDATA%/PhantomShade/voice_history.jsonl -> ring buffer (max 500 JSON lines)

Security guarantees:
- run_powershell / run_python actions require explicit "allow" via the existing
  StateServer approval bubble before execution.
- launch_exe requires an absolute path (rejects relative paths / path traversal).
- open_url / webhook require http:// or https://.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Callable

from .config import data_dir

log = logging.getLogger(__name__)

_store_lock = threading.RLock()
_history_lock = threading.RLock()

VOICE_HISTORY_MAX = 500
APPROVAL_WAIT_S = 42.0

VALID_ACTION_TYPES = {
    "launch_exe",
    "open_url",
    "run_powershell",
    "run_python",
    "send_hotkey",
    "webhook",
}

HIGH_RISK_ACTIONS = {"run_powershell", "run_python"}

# Compact Traditional -> Simplified character map for alias matching (#37).
_TRAD_TO_SIMP = str.maketrans(
    "記事本體關閉開啟瀏覽網機電腦聲靜調鎖檢頁載靈喚換影話說寫畫圖檔視窗鍵盤飛訊號語音盤算鐘點時間歷錄製觸發動作",
    "记事本体关闭开启浏览网机电脳声静调锁检页载灵唤换影话说写画图档视窗键盘飞讯号语音盘算钟点时间历录制触发动作".replace("脳", "脑"),
)

# Win32 Virtual-Key codes for send_hotkey (#35).
VK_MAP: dict[str, int] = {
    "CTRL": 0x11,
    "CONTROL": 0x11,
    "SHIFT": 0x10,
    "ALT": 0x12,
    "WIN": 0x5B,
    "META": 0x5B,
    "SUPER": 0x5B,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "TAB": 0x09,
    "SPACE": 0x20,
    "BACKSPACE": 0x08,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "INSERT": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "PRINTSCREEN": 0x2C,
    "PRTSC": 0x2C,
    "PLAYPAUSE": 0xB3,
    "MUTE": 0xAD,
    "VOLUMEUP": 0xAF,
    "VOLUMEDOWN": 0xAE,
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
}


def macros_path() -> Path:
    return data_dir() / "macros.json"


def voice_history_path() -> Path:
    return data_dir() / "voice_history.jsonl"


def fold_zh_case(text: str) -> str:
    """Fold case and Traditional->Simplified for consistent bilingual alias matching."""
    return (text or "").strip().lower().translate(_TRAD_TO_SIMP)


def normalize_with_aliases(text: str, aliases: dict[str, str] | None) -> str:
    """Apply alias correction table (multi-to-one, case-insensitive, Trad/Simp tolerant).

    Matches longest keys first so specific phrases beat shorter substrings.
    """
    raw = (text or "").strip()
    if not raw or not aliases:
        return raw

    # Build folded lookup: folded_src -> target
    # Also support slash-separated shorthand keys like "幻影/換影/喚影": "小影"
    pairs: list[tuple[str, str]] = []
    for k, v in aliases.items():
        target = str(v or "").strip()
        if not target:
            continue
        for sub in str(k or "").split("/"):
            folded = fold_zh_case(sub)
            if folded:
                pairs.append((folded, target))

    if not pairs:
        return raw

    # Exact full-string match first
    folded_raw = fold_zh_case(raw)
    for src_f, target in pairs:
        if folded_raw == src_f:
            return target

    # Substring replacement (longest first) using folded positions
    pairs.sort(key=lambda item: len(item[0]), reverse=True)
    current = raw
    for src_f, target in pairs:
        cur_folded = fold_zh_case(current)
        if src_f not in cur_folded:
            continue
        out: list[str] = []
        pos = 0
        slen = len(src_f)
        while pos < len(current):
            idx = cur_folded.find(src_f, pos)
            if idx < 0:
                out.append(current[pos:])
                break
            out.append(current[pos:idx])
            out.append(target)
            pos = idx + slen
        current = "".join(out)
    return current


def parse_hotkey(keys: str) -> list[tuple[str, int]]:
    """Parse a hotkey spec like 'Ctrl+Shift+S' into [(KEY_NAME, vk_code), ...].

    Raises ValueError on empty or unknown key names.
    """
    raw = (keys or "").strip()
    if not raw:
        raise ValueError("Hotkey string is empty")
    parts = [p.strip().upper() for p in re.split(r"\s*\+\s*", raw) if p.strip()]
    if not parts:
        raise ValueError("Hotkey string has no keys")
    result: list[tuple[str, int]] = []
    for p in parts:
        if p not in VK_MAP:
            raise ValueError(f"Unknown hotkey key: {p}")
        result.append((p, VK_MAP[p]))
    return result


def is_absolute_exe_path(path: str) -> bool:
    """True for Windows absolute paths (C:\\... or \\\\server\\...) or POSIX absolute paths."""
    p = (path or "").strip()
    if not p:
        return False
    if re.match(r"^[A-Za-z]:[\\/]", p):
        return True
    if p.startswith("\\\\"):
        return True
    return os.path.isabs(p)


def _send_hotkey_win32(vk_codes: list[int]) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    for vk in vk_codes:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vk_codes):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    return True


def build_macros_sync_payload(macros: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the shared-protocol `macros.sync` data payload (#36).

    Contract: {"macros": [{"id": str, "label": str, "trigger": str}]}
    """
    items: list[dict[str, str]] = []
    for m in macros:
        if not isinstance(m, dict) or not m.get("enabled", True):
            continue
        mid = str(m.get("id") or "").strip()
        triggers = m.get("triggers") or []
        if isinstance(triggers, str):
            triggers = [t.strip() for t in triggers.split(",") if t.strip()]
        first_trigger = str(triggers[0]).strip() if triggers else ""
        if not mid or not first_trigger:
            continue
        label = str(m.get("label") or first_trigger).strip()
        items.append({"id": mid, "label": label, "trigger": first_trigger})
    return {"macros": items}


def broadcast_macros_sync(ws, macros: list[dict[str, Any]]) -> bool:
    """Broadcast macros.sync to all connected Android clients."""
    if ws is None:
        return False
    try:
        payload = build_macros_sync_payload(macros)
        ws.broadcast("macros.sync", payload)
        return True
    except Exception:
        log.exception("broadcast macros.sync failed")
        return False


def build_macro_list_v2_payload(macros: list[dict[str, Any]], *, updated_at: int | None = None) -> dict[str, Any]:
    """Build C6 frozen `macro.list` payload: `{macros: [{id, label, trigger}], updatedAt}` (#52)."""
    base = build_macros_sync_payload(macros)
    base["updatedAt"] = int(updated_at if updated_at is not None else time.time() * 1000)
    return base


def broadcast_macro_list_v2(ws, macros: list[dict[str, Any]]) -> bool:
    """Broadcast C6 `macro.list` to connected Android devices."""
    if ws is None or not hasattr(ws, "broadcast"):
        return False
    try:
        ws.broadcast("macro.list", build_macro_list_v2_payload(macros))
        return True
    except Exception:
        log.debug("broadcast macro.list failed", exc_info=True)
        return False


class MacroStore:
    """Thread-safe atomic storage for macros.json and voice_history.jsonl."""

    def __init__(
        self,
        path: Path | None = None,
        history_path: Path | None = None,
    ) -> None:
        self._path = path
        self._history_path = history_path

    @property
    def path(self) -> Path:
        return self._path or macros_path()

    @property
    def history_path(self) -> Path:
        return self._history_path or voice_history_path()

    def load(self) -> dict[str, Any]:
        with _store_lock:
            p = self.path
            if p.is_file():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        macros = data.get("macros")
                        aliases = data.get("aliases")
                        return {
                            "macros": macros if isinstance(macros, list) else [],
                            "aliases": aliases if isinstance(aliases, dict) else {},
                        }
                except Exception:
                    log.exception("macros.json load failed, returning empty")
            return {"macros": [], "aliases": {}}

    def save(self, data: dict[str, Any]) -> None:
        with _store_lock:
            p = self.path
            tmp: Path | None = None
            try:
                payload = json.dumps(
                    {
                        "macros": data.get("macros", []),
                        "aliases": data.get("aliases", {}),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                p.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix="macros.", suffix=".tmp", dir=str(p.parent))
                tmp = Path(tmp_name)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write(payload)
                    f.flush()
                os.replace(tmp, p)
                tmp = None
            except Exception:
                log.exception("macros.json save failed")
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)

    def get_macros(self) -> list[dict[str, Any]]:
        return self.load()["macros"]

    def set_macros(self, macros: list[dict[str, Any]]) -> list[dict[str, Any]]:
        cleaned: list[dict[str, Any]] = []
        for item in macros:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or f"macro-{uuid.uuid4().hex[:8]}").strip()
            triggers = item.get("triggers") or []
            if isinstance(triggers, str):
                triggers = [t.strip() for t in re.split(r"[,;\n]", triggers) if t.strip()]
            else:
                triggers = [str(t).strip() for t in triggers if str(t).strip()]
            action = item.get("action") if isinstance(item.get("action"), dict) else {}
            atype = str(action.get("type") or "").strip()
            if atype not in VALID_ACTION_TYPES:
                continue
            label = str(item.get("label") or (triggers[0] if triggers else mid)).strip()
            cleaned.append({
                "id": mid,
                "label": label,
                "triggers": triggers,
                "action": action,
                "enabled": bool(item.get("enabled", True)),
            })
        data = self.load()
        data["macros"] = cleaned
        self.save(data)
        return cleaned

    def get_aliases(self) -> dict[str, str]:
        return self.load()["aliases"]

    def set_aliases(self, aliases: dict[str, str]) -> dict[str, str]:
        cleaned = {
            str(k).strip(): str(v).strip()
            for k, v in (aliases or {}).items()
            if str(k).strip() and str(v).strip()
        }
        data = self.load()
        data["aliases"] = cleaned
        self.save(data)
        return cleaned

    def add_alias(self, heard: str, canonical: str) -> dict[str, str]:
        aliases = self.get_aliases()
        h = (heard or "").strip()
        c = (canonical or "").strip()
        if h and c:
            aliases[h] = c
            return self.set_aliases(aliases)
        return aliases

    # ── voice_history.jsonl (ring buffer max 500) ───────────
    def append_history(
        self,
        source: str,
        raw_text: str,
        matched: str,
        result: str,
        normalized_text: str | None = None,
    ) -> dict[str, Any]:
        entry = {
            "ts": int(time.time() * 1000),
            "source": str(source or "manual"),
            "rawText": str(raw_text or ""),
            "normalizedText": str(normalized_text if normalized_text is not None else raw_text),
            "matched": str(matched or ""),
            "result": str(result or "")[:300],
        }
        with _history_lock:
            p = self.history_path
            p.parent.mkdir(parents=True, exist_ok=True)
            lines: list[str] = []
            if p.is_file():
                try:
                    lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
                except Exception:
                    lines = []
            lines.append(json.dumps(entry, ensure_ascii=False))
            if len(lines) > VOICE_HISTORY_MAX:
                lines = lines[-VOICE_HISTORY_MAX:]
            fd, tmp_name = tempfile.mkstemp(prefix="vhist.", suffix=".tmp", dir=str(p.parent))
            tmp = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lines) + "\n")
                os.replace(tmp, p)
            finally:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
        return entry

    def get_history(self, limit: int = 100) -> list[dict[str, Any]]:
        with _history_lock:
            p = self.history_path
            if not p.is_file():
                return []
            out: list[dict[str, Any]] = []
            for ln in p.read_text(encoding="utf-8").splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    out.append(json.loads(ln))
                except Exception:
                    continue
            if limit > 0:
                return out[-limit:]
            return out

    def clear_history(self) -> None:
        with _history_lock:
            p = self.history_path
            if p.is_file():
                p.unlink(missing_ok=True)


class MacroEngine:
    """Matches and executes user-defined macros with safety & approval guards."""

    def __init__(
        self,
        store: MacroStore | None = None,
        server=None,
        approval_fn: Callable[[str, str], str] | None = None,
        subprocess_run: Callable[..., Any] | None = None,
        hotkey_fn: Callable[[list[int]], bool] | None = None,
        urlopen_fn: Callable[..., Any] | None = None,
    ) -> None:
        self.store = store or MacroStore()
        self.server = server
        self._approval_fn = approval_fn
        self._subprocess_run = subprocess_run or subprocess.run
        self._hotkey_fn = hotkey_fn or _send_hotkey_win32
        self._urlopen_fn = urlopen_fn or urllib.request.urlopen

    def match(self, text: str) -> dict[str, Any] | None:
        """Find the first enabled macro whose trigger matches text (regex/phrase, case+Trad/Simp folded)."""
        folded = fold_zh_case(text)
        if not folded:
            return None
        for macro in self.store.get_macros():
            if not macro.get("enabled", True):
                continue
            for trig in macro.get("triggers") or []:
                t_folded = fold_zh_case(str(trig))
                if not t_folded:
                    continue
                try:
                    if re.search(t_folded, folded):
                        return macro
                except re.error:
                    if t_folded in folded:
                        return macro
        return None

    def _request_approval(self, tool_name: str, summary: str) -> str:
        if self._approval_fn is not None:
            return str(self._approval_fn(tool_name, summary))
        if self.server is None:
            return "deny"
        request_id = uuid.uuid4().hex
        self.server.approvals.create(request_id)
        self.server.push_approval({
            "requestId": request_id,
            "toolName": tool_name,
            "summary": summary[:300],
        })
        return str(self.server.approvals.wait(request_id, APPROVAL_WAIT_S))

    def execute(self, macro: dict[str, Any]) -> str:
        """Execute a matched macro dict and return a user-facing English status string."""
        action = macro.get("action") or {}
        atype = str(action.get("type") or "")
        label = str(macro.get("label") or macro.get("id") or "Macro")

        if atype == "launch_exe":
            exe_path = str(action.get("path") or "").strip()
            if not is_absolute_exe_path(exe_path):
                return f"⚠ Macro '{label}' blocked: launch_exe requires an absolute path"
            if sys.platform == "win32":
                os.startfile(exe_path)  # noqa: S606
                return f"🚀 Launched {label}"
            return f"⚠ Macro '{label}': launch_exe is Windows-only"

        if atype == "open_url":
            url = str(action.get("url") or "").strip()
            if not re.match(r"^https?://", url, re.IGNORECASE):
                return f"⚠ Macro '{label}' blocked: URL must start with http:// or https://"
            webbrowser.open(url)
            return f"🌐 Opened {label}"

        if atype == "send_hotkey":
            keys = str(action.get("keys") or "").strip()
            parsed = parse_hotkey(keys)
            vk_codes = [vk for _name, vk in parsed]
            ok = self._hotkey_fn(vk_codes)
            return f"⌨ Sent hotkey {keys}" if ok else f"⚠ Hotkey {keys} is Windows-only"

        if atype == "webhook":
            url = str(action.get("url") or "").strip()
            if not re.match(r"^https?://", url, re.IGNORECASE):
                return f"⚠ Macro '{label}' blocked: webhook URL must start with http:// or https://"
            method = str(action.get("method") or "POST").upper()
            payload_raw = action.get("payload")
            data_bytes: bytes | None = None
            headers = {"User-Agent": "PhantomShade-Macro/0.7"}
            if payload_raw is not None and payload_raw != "":
                if isinstance(payload_raw, (dict, list)):
                    data_bytes = json.dumps(payload_raw).encode("utf-8")
                else:
                    data_bytes = str(payload_raw).encode("utf-8")
                headers["Content-Type"] = "application/json"
            req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
            with self._urlopen_fn(req, timeout=10) as resp:
                code = getattr(resp, "status", 200)
            return f"🔗 Webhook '{label}' completed (HTTP {code})"

        if atype in HIGH_RISK_ACTIONS:
            script = str(action.get("script") or "").strip()
            if not script:
                return f"⚠ Macro '{label}' has an empty script"
            decision = self._request_approval(
                atype,
                f"Macro '{label}' wants to run {atype}:\n{script[:200]}",
            )
            if decision != "allow":
                return f"🛑 Macro '{label}' denied ({decision})"
            if atype == "run_powershell":
                cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]
            else:
                cmd = [sys.executable, "-c", script]
            proc = self._subprocess_run(cmd, capture_output=True, text=True, timeout=30)
            rc = getattr(proc, "returncode", 0)
            if rc == 0:
                return f"✅ Macro '{label}' completed"
            err = (getattr(proc, "stderr", "") or "").strip()[:120]
            return f"⚠ Macro '{label}' failed (exit {rc}){': ' + err if err else ''}"

        return f"⚠ Unsupported macro action type: {atype}"
