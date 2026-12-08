"""Cross-device clipboard history & image attachment manager (#48, C6 clipboard.history).

- Retains recent clipboard entries in memory (default 30, configurable via `clipboard.historyMax`).
- Stores image bytes in memory + session temp directory deleted automatically via `atexit` on exit.
- Generates <= 240px thumbnails & compresses >1,000,000 base64 chars via Pillow when available
  (patterned after PhantomCheck DesktopImageAttachment.kt).
- Enforces `clipboard.otpGuard` when pushing sensitive verification codes to phone.
- Registers C6 `clipboard.history` and wraps `clipboard.sync` via `WsServer.register_handler`.
"""
from __future__ import annotations

import atexit
import base64
import io
import logging
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)

DEFAULT_HISTORY_MAX = 30
MIN_HISTORY_MAX = 10
MAX_HISTORY_MAX = 500
MAX_IMAGE_BASE64_CHARS = 1_000_000
THUMB_MAX_DIM = 240

_OTP_EXACT_RE = re.compile(r"^\s*\d{4,8}\s*$")
_OTP_PHRASE_RE = re.compile(
    r"(?:驗證碼|验证码|動態密碼|动态密码|一次性密碼|verification\s*code|security\s*code|passcode|otp)\D{0,16}\b\d{4,8}\b",
    re.IGNORECASE,
)


def is_otp_text(text: str) -> bool:
    """Detect 4-8 digit OTP / verification codes so otpGuard skips automatic sync."""
    s = str(text or "").strip()
    if not s or len(s) > 240:
        return False
    if _OTP_EXACT_RE.fullmatch(s):
        return True
    return bool(_OTP_PHRASE_RE.search(s))


def _clamp_history_max(val: Any) -> int:
    try:
        iv = int(val)
    except (TypeError, ValueError):
        return DEFAULT_HISTORY_MAX
    return max(MIN_HISTORY_MAX, min(MAX_HISTORY_MAX, iv))


def _strip_data_uri(data_uri_or_b64: str, default_mime: str = "image/png") -> tuple[str, bytes]:
    raw = str(data_uri_or_b64 or "").strip()
    mime = default_mime
    b64_part = raw
    if raw.startswith("data:") and ";base64," in raw:
        header, b64_part = raw.split(";base64,", 1)
        mime = header[5:] or default_mime
    decoded = base64.b64decode(b64_part.encode("ascii"), validate=False)
    return mime, decoded


def prepare_image_attachment(raw_bytes: bytes, mime_type: str = "image/png") -> dict[str, Any]:
    """Build full data URI (compressed if >1M base64 chars) + <=240px thumbnail data URI."""
    if not raw_bytes:
        raise ValueError("Image data is empty")

    eff_mime = mime_type if str(mime_type).startswith("image/") else "image/png"
    out_bytes = bytes(raw_bytes)
    thumb_bytes = out_bytes
    thumb_mime = eff_mime
    width = 0
    height = 0

    try:
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(raw_bytes)) as img:
            width, height = img.size
            # Build <= 240px thumbnail
            thumb_img = img.copy()
            thumb_img.thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM))
            if thumb_img.mode not in ("RGB", "RGBA"):
                thumb_img = thumb_img.convert("RGBA")
            tb = io.BytesIO()
            thumb_img.save(tb, format="PNG", optimize=True)
            thumb_bytes = tb.getvalue()
            thumb_mime = "image/png"

            # Compress full payload if base64 exceeds limit
            cur_b64_len = ((len(out_bytes) + 2) // 3) * 4
            if cur_b64_len > MAX_IMAGE_BASE64_CHARS:
                work = img.convert("RGB")
                for scale in (1.0, 0.75, 0.5, 0.35):
                    w2 = max(120, int(work.width * scale))
                    h2 = max(120, int(work.height * scale))
                    resized = work if scale == 1.0 else work.resize((w2, h2))
                    for quality in (88, 75, 62, 50):
                        buf = io.BytesIO()
                        resized.save(buf, format="JPEG", quality=quality, optimize=True)
                        cand = buf.getvalue()
                        if ((len(cand) + 2) // 3) * 4 <= MAX_IMAGE_BASE64_CHARS:
                            out_bytes = cand
                            eff_mime = "image/jpeg"
                            width, height = resized.size
                            break
                    if eff_mime == "image/jpeg" and ((len(out_bytes) + 2) // 3) * 4 <= MAX_IMAGE_BASE64_CHARS:
                        break
    except Exception:
        # Pillow missing or undecodable test fixture bytes: pass through if within cap
        pass

    full_b64 = base64.b64encode(out_bytes).decode("ascii")
    if len(full_b64) > MAX_IMAGE_BASE64_CHARS:
        raise ValueError("Image exceeds maximum transfer size")
    thumb_b64 = base64.b64encode(thumb_bytes).decode("ascii")

    return {
        "mimeType": eff_mime,
        "dataUri": f"data:{eff_mime};base64,{full_b64}",
        "thumbDataUri": f"data:{thumb_mime};base64,{thumb_b64}",
        "sizeBytes": len(out_bytes),
        "width": width,
        "height": height,
        "rawBytes": out_bytes,
    }


class ClipboardHistoryStore:
    """In-memory clipboard history (text + temp-file-backed image thumbnails)."""

    def __init__(self, cfg: dict[str, Any] | None = None, max_items: int | None = None) -> None:
        self._lock = threading.RLock()
        self._cfg = cfg
        self._explicit_max = _clamp_history_max(max_items) if max_items is not None else None
        self._items: list[dict[str, Any]] = []
        self._temp_dir: Path | None = None
        self._cleaned = False
        atexit.register(self.cleanup)

    def _get_clip_cfg(self) -> dict[str, Any]:
        if isinstance(self._cfg, dict) and isinstance(self._cfg.get("clipboard"), dict):
            return self._cfg["clipboard"]
        return {}

    def get_max_items(self) -> int:
        if self._explicit_max is not None:
            return self._explicit_max
        ccfg = self._get_clip_cfg()
        if "historyMax" in ccfg:
            # Respect configured limit; default 30 if unset, else schema/explicit value
            return _clamp_history_max(ccfg.get("historyMax", DEFAULT_HISTORY_MAX))
        return DEFAULT_HISTORY_MAX

    def set_max_items(self, max_items: int) -> int:
        clamped = _clamp_history_max(max_items)
        with self._lock:
            ccfg = self._get_clip_cfg()
            if isinstance(self._cfg, dict):
                self._cfg.setdefault("clipboard", {})["historyMax"] = clamped
                if self._explicit_max is not None:
                    self._explicit_max = clamped
            else:
                self._explicit_max = clamped
            self._trim_locked()
        return clamped

    def get_otp_guard(self) -> bool:
        return bool(self._get_clip_cfg().get("otpGuard", True))

    def get_max_chars(self) -> int:
        try:
            return max(256, min(50000, int(self._get_clip_cfg().get("maxChars", 5000))))
        except (TypeError, ValueError):
            return 5000

    def _ensure_temp_dir_locked(self) -> Path:
        if self._temp_dir is None or not self._temp_dir.exists():
            self._temp_dir = Path(tempfile.mkdtemp(prefix="phantomshade_clip_"))
            self._cleaned = False
        return self._temp_dir

    def _remove_item_tempfile(self, item: dict[str, Any]) -> None:
        tp = item.get("tempPath")
        if tp:
            try:
                Path(tp).unlink(missing_ok=True)
            except OSError:
                pass

    def _trim_locked(self) -> None:
        cap = self.get_max_items()
        while len(self._items) > cap:
            evicted = self._items.pop()
            self._remove_item_tempfile(evicted)

    def add_text(
        self,
        text: str,
        *,
        src: str = "desktop-win",
        ts: int | None = None,
        item_id: str | None = None,
    ) -> dict[str, Any] | None:
        raw = str(text or "")
        if not raw.strip():
            return None
        clipped = raw[: self.get_max_chars()]
        now_ms = int(ts if ts is not None else time.time() * 1000)

        with self._lock:
            # Dedupe against top entry or any identical recent text item
            for idx, existing in enumerate(self._items):
                if existing.get("kind") == "text" and existing.get("text") == clipped:
                    existing["ts"] = max(int(existing.get("ts") or 0), now_ms)
                    existing["src"] = str(src or existing.get("src") or "desktop-win")
                    self._items.insert(0, self._items.pop(idx))
                    return self._public_item(existing)

            entry: dict[str, Any] = {
                "id": str(item_id or uuid.uuid4().hex[:12]),
                "kind": "text",
                "text": clipped,
                "src": str(src or "desktop-win"),
                "ts": now_ms,
                "isOtp": is_otp_text(clipped),
            }
            self._items.insert(0, entry)
            self._trim_locked()
            return self._public_item(entry)

    def add_image(
        self,
        *,
        raw_bytes: bytes | None = None,
        data_uri: str | None = None,
        mime_type: str = "image/png",
        src: str = "desktop-win",
        label: str = "",
        ts: int | None = None,
        item_id: str | None = None,
    ) -> dict[str, Any]:
        eff_mime = mime_type
        if raw_bytes is None:
            if not data_uri:
                raise ValueError("Either raw_bytes or data_uri is required")
            eff_mime, raw_bytes = _strip_data_uri(data_uri, default_mime=mime_type)

        prepared = prepare_image_attachment(raw_bytes, mime_type=eff_mime)
        eid = str(item_id or uuid.uuid4().hex[:12])
        now_ms = int(ts if ts is not None else time.time() * 1000)
        ext = ".jpg" if prepared["mimeType"] == "image/jpeg" else ".png"

        with self._lock:
            tdir = self._ensure_temp_dir_locked()
            temp_file = tdir / f"{eid}{ext}"
            temp_file.write_bytes(prepared["rawBytes"])

            entry: dict[str, Any] = {
                "id": eid,
                "kind": "image",
                "text": str(label or f"Image ({prepared['width']}x{prepared['height']})").strip(),
                "mimeType": prepared["mimeType"],
                "dataUri": prepared["dataUri"],
                "thumbDataUri": prepared["thumbDataUri"],
                "sizeBytes": prepared["sizeBytes"],
                "width": prepared["width"],
                "height": prepared["height"],
                "tempPath": str(temp_file),
                "src": str(src or "desktop-win"),
                "ts": now_ms,
                "isOtp": False,
            }
            self._items.insert(0, entry)
            self._trim_locked()
            return self._public_item(entry)

    @staticmethod
    def _public_item(item: dict[str, Any]) -> dict[str, Any]:
        out = {
            "id": str(item.get("id") or ""),
            "kind": str(item.get("kind") or "text"),
            "text": str(item.get("text") or ""),
            "src": str(item.get("src") or "desktop-win"),
            "ts": int(item.get("ts") or 0),
            "isOtp": bool(item.get("isOtp", False)),
        }
        if out["kind"] == "image":
            out["mimeType"] = str(item.get("mimeType") or "image/png")
            out["thumbDataUri"] = str(item.get("thumbDataUri") or "")
            out["dataUri"] = str(item.get("dataUri") or "")
            out["sizeBytes"] = int(item.get("sizeBytes") or 0)
            out["width"] = int(item.get("width") or 0)
            out["height"] = int(item.get("height") or 0)
        return out

    def list_items(self, limit: int | None = None) -> list[dict[str, Any]]:
        with self._lock:
            cap = int(limit) if limit is not None and int(limit) > 0 else self.get_max_items()
            return [self._public_item(it) for it in self._items[:cap]]

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        eid = str(item_id or "").strip()
        with self._lock:
            for it in self._items:
                if it.get("id") == eid:
                    return self._public_item(it)
        return None

    def get_temp_file_path(self, item_id: str) -> Path | None:
        eid = str(item_id or "").strip()
        with self._lock:
            for it in self._items:
                if it.get("id") == eid and it.get("tempPath"):
                    return Path(it["tempPath"])
        return None

    def delete_item(self, item_id: str) -> bool:
        eid = str(item_id or "").strip()
        with self._lock:
            for idx, it in enumerate(self._items):
                if it.get("id") == eid:
                    removed = self._items.pop(idx)
                    self._remove_item_tempfile(removed)
                    return True
        return False

    def clear(self) -> int:
        with self._lock:
            cnt = len(self._items)
            for it in self._items:
                self._remove_item_tempfile(it)
            self._items.clear()
            return cnt

    def cleanup(self) -> None:
        """Delete all temporary image files & clear in-memory image payloads on app exit."""
        with self._lock:
            self._items.clear()
            tdir = self._temp_dir
            self._temp_dir = None
            self._cleaned = True
        if tdir is not None and tdir.exists():
            try:
                shutil.rmtree(tdir, ignore_errors=True)
            except Exception:
                pass

    # ── Protocol v2 C6 clipboard.history ─────────────────────

    def build_history_sync_payload(self, limit: int | None = None) -> dict[str, Any]:
        cap = self.get_max_items() if limit is None else _clamp_history_max(limit)
        items = self.list_items(limit=cap)
        sync_items: list[dict[str, Any]] = []
        for it in items:
            entry: dict[str, Any] = {
                "id": it["id"],
                "kind": it["kind"],
                "text": it["text"],
                "ts": it["ts"],
                "src": it["src"],
            }
            if it["kind"] == "image":
                entry["mimeType"] = it.get("mimeType", "image/png")
                entry["thumbDataUri"] = it.get("thumbDataUri", "")
                entry["dataUri"] = it.get("dataUri", "")
            sync_items.append(entry)
        return {"items": sync_items, "maxItems": cap}

    def apply_remote_history(self, data: dict[str, Any]) -> int:
        raw_items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(raw_items, list):
            return 0
        applied = 0
        # Apply oldest first so newest stays at index 0
        ordered = sorted(
            [x for x in raw_items if isinstance(x, dict)],
            key=lambda x: int(x.get("ts") or 0),
        )
        with self._lock:
            existing_ids = {it.get("id") for it in self._items}
        for item in ordered:
            eid = str(item.get("id") or "").strip()
            if eid and eid in existing_ids:
                continue
            kind = str(item.get("kind") or ("image" if item.get("dataUri") or item.get("thumbDataUri") else "text"))
            ts = int(item.get("ts") or time.time() * 1000)
            src = str(item.get("src") or "android-app")
            if kind == "image" and (item.get("dataUri") or item.get("thumbDataUri")):
                try:
                    uri = str(item.get("dataUri") or item.get("thumbDataUri"))
                    self.add_image(
                        data_uri=uri,
                        mime_type=str(item.get("mimeType") or "image/png"),
                        src=src,
                        label=str(item.get("text") or "Image"),
                        ts=ts,
                        item_id=eid or None,
                    )
                    applied += 1
                except Exception:
                    log.debug("skipped invalid remote clipboard image", exc_info=True)
            else:
                txt = str(item.get("text") or "")
                if txt.strip():
                    self.add_text(txt, src=src, ts=ts, item_id=eid or None)
                    applied += 1
        return applied

    def push_item_to_phone(self, ws: Any, item_id: str, *, force_otp: bool = False) -> dict[str, Any]:
        item = self.get_item(item_id)
        if item is None:
            return {"ok": False, "error": "Clipboard entry not found"}
        if item.get("isOtp") and self.get_otp_guard() and not force_otp:
            return {"ok": False, "blockedByOtpGuard": True, "error": "Blocked by OTP guard"}
        if ws is None or not hasattr(ws, "broadcast"):
            return {"ok": False, "error": "WebSocket server unavailable"}

        if item["kind"] == "text":
            ws.broadcast("clipboard.sync", {"text": item["text"]})
        ws.broadcast("clipboard.history", self.build_history_sync_payload())
        return {"ok": True, "item": item}


def register_ws_handlers(
    ws: Any,
    store: ClipboardHistoryStore,
    *,
    on_bubble: Callable[[str, str], None] | None = None,
    set_local_clipboard_fn: Callable[[str], bool] | None = None,
) -> None:
    """Register C6 `clipboard.history` and enhance `clipboard.sync` to record history."""
    if ws is None or not hasattr(ws, "register_handler"):
        return

    def _audit(mtype: str, result: str, meta: dict[str, Any] | None, summary: str) -> None:
        audit = getattr(ws, "audit_log", None)
        if audit is not None and hasattr(audit, "record"):
            try:
                audit.record(
                    msg_type=mtype,
                    result=result,
                    device_id=str((meta or {}).get("deviceId", "")),
                    device_name=str((meta or {}).get("deviceName", "")),
                    summary=summary[:120],
                )
            except Exception:
                pass

    def _on_clipboard_history(_ws_conn: Any, _mid: str, _src: str, data: dict[str, Any], meta: dict[str, Any] | None) -> None:
        cnt = store.apply_remote_history(data or {})
        _audit("clipboard.history", "allowed", meta, f"merged={cnt}")

    def _on_clipboard_sync(_ws_conn: Any, _mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None) -> None:
        text = str((data or {}).get("text") or "")
        dev_name = str((meta or {}).get("deviceName") or src or "phone")
        if text.strip():
            store.add_text(text, src=dev_name)
        cfg = getattr(ws, "cfg", {}) or {}
        if text and cfg.get("clipboardSync"):
            setter = set_local_clipboard_fn
            if setter is None:
                from .win32_utils import set_clipboard_text

                setter = set_clipboard_text
            ok = False
            try:
                if setter(text[:2000]):
                    ok = True
                    if callable(on_bubble):
                        on_bubble("📋 Clipboard received from phone", "info")
                    elif callable(getattr(ws, "on_bubble", None)):
                        ws.on_bubble("📋 Clipboard received from phone", "info")
            except Exception:
                log.debug("set_clipboard_text failed", exc_info=True)
            _audit("clipboard.sync", "allowed" if ok else "failed", meta, f"{len(text)} chars")
        else:
            _audit(
                "clipboard.sync",
                "rejected" if text else "failed",
                meta,
                "clipboardSync disabled" if text else "empty",
            )

    ws.register_handler("clipboard.history", _on_clipboard_history, require_auth=True)
    ws.register_handler("clipboard.sync", _on_clipboard_sync, require_auth=True)
