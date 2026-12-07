"""PhantomShade - Windows desktop main program.

Startup flow (v0.7.0):
1. Single-instance guard (named mutex, same as PhantomCheck v4.9.0)
2. Load config + apply saved locale (i18n)
3. Show native Win32 Splash Screen (#39) BEFORE heavy init and BEFORE webview.start()
4. Start the local HTTP state server on 127.0.0.1:47825 with SQLite history (#42)
5. Load desktop extensions via `phantomshade.ext.load_extensions(api)` (Rule 3)
6. Create the pywebview transparent frameless topmost pet window (focus=True)
7. After the window is shown (`on_shown`): fade out & close splash, apply Win32
   transparency, DPI auto-fit, start DisplayGuard (#49), start fullscreen_watcher
   with Event stop flag & per-monitor check (#81), start global hotkey (#43),
   start voice wake, firewall hint, background update check
8. Start the cross-device WebSocket server (0.0.0.0:47826) + mDNS
9. System tray icon (multi-state #40 + expanded menu #44 + dynamic ext Tools)
10. Full-screen control console window (first launch or showOnStart) + optional Mini Dock (#44)
"""
from __future__ import annotations

import logging
import sys
import threading
import time
import uuid
from pathlib import Path

import webview

from phantomshade import i18n
from phantomshade.api import PetApi
from phantomshade.commands import CommandHandler
from phantomshade.config import history_db_path, load_config, log_path, save_config
from phantomshade.display_guard import DisplayGuard, is_fullscreen_on_monitor
from phantomshade.ext import load_extensions, registry as ext_registry
from phantomshade.hotkey_manager import DEFAULT_MODIFIERS, DEFAULT_VK, HotkeyManager
from phantomshade.i18n import tr
from phantomshade.mdns import MdnsBroadcaster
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
from phantomshade.ws_server import WsServer

LOG_PATH = log_path()
LOG_MAX_BYTES = 200 * 1024


def _setup_file_logging() -> None:
    """Also mirror logs to %LOCALAPPDATA%/PhantomShade/PhantomShade.log (v0.4.0)."""
    try:
        if LOG_PATH.is_file() and LOG_PATH.stat().st_size > LOG_MAX_BYTES:
            keep = LOG_PATH.read_bytes()[-LOG_MAX_BYTES:]
            LOG_PATH.write_bytes(keep)
        handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s %(message)s"))
        logging.getLogger().addHandler(handler)
    except Exception:
        pass  # logging must never break the app


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("phantomshade")

WINDOW_W = 260
WINDOW_H = 340
CONSOLE_MIN_W = 760
CONSOLE_MIN_H = 540
PALETTE_W = 520
PALETTE_H = 380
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


def resource_dir() -> Path:
    """Resources live in sys._MEIPASS when frozen by PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def _resolve_ext_url(raw_url: str) -> str:
    """Resolve an extension's `EXT_WINDOW_URL` (absolute URI or path relative to ui/)."""
    s = str(raw_url or "").strip()
    if s.startswith(("http://", "https://", "file://")):
        return s
    p = Path(s)
    if p.is_absolute():
        return p.as_uri()
    candidate = resource_dir() / s
    if candidate.is_file():
        return candidate.as_uri()
    return (resource_dir() / "ui" / s).as_uri()


def _make_tray_icon_image(state: str = "normal", has_update: bool = False):
    """Draw a multi-state ghost tray icon with Pillow (#40).

    States:
      - normal: brand purple
      - listening: cyan
      - disconnected: gray
      - dnd: red
    When `has_update` is True, draws a green notification badge in the top-right corner.
    """
    from PIL import Image, ImageDraw

    color = TRAY_STATE_COLORS.get(state, TRAY_STATE_COLORS["normal"])
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # round head + body + wavy bottom + eyes
    d.ellipse((10, 8, 54, 52), fill=color)
    d.rectangle((10, 30, 54, 52), fill=color)
    d.polygon(
        [(10, 52), (18, 44), (26, 52), (34, 44), (42, 52), (50, 44), (54, 52), (54, 58), (10, 58)],
        fill=color,
    )
    d.ellipse((22, 24, 28, 30), fill=(15, 23, 42, 255))
    d.ellipse((36, 24, 42, 30), fill=(15, 23, 42, 255))
    if has_update:
        # Green update badge with dark ring for contrast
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


def _start_tray(api: PetApi, server: StateServer, cfg: dict, update_flag: list[bool]) -> object | None:
    """Start the system tray (#40 multi-state + #44 rich menu + Rule 3 ext Tools)."""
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

        def open_console(icon, item):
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

        def _is_voice_muted(item) -> bool:
            if not api.voice:
                return True
            try:
                return not bool(api.voice.status().get("running"))
            except Exception:
                return True

        menu_items = [
            pystray.MenuItem("Show Phantom", show, default=True),
            pystray.MenuItem("Hide Phantom", hide),
            pystray.MenuItem("Mute Microphone", toggle_mic, checked=_is_voice_muted),
        ]
        if api.has_click_through():
            menu_items.append(
                pystray.MenuItem(
                    "Click-Through",
                    toggle_click_through,
                    checked=lambda item: bool(api._click_through_enabled),
                )
            )
        menu_items.extend(
            [
                pystray.MenuItem("Do Not Disturb", toggle_dnd, checked=lambda item: bool(cfg.get("dnd"))),
                pystray.MenuItem("Disconnect Phone", disconnect_phone),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Command Palette", open_palette),
                pystray.MenuItem(
                    "Mini Control Dock",
                    toggle_mini_dock,
                    checked=lambda item: api.mini_dock_window is not None,
                ),
            ]
        )

        # Rule 3: dynamically list registered ext windows under Tools
        ext_wins = ext_registry.list_windows()
        if ext_wins:
            ext_sub_items = [
                pystray.MenuItem(
                    ew["title"],
                    (lambda eid: lambda icon, item: api.open_ext_window(eid))(ew["id"]),
                )
                for ew in ext_wins
            ]
            menu_items.append(pystray.MenuItem("Tools", pystray.Menu(*ext_sub_items)))

        menu_items.extend(
            [
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Start with Windows", toggle_autostart, checked=lambda item: is_autostart_enabled()),
                pystray.MenuItem("Check for Updates", check_upd),
                pystray.MenuItem("Open Console", open_console),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("About", about),
                pystray.MenuItem("Quit", quit_),
            ]
        )

        st, upd = _compute_tray_state(api, cfg, bool(update_flag[0]))
        icon = pystray.Icon(
            "PhantomShade",
            _make_tray_icon_image(st, has_update=upd),
            f"PhantomShade v{APP_VERSION}",
            pystray.Menu(*menu_items),
        )
        icon.run_daemon()
        api.has_tray = True
        api.on_tray_refresh = lambda: refresh_icon_img(icon)
        log.info("tray icon started")
        return icon
    except Exception:
        log.exception("tray unavailable (pystray/Pillow not installed?); hide feature disabled")
        return None


def main() -> None:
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
                    0x00000040,  # MB_ICONINFORMATION
                )
            except Exception:
                pass
        else:
            print("PhantomShade is already running (check the system tray or the ghost on your desktop)")
        return

    log.info("PhantomShade v%s starting...", APP_VERSION)

    cfg = load_config()
    i18n.set_locale(cfg.get("ui", {}).get("locale", "en"))

    # ── #39 Native Win32 Splash Screen (MUST show BEFORE heavy init & webview.start) ──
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

    # ── command pipeline ──
    router = CommandHandler(server, cfg=cfg)

    # ── voice wake ──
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

    ui_path = resource_dir() / "ui" / "pet.html"
    window = webview.create_window(
        "PhantomShade",
        url=ui_path.as_uri(),
        js_api=api,
        width=WINDOW_W,
        height=WINDOW_H,
        x=int(cfg.get("x", 120)),
        y=int(cfg.get("y", 120)),
        transparent=True,
        frameless=True,
        on_top=True,
        resizable=False,
        focus=True,
    )
    api.attach(window)
    server.attach(window)

    # ── full-screen control console window ────────────────────
    def create_console_window():
        if api.console_window is not None:
            try:
                api.console_window.show()
                return api.console_window
            except Exception:
                api.console_window = None
        console_path = resource_dir() / "ui" / "console.html"
        w = webview.create_window(
            "PhantomShade Console",
            url=console_path.as_uri(),
            js_api=api,
            maximized=True,
            min_size=(CONSOLE_MIN_W, CONSOLE_MIN_H),
        )
        api.console_window = w

        def _on_console_closed():
            api.console_window = None

        w.events.closed += _on_console_closed
        return w

    api.on_open_console = create_console_window

    # ── #43 Command Palette window ────────────────────────────
    def create_palette_window():
        if api.palette_window is not None:
            try:
                api.palette_window.show()
                api.palette_window.evaluate_js("window.PhantomPalette && window.PhantomPalette.focus()")
                return api.palette_window
            except Exception:
                api.palette_window = None
        palette_path = resource_dir() / "ui" / "palette.html"
        px, py = center_position(PALETTE_W, PALETTE_H)
        w = webview.create_window(
            "PhantomShade Command Palette",
            url=palette_path.as_uri(),
            js_api=api,
            width=PALETTE_W,
            height=PALETTE_H,
            x=px,
            y=max(60, py - 80),
            frameless=True,
            on_top=True,
            resizable=False,
            focus=True,
        )
        api.palette_window = w

        def _on_palette_closed():
            api.palette_window = None

        w.events.closed += _on_palette_closed
        return w

    api.on_open_palette = create_palette_window

    # ── #44 Mini Control Dock window ──────────────────────────
    def create_mini_dock_window():
        if api.mini_dock_window is not None:
            try:
                api.mini_dock_window.show()
                return api.mini_dock_window
            except Exception:
                api.mini_dock_window = None
        dock_path = resource_dir() / "ui" / "mini_dock.html"
        dx, _dy = center_position(MINI_DOCK_W, MINI_DOCK_H)
        w = webview.create_window(
            "PhantomShade Mini Dock",
            url=dock_path.as_uri(),
            js_api=api,
            width=MINI_DOCK_W,
            height=MINI_DOCK_H,
            x=dx,
            y=24,
            frameless=True,
            on_top=True,
            resizable=False,
            focus=True,
        )
        api.mini_dock_window = w

        def _on_dock_closed():
            api.mini_dock_window = None

        w.events.closed += _on_dock_closed
        return w

    api.on_open_mini_dock = create_mini_dock_window

    # ── Rule 3: Dynamic ext window creator ────────────────────
    def create_ext_window(ext_id: str, title: str, url: str):
        existing = api.ext_windows.get(ext_id)
        if existing is not None:
            try:
                existing.show()
                return existing
            except Exception:
                api.ext_windows.pop(ext_id, None)
        w = webview.create_window(
            title or ext_id,
            url=_resolve_ext_url(url),
            js_api=api,
            width=820,
            height=600,
            resizable=True,
        )
        api.ext_windows[ext_id] = w

        def _on_ext_closed():
            api.ext_windows.pop(ext_id, None)

        w.events.closed += _on_ext_closed
        return w

    api.on_open_ext_window = create_ext_window

    # #81: stop event for background watcher threads
    quit_event = threading.Event()
    has_update_flag = [False]

    def quit_all():
        """Close every window and signal background loops to stop."""
        quit_event.set()
        for w in list(api.ext_windows.values()):
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                pass
        for w in (api.palette_window, api.mini_dock_window, api.console_window, api.window):
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                log.exception("window destroy failed during quit")

    api.on_quit = quit_all

    server.start()

    # ── cross-device WebSocket server + mDNS ──
    ws: WsServer | None = None
    mdns: MdnsBroadcaster | None = None
    if cfg.get("ws", {}).get("enabled", True):
        ws = WsServer(
            cfg,
            on_command=lambda text, source: router.handle(text, source),
            on_pet_state=lambda state, reason: router.set_state(state, reason),
            on_approval_response=lambda rid, decision: server.approvals.resolve(rid, decision),
        )
        ws.on_bubble = lambda text, level: server.push_bubble(text, level, 8000, source="phone")
        ws.start()
        router.ws = ws
        api.ws = ws
        server.on_message = ws.broadcast_message
        if cfg.get("mdns", {}).get("enabled", True):
            try:
                mdns = MdnsBroadcaster(ws.port)
                mdns.start()
            except Exception:
                log.exception("mDNS broadcast failed")
                mdns = None

    # ── #43 Global Hotkey Manager ──
    hk_cfg = cfg.get("hotkey", {}) or {}
    hotkey_mgr = HotkeyManager(
        modifiers=hk_cfg.get("modifiers", DEFAULT_MODIFIERS),
        vk=int(hk_cfg.get("vk", DEFAULT_VK)),
        on_trigger=api.open_palette,
        on_conflict=lambda label: server.push_bubble(
            tr("bubble.hotkey_conflict", label=label), "warn", 10000
        ),
    )

    # ── #49 Multi-monitor Display Guard ──
    def _on_display_repositioned(nx: int, ny: int) -> None:
        cfg["x"], cfg["y"] = nx, ny
        save_config(cfg)
        server.push_bubble(tr("bubble.display_repositioned"), "info", 5000)

    display_guard = DisplayGuard(
        get_hwnd=lambda: hwnd_of(window),
        on_repositioned=_on_display_repositioned,
    )

    # ── post-shown background tasks ──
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

    def on_shown() -> None:
        # #39: Fade out and destroy native splash once pet window is visible
        splash.close(fade=True)

        hwnd = hwnd_of(window)
        apply_pet_transparency(hwnd)

        def fix_dpi_layout() -> None:
            try:
                iw = window.evaluate_js("window.innerWidth")
                ih = window.evaluate_js("window.innerHeight")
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
                new_w = int(round(WINDOW_W * ratio))
                new_h = int(round(WINDOW_H * ratio))
                new_w = max(180, min(new_w, int(WINDOW_W * 3)))
                new_h = max(240, min(new_h, int(WINDOW_H * 3)))
                log.info(
                    "high-DPI layout: viewport %sx%s (scale %.2f) -> window %sx%s",
                    iw,
                    ih,
                    scale,
                    new_w,
                    new_h,
                )
                window.resize(new_w, new_h)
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

        # #81: fullscreen_watcher with quit_event stop flag + MonitorFromWindow per-monitor check
        def fullscreen_watcher() -> None:
            hidden = False
            while not quit_event.wait(FULLSCREEN_POLL_S):
                try:
                    fs = is_fullscreen_on_monitor(hwnd)
                    if fs != hidden:
                        hidden = fs
                        window.evaluate_js(
                            f"window.Phantom && window.Phantom.setHidden({'true' if fs else 'false'})"
                        )
                except Exception:
                    pass

        threading.Thread(target=fullscreen_watcher, daemon=True, name="phantom-fs-watch").start()
        display_guard.start()
        if hk_cfg.get("enabled", True):
            hotkey_mgr.register()
        threading.Thread(target=start_voice_and_prompt, daemon=True, name="phantom-voice-start").start()
        if ws:
            threading.Thread(target=firewall_hint, daemon=True, name="phantom-fw-hint").start()
        threading.Thread(target=auto_update_check, daemon=True, name="phantom-update-check").start()

    window.events.shown += on_shown

    # ── system tray ───────────────────────────────────────────
    tray_icon = _start_tray(api, server, cfg, has_update_flag)

    console_cfg = cfg.setdefault("console", {})
    show_console = bool(console_cfg.get("showOnStart", False)) or not bool(
        console_cfg.get("introShown", False)
    )
    if show_console:
        console_cfg["introShown"] = True
        try:
            save_config(cfg)
        except Exception:
            log.debug("saving console.introShown failed", exc_info=True)
        create_console_window()

    if cfg.get("miniDock", {}).get("enabled", False):
        create_mini_dock_window()

    log.info("PhantomShade started")
    try:
        # Startup order note (#39): splash.show() ran above, strictly before webview.start()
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
