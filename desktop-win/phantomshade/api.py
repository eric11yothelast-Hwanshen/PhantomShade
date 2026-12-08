"""pywebview JS bridge API: the frontend calls window.pywebview.api.<method>().

v0.7.0 (Shell 4 desktop integration):
- Ext loader bridge: list_ext_windows() / open_ext_window(ext_id)
- #42 Persistent SQLite notification center: get_history(query, source, limit), export_history()
- #43 Command palette: get_palette_items(), open_palette(), close_palette()
- #44 Mini dock & rich tray controls: open_mini_dock(), close_mini_dock(),
      toggle_click_through(), disconnect_phone(), get_dock_state()
- #45 Desktop i18n: get_locale(), get_i18n_bundle(), set_setting("locale", ...), tr() bubbles
- #46 Console themes: set_setting("theme"|"accent"|"splash", ...)
- #47 Diagnostics & redacted ZIP export: get_diagnostics(), get_diagnostics_json(),
      export_diagnostics_zip()
- #48 Agent Hooks wizard: detect_agent_configs(), preview_agent_hook(),
      install_agent_hook(), test_agent_hook()
"""
from __future__ import annotations

import json
import logging
import re
import socket
import sys
import threading
import time
import types
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import config_schema, hooks_wizard, i18n, self_update
from .api_fragments import load_api_fragments
from .config import config_path, exports_dir, log_path, save_config
from .ext import registry as ext_registry
from .i18n import tr
from .netinfo import lan_ip, pairing_text
from .state_server import PORT as HTTP_PORT, StateServer
from .updater import check_update
from .version import APP_VERSION, RELEASES_URL, REPO_URL
from .win32_utils import (
    center_position,
    get_window_rect,
    hwnd_of,
    is_autostart_enabled,
    move_window_by,
    move_window_to,
    set_autostart,
)

log = logging.getLogger(__name__)

COMMAND_HISTORY_MAX = 20

BUILTIN_PALETTE_COMMANDS: list[dict[str, str]] = [
    {"id": "cmd:open_console", "kind": "command", "titleKey": "palette.cmd.open_console", "title": "Open Console", "command": "open console", "keywords": "console main settings dashboard 主視窗 控制台"},
    {"id": "cmd:find_phone", "kind": "command", "titleKey": "palette.cmd.find_phone", "title": "Find My Phone", "command": "find my phone", "keywords": "phone ring locate 找手機"},
    {"id": "cmd:my_ip", "kind": "command", "titleKey": "palette.cmd.my_ip", "title": "Show Pairing IP", "command": "my ip", "keywords": "ip address pair 配對"},
    {"id": "cmd:check_update", "kind": "command", "titleKey": "palette.cmd.check_update", "title": "Check for Updates", "command": "check update", "keywords": "update version release 檢查更新"},
    {"id": "cmd:update_now", "kind": "command", "titleKey": "palette.cmd.update_now", "title": "Download & Install Update", "command": "update now", "keywords": "self update upgrade 更新"},
    {"id": "cmd:test_bubble", "kind": "command", "titleKey": "palette.cmd.test_bubble", "title": "Send Test Bubble", "command": "test bubble", "keywords": "notification test 測試氣泡"},
    {"id": "cmd:volume_up", "kind": "command", "titleKey": "palette.cmd.volume_up", "title": "Volume Up", "command": "volume up", "keywords": "audio louder 音量"},
    {"id": "cmd:volume_down", "kind": "command", "titleKey": "palette.cmd.volume_down", "title": "Volume Down", "command": "volume down", "keywords": "audio quieter 音量"},
    {"id": "cmd:mute", "kind": "command", "titleKey": "palette.cmd.mute", "title": "Mute Audio", "command": "mute", "keywords": "silent audio 靜音"},
    {"id": "cmd:unmute", "kind": "command", "titleKey": "palette.cmd.unmute", "title": "Unmute Audio", "command": "unmute", "keywords": "audio sound 取消靜音"},
    {"id": "cmd:play_pause", "kind": "command", "titleKey": "palette.cmd.play_pause", "title": "Play / Pause Media", "command": "play pause", "keywords": "music media 播放 暫停"},
    {"id": "cmd:next_track", "kind": "command", "titleKey": "palette.cmd.next_track", "title": "Next Track", "command": "next track", "keywords": "music skip 下一首"},
    {"id": "cmd:lock_screen", "kind": "command", "titleKey": "palette.cmd.lock_screen", "title": "Lock Screen", "command": "lock screen", "keywords": "lock workstation 鎖定"},
    {"id": "cmd:battery", "kind": "command", "titleKey": "palette.cmd.battery", "title": "Check Battery", "command": "battery", "keywords": "power charge 電量"},
    {"id": "cmd:time", "kind": "command", "titleKey": "palette.cmd.time", "title": "What Time Is It", "command": "what time is it", "keywords": "clock 幾點"},
    {"id": "cmd:date", "kind": "command", "titleKey": "palette.cmd.date", "title": "What Is the Date", "command": "what is the date", "keywords": "calendar 日期"},
    {"id": "cmd:notepad", "kind": "command", "titleKey": "palette.cmd.notepad", "title": "Open Notepad", "command": "notepad", "keywords": "editor 記事本"},
    {"id": "cmd:calculator", "kind": "command", "titleKey": "palette.cmd.calculator", "title": "Open Calculator", "command": "calculator", "keywords": "calc 計算機"},
    {"id": "cmd:browser", "kind": "command", "titleKey": "palette.cmd.browser", "title": "Open Browser", "command": "browser", "keywords": "web 瀏覽器"},
    {"id": "cmd:hide_pet", "kind": "command", "titleKey": "palette.cmd.hide_pet", "title": "Hide Pet", "command": "hide pet", "keywords": "hide ghost 隱藏桌寵"},
    {"id": "cmd:show_pet", "kind": "command", "titleKey": "palette.cmd.show_pet", "title": "Show Pet", "command": "show pet", "keywords": "show ghost 顯示桌寵"},
    {"id": "cmd:download_model", "kind": "command", "titleKey": "palette.cmd.download_model", "title": "Download Voice Model", "command": "download model", "keywords": "voice kws sherpa 模型"},
    {"id": "cmd:help", "kind": "command", "titleKey": "palette.cmd.help", "title": "Show Help", "command": "help", "keywords": "guide commands 說明"},
]

_SENSITIVE_KEY_RE = re.compile(r"(token|secret|password|passwd|fingerprint|key|auth)", re.IGNORECASE)


def check_port_in_use(host: str, port: int) -> bool:
    """Return True if `(host, port)` is currently bound/in-use, False if free."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, int(port)))
        return False
    except OSError:
        return True
    finally:
        try:
            sock.close()
        except Exception:
            pass


def detect_webview2_version() -> str:
    """Query the Windows registry for installed Edge WebView2 Runtime version."""
    if sys.platform != "win32":
        return "unknown"
    try:
        import winreg

        guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        candidates = [
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
        ]
        for root, subkey in candidates:
            try:
                with winreg.OpenKey(root, subkey) as k:
                    ver, _ = winreg.QueryValueEx(k, "pv")
                    if ver:
                        return str(ver)
            except OSError:
                continue
    except Exception:
        log.debug("WebView2 registry probe failed", exc_info=True)
    return "unknown"


def redact_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Deep-copy `cfg` and redact sensitive keys (token, fingerprint, secret, password)."""
    def _scrub(obj: Any) -> Any:
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if _SENSITIVE_KEY_RE.search(str(k)) and v:
                    out[k] = "***REDACTED***"
                else:
                    out[k] = _scrub(v)
            return out
        if isinstance(obj, list):
            return [_scrub(x) for x in obj]
        return obj

    return _scrub(cfg)


def _probe_firewall_status() -> str:
    try:
        from . import firewall_helper  # type: ignore[attr-defined]

        for fn_name in ("get_status", "status", "check_rule"):
            fn = getattr(firewall_helper, fn_name, None)
            if callable(fn):
                return str(fn())
    except Exception:
        pass
    return "unknown"


def _probe_mic_count() -> str:
    try:
        import sounddevice as sd

        devs = sd.query_devices()
        count = sum(1 for d in devs if int(d.get("max_input_channels", 0) or 0) > 0)
        return str(count)
    except Exception:
        return "unavailable"


def _probe_model_sha256() -> str:
    try:
        from .model_downloader import default_models_dir, verify_installed

        models_dir = default_models_dir()
        manifest = models_dir / "manifest.json"
        if not manifest.is_file():
            return "not-installed"
        ok, detail = verify_installed(models_dir)
        return f"ok ({detail})" if ok else f"failed ({detail})"
    except Exception:
        return "unknown"


def _probe_tls_fingerprint() -> str:
    try:
        from . import tls as tls_mod  # type: ignore[attr-defined]

        for fn_name in ("get_fingerprint", "fingerprint", "cert_fingerprint"):
            fn = getattr(tls_mod, fn_name, None)
            if callable(fn):
                fp = fn()
                if fp:
                    s = str(fp)
                    return s[:12] + "..." if len(s) > 16 else s
    except Exception:
        pass
    return "none"


def _probe_click_through_module():
    try:
        from .ext import pet_engine_ext  # type: ignore[attr-defined]

        return pet_engine_ext
    except Exception:
        return None


class PetApi:
    """Facade JS bridge API: existing methods + dynamically loaded `api_fragments/`."""

    def __init__(self, server: StateServer, cfg: dict, command_handler=None, voice=None, ws=None) -> None:
        self.server = server
        self.cfg = cfg
        self.command_handler = command_handler  # commands.CommandHandler
        self.voice = voice  # voice_wake.VoiceController
        self.ws = ws  # ws_server.WsServer (optional, injected by main.py)
        self.window = None  # primary pet window (slot 1), attached by main.py / PetWindowManager
        self.main_window = None  # v0.8.0 primary SPA window
        self.console_window = None  # legacy alias pointing to main_window
        self.palette_window = None  # #43 command palette window
        self.mini_dock_window = None  # #44 mini dock window
        self.aux_windows: dict[str, Any] = {}  # aux_id -> pywebview Window
        self.ext_windows: dict[str, Any] = {}  # kept for legacy callers
        self.pet_manager = None  # PetWindowManager (Contract C5)
        self.hotkey_manager = None  # HotkeyManager (injected by main.py)
        self.has_tray = False  # set True by main.py after the tray starts
        self.on_open_console = None  # callback injected by main.py
        self.on_navigate_main = None  # callback(page_id) injected by main.py
        self.on_open_palette = None  # callback injected by main.py
        self.on_open_mini_dock = None  # callback injected by main.py
        self.on_open_aux_window = None  # callback(win_id) injected by main.py
        self.on_open_ext_window = None  # legacy fallback callback(ext_id, title, url)
        self.on_resident_toggle = None  # callback(enabled) injected by main.py
        self.on_tray_refresh = None  # callback injected by main.py to refresh tray icon/state
        self.on_tray_rebuild = None  # callback injected by main.py to rebuild tray labels on locale change
        self.on_window_minimize = None
        self.on_window_maximize = None
        self.on_window_close = None
        self.on_quit = None  # callback injected by main.py (closes everything)
        self._download_thread: threading.Thread | None = None
        self._update_thread: threading.Thread | None = None
        self._last_progress = 0.0
        self._click_through_enabled = False
        self._main_maximized = True

        # Contract C3: internal registry of exposed JS bridge methods
        self._registered_methods: dict[str, Any] = {}
        for attr_name in dir(type(self)):
            if attr_name.startswith("_") or attr_name in ("attach", "register_method", "list_registered_methods"):
                continue
            attr = getattr(self, attr_name, None)
            if callable(attr):
                self._registered_methods[attr_name] = attr

        load_api_fragments(self, self.register_method)

    def register_method(self, name: str, fn: Callable[..., Any]) -> None:
        """Bind a public JS-bridge method onto this PetApi instance (Contract C3)."""
        clean = str(name or "").strip()
        if not clean or clean.startswith("_") or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", clean):
            raise ValueError(f"invalid bridge method name: {name!r}")
        if not callable(fn):
            raise TypeError(f"bridge method {name!r} must be callable")
        bound = types.MethodType(fn, self) if getattr(fn, "__self__", None) is None else fn
        setattr(self, clean, bound)
        self._registered_methods[clean] = bound

    def list_registered_methods(self) -> list[str]:
        """Return sorted names of all registered JS-bridge methods."""
        return sorted(self._registered_methods.keys())

    def attach(self, window) -> None:
        self.window = window

    # ── ext loader bridge (Rule 3 / #04 SPA routing) ─────────
    def list_ext_windows(self) -> str:
        """Return JSON list of registered ext routes (`[{id, title, url}]`)."""
        return json.dumps(ext_registry.list_windows(), ensure_ascii=False)

    def open_ext_window(self, ext_id: str) -> bool:
        """Route an extension tool directly inside the SPA main window (#04)."""
        eid = str(ext_id or "").strip()
        desc = ext_registry.get(eid)
        if not desc or not (desc.window_url or desc.page_id):
            log.warning("open_ext_window: unknown or headless ext_id=%s", ext_id)
            return False

        page_id = ext_registry.resolve_page_id(desc.ext_id, desc.window_url)
        if self.on_navigate_main:
            try:
                self.on_navigate_main(page_id)
                return True
            except Exception:
                log.exception("open_ext_window SPA route failed for %s", ext_id)
                return False

        if self.main_window is not None:
            try:
                self.main_window.show()
                payload = json.dumps(page_id)
                self.main_window.evaluate_js(
                    f"window.PhantomApp && window.PhantomApp.navigate && window.PhantomApp.navigate({payload})"
                )
                return True
            except Exception:
                log.exception("open_ext_window main_window route failed for %s", ext_id)

        if self.on_open_ext_window:
            try:
                self.on_open_ext_window(desc.ext_id, desc.resolved_title(), desc.window_url)
                return True
            except Exception:
                log.exception("open_ext_window fallback failed for %s", ext_id)
                return False
        return False

    # ── dragging (frontend pointer events -> Win32 SetWindowPos) ──
    def drag_move(self, dx: float, dy: float) -> list[int]:
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return [0, 0]
        try:
            x, y = move_window_by(hwnd, int(dx), int(dy))
        except Exception:
            log.debug("drag_move failed", exc_info=True)
            return [0, 0]
        return [x, y]

    def drag_end(self) -> None:
        """Drag finished: persist the coordinates."""
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return
        try:
            x, y, _w, _h = get_window_rect(hwnd)
            self.cfg["x"], self.cfg["y"] = x, y
            save_config(self.cfg)
        except Exception:
            log.exception("drag_end failed")

    # ── bubble approval replies ──────────────────────────────
    def decide(self, request_id: str, decision: str) -> None:
        if decision in ("allow", "deny", "ask"):
            self.server.approvals.resolve(request_id, decision)

    def dismiss_bubble(self) -> None:
        self.server.push_bubble("", "info", 0)

    # ── command pipeline ─────────────────────────────────────
    def send_command(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        self._remember_command(text)
        if self.command_handler:
            self.command_handler.handle(text, "manual")

    def _remember_command(self, text: str) -> None:
        """Append to the persisted command history (deduped consecutive, capped)."""
        try:
            hist = self.cfg.setdefault("commandHistory", [])
            if hist and hist[-1] == text:
                return
            hist.append(text)
            del hist[:-COMMAND_HISTORY_MAX]
            save_config(self.cfg)
        except Exception:
            log.exception("command history save failed")

    def get_command_history(self) -> str:
        """Command input history for up/down arrows (JSON array, oldest -> newest)."""
        return json.dumps(self.cfg.get("commandHistory", []), ensure_ascii=False)

    def clear_command_history(self) -> bool:
        try:
            self.cfg["commandHistory"] = []
            save_config(self.cfg)
            return True
        except Exception:
            return False

    def run_command(self, text: str) -> None:
        """Used by the quick-menu one-tap buttons (same as send_command, separate semantics)."""
        self.send_command(text)

    # ── #43 command palette ──────────────────────────────────
    def get_palette_items(self) -> str:
        """Return localized built-in commands + macros + ext SPA routes."""
        items: list[dict[str, str]] = []
        for cmd in BUILTIN_PALETTE_COMMANDS:
            item = dict(cmd)
            title_key = item.pop("titleKey", "")
            if title_key:
                item["title"] = tr(title_key, default=item["title"])
            items.append(item)

        # Optional Shell 3 macro_engine integration (graceful if not merged yet)
        try:
            from . import macro_engine  # type: ignore[attr-defined]

            list_fn = getattr(macro_engine, "list_macros", None)
            if callable(list_fn):
                for m in list_fn() or []:
                    if isinstance(m, dict):
                        name = str(m.get("name") or m.get("label") or m.get("id") or "")
                        if name:
                            items.append(
                                {
                                    "id": f"macro:{name}",
                                    "kind": "macro",
                                    "title": tr(
                                        "palette.macro_prefix",
                                        default="Macro: {name}",
                                        name=name,
                                    ),
                                    "command": str(m.get("trigger") or name),
                                    "keywords": "macro 巨集 " + str(m.get("description") or ""),
                                }
                            )
        except Exception:
            pass

        for ext in ext_registry.list_windows():
            items.append(
                {
                    "id": f"ext:{ext['id']}",
                    "kind": "ext",
                    "title": ext["title"],
                    "extId": ext["id"],
                    "pageId": ext_registry.resolve_page_id(ext["id"], ext.get("url")),
                    "keywords": f"tool extension 工具 {ext['id']} {ext['title']}",
                }
            )
        return json.dumps(items, ensure_ascii=False)

    def open_palette(self) -> bool:
        if self.on_open_palette:
            try:
                self.on_open_palette()
                return True
            except Exception:
                log.exception("open_palette failed")
        return False

    def close_palette(self) -> None:
        try:
            if self.palette_window is not None:
                self.palette_window.hide()
        except Exception:
            pass

    # ── #44 mini dock & rich tray controls ───────────────────
    def open_mini_dock(self) -> bool:
        if self.on_open_mini_dock:
            try:
                self.on_open_mini_dock()
                self.cfg.setdefault("miniDock", {})["enabled"] = True
                save_config(self.cfg)
                return True
            except Exception:
                log.exception("open_mini_dock failed")
        return False

    def close_mini_dock(self) -> None:
        try:
            if self.mini_dock_window is not None:
                self.mini_dock_window.destroy()
                self.mini_dock_window = None
            self.cfg.setdefault("miniDock", {})["enabled"] = False
            save_config(self.cfg)
        except Exception:
            log.debug("close_mini_dock failed", exc_info=True)

    def has_click_through(self) -> bool:
        mod = _probe_click_through_module()
        return bool(mod and any(callable(getattr(mod, fn, None)) for fn in ("toggle_click_through", "set_click_through")))

    def toggle_click_through(self) -> bool:
        mod = _probe_click_through_module()
        if not mod:
            return False
        try:
            toggle_fn = getattr(mod, "toggle_click_through", None)
            if callable(toggle_fn):
                res = toggle_fn(self.window)
                self._click_through_enabled = bool(res)
                return self._click_through_enabled
            set_fn = getattr(mod, "set_click_through", None)
            if callable(set_fn):
                want = not self._click_through_enabled
                set_fn(self.window, want)
                self._click_through_enabled = want
                return self._click_through_enabled
        except Exception:
            log.exception("toggle_click_through failed")
        return False

    def disconnect_phone(self) -> bool:
        """Broadcast disconnect notice and close all connected WS phone clients."""
        ws = self.ws or (getattr(self.command_handler, "ws", None) if self.command_handler else None)
        if not ws:
            return False
        try:
            if hasattr(ws, "broadcast"):
                ws.broadcast("session.disconnect", {"reason": "user_requested"})
            clients = list(getattr(ws, "_clients", ()) or ())
            loop = getattr(ws, "_loop", None)
            if clients:
                if loop and not loop.is_closed():
                    import asyncio

                    for c in clients:
                        try:
                            asyncio.run_coroutine_threadsafe(c.close(code=1000, reason="Disconnected by desktop"), loop)
                        except Exception:
                            pass
                try:
                    ws._clients.clear()
                except Exception:
                    pass
            self.server.push_bubble(tr("bubble.phone_disconnected"), "info", 5000, source="phone")
            self._notify_tray()
            return True
        except Exception:
            log.exception("disconnect_phone failed")
            return False

    def get_dock_state(self) -> str:
        voice_running = False
        if self.voice:
            try:
                voice_running = bool(self.voice.status().get("running"))
            except Exception:
                pass
        ws = self.ws or (getattr(self.command_handler, "ws", None) if self.command_handler else None)
        client_count = int(getattr(ws, "client_count", 0) or 0) if ws else 0
        return json.dumps(
            {
                "dnd": bool(self.cfg.get("dnd")),
                "voiceRunning": voice_running,
                "hasClickThrough": self.has_click_through(),
                "clickThrough": self._click_through_enabled,
                "clientCount": client_count,
                "hasTray": self.has_tray,
            },
            ensure_ascii=False,
        )

    # ── #45 / C7 desktop i18n ────────────────────────────────
    def get_locale(self) -> str:
        return i18n.get_locale()

    def get_i18n_bundle(self, locale: str = "") -> str:
        loc = locale or self.cfg.get("ui", {}).get("locale", i18n.get_locale())
        return json.dumps(i18n.load_console_bundle(loc), ensure_ascii=False)

    def broadcast_i18n_changed(self, locale: str | None = None) -> int:
        """Broadcast `i18n.changed` event + bundle to every live pywebview window (C7 / #95)."""
        loc = i18n.normalize_locale(locale or i18n.get_locale())
        payload = json.dumps(
            {"locale": loc, "bundle": i18n.load_all_bundles(loc)},
            ensure_ascii=False,
        )
        script = (
            "(function(d){"
            "try{window.dispatchEvent(new CustomEvent('i18n.changed',{detail:d}));}catch(_){}"
            "try{if(window.PhantomI18n&&window.PhantomI18n.apply){window.PhantomI18n.apply(d);}}catch(_){}"
            "try{if(window.Phantom&&window.Phantom.onI18nChanged){window.Phantom.onI18nChanged(d);}}catch(_){}"
            f"}})({payload});"
        )
        targets: list[Any] = []
        seen_ids: set[int] = set()

        def _add(win: Any) -> None:
            if win is not None and id(win) not in seen_ids:
                seen_ids.add(id(win))
                targets.append(win)

        _add(self.main_window)
        _add(self.console_window)
        _add(self.window)
        if self.pet_manager is not None and hasattr(self.pet_manager, "active_windows"):
            try:
                for pw in self.pet_manager.active_windows():
                    _add(pw)
            except Exception:
                pass
        _add(self.palette_window)
        _add(self.mini_dock_window)
        for aw in list(self.aux_windows.values()):
            _add(aw)
        for ew in list(self.ext_windows.values()):
            _add(ew)

        notified = 0
        for win in targets:
            eval_fn = getattr(win, "evaluate_js", None)
            if callable(eval_fn):
                try:
                    eval_fn(script)
                    notified += 1
                except Exception:
                    log.debug("i18n broadcast skipped for closed window", exc_info=True)
        return notified

    # ── about / updates / history ────────────────────────────
    def get_about(self) -> str:
        """About panel data (JSON string)."""
        voice_running = False
        if self.voice:
            try:
                voice_running = bool(self.voice.status().get("running"))
            except Exception:
                pass
        ws_port = int(self.cfg.get("ws", {}).get("port", 47826))
        ws = self.ws or (getattr(self.command_handler, "ws", None) if self.command_handler else None)
        client_count = int(getattr(ws, "client_count", 0) or 0) if ws else 0
        hints = self.cfg.get("hints", {}) or {}
        ui_cfg = self.cfg.get("ui", {}) or {}
        hk_cfg = self.cfg.get("hotkey", {}) or {}
        pet_cfg = self.cfg.get("pet", {}) or {}
        scale = float(config_schema.get_by_path(self.cfg, "appearance.scale", self.cfg.get("petScale", 1.0)) or 1.0)
        info = {
            "version": APP_VERSION,
            "repoUrl": REPO_URL,
            "releasesUrl": RELEASES_URL,
            "channel": self.cfg.get("update", {}).get("channel", "stable"),
            "autoCheck": bool(self.cfg.get("update", {}).get("autoCheck", True)),
            "autoDownload": bool(self.cfg.get("update", {}).get("autoDownload", True)),
            "dnd": bool(self.cfg.get("dnd")),
            "petScale": scale,
            "bubbleTtl": int(self.cfg.get("bubble", {}).get("ttlSec", 8)),
            "clipboardSync": bool(self.cfg.get("clipboardSync")),
            "autostart": is_autostart_enabled(),
            "hasTray": self.has_tray,
            "voiceRunning": voice_running,
            "wsEnabled": bool(self.cfg.get("ws", {}).get("enabled", True)),
            "wsPort": ws_port,
            "clientCount": client_count,
            # v0.5.0
            "lanIp": lan_ip(),
            "pairing": pairing_text(lan_ip(), ws_port),
            "welcome": not bool(hints.get("welcomeShown", False)),
            "consoleOnStart": bool(self.cfg.get("console", {}).get("showOnStart", False)),
            "selfUpdateSupported": self_update.can_self_update(),
            # v0.7.0 / v0.8.0
            "locale": ui_cfg.get("locale", i18n.get_locale()),
            "theme": ui_cfg.get("theme", "dark"),
            "bgTheme": ui_cfg.get("bgTheme", "midnight"),
            "accent": ui_cfg.get("accent", "#a78bfa"),
            "highContrast": bool(ui_cfg.get("highContrast", False)),
            "splash": bool(ui_cfg.get("splash", True)),
            "residentEnabled": bool(pet_cfg.get("residentEnabled", True)),
            "closeBehavior": ui_cfg.get("closeBehavior", "minimize_to_tray"),
            "hotkeyLabel": str(hk_cfg.get("label", "Ctrl+K")),
            "hotkeyEnabled": bool(hk_cfg.get("enabled", True)),
            "miniDockOpen": self.mini_dock_window is not None,
            "extWindows": ext_registry.list_windows(),
        }
        return json.dumps(info, ensure_ascii=False)

    def check_update(self) -> str:
        """In-app update check (background; result pushed via window.Phantom.onUpdateResult)."""
        channel = self.cfg.get("update", {}).get("channel", "stable")

        def worker() -> None:
            result = check_update(channel)
            payload = json.dumps(result or {"failed": True}, ensure_ascii=False)
            try:
                self.window.evaluate_js(f"window.Phantom && window.Phantom.onUpdateResult({payload})")
            except Exception:
                log.exception("update result push failed")
                if result is None:
                    self.server.push_bubble(tr("bubble.update_check_failed"), "warn", 8000)
                elif result["isNewer"]:
                    self.server.push_bubble(
                        tr("bubble.update_available", latest=result["latest"]), "success", 15000, bypass_dnd=True
                    )
                else:
                    self.server.push_bubble(tr("bubble.update_up_to_date", version=APP_VERSION), "success", 6000)

        threading.Thread(target=worker, daemon=True, name="phantom-update-check").start()
        return "checking"

    def check_update_sync(self) -> str:
        """Synchronous update check for the console (returns the result JSON directly)."""
        channel = self.cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        return json.dumps(result or {"failed": True}, ensure_ascii=False)

    # ── v0.4.0 in-app self-update ────────────────────────────
    def download_update(self) -> str:
        """Start the background self-update download using the current channel."""
        channel = self.cfg.get("update", {}).get("channel", "stable")
        st = self_update.get_state()
        if st["phase"] in ("downloading", "applying"):
            return "downloading"

        def worker() -> None:
            result = check_update(channel)
            if result is None:
                self.server.push_bubble(tr("bubble.update_check_failed"), "warn", 8000)
                return
            if not result.get("isNewer"):
                self.server.push_bubble(tr("bubble.update_up_to_date", version=APP_VERSION), "success", 6000)
                return
            if not result.get("exeUrl"):
                self.server.push_bubble(tr("bubble.update_no_asset", latest=result["latest"]), "warn", 10000)
                return
            self.server.push_bubble(
                tr("bubble.update_downloading", latest=result["latest"]), "info", 6000, bypass_dnd=True
            )
            self_update.download_update(result)

        if self._update_thread and self._update_thread.is_alive():
            return "checking"
        self._update_thread = threading.Thread(
            target=worker, daemon=True, name="phantom-self-update-api"
        )
        self._update_thread.start()
        return "started"

    def get_update_state(self) -> str:
        """Self-update progress/state for the UI (polled)."""
        return json.dumps(self_update.get_state(), ensure_ascii=False)

    def cancel_update(self) -> bool:
        """Abort an in-flight self-update download."""
        return self_update.cancel_update()

    def apply_update(self) -> bool:
        """Swap in the downloaded build and restart the app (phase must be ready)."""
        ok = self_update.apply_update()
        if ok and self.on_quit:
            try:
                self.on_quit()
            except Exception:
                log.exception("quit after apply_update failed")
        return ok

    # ── #42 persistent notification center ───────────────────
    def get_history(self, query: str = "", source: str = "", limit: int = 100) -> str:
        """Notification history (SQLite-backed, supports keyword query + source filter)."""
        return json.dumps(
            self.server.get_history(limit=int(limit or 100), query=str(query or ""), source=str(source or "")),
            ensure_ascii=False,
        )

    def clear_history(self) -> bool:
        """Clear the notification history."""
        try:
            self.server.clear_history()
            return True
        except Exception:
            log.exception("clear_history failed")
            return False

    def export_history(self) -> str:
        """Export notification history JSON to %LOCALAPPDATA%/PhantomShade/exports/."""
        try:
            return self.server.export_history()
        except Exception:
            log.exception("export_history failed")
            return ""

    # ── #47 diagnostics + redacted ZIP export ────────────────
    def _collect_diagnostics_dict(self) -> dict[str, Any]:
        ws_port = int(self.cfg.get("ws", {}).get("port", 47826))
        try:
            ip = lan_ip()
        except Exception:
            ip = "unknown"
        try:
            cfg_p = str(config_path())
        except Exception:
            cfg_p = "unknown"
        upd = self_update.get_state()
        return {
            "version": APP_VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
            "python": f"{sys.version.split()[0]} on {sys.platform}",
            "webview2": detect_webview2_version(),
            "configPath": cfg_p,
            "logPath": str(log_path()),
            "httpPort": HTTP_PORT,
            "httpPortInUse": check_port_in_use("127.0.0.1", HTTP_PORT),
            "wsPort": ws_port,
            "wsPortInUse": check_port_in_use("0.0.0.0", ws_port),
            "wsEnabled": bool(self.cfg.get("ws", {}).get("enabled", True)),
            "lanIp": ip,
            "mdnsEnabled": bool(self.cfg.get("mdns", {}).get("enabled", True)),
            "firewall": _probe_firewall_status(),
            "micCount": _probe_mic_count(),
            "modelSha256": _probe_model_sha256(),
            "tlsFingerprint": _probe_tls_fingerprint(),
            "updateChannel": self.cfg.get("update", {}).get("channel", "stable"),
            "updatePhase": f"{upd.get('phase')} {upd.get('version') or ''}".strip(),
            "updateError": upd.get("error") or "-",
            "dnd": bool(self.cfg.get("dnd")),
            "tray": self.has_tray,
            "autostart": is_autostart_enabled(),
            "voiceEnabled": bool(self.cfg.get("voice", {}).get("enabled", True)),
            "tokenSet": bool(self.cfg.get("token")),
            "historyEntries": self.server.history_count() if hasattr(self.server, "history_count") else len(self.server.get_history(limit=100)),
        }

    def get_diagnostics_json(self) -> str:
        """Structured JSON diagnostics for the Console diagnostics panel (#47)."""
        return json.dumps(self._collect_diagnostics_dict(), ensure_ascii=False)

    def get_diagnostics(self) -> str:
        """Plain-text support bundle: version, runtime, WebView2, ports, firewall, mic, model, TLS."""
        d = self._collect_diagnostics_dict()
        lines = [
            f"PhantomShade v{d['version']}",
            f"Frozen build: {d['frozen']}",
            f"Python: {d['python']}",
            f"WebView2: {d['webview2']}",
            f"Config: {d['configPath']}",
            f"Log: {d['logPath']}",
            f"HTTP {d['httpPort']} in-use: {d['httpPortInUse']}",
            f"WS: {'on' if d['wsEnabled'] else 'off'} port {d['wsPort']} (in-use: {d['wsPortInUse']})",
            f"LAN IP: {d['lanIp']}",
            f"mDNS: {'on' if d['mdnsEnabled'] else 'off'}",
            f"Firewall: {d['firewall']}",
            f"Microphones: {d['micCount']}",
            f"Model SHA-256: {d['modelSha256']}",
            f"TLS Fingerprint: {d['tlsFingerprint']}",
            f"Update channel: {d['updateChannel']}",
            f"Update phase: {d['updatePhase']}",
            f"Update error: {d['updateError']}",
            f"DND: {d['dnd']}",
            f"Tray: {d['tray']}",
            f"Autostart: {d['autostart']}",
            f"Voice enabled: {d['voiceEnabled']}",
            f"Token set: {d['tokenSet']}",
            f"History entries: {d['historyEntries']}",
        ]
        return "\n".join(lines)

    def export_diagnostics_zip(self, export_dir: Path | str | None = None) -> str:
        """Bundle redacted config.json + PhantomShade.log + diagnostics.txt into a ZIP (#47)."""
        try:
            target_dir = Path(export_dir) if export_dir is not None else exports_dir()
            target_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            zip_path = target_dir / f"diagnostics-{stamp}.zip"

            token_val = str(self.cfg.get("token") or "")
            redacted_cfg = redact_config(self.cfg)
            diag_txt = self.get_diagnostics()
            if token_val:
                diag_txt = diag_txt.replace(token_val, "***REDACTED***")

            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("diagnostics.txt", diag_txt.encode("utf-8"))
                zf.writestr(
                    "config.redacted.json",
                    json.dumps(redacted_cfg, ensure_ascii=False, indent=2).encode("utf-8"),
                )
                lp = log_path()
                if lp.is_file():
                    raw_log = lp.read_text(encoding="utf-8", errors="replace")
                    if token_val:
                        raw_log = raw_log.replace(token_val, "***REDACTED***")
                    zf.writestr("PhantomShade.log", raw_log.encode("utf-8"))
            return str(zip_path)
        except Exception:
            log.exception("export_diagnostics_zip failed")
            return ""

    def copy_diagnostics(self) -> bool:
        """Copy the diagnostics bundle to the clipboard (no telemetry, no upload)."""
        try:
            from .win32_utils import set_clipboard_text

            return bool(set_clipboard_text(self.get_diagnostics()))
        except Exception:
            log.exception("copy_diagnostics failed")
            return False

    def copy_text(self, text: str) -> bool:
        """Copy arbitrary UI text (pairing info, release notes) to the clipboard."""
        try:
            from .win32_utils import set_clipboard_text

            return bool(set_clipboard_text(str(text or "")[:4000]))
        except Exception:
            log.exception("copy_text failed")
            return False

    # ── #48 AI Agent Hooks wizard ────────────────────────────
    def detect_agent_configs(self) -> str:
        return json.dumps(hooks_wizard.detect_agents(), ensure_ascii=False)

    def preview_agent_hook(self, agent_id: str) -> str:
        return json.dumps(hooks_wizard.preview_hook_config(agent_id), ensure_ascii=False)

    def install_agent_hook(self, agent_id: str) -> str:
        return json.dumps(hooks_wizard.install_hook_config(agent_id), ensure_ascii=False)

    def test_agent_hook(self) -> str:
        res = hooks_wizard.send_simulated_test(token=str(self.cfg.get("token") or ""), port=HTTP_PORT)
        if res.get("ok"):
            self.server.push_bubble(tr("bubble.hook_test_sent"), "success", 6000, source="agent-hook")
        return json.dumps(res, ensure_ascii=False)

    # ── settings panel single entry point ─────────────────────
    def _notify_tray(self) -> None:
        if self.on_tray_refresh:
            try:
                self.on_tray_refresh()
            except Exception:
                pass

    def _rebuild_tray(self) -> None:
        if self.on_tray_rebuild:
            try:
                self.on_tray_rebuild()
            except Exception:
                pass

    def set_setting(self, key: str, value) -> bool:
        """Validate via C1 config_schema -> update cfg -> save -> apply side effects."""
        try:
            canonical = config_schema.resolve_key(key)
            # Legacy compatibility: channel="other" falls back to "stable" if caller sent arbitrary str?
            # Wait: schema rejects invalid enum, while channel callers only pass "stable"/"beta".
            ok, err, coerced = config_schema.validate_value(canonical, value)
            if not ok:
                log.debug("set_setting rejected (%s=%r): %s", key, value, err)
                return False

            if canonical == "autostart":
                applied = set_autostart(
                    bool(coerced),
                    frozen=bool(getattr(sys, "frozen", False)),
                    exe_path=sys.executable,
                    script_path=str(_main_py_path()),
                )
                if not applied:
                    return False

            config_schema.set_by_path(self.cfg, canonical, coerced)

            # Side-effect synchronization
            if canonical == "appearance.scale":
                self.cfg["petScale"] = coerced
                pet_engine = getattr(self, "_pet_engine", None)
                if pet_engine is not None and isinstance(getattr(pet_engine, "appearance", None), dict):
                    pet_engine.appearance["scale"] = coerced
            elif canonical in ("ws.port", "link.port"):
                config_schema.set_by_path(self.cfg, "ws.port", coerced)
                config_schema.set_by_path(self.cfg, "link.port", coerced)
            elif canonical == "ui.locale":
                loc = i18n.set_locale(str(coerced))
                config_schema.set_by_path(self.cfg, "ui.locale", loc)
                self._rebuild_tray()
                self.broadcast_i18n_changed(loc)
            elif canonical == "ui.language":
                eff = i18n.detect_system_locale() if coerced == "auto" else str(coerced)
                loc = i18n.set_locale(eff)
                config_schema.set_by_path(self.cfg, "ui.locale", loc)
                self._rebuild_tray()
                self.broadcast_i18n_changed(loc)
            elif canonical == "pet.residentEnabled":
                if callable(self.on_resident_toggle):
                    try:
                        self.on_resident_toggle(bool(coerced))
                    except Exception:
                        log.exception("on_resident_toggle failed")

            save_config(self.cfg)
            self._notify_tray()
            log.info("setting changed: %s (%s) = %s", key, canonical, coerced)
            return True
        except Exception:
            log.exception("set_setting failed: %s", key)
            return False

    def mark_hint_shown(self, name: str) -> bool:
        """Remember a one-time bubble (welcome / firewall) so it never nags again."""
        key = str(name or "").strip()
        if not key:
            return False
        try:
            self.cfg.setdefault("hints", {})[key + "Shown"] = True
            save_config(self.cfg)
            return True
        except Exception:
            log.exception("mark_hint_shown failed")
            return False

    # ── window control ───────────────────────────────────────
    def reset_position(self) -> list[int]:
        """One tap: move the pet back on screen (in case it was dragged off-screen)."""
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return [0, 0]
        x, y, w, h = get_window_rect(hwnd)
        nx, ny = center_position(w, h)
        move_window_to(hwnd, nx, ny)
        self.cfg["x"], self.cfg["y"] = nx, ny
        save_config(self.cfg)
        return [nx, ny]

    def hide_pet(self) -> None:
        """Hide the pet window (only allowed when the tray is available; tray 'Show' restores it)."""
        if not self.has_tray:
            return
        try:
            if self.window:
                self.window.hide()
        except Exception:
            log.exception("hide failed")

    def show_pet(self) -> None:
        """Show the pet window again (SPA / tray counterpart of hide_pet)."""
        try:
            if self.pet_manager is not None:
                self.pet_manager.show_slot(1)
            elif self.window:
                self.window.show()
        except Exception:
            log.exception("show failed")

    def open_console(self) -> None:
        """Open (or focus) the main SPA desktop window."""
        if self.on_open_console:
            try:
                self.on_open_console()
            except Exception:
                log.exception("open_console failed")

    def quit_app(self) -> None:
        """Quit the app (quick menu / tray / main window). Closes every window."""
        try:
            if self.on_quit:
                self.on_quit()
                return
        except Exception:
            log.exception("quit callback failed")
        if self.pet_manager is not None and hasattr(self.pet_manager, "destroy_all"):
            try:
                self.pet_manager.destroy_all()
            except Exception:
                pass
        for w in list(self.aux_windows.values()) + list(self.ext_windows.values()) + [
            self.palette_window,
            self.mini_dock_window,
            self.console_window,
            self.main_window,
            self.window,
        ]:
            try:
                if w:
                    w.destroy()
            except Exception:
                log.exception("quit destroy failed")

    # ── voice wake control ───────────────────────────────────
    def get_voice_status(self) -> str:
        if not self.voice:
            return json.dumps({"running": False, "enabled": False})
        return json.dumps(self.voice.status(), ensure_ascii=False)

    def start_voice(self) -> str:
        if not self.voice:
            return "unavailable"
        ok, _reason, msg = self.voice.start()
        self._notify_tray()
        return "ok" if ok else msg

    def stop_voice(self) -> str:
        if self.voice:
            self.voice.stop()
        self._notify_tray()
        return "ok"

    # ── model download (one tap; background, auto-starts wake on completion) ──
    def download_models(self, model: str = "zh-en") -> str:
        if self._download_thread and self._download_thread.is_alive():
            return "busy"
        self._last_progress = 0.0

        def worker() -> None:
            try:
                from .model_downloader import DownloadCancelled, download_model, reset_cancel

                reset_cancel()
                result = download_model(model, on_progress=self._progress_bubble)
                if result:
                    self.server.push_bubble(
                        tr("bubble.model_downloaded", model=model), "success", 6000, source="voice"
                    )
                    if self.voice:
                        ok, reason, msg = self.voice.start()
                        if not ok and reason != "running":
                            self.server.push_bubble(msg, "warn", 8000, source="voice")
                        self._notify_tray()
                else:
                    self.server.push_bubble(tr("bubble.model_missing_after"), "error", 10000, source="voice")
            except Exception as e:  # noqa: BLE001
                from .model_downloader import DownloadCancelled

                if isinstance(e, DownloadCancelled):
                    self.server.push_bubble(tr("bubble.model_cancelled"), "warn", 6000, source="voice")
                    return
                log.exception("model download failed")
                self.server.push_bubble(tr("bubble.model_failed", err=e), "error", 12000, source="voice")

        self._download_thread = threading.Thread(
            target=worker, daemon=True, name="phantom-model-dl"
        )
        self._download_thread.start()
        log.info("model download started: %s", model)
        return "started"

    def cancel_model_download(self) -> bool:
        """Abort the in-flight wake-model download (v0.4.0)."""
        if not (self._download_thread and self._download_thread.is_alive()):
            return False
        from .model_downloader import cancel_download

        return cancel_download()

    def _progress_bubble(self, done: int, total: int) -> None:
        """Throttled download progress bubble (every 3 seconds or on completion)."""
        now = time.time()
        if now - self._last_progress < 3.0 and done < total:
            return
        self._last_progress = now
        pct = int(done * 100 / total) if total else 0
        self.server.push_bubble(
            tr("bubble.model_progress", pct=pct, done_mb=done // 1048576, total_mb=total // 1048576),
            "info",
            0,
            source="voice",
        )

    # ── config ───────────────────────────────────────────────
    def get_config(self) -> str:
        return json.dumps(self.cfg, ensure_ascii=False)

    def set_config(self, cfg_json: str) -> bool:
        """Deep-merge a partial config patch (a flat update would wipe nested keys)."""
        try:
            patch: dict[str, Any] = json.loads(cfg_json)
            if not isinstance(patch, dict):
                return False
        except Exception:
            return False
        from .config import _deep_merge

        _deep_merge(self.cfg, patch)
        save_config(self.cfg)
        return True

    def ping(self) -> str:
        return "pong"


def _main_py_path():
    return Path(__file__).resolve().parent.parent / "main.py"
