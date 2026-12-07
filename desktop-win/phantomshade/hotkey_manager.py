"""Global hotkey manager (#43, pure ctypes Win32 RegisterHotKey).

- Registers a system-wide shortcut (default: Alt+Space) on a dedicated daemon
  thread running a Win32 `GetMessageW` loop.
- `register()` and `unregister()` are idempotent.
- Registration conflicts (another app owns the shortcut) are logged and passed
  to `on_conflict(label)` so main.py can show a non-fatal bubble hint.
- Safe to import and use on non-Windows platforms (`IS_WINDOWS` guard).
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Callable

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

# Win32 RegisterHotKey modifier flags
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

DEFAULT_VK = 0x20  # VK_SPACE
DEFAULT_MODIFIERS = ["alt"]
HOTKEY_ID = 1

_MOD_MAP = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
}


def parse_modifiers(modifiers: list[str] | tuple[str, ...] | int) -> int:
    """Convert a list of modifier names (['alt', 'ctrl']) or bitmask to Win32 flags."""
    if isinstance(modifiers, int):
        return modifiers | MOD_NOREPEAT
    flags = 0
    for m in modifiers or []:
        flags |= _MOD_MAP.get(str(m).strip().lower(), 0)
    if flags == 0:
        flags = MOD_ALT
    return flags | MOD_NOREPEAT


def format_hotkey_label(modifiers: list[str] | tuple[str, ...], vk: int) -> str:
    parts = [str(m).strip().capitalize() for m in (modifiers or DEFAULT_MODIFIERS) if str(m).strip()]
    key_name = "Space" if vk == 0x20 else (chr(vk) if 0x30 <= vk <= 0x5A else f"VK_{vk:#x}")
    return "+".join(parts + [key_name])


class HotkeyManager:
    """Manages one global Win32 hotkey with idempotent register/unregister."""

    def __init__(
        self,
        modifiers: list[str] | tuple[str, ...] = DEFAULT_MODIFIERS,
        vk: int = DEFAULT_VK,
        on_trigger: Callable[[], None] | None = None,
        on_conflict: Callable[[str], None] | None = None,
    ) -> None:
        self.modifiers = list(modifiers or DEFAULT_MODIFIERS)
        self.vk = int(vk or DEFAULT_VK)
        self.on_trigger = on_trigger
        self.on_conflict = on_conflict
        self._lock = threading.Lock()
        self._registered = False
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._ready = threading.Event()
        self._reg_ok = False

    @property
    def label(self) -> str:
        return format_hotkey_label(self.modifiers, self.vk)

    @property
    def is_registered(self) -> bool:
        with self._lock:
            return self._registered

    def register(self) -> bool:
        """Register the global hotkey (idempotent). Returns True if active."""
        with self._lock:
            if self._registered:
                return True
            if not IS_WINDOWS:
                # Non-Windows: track logical state cleanly for tests & cross-platform dev
                self._registered = True
                return True
            self._ready.clear()
            self._reg_ok = False
            self._thread = threading.Thread(
                target=self._run_win32_loop, daemon=True, name="phantom-hotkey"
            )
            self._thread.start()

        self._ready.wait(timeout=2.0)
        with self._lock:
            self._registered = self._reg_ok
            ok = self._reg_ok

        if not ok:
            log.warning("global hotkey registration failed (conflict?): %s", self.label)
            if self.on_conflict:
                try:
                    self.on_conflict(self.label)
                except Exception:
                    log.debug("on_conflict callback failed", exc_info=True)
        return ok

    def unregister(self) -> bool:
        """Unregister the global hotkey (idempotent). Returns True if it was active."""
        with self._lock:
            if not self._registered:
                return False
            self._registered = False
            tid = self._thread_id
            thread = self._thread
            self._thread = None
            self._thread_id = 0

        if IS_WINDOWS and tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                log.debug("PostThreadMessageW(WM_QUIT) failed", exc_info=True)
            if thread and thread.is_alive():
                thread.join(timeout=1.5)
        return True

    def stop(self) -> None:
        self.unregister()

    def reconfigure(self, modifiers: list[str], vk: int) -> bool:
        """Unregister previous hotkey and register a new combination."""
        self.unregister()
        self.modifiers = list(modifiers or DEFAULT_MODIFIERS)
        self.vk = int(vk or DEFAULT_VK)
        return self.register()

    def _run_win32_loop(self) -> None:  # pragma: no cover - Windows message loop
        try:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._thread_id = int(kernel32.GetCurrentThreadId())

            mod_flags = parse_modifiers(self.modifiers)
            ok = bool(user32.RegisterHotKey(None, HOTKEY_ID, mod_flags, self.vk))
            self._reg_ok = ok
            self._ready.set()
            if not ok:
                return

            log.info("global hotkey registered: %s", self.label)
            msg = wintypes.MSG()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        if self.on_trigger:
                            try:
                                threading.Thread(
                                    target=self.on_trigger,
                                    daemon=True,
                                    name="phantom-hotkey-fire",
                                ).start()
                            except Exception:
                                log.exception("hotkey callback failed")
            finally:
                user32.UnregisterHotKey(None, HOTKEY_ID)
                log.info("global hotkey unregistered: %s", self.label)
        except Exception:
            log.exception("hotkey loop crashed")
            self._reg_ok = False
            self._ready.set()
