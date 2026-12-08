"""Global hotkey manager (#14, #43, #97 — pure ctypes Win32 RegisterHotKey).

- Registers a system-wide shortcut (default since v0.8.0: Ctrl+K, with Alt+Space
  and custom combinations selectable) on a dedicated daemon thread running a Win32
  `GetMessageW` loop.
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
from typing import Any, Callable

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

# v0.8.0 (#97): default global hotkey changed from Alt+Space -> Ctrl+K
DEFAULT_VK = 0x4B  # VK_K
DEFAULT_MODIFIERS: list[str] = ["ctrl"]
HOTKEY_ID = 1

_MOD_MAP = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
}

_VK_SPECIAL_NAMES: dict[int, str] = {
    0x20: "Space",
    0x09: "Tab",
    0x0D: "Enter",
    0xBC: ",",
    0xBE: ".",
    0xBF: "/",
    0xC0: "`",
}
for _fn in range(1, 13):
    _VK_SPECIAL_NAMES[0x70 + (_fn - 1)] = f"F{_fn}"

_NAME_TO_VK: dict[str, int] = {v.lower(): k for k, v in _VK_SPECIAL_NAMES.items()}
_NAME_TO_VK.update({"comma": 0xBC, "period": 0xBE, "slash": 0xBF, "tilde": 0xC0})
for _ch in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _NAME_TO_VK[_ch.lower()] = ord(_ch)

HOTKEY_PRESETS: tuple[dict[str, Any], ...] = (
    {"id": "ctrl_k", "modifiers": ["ctrl"], "vk": 0x4B, "label": "Ctrl+K"},
    {"id": "alt_space", "modifiers": ["alt"], "vk": 0x20, "label": "Alt+Space"},
    {"id": "ctrl_shift_k", "modifiers": ["ctrl", "shift"], "vk": 0x4B, "label": "Ctrl+Shift+K"},
    {"id": "ctrl_alt_p", "modifiers": ["ctrl", "alt"], "vk": 0x50, "label": "Ctrl+Alt+P"},
)


def vk_from_key_name(name: str) -> int | None:
    """Resolve a human-readable key name ('K', 'Space', 'F8', ',') to Win32 VK."""
    clean = str(name or "").strip().lower()
    if not clean:
        return None
    if clean in _NAME_TO_VK:
        return _NAME_TO_VK[clean]
    if clean.startswith("0x"):
        try:
            val = int(clean, 16)
            return val if 0x08 <= val <= 0xFE else None
        except ValueError:
            return None
    return None


def parse_modifiers(modifiers: list[str] | tuple[str, ...] | int) -> int:
    """Convert a list of modifier names (['ctrl', 'shift']) or bitmask to Win32 flags."""
    if isinstance(modifiers, int):
        return modifiers | MOD_NOREPEAT
    flags = 0
    for m in modifiers or []:
        flags |= _MOD_MAP.get(str(m).strip().lower(), 0)
    if flags == 0:
        flags = MOD_CONTROL
    return flags | MOD_NOREPEAT


def format_hotkey_label(modifiers: list[str] | tuple[str, ...], vk: int) -> str:
    parts = [str(m).strip().capitalize() for m in (modifiers or DEFAULT_MODIFIERS) if str(m).strip()]
    if vk in _VK_SPECIAL_NAMES:
        key_name = _VK_SPECIAL_NAMES[vk]
    elif 0x30 <= vk <= 0x5A:
        key_name = chr(vk)
    else:
        key_name = f"VK_{vk:#x}"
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
