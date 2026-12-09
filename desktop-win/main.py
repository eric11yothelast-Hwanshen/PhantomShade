"""PhantomShade - Windows desktop main program (v0.8.0 SPA Main Shell).

Startup flow (v0.8.0):
1. Single-instance guard (named mutex)
2. Load config (Contract C1 schema migration + first-run system locale detection)
3. Show native Win32 Splash Screen (#39) BEFORE heavy init & webview.start()
4. Start local HTTP StateServer (127.0.0.1:47825, SQLite history)
5. Load desktop extensions (`phantomshade.ext.load_extensions(api)`)
6. Create the primary frameless maximized SPA main window (`ui/app.html`, #01/#02)
7. Conditionally create floating pet window (slot 1 via PetWindowManager) when
   `pet.residentEnabled` is true (default true -> 2 windows total, zero popup ext windows)
8. Start WsServer (0.0.0.0:47826) + mDNS (reading `link.mdnsName`), HotkeyManager (default Ctrl+K),
   DisplayGuard, fullscreen_watcher, voice wake, and auto-update check
9. Multi-state pystray icon with 100% i18n menu labels & live rebuild on language switch (#91)
"""
from __future__ import annotations

import json
import logging
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

try:
    import webview
except ImportError:  # pragma: no cover - allows headless inspection/tests
    webview = None  # type: ignore[assignment]

from phantomshade import i18n
from phantomshade.api import PetApi
from phantomshade.bridge_facade import bridge_health, build_bridge_facade
from phantomshade.commands import CommandHandler
from phantomshade.config import history_db_path, load_config, log_path, save_config
from phantomshade.display_guard import DisplayGuard, is_fullscreen_on_monitor
from phantomshade.ext import load_extensions, registry as ext_registry
from phantomshade.hotkey_manager import DEFAULT_MODIFIERS, DEFAULT_VK, HotkeyManager
from phantomshade.i18n import tr
from phantomshade.mdns import MdnsBroadcaster
from phantomshade.pet_windows import PET_WINDOW_H, PET_WINDOW_W, PetWindowManager
from phantomshade.splash_window import SplashWindow
from phantomshade.state_server import StateServer
from phantomshade.updater import check_update
from phantomshade.version import APP_VERSION
from phantomshade.voice_wake import VoiceController
from phantomshade.win32_utils import (
    acquire_single_instance,
    apply_pet_transparency,
    center_position,
    clamp_peek,
    dpi_scale,
    get_window_rect,
    hwnd_of,
    is_autostart_enabled,
    is_position_visible,
    move_window_to,
    set_autostart,
)
from phantomshade.window_state import MIN_HEIGHT, MIN_WIDTH, capture_window_state, load_window_state
from phantomshade.ws_server import WsServer

LOG_PATH = log_path()
LOG_MAX_BYTES = 200 * 1024


def _setup_file_logging() -> None:
    """Mirror logs to %LOCALAPPDATA%/PhantomShade/PhantomShade.log (v0.4.0)."""
    try:
        if LOG_PATH.is_file() and LOG_PATH.stat().st_size > LOG_MAX_BYTES:
            keep = LOG_PATH.read_bytes()[-LOG_MAX_BYTES:]
            LOG_PATH.write_bytes(keep)
        handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s %(message)s"))
        logging.getLogger().addHandler(handler)
    except Exception:
        pass


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("phantomshade")

WINDOW_W = PET_WINDOW_W
WINDOW_H = PET_WINDOW_H
PALETTE_W = 540
PALETTE_H = 400
MINI_DOCK_W = 360
MINI_DOCK_H = 56
FULLSCREEN_POLL_S = 2.0
MODEL_PROMPT_DELAY_S = 2.0
MODEL_PROMPT_TIMEOUT_S = 180.0
UPDATE_CHECK_DELAY_S = 4.0

TRAY_STATE_COLORS = {
    "normal": (167, 139, 250, 255),        # brand purple
    "listening": (34, 211, 238, 255),      # cyan
    "disconnected": (148, 163, 184, 255),  # slate gray
    "dnd": (248, 113, 113, 255),           # red
}

# Contract C5: Pre-registered auxiliary windows (palette, mini_dock, and Wave 2 shells)
AUX_WINDOW_SPECS: dict[str, dict[str, Any]] = {
    "palette": {
        "title": "PhantomShade Command Palette",
        "path": "ui/palette.html",
        "width": PALETTE_W,
        "height": PALETTE_H,
        "frameless": True,
        "on_top": True,
        "resizable": False,
        "focus": True,
        "attr": "palette_window",
        "on_show_js": "window.PhantomPalette && window.PhantomPalette.focus()",
    },
    "mini_dock": {
        "title": "PhantomShade Mini Dock",
        "path": "ui/mini_dock.html",
        "width": MINI_DOCK_W,
        "height": MINI_DOCK_H,
        "frameless": True,
        "on_top": True,
        "resizable": False,
        "focus": True,
        "attr": "mini_dock_window",
    },
    "widget_card": {
        "title": "PhantomShade Widget Card",
        "path": "ui/app.html",
        "hash": "#/home?aux=widget_card",
        "width": 320,
        "height": 220,
        "frameless": True,
        "on_top": False,
        "resizable": False,
        "focus": True,
    },
    "toast": {
        "title": "PhantomShade Toast",
        "path": "ui/app.html",
        "hash": "#/notifications?aux=toast",
        "width": 360,
        "height": 112,
        "frameless": True,
        "on_top": True,
        "resizable": False,
        "focus": False,
    },
    "floating_chat": {
        "title": "PhantomShade Floating Chat",
        "path": "ui/app.html",
        "hash": "#/home?aux=floating_chat",
        "width": 400,
        "height": 500,
        "frameless": True,
        "on_top": True,
        "resizable": True,
        "focus": True,
    },
}


def resource_dir() -> Path:
    """Resources live in sys._MEIPASS when frozen by PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def _resolve_aux_url(spec: dict[str, Any]) -> str:
    rel = str(spec.get("path") or "ui/app.html").strip()
    uri = (resource_dir() / rel).as_uri()
    frag = str(spec.get("hash") or "").strip()
    return f"{uri}{frag}" if frag else uri


def _make_tray_icon_image(state: str = "normal", has_update: bool = False):
    """Draw a multi-state ghost tray icon with Pillow (#40)."""
    from PIL import Image, ImageDraw

    color = TRAY_STATE_COLORS.get(state, TRAY_STATE_COLORS["normal"])
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((10, 8, 54, 52), fill=color)
    d.rectangle((10, 30, 54, 52), fill=color)
    d.polygon(
        [(10, 52), (18, 44), (26, 52), (34, 44), (42, 52), (50, 44), (54, 52), (54, 58), (10, 58)],
        fill=color,
    )
    d.ellipse((22, 24, 28, 30), fill=(15, 23, 42, 255))
    d.ellipse((36, 24, 42, 30), fill=(15, 23, 42, 255))
    if has_update:
        d.ellipse((42, 4, 62, 24), fill=(15, 23, 42, 255))
        d.ellipse((45, 7, 59, 21), fill=(34, 197, 94, 255))
    return img


def _compute_tray_state(api: PetApi, cfg: dict, has_update: bool = False) -> tuple[str, bool]:
    if cfg.get("dnd"):
        return "dnd", has_update
    if api.voice:
        try:
            if api.voice.status().get("running"):
                return "listening", has_update
        except Exception:
            pass
    if cfg.get("ws", {}).get("enabled", True) and api.ws is not None:
        if int(getattr(api.ws, "client_count", 0) or 0) == 0:
            return "normal", has_update
    elif not cfg.get("ws", {}).get("enabled", True):
        return "disconnected", has_update
    return "normal", has_update


def _build_tray_menu(pystray_mod: Any, api: PetApi, cfg: dict, actions: dict[str, Any]):
    """Build localized pystray Menu reading every item via `tr('tray.*')` (#91)."""
    menu_cls = pystray_mod.Menu
    item_cls = pystray_mod.MenuItem

    def _is_voice_muted(_item) -> bool:
        if not api.voice:
            return True
        try:
            return not bool(api.voice.status().get("running"))
        except Exception:
            return True

    def _is_resident(_item) -> bool:
        return bool(cfg.get("pet", {}).get("residentEnabled", True))

    menu_items = [
        item_cls(tr("tray.open_main", default="Open PhantomShade"), actions["open_main"], default=True),
        item_cls(
            tr("tray.resident", default="Floating Pet Resident"),
            actions["toggle_resident"],
            checked=_is_resident,
        ),
        item_cls(tr("tray.show_pet", default="Show Floating Pet"), actions["show"]),
        item_cls(tr("tray.hide_pet", default="Hide Floating Pet"), actions["hide"]),
        item_cls(tr("tray.mute_mic", default="Mute Microphone"), actions["toggle_mic"], checked=_is_voice_muted),
    ]
    if api.has_click_through():
        menu_items.append(
            item_cls(
                tr("tray.click_through", default="Click-Through"),
                actions["toggle_click_through"],
                checked=lambda _item: bool(api._click_through_enabled),
            )
        )
    menu_items.extend(
        [
            item_cls(
                tr("tray.dnd", default="Do Not Disturb"),
                actions["toggle_dnd"],
                checked=lambda _item: bool(cfg.get("dnd")),
            ),
            item_cls(tr("tray.disconnect_phone", default="Disconnect Phone"), actions["disconnect_phone"]),
            menu_cls.SEPARATOR,
            item_cls(tr("tray.palette", default="Command Palette"), actions["open_palette"]),
            item_cls(
                tr("tray.mini_dock", default="Mini Control Dock"),
                actions["toggle_mini_dock"],
                checked=lambda _item: api.mini_dock_window is not None,
            ),
        ]
    )

    # Rule 3 / #93: dynamically list registered ext routes with localized titles
    ext_wins = ext_registry.list_windows()
    if ext_wins:
        ext_sub_items = [
            item_cls(
                ew["title"],
                (lambda eid: lambda _icon, _item: api.open_ext_window(eid))(ew["id"]),
            )
            for ew in ext_wins
        ]
        menu_items.append(item_cls(tr("tray.tools", default="Tools"), menu_cls(*ext_sub_items)))

    menu_items.extend(
        [
            menu_cls.SEPARATOR,
            item_cls(
                tr("tray.autostart", default="Start with Windows"),
                actions["toggle_autostart"],
                checked=lambda _item: is_autostart_enabled(),
            ),
            item_cls(tr("tray.check_update", default="Check for Updates"), actions["check_upd"]),
            menu_cls.SEPARATOR,
            item_cls(tr("tray.about", default="About"), actions["about"]),
            item_cls(tr("tray.quit", default="Quit PhantomShade"), actions["quit"]),
        ]
    )
    return menu_cls(*menu_items)


def _start_tray(api: PetApi, server: StateServer, cfg: dict, update_flag: list[bool]) -> object | None:
    """Start the system tray (#40 multi-state + #44 rich menu + #91 i18n rebuild)."""
    if not cfg.get("tray", True):
        return None
    try:
        import pystray

        def refresh_icon_img(icon_obj) -> None:
            try:
                st, upd = _compute_tray_state(api, cfg, bool(update_flag[0]))
                icon_obj.icon = _make_tray_icon_image(st, has_update=upd)
            except Exception:
                pass

        def toggle_dnd(icon, item):
            cfg["dnd"] = not bool(cfg.get("dnd"))
            save_config(cfg)
            server.push_bubble(
                tr("bubble.dnd_on") if cfg["dnd"] else tr("bubble.dnd_off"),
                "info",
                5000,
            )
            refresh_icon_img(icon)

        def toggle_mic(icon, item):
            if not api.voice:
                return
            try:
                running = bool(api.voice.status().get("running"))
            except Exception:
                running = False
            if running:
                api.stop_voice()
            else:
                api.start_voice()
            refresh_icon_img(icon)

        def toggle_resident(icon, item):
            cur = bool(cfg.get("pet", {}).get("residentEnabled", True))
            api.set_setting("pet.residentEnabled", not cur)
            refresh_icon_img(icon)

        def toggle_click_through(icon, item):
            api.toggle_click_through()

        def disconnect_phone(icon, item):
            api.disconnect_phone()
            refresh_icon_img(icon)

        def show(icon, item):
            api.show_pet()
            hwnd = hwnd_of(api.window)
            if hwnd:
                apply_pet_transparency(hwnd)

        def hide(icon, item):
            api.hide_pet()

        def check_upd(icon, item):
            api.check_update()

        def open_main(icon, item):
            api.open_console()

        def open_palette(icon, item):
            api.open_palette()

        def toggle_mini_dock(icon, item):
            if api.mini_dock_window is not None:
                api.close_mini_dock()
            else:
                api.open_mini_dock()

        def toggle_autostart(icon, item):
            want = not is_autostart_enabled()
            ok = set_autostart(
                want,
                frozen=bool(getattr(sys, "frozen", False)),
                exe_path=sys.executable,
                script_path=str(Path(__file__).resolve()),
            )
            if ok:
                cfg["autostart"] = want
                save_config(cfg)
                server.push_bubble(
                    tr("bubble.autostart_on") if want else tr("bubble.autostart_off"),
                    "info",
                    5000,
                )
            else:
                server.push_bubble(tr("bubble.autostart_failed"), "warn", 8000)

        def about(icon, item):
            server.push_bubble(tr("bubble.about", version=APP_VERSION), "info", 8000)

        def quit_(icon, item):
            api.quit_app()

        actions = {
            "open_main": open_main,
            "toggle_resident": toggle_resident,
            "show": show,
            "hide": hide,
            "toggle_mic": toggle_mic,
            "toggle_click_through": toggle_click_through,
            "toggle_dnd": toggle_dnd,
            "disconnect_phone": disconnect_phone,
            "open_palette": open_palette,
            "toggle_mini_dock": toggle_mini_dock,
            "toggle_autostart": toggle_autostart,
            "check_upd": check_upd,
            "about": about,
            "quit": quit_,
        }

        st, upd = _compute_tray_state(api, cfg, bool(update_flag[0]))
        icon = pystray.Icon(
            "PhantomShade",
            _make_tray_icon_image(st, has_update=upd),
            f"PhantomShade v{APP_VERSION}",
            _build_tray_menu(pystray, api, cfg, actions),
        )
        icon.run_daemon()
        api.has_tray = True
        api.on_tray_refresh = lambda: refresh_icon_img(icon)

        def rebuild_menu() -> None:
            try:
                icon.menu = _build_tray_menu(pystray, api, cfg, actions)
                if hasattr(icon, "update_menu"):
                    icon.update_menu()
            except Exception:
                log.debug("tray menu rebuild skipped", exc_info=True)

        api.on_tray_rebuild = rebuild_menu
        log.info("tray icon started")
        return icon
    except Exception:
        log.exception("tray unavailable (pystray/Pillow not installed?); hide feature disabled")
        return None


def main() -> None:
    if webview is None:
        raise RuntimeError("pywebview is required to run PhantomShade")

    _setup_file_logging()

    # ── single-instance guard ─────────────────────────────────
    relaunched = any(str(a).lower() == "--updated" for a in sys.argv[1:])
    acquired = acquire_single_instance()
    if not acquired and relaunched:
        for _ in range(80):  # ~20 s
            time.sleep(0.25)
            if acquire_single_instance():
                acquired = True
                break
    if not acquired:
        log.warning("PhantomShade is already running (single-instance check), this process exits")
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    0,
                    "PhantomShade is already running.\n"
                    "Look for the ghost on your desktop or the tray icon.",
                    "PhantomShade",
                    0x00000040,
                )
            except Exception:
                pass
        else:
            print("PhantomShade is already running (check the system tray or the ghost on your desktop)")
        return

    log.info("PhantomShade v%s starting...", APP_VERSION)

    cfg = load_config()
    i18n.set_locale(cfg.get("ui", {}).get("locale", i18n.DEFAULT_LOCALE))

    # ── #39 Native Win32 Splash Screen (strictly BEFORE heavy init & webview.start) ──
    splash_enabled = bool(cfg.get("ui", {}).get("splash", True))
    splash = SplashWindow(version=APP_VERSION, enabled=splash_enabled)
    splash.show()

    # ── v0.4.0 self-update housekeeping ──────────────────────
    try:
        from phantomshade.self_update import cleanup_old_files

        cleanup_old_files()
    except Exception:
        log.exception("self-update cleanup failed")

    # #42: SQLite-backed persistent notification history
    server = StateServer(token=cfg.get("token", ""), cfg=cfg, db_path=history_db_path())

    # ── v0.4.0 off-screen position guard ─────────────────────
    try:
        if not is_position_visible(int(cfg.get("x", 120)), int(cfg.get("y", 120))):
            nx, ny = center_position(WINDOW_W, WINDOW_H)
            log.warning(
                "saved pet position (%s, %s) is off-screen; resetting to (%s, %s)",
                cfg.get("x"),
                cfg.get("y"),
                nx,
                ny,
            )
            cfg["x"], cfg["y"] = nx, ny
            save_config(cfg)
    except Exception:
        log.exception("position guard failed")

    # ── autostart sync ──
    if cfg.get("autostart") and sys.platform == "win32" and not is_autostart_enabled():
        set_autostart(
            True,
            frozen=bool(getattr(sys, "frozen", False)),
            exe_path=sys.executable,
            script_path=str(Path(__file__).resolve()),
        )

    # ── command pipeline & voice wake ──
    router = CommandHandler(server, cfg=cfg)

    def on_keyword(kw: str) -> None:
        router.notify_listening(kw)
        server.push_bubble(tr("bubble.voice_heard", kw=kw), "success", 8000, source="voice")

    def on_voice_error(msg: str) -> None:
        server.push_bubble(msg, "warn", 10000, source="voice")

    voice = VoiceController(cfg, on_keyword=on_keyword, on_error=on_voice_error)

    api = PetApi(server, cfg, command_handler=router, voice=voice)
    router.on_download_model = api.download_models
    router.on_open_console = api.open_console
    router.on_hide_pet = api.hide_pet
    router.on_show_pet = api.show_pet

    # ── Rule 3: Load desktop extensions (`phantomshade/ext/*_ext.py`) ──
    load_extensions(api)

    # ── v0.8.1 bridge hotfix: hand pywebview a flat, method-only facade ──
    # pywebview 5.4 recursively scans js_api with dir()+getattr; any unreadable
    # attribute silently aborts API injection. `bridge` exposes bridge methods
    # only, so every create_window() below must pass it instead of `api`.
    bridge = build_bridge_facade(api)
    try:
        _bridge_report = json.loads(bridge_health(bridge))
    except Exception:
        log.exception("bridge health check failed")
        _bridge_report = {"ok": True, "missing": [], "total": 0}
    log.info("bridge facade ready: %d methods", _bridge_report["total"])
    if not _bridge_report["ok"]:
        _missing = ", ".join(_bridge_report["missing"])
        log.error("BRIDGE_SELFCHECK missing: %s", _missing)
        server.push_bubble(
            "Bridge self-check failed 橋接自檢失敗: " + _missing,
            "warn",
            12000,
        )

    # ── #01 Primary Maximized Main SPA Window (`ui/app.html`) ──
    win_state = load_window_state()
    app_url = (resource_dir() / "ui" / "app.html").as_uri()
    use_custom_titlebar = bool(cfg.get("ui", {}).get("useCustomTitleBar", True))
    is_maximized = bool(win_state.get("maximized", True))
    main_kwargs: dict[str, Any] = {
        "url": app_url,
        "js_api": bridge,
        "width": int(win_state.get("width", 1280)),
        "height": int(win_state.get("height", 800)),
        "maximized": is_maximized,
        "min_size": (MIN_WIDTH, MIN_HEIGHT),
        "frameless": use_custom_titlebar,
        "resizable": True,
        "easy_drag": False,
        "focus": True,
    }
    if not is_maximized and win_state.get("x") is not None and win_state.get("y") is not None:
        main_kwargs["x"] = int(win_state["x"])
        main_kwargs["y"] = int(win_state["y"])

    main_window = webview.create_window(
        tr("app.window_title", default="PhantomShade"),
        **main_kwargs,
    )
    api.main_window = main_window
    api.console_window = main_window
    api._main_maximized = is_maximized

    quit_event = threading.Event()
    quitting_flag = [False]
    has_update_flag = [False]

    def show_and_focus_main_window(tab_key: str | None = None) -> None:
        try:
            main_window.show()
            if hasattr(main_window, "restore") and not api._main_maximized:
                try:
                    main_window.restore()
                except Exception:
                    pass
            if tab_key:
                payload = json.dumps(str(tab_key))
                main_window.evaluate_js(
                    f"window.PhantomApp && window.PhantomApp.navigate && window.PhantomApp.navigate({payload})"
                )
        except Exception:
            log.debug("show_and_focus_main_window failed", exc_info=True)

    api.on_open_console = lambda: show_and_focus_main_window()
    api.on_navigate_main = lambda page_id: show_and_focus_main_window(page_id)

    def _handle_minimize() -> None:
        try:
            main_window.minimize()
        except Exception:
            pass

    def _handle_toggle_maximize() -> bool:
        try:
            if api._main_maximized:
                if hasattr(main_window, "restore"):
                    main_window.restore()
                api._main_maximized = False
            else:
                if hasattr(main_window, "maximize"):
                    main_window.maximize()
                api._main_maximized = True
            capture_window_state(main_window, maximized=api._main_maximized)
        except Exception:
            log.debug("toggle maximize failed", exc_info=True)
        return api._main_maximized

    def _minimize_to_tray_or_exit() -> bool:
        """Apply `ui.closeBehavior`: return True to allow destruction, False to hide to tray."""
        capture_window_state(main_window, maximized=api._main_maximized)
        if quitting_flag[0]:
            return True
        behavior = str(cfg.get("ui", {}).get("closeBehavior", "minimize_to_tray"))
        if behavior == "minimize_to_tray" and api.has_tray:
            try:
                main_window.hide()
            except Exception:
                pass
            hints = cfg.setdefault("hints", {})
            if not hints.get("trayMinimizeShown"):
                hints["trayMinimizeShown"] = True
                try:
                    save_config(cfg)
                except Exception:
                    pass
                server.push_bubble(tr("bubble.minimized_to_tray"), "info", 8000)
            return False
        quit_all()
        return True

    def _handle_window_close_btn() -> None:
        if _minimize_to_tray_or_exit():
            try:
                main_window.destroy()
            except Exception:
                pass

    api.on_window_minimize = _handle_minimize
    api.on_window_maximize = _handle_toggle_maximize
    api.on_window_close = _handle_window_close_btn

    main_window.events.closing += _minimize_to_tray_or_exit

    # ── Contract C5: Generic Auxiliary Window Factory ─────────
    def create_aux_window(win_id: str):
        wid = str(win_id or "").strip()
        spec = AUX_WINDOW_SPECS.get(wid)
        if not spec:
            log.warning("unknown aux window id: %s", wid)
            return None
        existing = api.aux_windows.get(wid)
        if existing is not None:
            try:
                existing.show()
                show_js = spec.get("on_show_js")
                if show_js:
                    existing.evaluate_js(show_js)
                return existing
            except Exception:
                api.aux_windows.pop(wid, None)

        w_px = int(spec.get("width", 400))
        h_px = int(spec.get("height", 300))
        px, py = center_position(w_px, h_px)
        if wid == "palette":
            py = max(60, py - 80)
        elif wid == "mini_dock":
            py = 24

        w = webview.create_window(
            str(spec.get("title") or wid),
            url=_resolve_aux_url(spec),
            js_api=bridge,
            width=w_px,
            height=h_px,
            x=px,
            y=py,
            frameless=bool(spec.get("frameless", True)),
            on_top=bool(spec.get("on_top", False)),
            resizable=bool(spec.get("resizable", False)),
            focus=bool(spec.get("focus", True)),
        )
        api.aux_windows[wid] = w
        attr_name = spec.get("attr")
        if attr_name:
            setattr(api, attr_name, w)

        def _on_aux_closed() -> None:
            api.aux_windows.pop(wid, None)
            if attr_name and getattr(api, attr_name, None) is w:
                setattr(api, attr_name, None)

        w.events.closed += _on_aux_closed
        return w

    api.on_open_aux_window = create_aux_window
    api.on_open_palette = lambda: create_aux_window("palette")
    api.on_open_mini_dock = lambda: create_aux_window("mini_dock")

    # ── Background services & watchers ────────────────────────
    server.start()

    ws: WsServer | None = None
    mdns: MdnsBroadcaster | None = None
    if cfg.get("ws", {}).get("enabled", True):
        def _handle_phone_event(ev_kind: str, info: dict[str, Any] | None = None) -> None:
            fn = getattr(api, "_dispatch_phone_reaction", None)
            if callable(fn):
                payload = info or {}
                fn(
                    ev_kind,
                    caller=str(payload.get("caller") or ""),
                    device_name=str(payload.get("deviceName") or ""),
                    duration_sec=int(payload.get("durationSec") or 15),
                )

        router.on_phone_event = _handle_phone_event
        ws = WsServer(
            cfg,
            on_command=lambda text, source: router.handle(text, source),
            on_pet_state=lambda state, reason: router.set_state(state, reason),
            on_approval_response=lambda rid, decision: server.approvals.resolve(rid, decision),
            on_phone_event=_handle_phone_event,
        )
        ws.on_bubble = lambda text, level: server.push_bubble(text, level, 8000, source="phone")
        ws.start()
        router.ws = ws
        api.ws = ws
        server.on_message = ws.broadcast_message
        if cfg.get("mdns", {}).get("enabled", True):
            try:
                mdns = MdnsBroadcaster(ws.port, cfg=cfg)
                mdns.start()
            except Exception:
                log.exception("mDNS broadcast failed")
                mdns = None

    hk_cfg = cfg.get("hotkey", {}) or {}
    hotkey_mgr = HotkeyManager(
        modifiers=hk_cfg.get("modifiers", DEFAULT_MODIFIERS),
        vk=int(hk_cfg.get("vk", DEFAULT_VK)),
        on_trigger=api.open_palette,
        on_conflict=lambda label: server.push_bubble(
            tr("bubble.hotkey_conflict", label=label), "warn", 10000
        ),
    )
    api.hotkey_manager = hotkey_mgr

    def _on_display_repositioned(nx: int, ny: int) -> None:
        cfg["x"], cfg["y"] = nx, ny
        save_config(cfg)
        server.push_bubble(tr("bubble.display_repositioned"), "info", 5000)

    display_guard = DisplayGuard(
        get_hwnd=lambda: hwnd_of(api.window) if api.window is not None else 0,
        on_repositioned=_on_display_repositioned,
    )

    def start_voice_and_prompt() -> None:
        if quit_event.wait(MODEL_PROMPT_DELAY_S):
            return
        ok, reason, msg = voice.start()
        if ok:
            api._notify_tray()
            return
        if reason == "model":
            log.info("wake model missing; prompting for one-click download")
            request_id = uuid.uuid4().hex
            server.approvals.create(request_id)
            server.push_approval(
                {
                    "requestId": request_id,
                    "toolName": "download_models",
                    "summary": tr("approval.model_summary"),
                }
            )
            decision = server.approvals.wait(request_id, MODEL_PROMPT_TIMEOUT_S)
            if decision == "allow":
                api.download_models("zh-en")
            else:
                server.push_bubble(tr("bubble.model_skipped"), "info", 12000, source="voice")
        elif reason not in ("disabled", "running"):
            log.warning("voice wake not started: %s", msg)
            server.push_bubble(tr("bubble.voice_not_started", msg=msg), "warn", 10000, source="voice")

    def firewall_hint() -> None:
        if cfg.get("hints", {}).get("firewallShown"):
            return
        if quit_event.wait(MODEL_PROMPT_DELAY_S + 1.0):
            return
        cfg.setdefault("hints", {})["firewallShown"] = True
        try:
            save_config(cfg)
        except Exception:
            log.debug("saving the firewall hint flag failed", exc_info=True)
        server.push_bubble(tr("bubble.firewall_hint"), "info", 15000)

    def auto_update_check() -> None:
        if quit_event.wait(UPDATE_CHECK_DELAY_S):
            return
        if not cfg.get("update", {}).get("autoCheck", True):
            return
        channel = cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if not (result and result.get("isNewer")):
            return
        has_update_flag[0] = True
        api._notify_tray()
        server.push_bubble(
            tr("bubble.update_available", latest=result["latest"]),
            "success",
            15000,
            bypass_dnd=True,
        )
        if cfg.get("update", {}).get("autoDownload", True) and result.get("exeUrl"):
            from phantomshade import self_update

            log.info("auto-downloading update %s in the background", result["latest"])
            self_update.download_update(result)

    def on_update_ready(version: str) -> None:
        has_update_flag[0] = True
        api._notify_tray()
        server.push_bubble(
            tr("bubble.update_ready", version=version),
            "success",
            20000,
            bypass_dnd=True,
        )
        request_id = uuid.uuid4().hex
        server.approvals.create(request_id)
        server.push_approval(
            {
                "requestId": request_id,
                "toolName": "apply_update",
                "summary": tr("approval.update_summary", version=version),
            }
        )
        decision = server.approvals.wait(request_id, 300)
        if decision == "allow":
            if not api.apply_update():
                st = self_update.get_state()
                server.push_bubble(
                    tr("bubble.update_apply_failed", err=st.get("error") or "unknown error"),
                    "error",
                    15000,
                    bypass_dnd=True,
                )

    from phantomshade import self_update

    self_update.on_ready = on_update_ready

    # ── Contract C5: Floating Pet Window Manager ──────────────
    bg_started_lock = threading.Lock()
    bg_started = [False]

    def ensure_background_started() -> None:
        with bg_started_lock:
            if bg_started[0]:
                return
            bg_started[0] = True
        splash.close(fade=True)
        display_guard.start()
        if hk_cfg.get("enabled", True):
            hotkey_mgr.register()
        threading.Thread(target=start_voice_and_prompt, daemon=True, name="phantom-voice-start").start()
        if ws:
            threading.Thread(target=firewall_hint, daemon=True, name="phantom-fw-hint").start()
        threading.Thread(target=auto_update_check, daemon=True, name="phantom-update-check").start()

    def _wire_pet_window(pet_win) -> None:
        def _on_pet_shown() -> None:
            ensure_background_started()
            hwnd = hwnd_of(pet_win)
            apply_pet_transparency(hwnd)

            def fix_dpi_layout() -> None:
                try:
                    iw = pet_win.evaluate_js("window.innerWidth")
                    ih = pet_win.evaluate_js("window.innerHeight")
                    iw = float(iw or 0)
                    ih = float(ih or 0)
                    if iw < 40 or ih < 40:
                        return
                    scale = max(dpi_scale(hwnd), 1.0)
                    ratio_w = WINDOW_W / iw
                    ratio_h = WINDOW_H / ih
                    ratio = max(ratio_w, ratio_h)
                    if abs(ratio - 1.0) < 0.06:
                        return
                    new_w = max(180, min(int(round(WINDOW_W * ratio)), int(WINDOW_W * 3)))
                    new_h = max(240, min(int(round(WINDOW_H * ratio)), int(WINDOW_H * 3)))
                    log.info(
                        "high-DPI layout: viewport %sx%s (scale %.2f) -> window %sx%s",
                        iw, ih, scale, new_w, new_h,
                    )
                    pet_win.resize(new_w, new_h)
                    time.sleep(0.15)
                    try:
                        x, y, w, h = get_window_rect(hwnd)
                        nx, ny = clamp_peek(x, y, w, h)
                        if (nx, ny) != (x, y):
                            move_window_to(hwnd, nx, ny)
                    except Exception:
                        log.debug("post-resize clamp skipped", exc_info=True)
                except Exception:
                    log.debug("DPI layout adjustment skipped", exc_info=True)

            threading.Thread(target=fix_dpi_layout, daemon=True, name="phantom-dpi").start()

            def fullscreen_watcher() -> None:
                hidden = False
                while not quit_event.wait(FULLSCREEN_POLL_S):
                    try:
                        fs = is_fullscreen_on_monitor(hwnd)
                        if fs != hidden:
                            hidden = fs
                            pet_win.evaluate_js(
                                f"window.Phantom && window.Phantom.setHidden({'true' if fs else 'false'})"
                            )
                    except Exception:
                        pass

            threading.Thread(target=fullscreen_watcher, daemon=True, name="phantom-fs-watch").start()

        pet_win.events.shown += _on_pet_shown

    pet_mgr = PetWindowManager(
        cfg=cfg,
        api=bridge,
        ui_url=(resource_dir() / "ui" / "pet.html").as_uri(),
        server=server,
        on_primary_created=_wire_pet_window,
    )
    api.pet_manager = pet_mgr
    api.on_resident_toggle = pet_mgr.set_resident

    if pet_mgr.is_resident_enabled():
        pet_mgr.ensure_slot(1)

    main_window.events.shown += lambda: ensure_background_started()

    def quit_all() -> None:
        """Close every window and signal background loops to stop."""
        quitting_flag[0] = True
        quit_event.set()
        capture_window_state(main_window, maximized=api._main_maximized)
        pet_mgr.destroy_all()
        for w in list(api.aux_windows.values()):
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                pass
        for w in (api.palette_window, api.mini_dock_window, main_window):
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                log.exception("window destroy failed during quit")

    api.on_quit = quit_all

    # ── system tray ───────────────────────────────────────────
    tray_icon = _start_tray(api, server, cfg, has_update_flag)

    if cfg.get("miniDock", {}).get("enabled", False):
        create_aux_window("mini_dock")

    log.info("PhantomShade v%s started (SPA main window + resident=%s)", APP_VERSION, pet_mgr.is_resident_enabled())
    try:
        webview.start()
    finally:
        quit_event.set()
        splash.close(fade=False)
        hotkey_mgr.stop()
        display_guard.stop()
        voice.stop()
        if tray_icon:
            try:
                tray_icon.stop()
            except Exception:
                pass
        if mdns:
            mdns.stop()
        if ws:
            ws.stop()
        server.stop()
        log.info("PhantomShade exited")


if __name__ == "__main__":
    main()
