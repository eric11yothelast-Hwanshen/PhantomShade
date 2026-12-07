"""PhantomShade - Windows desktop main program.

Startup flow:
1. Single-instance guard (named mutex, same as PhantomCheck v4.9.0)
2. Load config (saved position / voice / WebSocket / mDNS / update channel / DND / token)
3. Start the local HTTP state server on 127.0.0.1:47825 (/state /say /approval /health)
4. Create the pywebview transparent frameless topmost pet window
   (focus=True: the command input box needs keyboard focus)
5. After the window is shown: apply the Win32 transparency style, start voice wake
   and the model download prompt, show the firewall hint, check updates in background
6. Start the cross-device WebSocket server (0.0.0.0:47826) and advertise _phantomshade._tcp. via mDNS
7. System tray icon (pystray, optional: degrades automatically when unavailable, hide disabled)
8. Full-screen detection (foreground fullscreen -> pet auto-hides)
9. Full-screen control console window (v0.3.0): a normal resizable maximized window with
   every setting, history, command input and a prominent Quit button, so the app can
   always be controlled and exited even without the tray
"""
from __future__ import annotations

import logging
import sys
import threading
import time
import uuid
from pathlib import Path

import webview

from phantomshade.api import PetApi
from phantomshade.commands import CommandHandler
from phantomshade.config import load_config, log_path, save_config
from phantomshade.mdns import MdnsBroadcaster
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
    is_fullscreen_active,
    is_position_visible,
    move_window_to,
    set_autostart,
)
from phantomshade.ws_server import WsServer

LOG_PATH = log_path()
LOG_MAX_BYTES = 200 * 1024


def _setup_file_logging() -> None:
    """Also mirror logs to %LOCALAPPDATA%/PhantomShade/PhantomShade.log (v0.4.0).

    A windowed exe has no console, so the file is the only way to diagnose
    problems in the field. The file is truncated to the last 200KB at startup.
    """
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
FULLSCREEN_POLL_S = 2.0
MODEL_PROMPT_DELAY_S = 2.0
MODEL_PROMPT_TIMEOUT_S = 180.0
UPDATE_CHECK_DELAY_S = 4.0


def resource_dir() -> Path:
    """Resources live in sys._MEIPASS when frozen by PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def _make_tray_icon_image():
    """Draw a ghost icon with Pillow (no external image file needed)."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # round head + body + wavy bottom + eyes
    d.ellipse((10, 8, 54, 52), fill=(167, 139, 250, 255))
    d.rectangle((10, 30, 54, 52), fill=(167, 139, 250, 255))
    d.polygon([(10, 52), (18, 44), (26, 52), (34, 44), (42, 52), (50, 44), (54, 52), (54, 58), (10, 58)], fill=(167, 139, 250, 255))
    d.ellipse((22, 24, 28, 30), fill=(15, 23, 42, 255))
    d.ellipse((36, 24, 42, 30), fill=(15, 23, 42, 255))
    return img


def _start_tray(api, server, cfg) -> object | None:
    """Start the system tray (same as the PhantomCheck desktop side); returns None and degrades on failure."""
    if not cfg.get("tray", True):
        return None
    try:
        import pystray

        def toggle_dnd(icon, item):
            cfg["dnd"] = not bool(cfg.get("dnd"))
            save_config(cfg)
            server.push_bubble(
                "🔕 DND on: bubbles go to history only" if cfg["dnd"] else "🔔 DND off: bubbles restored",
                "info", 5000,
            )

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
                    "🚀 Starts with Windows: ON" if want else "🚀 Starts with Windows: OFF",
                    "info", 5000,
                )
            else:
                server.push_bubble("⚠ Could not change the autostart registry key", "warn", 8000)

        def about(icon, item):
            server.push_bubble(f"👻 PhantomShade v{APP_VERSION} (open Settings / Check for updates from the tray menu)", "info", 8000)

        def quit_(icon, item):
            api.quit_app()

        menu = pystray.Menu(
            pystray.MenuItem("Show Phantom", show, default=True),
            pystray.MenuItem("Hide Phantom", hide),
            pystray.MenuItem("Do Not Disturb", toggle_dnd, checked=lambda item: bool(cfg.get("dnd"))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start with Windows", toggle_autostart, checked=lambda item: is_autostart_enabled()),
            pystray.MenuItem("Check for Updates", check_upd),
            pystray.MenuItem("Open Console", open_console),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("About", about),
            pystray.MenuItem("Quit", quit_),
        )
        icon = pystray.Icon("PhantomShade", _make_tray_icon_image(), f"PhantomShade v{APP_VERSION}", menu)
        icon.run_daemon()
        api.has_tray = True
        log.info("tray icon started")
        return icon
    except Exception:
        log.exception("tray unavailable (pystray/Pillow not installed?); hide feature disabled")
        return None


def main() -> None:
    _setup_file_logging()

    # ── single-instance guard ─────────────────────────────────
    # v0.5.0: a self-update relaunch passes --updated. The old process is still
    # shutting down at that moment, so the fresh build waits for the mutex
    # instead of exiting immediately (that was the "app disappears after
    # updating" bug).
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
        # A windowed exe has no console: print() is invisible, so show a MessageBox.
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

    # ── v0.4.0 self-update housekeeping ──────────────────────
    try:
        from phantomshade.self_update import cleanup_old_files

        cleanup_old_files()
    except Exception:
        log.exception("self-update cleanup failed")

    cfg = load_config()
    server = StateServer(token=cfg.get("token", ""), cfg=cfg)

    # ── v0.4.0 off-screen position guard ─────────────────────
    # A saved position can land outside the current monitor layout after an
    # unplug/resolution change; snap back to the screen center in that case.
    try:
        if not is_position_visible(int(cfg.get("x", 120)), int(cfg.get("y", 120))):
            nx, ny = center_position(WINDOW_W, WINDOW_H)
            log.warning("saved pet position (%s, %s) is off-screen; resetting to (%s, %s)",
                        cfg.get("x"), cfg.get("y"), nx, ny)
            cfg["x"], cfg["y"] = nx, ny
            save_config(cfg)
    except Exception:
        log.exception("position guard failed")

    # ── autostart sync (re-write the registry key after the exe moves/reinstall) ──
    if cfg.get("autostart") and sys.platform == "win32" and not is_autostart_enabled():
        set_autostart(
            True,
            frozen=bool(getattr(sys, "frozen", False)),
            exe_path=sys.executable,
            script_path=str(Path(__file__).resolve()),
        )

    # ── command pipeline (state machine: idle -> listening -> processing) ──
    router = CommandHandler(server, cfg=cfg)

    # ── voice wake (does not crash when the model is missing; see the prompt in on_shown) ──
    def on_keyword(kw: str) -> None:
        router.notify_listening(kw)
        server.push_bubble(f'🎙 Heard "{kw}", say a command or double-click to type...', "success", 8000)

    def on_voice_error(msg: str) -> None:
        server.push_bubble(msg, "warn", 10000)

    voice = VoiceController(cfg, on_keyword=on_keyword, on_error=on_voice_error)

    api = PetApi(server, cfg, command_handler=router, voice=voice)
    router.on_download_model = api.download_models
    # v0.5.0: voice/manual commands can also drive the windows
    router.on_open_console = api.open_console
    router.on_hide_pet = api.hide_pet
    router.on_show_pet = api.show_pet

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
        focus=True,  # v0.1.0 lesson: focus=False -> WS_EX_NOACTIVATE -> cannot type
    )
    api.attach(window)
    server.attach(window)

    # ── full-screen control console window (v0.3.0) ───────────
    def create_console_window():
        """Create (or re-show) the console window; closing it only closes the console."""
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

    def quit_all():
        """Close every window (console first, then pet); the tray stops in the finally block."""
        for w in (api.console_window, api.window):
            try:
                if w is not None:
                    w.destroy()
            except Exception:
                log.exception("window destroy failed during quit")

    api.on_quit = quit_all

    server.start()

    # ── cross-device WebSocket server + mDNS broadcast (must be ready before on_shown) ──
    ws: WsServer | None = None
    mdns: MdnsBroadcaster | None = None
    if cfg.get("ws", {}).get("enabled", True):
        ws = WsServer(
            cfg,
            on_command=lambda text, source: router.handle(text, source),
            on_pet_state=lambda state, reason: router.set_state(state, reason),
            on_approval_response=lambda rid, decision: server.approvals.resolve(rid, decision),
        )
        ws.on_bubble = lambda text, level: server.push_bubble(text, level, 8000)
        ws.start()
        router.ws = ws
        # HTTP /state, /say events -> forwarded to every connected Android device
        server.on_message = ws.broadcast_message
        if cfg.get("mdns", {}).get("enabled", True):
            try:
                mdns = MdnsBroadcaster(ws.port)
                mdns.start()
            except Exception:
                log.exception("mDNS broadcast failed (zeroconf not installed? cross-device needs a manual IP)")
                mdns = None

    # ── things to do only after the window is ready (evaluate_js needs the frontend loaded) ──
    def start_voice_and_prompt() -> None:
        time.sleep(MODEL_PROMPT_DELAY_S)
        ok, reason, msg = voice.start()
        if ok:
            return
        if reason == "model":
            log.info("wake model missing; prompting for one-click download")
            request_id = uuid.uuid4().hex
            server.approvals.create(request_id)
            server.push_approval(
                {
                    "requestId": request_id,
                    "toolName": "download_models",
                    "summary": "The offline voice wake model is not downloaded yet (zh-en bilingual, ~38 MB).\nDownload it automatically now?",
                }
            )
            decision = server.approvals.wait(request_id, MODEL_PROMPT_TIMEOUT_S)
            if decision == "allow":
                api.download_models("zh-en")
            else:
                server.push_bubble(
                    "Model download skipped. Later: double-click the pet and type 'download model', "
                    "or run python scripts/download_models.py",
                    "info",
                    12000,
                )
        elif reason not in ("disabled", "running"):
            log.warning("voice wake not started: %s", msg)
            server.push_bubble(f"⚠ Voice wake not started: {msg}", "warn", 10000)

    def firewall_hint() -> None:
        """The WS server listens externally for the first time; hint the user to allow the firewall (once)."""
        if cfg.get("hints", {}).get("firewallShown"):
            return
        time.sleep(MODEL_PROMPT_DELAY_S + 1.0)
        cfg.setdefault("hints", {})["firewallShown"] = True
        try:
            save_config(cfg)
        except Exception:
            log.debug("saving the firewall hint flag failed", exc_info=True)
        server.push_bubble(
            "📡 Cross-device link is listening on port 47826. When pairing a phone for the first time, "
            "if the Windows Firewall prompt appears, click 'Allow access', otherwise the phone cannot connect.",
            "info",
            15000,
        )

    def auto_update_check() -> None:
        """Background update check on startup (PhantomCheck policy: silent on failure, notify only on newer versions).

        v0.4.0: with update.autoDownload (default on) the new build is downloaded
        in the background right away; once verified, an approval bubble offers
        "Restart to update" (the install itself always asks).
        """
        time.sleep(UPDATE_CHECK_DELAY_S)
        if not cfg.get("update", {}).get("autoCheck", True):
            return
        channel = cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if not (result and result.get("isNewer")):
            return
        server.push_bubble(
            f"🎉 New version {result['latest']} available! Single-click the pet -> 'About' to see the release notes",
            "success",
            15000,
            bypass_dnd=True,
        )
        if cfg.get("update", {}).get("autoDownload", True) and result.get("exeUrl"):
            from phantomshade import self_update

            log.info("auto-downloading update %s in the background", result["latest"])
            self_update.download_update(result)

    def on_update_ready(version: str) -> None:
        """Self-update download finished + verified: offer a one-tap restart (approval bubble)."""
        server.push_bubble(
            f"✅ Update {version} downloaded and verified. Restart now to finish updating?",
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
                "summary": f"PhantomShade {version} is downloaded and verified.\nRestart the app now to apply the update?",
            }
        )
        decision = server.approvals.wait(request_id, 300)  # 5 minutes
        if decision == "allow":
            if not api.apply_update():
                # v0.5.0: never fail silently - the swap can be blocked by a
                # locked exe (antivirus) or a missing staged file.
                st = self_update.get_state()
                server.push_bubble(
                    "⚠ Could not apply the update: "
                    + (st.get("error") or "unknown error")
                    + "\nOpen About to retry, or install from the downloads page.",
                    "error",
                    15000,
                    bypass_dnd=True,
                )

    # v0.4.0: bubble + approval when the self-update download is verified
    from phantomshade import self_update

    self_update.on_ready = on_update_ready

    def on_shown() -> None:
        hwnd = hwnd_of(window)
        apply_pet_transparency(hwnd)

        # ── v0.5.0 high-DPI layout fix ─────────────────────────
        # The window is created at 260x340 logical px. On 125 %/150 % Windows
        # scaling the WebView viewport can end up smaller than that (173 px at
        # 150 %), which is why the panels overflowed. Measure the real viewport
        # and grow the window by the same ratio, so the CSS box is always
        # 260x340 regardless of the display scale.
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
                    iw, ih, scale, new_w, new_h,
                )
                window.resize(new_w, new_h)
                # Keep the grown window inside the desktop (it may now poke out
                # of the right/bottom edge of a small screen).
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
            while True:
                time.sleep(FULLSCREEN_POLL_S)
                try:
                    fs = is_fullscreen_active(hwnd)
                    if fs != hidden:
                        hidden = fs
                        window.evaluate_js(
                            f"window.Phantom && window.Phantom.setHidden({'true' if fs else 'false'})"
                        )
                except Exception:
                    pass

        threading.Thread(target=fullscreen_watcher, daemon=True, name="phantom-fs-watch").start()
        threading.Thread(target=start_voice_and_prompt, daemon=True, name="phantom-voice-start").start()
        if ws:
            threading.Thread(target=firewall_hint, daemon=True, name="phantom-fw-hint").start()
        threading.Thread(target=auto_update_check, daemon=True, name="phantom-update-check").start()

    window.events.shown += on_shown

    # ── system tray (pystray, optional) ───────────────────────
    tray_icon = _start_tray(api, server, cfg)

    # Show the console on start: first launch (discoverability) or when the user
    # explicitly enabled console.showOnStart. v0.5.0: an autostarted pet no
    # longer throws a maximised window over the desktop on every boot.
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

    log.info("PhantomShade started")
    try:
        webview.start()  # blocks until all windows are closed
    finally:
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
