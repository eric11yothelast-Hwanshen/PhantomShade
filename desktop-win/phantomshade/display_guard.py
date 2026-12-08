"""Multi-monitor hotplug display guard (#49) and per-monitor fullscreen detection (#81).

- Reuses `win32_utils` (`virtual_screen`, `is_position_visible`, `clamp_peek`,
  `get_window_rect`, `move_window_to`) via import only (never modifies win32_utils).
- Listens for `WM_DISPLAYCHANGE` via a lightweight hidden Win32 message window
  AND polls `virtual_screen()` every 2 s as a fallback. When a monitor is
  unplugged or resolution changes and the pet falls outside the visible area,
  moves the pet back into safe primary/virtual screen bounds.
- Implements `is_fullscreen_on_monitor(pet_hwnd)` (#81) using
  `MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST)` + `GetMonitorInfoW` so
  fullscreen detection compares against the foreground window's OWN monitor
  rather than only the primary display.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Any, Callable

from .win32_utils import (
    clamp_peek,
    clamp_to_monitors,
    enumerate_monitors,
    get_window_rect,
    is_position_visible,
    move_window_to,
    virtual_screen,
)

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

WM_DISPLAYCHANGE = 0x007E
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
MONITOR_DEFAULTTONEAREST = 0x00000002


def is_rect_visible_in_virtual(
    x: int,
    y: int,
    w: int,
    h: int,
    virtual_bounds: tuple[int, int, int, int],
    margin: int = 40,
) -> bool:
    """Pure-logic visibility check against a given virtual desktop `(vx, vy, vw, vh)`."""
    vx, vy, vw, vh = virtual_bounds
    if vw <= 0 or vh <= 0:
        return True
    return (vx - 160 <= x <= vx + vw - margin) and (vy <= y <= vy + vh - margin)


def compute_safe_position(
    x: int,
    y: int,
    w: int,
    h: int,
    virtual_bounds: tuple[int, int, int, int],
    primary_bounds: tuple[int, int, int, int] = (0, 0, 1920, 1080),
) -> tuple[int, int, bool]:
    """Pure-logic reposition calculation after display topology change.

    Returns `(new_x, new_y, moved)`.
    If `(x, y)` is still visible inside `virtual_bounds`, returns `(x, y, False)`.
    Otherwise clamps into the safe area of `primary_bounds` (falling back to
    `virtual_bounds`) and returns `(nx, ny, True)`.
    """
    if is_rect_visible_in_virtual(x, y, w, h, virtual_bounds):
        return x, y, False

    px, py, pw, ph = primary_bounds
    if pw <= 0 or ph <= 0:
        px, py, pw, ph = virtual_bounds

    pad = 24
    min_x = px + pad
    max_x = max(min_x, px + pw - w - pad)
    min_y = py + pad
    max_y = max(min_y, py + ph - h - pad)
    nx = max(min_x, min(x, max_x))
    ny = max(min_y, min(y, max_y))
    return int(nx), int(ny), True


def validate_target_screen_index(
    screen_index: int | None,
    monitors: list[dict[str, Any]] | None = None,
) -> tuple[int, bool]:
    """Validate explicit monitor index; falls back to primary if unplugged (#21).

    Returns `(effective_index, fell_back_to_primary)`.
    """
    mons = monitors if monitors else enumerate_monitors()
    if not mons:
        return 0, False
    primary_idx = next((int(m.get("index", i)) for i, m in enumerate(mons) if m.get("primary")), 0)
    if screen_index is None or int(screen_index) < 0:
        return primary_idx, False
    idx = int(screen_index)
    if 0 <= idx < len(mons):
        return idx, False
    return primary_idx, True


def compute_safe_position_monitors(
    x: int,
    y: int,
    w: int,
    h: int,
    monitors: list[dict[str, Any]],
) -> tuple[int, int, bool]:
    """Check rect against active monitor work areas; pull back to primary if unplugged (#21)."""
    if not monitors:
        return x, y, False
    cx = x + max(1, w) / 2.0
    cy = y + max(1, h) / 2.0
    for m in monitors:
        l, t, r, b = m["work"]
        if l <= cx < r and t <= cy < b:
            return x, y, False
    primary = next((m for m in monitors if m.get("primary")), monitors[0])
    nx, ny = clamp_to_monitors(x, y, w, h, monitors=[primary], margin=16)
    return int(nx), int(ny), True


def is_fullscreen_on_monitor(ignore_hwnd: int = 0) -> bool:
    """#81: True if the foreground window covers its OWN monitor (multi-monitor aware).

    Uses `MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST)` + `GetMonitorInfoW`
    instead of primary-screen `SM_CXSCREEN`/`SM_CYSCREEN`.
    """
    if not IS_WINDOWS:
        return False
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if not fg or fg == ignore_hwnd:
            return False

        # Skip desktop shell windows (Progman / WorkerW)
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(fg, cls_buf, 256)
        if cls_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        fg_rect = wintypes.RECT()
        if not user32.GetWindowRect(fg, ctypes.byref(fg_rect)):
            return False

        hmon = user32.MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST)
        if not hmon:
            return False
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False

        mon = mi.rcMonitor
        mon_w = mon.right - mon.left
        mon_h = mon.bottom - mon.top
        if mon_w <= 0 or mon_h <= 0:
            return False

        return (
            fg_rect.left <= mon.left + 2
            and fg_rect.top <= mon.top + 2
            and fg_rect.right >= mon.right - 2
            and fg_rect.bottom >= mon.bottom - 2
        )
    except Exception:
        log.debug("is_fullscreen_on_monitor failed", exc_info=True)
        return False


def _primary_bounds() -> tuple[int, int, int, int]:
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    try:
        u = ctypes.windll.user32
        return (0, 0, int(u.GetSystemMetrics(0) or 1920), int(u.GetSystemMetrics(1) or 1080))
    except Exception:
        return (0, 0, 1920, 1080)


class DisplayGuard:
    """Watches for monitor hotplug / resolution changes and keeps the pet on-screen."""

    def __init__(
        self,
        get_hwnd: Callable[[], int],
        on_repositioned: Callable[[int, int], None] | None = None,
        poll_interval_s: float = 2.0,
        on_monitors_changed: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> None:
        self._get_hwnd = get_hwnd
        self._on_repositioned = on_repositioned
        self._on_monitors_changed = on_monitors_changed
        self._poll_interval_s = max(0.5, float(poll_interval_s))
        self._stop_event = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._msg_thread: threading.Thread | None = None
        self._msg_hwnd: int = 0
        self._last_virtual: tuple[int, int, int, int] = virtual_screen()
        self._last_monitors: list[dict[str, Any]] = enumerate_monitors()

    def start(self) -> None:
        if self._poll_thread and self._poll_thread.is_alive():
            return
        self._stop_event.clear()
        self._last_virtual = virtual_screen()
        self._last_monitors = enumerate_monitors()
        self._poll_thread = threading.Thread(
            target=self._poll_loop, daemon=True, name="phantom-display-poll"
        )
        self._poll_thread.start()
        if IS_WINDOWS:
            self._msg_thread = threading.Thread(
                target=self._win32_msg_loop, daemon=True, name="phantom-display-msg"
            )
            self._msg_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if IS_WINDOWS and self._msg_hwnd:
            try:
                ctypes.windll.user32.PostMessageW(self._msg_hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=1.5)
        if self._msg_thread and self._msg_thread.is_alive():
            self._msg_thread.join(timeout=1.5)

    def _notify_monitors_changed(self, mons: list[dict[str, Any]]) -> None:
        if callable(self._on_monitors_changed):
            try:
                self._on_monitors_changed(mons)
            except Exception:
                log.debug("on_monitors_changed callback failed", exc_info=True)

    def check_and_reposition(self) -> bool:
        """Check current pet window rect against virtual screen; pull back if off-screen."""
        hwnd = 0
        try:
            hwnd = int(self._get_hwnd() or 0)
        except Exception:
            return False
        if not hwnd:
            return False
        try:
            x, y, w, h = get_window_rect(hwnd)
            vbounds = virtual_screen()
            if is_position_visible(x, y):
                return False
            nx, ny, moved = compute_safe_position(x, y, w, h, vbounds, _primary_bounds())
            if not moved:
                nx, ny = clamp_peek(x, y, w, h)
                moved = (nx, ny) != (x, y)
            if moved:
                move_window_to(hwnd, nx, ny)
                log.info("display change: repositioned pet (%s, %s) -> (%s, %s)", x, y, nx, ny)
                if self._on_repositioned:
                    self._on_repositioned(nx, ny)
                return True
        except Exception:
            log.debug("display_guard check failed", exc_info=True)
        return False

    def _poll_loop(self) -> None:
        while not self._stop_event.wait(self._poll_interval_s):
            try:
                current = virtual_screen()
                current_mons = enumerate_monitors()
                topology_changed = (current != self._last_virtual) or (current_mons != self._last_monitors)
                if topology_changed:
                    log.info("display topology changed: %s -> %s", self._last_virtual, current)
                    self._last_virtual = current
                    self._last_monitors = current_mons
                    self.check_and_reposition()
                    self._notify_monitors_changed(current_mons)
            except Exception:
                log.debug("display_guard poll error", exc_info=True)

    def _win32_msg_loop(self) -> None:  # pragma: no cover - Windows WM_DISPLAYCHANGE
        try:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32

            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            )

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_DISPLAYCHANGE:
                    self._last_virtual = virtual_screen()
                    mons = enumerate_monitors()
                    self._last_monitors = mons
                    self.check_and_reposition()
                    self._notify_monitors_changed(mons)
                    return 0
                if msg == WM_CLOSE:
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            proc_ref = WNDPROC(wndproc)
            hinst = kernel32.GetModuleHandleW(None)
            cls_name = f"PhantomShadeDisplayGuard_{id(self)}"
            wc = WNDCLASSW()
            wc.lpfnWndProc = proc_ref
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            user32.RegisterClassW(ctypes.byref(wc))

            hwnd = user32.CreateWindowExW(0, cls_name, "PhantomDisplayGuard", 0, 0, 0, 0, 0, 0, 0, hinst, 0)
            if not hwnd:
                return
            self._msg_hwnd = int(hwnd)
            msg = wintypes.MSG()
            while not self._stop_event.is_set() and user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            log.debug("WM_DISPLAYCHANGE listener failed (polling fallback active)", exc_info=True)
        finally:
            self._msg_hwnd = 0
