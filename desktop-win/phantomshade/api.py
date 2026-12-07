"""pywebview JS bridge API: the frontend calls window.pywebview.api.<method>().

v0.3.0 (full-screen console + English UI):
- get_about / check_update / check_update_sync: about panel, in-app update check
  (async push via window.Phantom.onUpdateResult, or synchronous for the console)
- get_history / clear_history: notification history (last 20) with clear support
- set_setting: single entry point for every settings toggle (update channel /
  auto-check / DND / pet scale / bubble TTL / autostart / clipboard sync);
  changes are saved and applied immediately
- open_console / show_pet / reset_position / hide_pet / quit_app: window control;
  quit_app closes every window (pet + console) so the app can always be exited

v0.4.0 (self-update + UX pack):
- download_update / get_update_state / cancel_update / apply_update: in-app
  self-update (background download with progress, sha256 verify, one-click
  swap + restart)
- send_command records a persisted command history (get_command_history /
  clear_command_history, capped at 20) for up/down-arrow recall
- set_setting adds autoDownload (background-download new versions)
- cancel_model_download aborts the wake-model download

v0.5.0:
- download_update no longer blocks the pywebview bridge: the GitHub check runs
  on a worker thread (the old version froze the window for up to 10 s).
- get_about returns the LAN IP / pairing hint, the welcome flag, the console
  auto-open setting and the log path.
- get_diagnostics / copy_diagnostics: one-tap support bundle (version, ports,
  paths, last update state) for bug reports - no telemetry, clipboard only.
- set_setting adds consoleOnStart; mark_hint_shown remembers one-time bubbles.
- set_config deep-merges so a partial patch cannot wipe nested defaults.
"""
from __future__ import annotations

import json
import logging
import sys
import threading
import time
from typing import Any

from . import self_update
from .config import log_path, save_config
from .netinfo import lan_ip, pairing_text
from .state_server import StateServer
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


class PetApi:
    """Every public method is exposed to the frontend JS (pywebview binds public methods only)."""

    def __init__(self, server: StateServer, cfg: dict, command_handler=None, voice=None) -> None:
        self.server = server
        self.cfg = cfg
        self.command_handler = command_handler  # commands.CommandHandler
        self.voice = voice  # voice_wake.VoiceController
        self.window = None  # pet window, attached by main.py after creation
        self.console_window = None  # full-screen console window, attached by main.py
        self.has_tray = False  # set True by main.py after the tray starts
        self.on_open_console = None  # callback injected by main.py
        self.on_quit = None  # callback injected by main.py (closes everything)
        self._download_thread: threading.Thread | None = None
        self._update_thread: threading.Thread | None = None
        self._last_progress = 0.0

    def attach(self, window) -> None:
        self.window = window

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
        hints = self.cfg.get("hints", {}) or {}
        info = {
            "version": APP_VERSION,
            "repoUrl": REPO_URL,
            "releasesUrl": RELEASES_URL,
            "channel": self.cfg.get("update", {}).get("channel", "stable"),
            "autoCheck": bool(self.cfg.get("update", {}).get("autoCheck", True)),
            "autoDownload": bool(self.cfg.get("update", {}).get("autoDownload", True)),
            "dnd": bool(self.cfg.get("dnd")),
            "petScale": float(self.cfg.get("petScale", 1.0)),
            "bubbleTtl": int(self.cfg.get("bubble", {}).get("ttlSec", 8)),
            "clipboardSync": bool(self.cfg.get("clipboardSync")),
            "autostart": is_autostart_enabled(),
            "hasTray": self.has_tray,
            "voiceRunning": voice_running,
            "wsEnabled": bool(self.cfg.get("ws", {}).get("enabled", True)),
            "wsPort": ws_port,
            # v0.5.0
            "lanIp": lan_ip(),
            "pairing": pairing_text(lan_ip(), ws_port),
            "welcome": not bool(hints.get("welcomeShown", False)),
            "consoleOnStart": bool(self.cfg.get("console", {}).get("showOnStart", False)),
            "selfUpdateSupported": self_update.can_self_update(),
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
                    self.server.push_bubble("⚠ Update check failed (offline or GitHub rate limit)", "warn", 8000)
                elif result["isNewer"]:
                    self.server.push_bubble(
                        f"🎉 New version {result['latest']} available!", "success", 15000, bypass_dnd=True
                    )
                else:
                    self.server.push_bubble(f"✅ Up to date (v{APP_VERSION})", "success", 6000)

        threading.Thread(target=worker, daemon=True, name="phantom-update-check").start()
        return "checking"

    def check_update_sync(self) -> str:
        """Synchronous update check for the console (returns the result JSON directly).

        The console shows a "Checking..." state before awaiting this call; the
        updater itself times out after 8 s and caches results for 60 s.
        """
        channel = self.cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        return json.dumps(result or {"failed": True}, ensure_ascii=False)

    # ── v0.4.0 in-app self-update ────────────────────────────
    def download_update(self) -> str:
        """Start the background self-update download using the current channel.

        Returns "started" | "checking" | "downloading" | "no-asset" | "up-to-date" | "failed".

        v0.5.0: the GitHub check runs on a worker thread. It used to run inline,
        which froze the pet/console window for up to 10 s on a slow network.
        """
        channel = self.cfg.get("update", {}).get("channel", "stable")
        st = self_update.get_state()
        if st["phase"] in ("downloading", "applying"):
            return "downloading"

        def worker() -> None:
            result = check_update(channel)
            if result is None:
                self.server.push_bubble(
                    "⚠ Update check failed (offline or GitHub rate limit)", "warn", 8000
                )
                return
            if not result.get("isNewer"):
                self.server.push_bubble(f"✅ Up to date (v{APP_VERSION})", "success", 6000)
                return
            if not result.get("exeUrl"):
                self.server.push_bubble(
                    f"⚠ {result['latest']} has no in-app installer; use the downloads page",
                    "warn", 10000,
                )
                return
            self.server.push_bubble(
                f"⬇ Downloading {result['latest']} in the background...", "info", 6000, bypass_dnd=True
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
            # New exe launched; shut every window down cleanly.
            try:
                self.on_quit()
            except Exception:
                log.exception("quit after apply_update failed")
        return ok

    def get_history(self) -> str:
        """Notification history (last 20 entries, JSON string)."""
        return json.dumps(self.server.get_history(), ensure_ascii=False)

    def clear_history(self) -> bool:
        """Clear the notification history."""
        try:
            self.server.clear_history()
            return True
        except Exception:
            log.exception("clear_history failed")
            return False

    # ── diagnostics (v0.5.0: one-tap support bundle, local only) ──
    def get_diagnostics(self) -> str:
        """Plain-text support bundle: version, ports, paths, update state."""
        from .win32_utils import is_autostart_enabled as _autostart

        try:
            from .netinfo import lan_ip as _lan_ip

            ip = _lan_ip()
        except Exception:
            ip = "unknown"
        try:
            from .config import config_path as _config_path

            cfg_path = str(_config_path())
        except Exception:
            cfg_path = "unknown"
        upd = self_update.get_state()
        lines = [
            f"PhantomShade v{APP_VERSION}",
            f"Frozen build: {bool(getattr(sys, 'frozen', False))}",
            f"Python: {sys.version.split()[0]} on {sys.platform}",
            f"Config: {cfg_path}",
            f"Log: {log_path()}",
            f"Update channel: {self.cfg.get('update', {}).get('channel', 'stable')}",
            f"Update phase: {upd.get('phase')} {upd.get('version') or ''}".rstrip(),
            f"Update error: {upd.get('error') or '-'}",
            f"WS: {'on' if self.cfg.get('ws', {}).get('enabled', True) else 'off'} port {self.cfg.get('ws', {}).get('port', 47826)}",
            f"LAN IP: {ip}",
            f"mDNS: {'on' if self.cfg.get('mdns', {}).get('enabled', True) else 'off'}",
            f"DND: {bool(self.cfg.get('dnd'))}",
            f"Tray: {self.has_tray}",
            f"Autostart: {_autostart()}",
            f"Voice enabled: {bool(self.cfg.get('voice', {}).get('enabled', True))}",
            f"Token set: {bool(self.cfg.get('token'))}",
            f"History entries: {len(self.server.get_history(limit=20))}",
        ]
        return "\n".join(lines)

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

    # ── settings panel single entry point ─────────────────────
    def set_setting(self, key: str, value) -> bool:
        """Change a setting: update cfg -> save -> apply immediately (True means the UI should refresh)."""
        try:
            if key == "channel":
                ch = "beta" if str(value) == "beta" else "stable"
                self.cfg.setdefault("update", {})["channel"] = ch
            elif key == "autoCheck":
                self.cfg.setdefault("update", {})["autoCheck"] = bool(value)
            elif key == "autoDownload":
                self.cfg.setdefault("update", {})["autoDownload"] = bool(value)
            elif key == "dnd":
                self.cfg["dnd"] = bool(value)
            elif key == "petScale":
                try:
                    self.cfg["petScale"] = float(value)
                except (TypeError, ValueError):
                    return False
            elif key == "bubbleTtl":
                try:
                    self.cfg.setdefault("bubble", {})["ttlSec"] = max(3, min(20, int(value)))
                except (TypeError, ValueError):
                    return False
            elif key == "clipboardSync":
                self.cfg["clipboardSync"] = bool(value)
            elif key == "consoleOnStart":
                self.cfg.setdefault("console", {})["showOnStart"] = bool(value)
            elif key == "autostart":
                ok = set_autostart(
                    bool(value),
                    frozen=bool(getattr(sys, "frozen", False)),
                    exe_path=sys.executable,
                    script_path=str(_main_py_path()),
                )
                if not ok:
                    return False
                self.cfg["autostart"] = bool(value)
            else:
                return False
            save_config(self.cfg)
            log.info("setting changed: %s = %s", key, value)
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
            self.window.hide()
        except Exception:
            log.exception("hide failed")

    def show_pet(self) -> None:
        """Show the pet window again (console / tray counterpart of hide_pet)."""
        try:
            if self.window:
                self.window.show()
        except Exception:
            log.exception("show failed")

    def open_console(self) -> None:
        """Open (or focus) the full-screen control console."""
        if self.on_open_console:
            try:
                self.on_open_console()
            except Exception:
                log.exception("open_console failed")

    def quit_app(self) -> None:
        """Quit the app (quick menu / tray / console). Closes every window."""
        try:
            if self.on_quit:
                self.on_quit()
                return
        except Exception:
            log.exception("quit callback failed")
        for w in (self.console_window, self.window):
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
        return "ok" if ok else msg

    def stop_voice(self) -> str:
        if self.voice:
            self.voice.stop()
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
                        f"✅ Wake model ({model}) downloaded, starting voice wake...", "success", 6000
                    )
                    if self.voice:
                        ok, reason, msg = self.voice.start()
                        if not ok and reason != "running":
                            self.server.push_bubble(msg, "warn", 8000)
                else:
                    self.server.push_bubble("⚠ Model files still not found after download", "error", 10000)
            except Exception as e:  # noqa: BLE001
                from .model_downloader import DownloadCancelled

                if isinstance(e, DownloadCancelled):
                    self.server.push_bubble("🛑 Model download cancelled", "warn", 6000)
                    return
                log.exception("model download failed")
                self.server.push_bubble(f"⚠ Model download failed: {e}", "error", 12000)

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
            f"⏳ Downloading wake model {pct}% ({done // 1048576} / {total // 1048576} MB)",
            "info",
            0,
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
    from pathlib import Path

    return Path(__file__).resolve().parent.parent / "main.py"
