"""Shell 1 API fragment: SPA shell snapshot, C1 config schema, C2 frontend error logging,
window controls, 6px Win32 borderless resize, custom background picker, and hotkey updates.
"""
from __future__ import annotations

import base64
import ctypes
import json
import logging
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .. import config_schema, hooks_wizard, i18n, self_update
from ..config import backgrounds_dir, log_path, save_config
from ..ext import registry as ext_registry
from ..hotkey_manager import HOTKEY_PRESETS, format_hotkey_label
from ..netinfo import lan_ip, pairing_text
from ..state_server import PORT as HTTP_PORT
from ..version import APP_VERSION, RELEASES_URL, REPO_URL
from ..win32_utils import hwnd_of, is_autostart_enabled
from ..window_state import capture_window_state, load_window_state

log = logging.getLogger(__name__)
front_log = logging.getLogger("phantomshade.frontend")

MAX_BG_BYTES = 25 * 1024 * 1024
ALLOWED_BG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}

# Win32 non-client hit-test constants for 6px frameless edge drag-to-resize (#02)
_WM_NCLBUTTONDOWN = 0x00A1
_HT_EDGES: dict[str, int] = {
    "w": 10,
    "left": 10,
    "e": 11,
    "right": 11,
    "n": 12,
    "top": 12,
    "nw": 13,
    "top-left": 13,
    "ne": 14,
    "top-right": 14,
    "s": 15,
    "bottom": 15,
    "sw": 16,
    "bottom-left": 16,
    "se": 17,
    "bottom-right": 17,
}


def _file_data_url(path: Path) -> str:
    if not path.is_file():
        return ""
    ext = path.suffix.lower()
    mime = _MIME_BY_EXT.get(ext, "image/png")
    try:
        raw = path.read_bytes()
        if not raw or len(raw) > MAX_BG_BYTES:
            return ""
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception:
        log.debug("failed reading background image %s", path, exc_info=True)
        return ""


def _redact_cfg_for_ui(cfg: dict[str, Any]) -> dict[str, Any]:
    copy_cfg = json.loads(json.dumps(cfg))
    if "token" in copy_cfg:
        copy_cfg["tokenSet"] = bool(copy_cfg.get("token"))
        copy_cfg["token"] = "***REDACTED***" if copy_cfg.get("token") else ""
    return copy_cfg


def _ensure_front_log_persisted(line: str) -> None:
    """Guarantee frontend errors reach PhantomShade.log even outside main() FileHandler setup."""
    lp = log_path()
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.FileHandler):
            try:
                if Path(handler.baseFilename).resolve() == lp.resolve():
                    return
            except Exception:
                pass
    try:
        lp.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with lp.open("a", encoding="utf-8") as f:
            f.write(f"{stamp} [phantomshade.frontend] ERROR {line}\n")
    except Exception:
        pass


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Attach Shell 1 SPA bridge methods onto `PetApi` via `register(name, fn)`."""

    def log_front_error(self, source: str = "ui", message: str = "", stack: str = "") -> bool:
        """Persist frontend runtime/bridge errors to PhantomShade.log (Contract C2)."""
        try:
            src = str(source or "ui").replace("\r", " ").replace("\n", " ")[:64]
            msg = str(message or "unknown frontend error").replace("\r", " ").replace("\n", " ")[:600]
            stk = str(stack or "").replace("\r", " ")[:1200]
            formatted = f"[{src}] {msg}" + (f" | {stk}" if stk else "")
            front_log.error("%s", formatted)
            _ensure_front_log_persisted(formatted)
            return True
        except Exception:
            return False

    def get_config_schema(self) -> str:
        """Return C1 schema fields & aliases for dynamic settings rendering."""
        return json.dumps(config_schema.export_schema_metadata(), ensure_ascii=False)

    def get_setting(self, key: str) -> str:
        canonical = config_schema.resolve_key(key)
        val = config_schema.get_by_path(self.cfg, canonical)
        return json.dumps({"key": canonical, "value": val}, ensure_ascii=False)

    def set_settings_batch(self, patch_json: str) -> str:
        """Validate and apply a dictionary of settings through the C1 schema gate."""
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        applied: dict[str, Any] = {}
        rejected: dict[str, str] = {}
        for k, v in patch.items():
            canonical = config_schema.resolve_key(k)
            ok, err, coerced = config_schema.validate_value(canonical, v)
            if not ok:
                rejected[str(k)] = err
                continue
            if self.set_setting(canonical, coerced):
                applied[canonical] = config_schema.get_by_path(self.cfg, canonical)
            else:
                rejected[str(k)] = "apply failed"

        return json.dumps(
            {
                "ok": len(rejected) == 0,
                "applied": applied,
                "rejected": rejected,
            },
            ensure_ascii=False,
        )

    def get_shell_state(self) -> str:
        """Unified snapshot consumed by the v0.8.0 SPA shell & Home Bento cards."""
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        ws_obj = self.ws or (
            getattr(self.command_handler, "ws", None) if self.command_handler else None
        )
        ws_port = int(config_schema.get_by_path(cfg, "ws.port", 47826) or 47826)
        ws_enabled = bool(config_schema.get_by_path(cfg, "ws.enabled", True))

        voice_status: dict[str, Any] = {"running": False, "enabled": False}
        vu_level: dict[str, Any] = {"rms": 0.0, "db": -60.0}
        if self.voice:
            try:
                voice_status = dict(self.voice.status() or {})
            except Exception:
                pass
            try:
                if hasattr(self.voice, "get_level"):
                    vu_level = dict(self.voice.get_level() or vu_level)
            except Exception:
                pass

        # Connected devices & RTT summary
        client_count = int(getattr(ws_obj, "client_count", 0) or 0) if ws_obj else 0
        auth_count = int(getattr(ws_obj, "authenticated_count", 0) or 0) if ws_obj else 0
        dev_statuses = ws_obj.get_device_statuses() if ws_obj and hasattr(ws_obj, "get_device_statuses") else {}
        rtt_summary = ws_obj.get_rtt_summary() if ws_obj and hasattr(ws_obj, "get_rtt_summary") else {}
        paired_devices: list[dict[str, Any]] = []
        if hasattr(self, "list_paired_devices"):
            try:
                paired_devices = json.loads(self.list_paired_devices())
            except Exception:
                paired_devices = []

        # History & today count
        total_notifs = 0
        today_notifs = 0
        try:
            total_notifs = (
                self.server.history_count()
                if hasattr(self.server, "history_count")
                else len(self.server.get_history(limit=1000))
            )
            now_dt = datetime.now()
            day_start_ms = int(
                datetime(now_dt.year, now_dt.month, now_dt.day).timestamp() * 1000
            )
            rows = self.server.get_history(limit=1000)
            today_notifs = sum(1 for r in rows if int(r.get("ts", 0) or 0) >= day_start_ms)
        except Exception:
            pass

        # Pet appearance
        pet_app: dict[str, Any] = {
            "activeSkin": "default",
            "scale": float(config_schema.get_by_path(cfg, "appearance.scale", 1.0) or 1.0),
        }
        pet_engine = getattr(self, "_pet_engine", None)
        if pet_engine is not None and isinstance(getattr(pet_engine, "appearance", None), dict):
            pet_app = dict(pet_engine.appearance)

        # Quick macros (graceful if Shell 3 macro_engine unavailable)
        macros: list[dict[str, Any]] = []
        try:
            from ..macro_engine import MacroStore

            macros = [m for m in MacroStore().get_macros() if m.get("enabled", True)][:8]
        except Exception:
            macros = []

        # AI agent hooks summary
        agents: list[dict[str, Any]] = []
        try:
            agents = hooks_wizard.detect_agents()
        except Exception:
            agents = []

        try:
            ip = lan_ip()
        except Exception:
            ip = "127.0.0.1"

        loc = i18n.get_locale()
        bg_path = str(config_schema.get_by_path(cfg, "ui.customBgPath", "") or "")
        bg_data_url = _file_data_url(Path(bg_path)) if bg_path else ""

        payload = {
            "version": APP_VERSION,
            "repoUrl": REPO_URL,
            "releasesUrl": RELEASES_URL,
            "locale": loc,
            "i18nBundle": i18n.load_all_bundles(loc),
            "config": _redact_cfg_for_ui(cfg),
            "autostart": is_autostart_enabled(),
            "hasTray": bool(self.has_tray),
            "maximized": bool(self.window_is_maximized()),
            "connection": {
                "wsEnabled": ws_enabled,
                "wsPort": ws_port,
                "lanIp": ip,
                "pairing": pairing_text(ip, ws_port),
                "clientCount": client_count,
                "authenticatedCount": auth_count,
                "deviceStatuses": dev_statuses,
                "rttSummary": rtt_summary,
                "pairedDevices": paired_devices,
            },
            "pet": {
                "residentEnabled": bool(config_schema.get_by_path(cfg, "pet.residentEnabled", True)),
                "clickThrough": bool(getattr(self, "_click_through_enabled", False)),
                "appearance": pet_app,
            },
            "voice": {
                "status": voice_status,
                "vu": vu_level,
            },
            "stats": {
                "commandCount": len(cfg.get("commandHistory", []) or []),
                "totalNotifications": total_notifs,
                "todayNotifications": today_notifs,
                "dnd": bool(cfg.get("dnd", False)),
            },
            "macros": macros,
            "agents": agents,
            "httpPort": HTTP_PORT,
            "extWindows": ext_registry.list_windows(),
            "updateState": self_update.get_state(),
            "customBgDataUrl": bg_data_url,
            "hotkeyPresets": list(HOTKEY_PRESETS),
        }
        return json.dumps(payload, ensure_ascii=False)

    # ── Window & Frameless Titlebar Controls (#01, #02, #12) ──
    def window_minimize(self) -> bool:
        try:
            if callable(getattr(self, "on_window_minimize", None)):
                self.on_window_minimize()
                return True
            win = getattr(self, "main_window", None)
            if win is not None:
                win.minimize()
                return True
        except Exception:
            log.debug("window_minimize failed", exc_info=True)
        return False

    def window_toggle_maximize(self) -> bool:
        try:
            if callable(getattr(self, "on_window_maximize", None)):
                return bool(self.on_window_maximize())
            win = getattr(self, "main_window", None)
            if win is not None:
                cur = bool(getattr(self, "_main_maximized", False))
                if cur and hasattr(win, "restore"):
                    win.restore()
                    self._main_maximized = False
                elif hasattr(win, "maximize"):
                    win.maximize()
                    self._main_maximized = True
                capture_window_state(win, maximized=bool(getattr(self, "_main_maximized", False)))
                return bool(getattr(self, "_main_maximized", False))
        except Exception:
            log.debug("window_toggle_maximize failed", exc_info=True)
        return False

    def window_is_maximized(self) -> bool:
        if hasattr(self, "_main_maximized"):
            return bool(getattr(self, "_main_maximized"))
        return bool(load_window_state().get("maximized", True))

    def window_close(self) -> bool:
        try:
            if callable(getattr(self, "on_window_close", None)):
                self.on_window_close()
                return True
            win = getattr(self, "main_window", None)
            if win is not None:
                win.hide()
                return True
        except Exception:
            log.debug("window_close failed", exc_info=True)
        return False

    def window_start_resize(self, edge: str) -> bool:
        """Start native Win32 borderless edge resize (6px border hit zone, #02)."""
        ht = _HT_EDGES.get(str(edge or "").strip().lower())
        if ht is None or sys.platform != "win32":
            return False
        win = getattr(self, "main_window", None)
        if win is None:
            return False
        hwnd = hwnd_of(win)
        if not hwnd:
            return False
        try:
            user32 = ctypes.windll.user32
            user32.ReleaseCapture()
            user32.SendMessageW(hwnd, _WM_NCLBUTTONDOWN, ht, 0)
            return True
        except Exception:
            log.debug("window_start_resize failed", exc_info=True)
            return False

    # ── Custom Background Image (#07) ────────────────────────
    def set_custom_background_file(self, source_path: str) -> str:
        """Validate, copy into managed `backgrounds/`, and activate custom wallpaper."""
        src = Path(str(source_path or "").strip())
        if not src.is_file():
            return json.dumps({"ok": False, "error": "File does not exist"})
        ext = src.suffix.lower() or ".png"
        if ext not in ALLOWED_BG_EXTS:
            return json.dumps({"ok": False, "error": f"Unsupported image format: {ext}"})
        try:
            size = src.stat().st_size
            if size <= 0 or size > MAX_BG_BYTES:
                return json.dumps({"ok": False, "error": "Image size exceeds 25 MB limit"})
            raw = src.read_bytes()
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        bdir = backgrounds_dir()
        target = bdir / f"custom_bg_{int(time.time() * 1000)}{ext}"
        tmp: Path | None = None
        try:
            fd, tmp_name = tempfile.mkstemp(prefix="bg.", suffix=".tmp", dir=str(bdir))
            tmp = Path(tmp_name)
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
            os.replace(tmp, target)
            tmp = None
            for old in bdir.iterdir():
                if old != target and old.name.startswith("custom_bg_"):
                    try:
                        old.unlink(missing_ok=True)
                    except OSError:
                        pass
        except Exception as exc:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
            return json.dumps({"ok": False, "error": str(exc)})

        self.set_setting("ui.customBgPath", str(target))
        return json.dumps(
            {
                "ok": True,
                "path": str(target),
                "dataUrl": _file_data_url(target),
            },
            ensure_ascii=False,
        )

    def pick_custom_background(self) -> str:
        """Open native file dialog to pick a custom background image (#07)."""
        win = getattr(self, "main_window", None) or getattr(self, "window", None)
        if win is None or not hasattr(win, "create_file_dialog"):
            return json.dumps({"ok": False, "error": "File dialog unavailable"})
        try:
            import webview

            selected = win.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=(
                    "Images (*.png;*.jpg;*.jpeg;*.webp;*.bmp)",
                    "All files (*.*)",
                ),
            )
            if not selected:
                return json.dumps({"ok": False, "cancelled": True})
            chosen = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
            return self.set_custom_background_file(chosen)
        except Exception as exc:
            log.exception("pick_custom_background failed")
            return json.dumps({"ok": False, "error": str(exc)})

    def clear_custom_background(self) -> str:
        cur = str(config_schema.get_by_path(self.cfg, "ui.customBgPath", "") or "")
        self.set_setting("ui.customBgPath", "")
        if cur:
            try:
                p = Path(cur)
                if p.is_file() and p.parent.resolve() == backgrounds_dir().resolve():
                    p.unlink(missing_ok=True)
            except Exception:
                pass
        return json.dumps({"ok": True})

    def get_custom_background_url(self) -> str:
        cur = str(config_schema.get_by_path(self.cfg, "ui.customBgPath", "") or "")
        if not cur:
            return json.dumps({"ok": True, "path": "", "dataUrl": ""})
        p = Path(cur)
        data_url = _file_data_url(p)
        return json.dumps(
            {"ok": bool(data_url), "path": cur, "dataUrl": data_url},
            ensure_ascii=False,
        )

    # ── Resident Pet, Navigation, Aux Windows & Hotkeys ───────
    def toggle_pet_resident(self, enabled: Any = None) -> str:
        cur = bool(config_schema.get_by_path(self.cfg, "pet.residentEnabled", True))
        want = (not cur) if enabled is None else bool(enabled)
        self.set_setting("pet.residentEnabled", want)
        return json.dumps({"ok": True, "residentEnabled": want})

    def test_pet_state(self, state: str = "thinking", message: str = "") -> bool:
        st = str(state or "idle").strip().lower()
        try:
            self.server.push_state({"state": st, "message": message or f"State: {st}"})
            return True
        except Exception:
            log.debug("test_pet_state failed", exc_info=True)
            return False

    def update_hotkey(
        self,
        modifiers_json: str,
        vk: int,
        enabled: bool = True,
    ) -> str:
        """Persist and re-register the global palette hotkey (#14, #97)."""
        try:
            mods = (
                json.loads(modifiers_json)
                if isinstance(modifiers_json, str)
                else list(modifiers_json or [])
            )
            if not isinstance(mods, list) or not mods:
                return json.dumps({"ok": False, "error": "modifiers required"})
            vk_int = int(vk)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        label = format_hotkey_label(mods, vk_int)
        hk = self.cfg.setdefault("hotkey", {})
        hk["enabled"] = bool(enabled)
        hk["modifiers"] = [str(m).lower() for m in mods]
        hk["vk"] = vk_int
        hk["label"] = label
        save_config(self.cfg)

        conflict = False
        mgr = getattr(self, "hotkey_manager", None)
        if mgr is not None:
            if hk["enabled"]:
                ok_reg = mgr.reconfigure(hk["modifiers"], vk_int)
                conflict = not ok_reg
            else:
                mgr.unregister()
        return json.dumps(
            {
                "ok": True,
                "enabled": hk["enabled"],
                "modifiers": hk["modifiers"],
                "vk": vk_int,
                "label": label,
                "conflict": conflict,
            },
            ensure_ascii=False,
        )

    def navigate_to_page(self, page_id: str) -> bool:
        target = str(page_id or "home").strip()
        if callable(getattr(self, "on_navigate_main", None)):
            try:
                self.on_navigate_main(target)
                return True
            except Exception:
                log.debug("on_navigate_main failed", exc_info=True)
        win = getattr(self, "main_window", None)
        if win is not None:
            try:
                payload = json.dumps(target)
                win.evaluate_js(
                    f"window.PhantomApp && window.PhantomApp.navigate && window.PhantomApp.navigate({payload})"
                )
                return True
            except Exception:
                pass
        return False

    def open_aux_window(self, win_id: str) -> bool:
        wid = str(win_id or "").strip()
        if callable(getattr(self, "on_open_aux_window", None)):
            try:
                return self.on_open_aux_window(wid) is not None
            except Exception:
                log.exception("open_aux_window failed for %s", wid)
        return False

    def list_aux_windows(self) -> str:
        specs = ["palette", "mini_dock", "widget_card", "toast", "floating_chat"]
        active = sorted(getattr(self, "aux_windows", {}).keys())
        return json.dumps({"registered": specs, "open": active}, ensure_ascii=False)

    def get_shortcuts_catalog(self) -> str:
        hk = self.cfg.get("hotkey", {}) if isinstance(self.cfg, dict) else {}
        pet_cfg = self.cfg.get("pet", {}) if isinstance(self.cfg, dict) else {}
        ct_mod = str(pet_cfg.get("clickThroughModifier", "Alt") or "Alt")
        items = [
            {"combo": str(hk.get("label", "Ctrl+K")), "desc": i18n.tr("shortcuts.palette"), "scope": "global", "action": "palette"},
            {"combo": "Ctrl+B", "desc": i18n.tr("shortcuts.sidebar"), "scope": "window", "action": "sidebar"},
            {"combo": "Ctrl+1..8", "desc": i18n.tr("shortcuts.tabs"), "scope": "window", "action": "tabs"},
            {"combo": "Ctrl+,", "desc": i18n.tr("shortcuts.settings"), "scope": "window", "action": "settings"},
            {"combo": "Ctrl+R", "desc": i18n.tr("shortcuts.refresh"), "scope": "window", "action": "refresh"},
            {"combo": "Esc", "desc": i18n.tr("shortcuts.pet_escape", default="Close radial menu or quick panel"), "scope": "pet", "action": "close_popup"},
            {"combo": "Ctrl+Wheel", "desc": i18n.tr("shortcuts.pet_scale", default="Zoom floating pet (50%–250%)"), "scope": "pet", "action": "scale"},
            {"combo": "Double-Click", "desc": i18n.tr("shortcuts.pet_dblclick", default="Open quick command box"), "scope": "pet", "action": "command"},
            {"combo": "Middle-Click", "desc": i18n.tr("shortcuts.pet_midclick", default="Toggle Do Not Disturb"), "scope": "pet", "action": "dnd"},
            {"combo": ct_mod, "desc": i18n.tr("shortcuts.pet_ct_unlock", default="Hold to unlock click-through"), "scope": "pet", "action": "clickthrough"},
        ]
        return json.dumps(items, ensure_ascii=False)

    # Register all fragment public methods cleanly via Contract C3
    for name, fn in (
        ("log_front_error", log_front_error),
        ("get_config_schema", get_config_schema),
        ("get_setting", get_setting),
        ("set_settings_batch", set_settings_batch),
        ("get_shell_state", get_shell_state),
        ("window_minimize", window_minimize),
        ("window_toggle_maximize", window_toggle_maximize),
        ("window_is_maximized", window_is_maximized),
        ("window_close", window_close),
        ("window_start_resize", window_start_resize),
        ("set_custom_background_file", set_custom_background_file),
        ("pick_custom_background", pick_custom_background),
        ("clear_custom_background", clear_custom_background),
        ("get_custom_background_url", get_custom_background_url),
        ("toggle_pet_resident", toggle_pet_resident),
        ("test_pet_state", test_pet_state),
        ("update_hotkey", update_hotkey),
        ("navigate_to_page", navigate_to_page),
        ("open_aux_window", open_aux_window),
        ("list_aux_windows", list_aux_windows),
        ("get_shortcuts_catalog", get_shortcuts_catalog),
    ):
        register(name, fn)
