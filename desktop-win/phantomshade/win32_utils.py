"""Win32 utilities: transparent topmost frameless window, drag & edge peek,
fullscreen detection, clipboard, single-instance guard, autostart (HKCU Run).

Pure ctypes implementation, no pywin32 dependency.
Transparency approach follows laijliang/desktop-pet-agent's _win32_transparency.py:
WebView2 renders via DirectComposition, but the default WinForms GDI redirection
surface would block the desktop; setting WS_EX_NOREDIRECTIONBITMAP prevents the
GDI surface from being created at all, then DwmExtendFrameIntoClientArea with
MARGINS(-1,-1,-1,-1) turns the whole client area into per-pixel-alpha "glass"
where alpha=0 shows the desktop through.

v0.1.0 lessons learned (root cause of fully click-through pet):
- Setting only WS_EX_LAYERED without calling SetLayeredWindowAttributes /
  UpdateLayeredWindow makes DWM treat the whole window as an alpha=0 layered
  window -> visually fully transparent and ALL mouse clicks fall through to
  applications below (even bubble buttons were unclickable).
  Fix: do not use WS_EX_LAYERED at all; transparency comes from
  NOREDIRECTIONBITMAP + DWM glass (per-pixel alpha, the window itself still
  receives input normally).
- WS_EX_NOACTIVATE keeps the window from ever gaining keyboard focus (the
  command input could not be typed into). pywebview's focus=False also adds
  this style automatically, so windows are always created with focus=True.
- v0.2.0 extra defense: WS_EX_TRANSPARENT (0x20, hit-testing transparency) is
  yet another bit that makes clicks fall through to windows below, distinct
  from LAYERED; all three bits are now actively cleared (idempotent, safe to
  call repeatedly) so any click-through style left over from any source is
  reverted.
"""
from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    _user32 = ctypes.windll.user32
    _dwmapi = ctypes.windll.dwmapi
    _kernel32 = ctypes.windll.kernel32
    # v0.5.0: HANDLE is pointer-sized. Without an explicit restype ctypes assumes
    # c_int, which truncates 64-bit handles - CloseHandle() then releases a
    # garbage handle (or none) and the single-instance mutex can never be freed.
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
else:  # pragma: no cover - for cross-platform dev checks
    _user32 = None
    _dwmapi = None
    _kernel32 = None

# ── constants ────────────────────────────────────────────────
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOREDIRECTIONBITMAP = 0x00200000
WS_EX_TRANSPARENT = 0x00000020  # hit-testing transparent: clicks fall through

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

HWND_TOPMOST = -1

SM_CXSCREEN = 0
SM_CYSCREEN = 1
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

ERROR_ALREADY_EXISTS = 183

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

# Virtual-key codes for media/hardware keys (keybd_event)
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREV = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3

KEYEVENTF_KEYUP = 0x0002


class MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def hwnd_of(window) -> int:
    """Get the native HWND from a pywebview window (WinForms backend)."""
    try:
        return int(window.native.Handle.ToInt32())
    except Exception:
        try:
            return int(window.native.Handle)
        except Exception:
            log.exception("failed to obtain native window handle")
            return 0


def apply_pet_transparency(hwnd: int) -> None:
    """Transparent + topmost + no taskbar button (clickable, keyboard-focusable)."""
    if not IS_WINDOWS or not hwnd:
        return
    try:
        ex = _user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        # Clear every style that causes click-through / no keyboard input
        # (idempotent, safe to call repeatedly)
        ex &= ~(WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT)
        ex |= WS_EX_NOREDIRECTIONBITMAP | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        _user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, ex)
        _user32.SetWindowPos(
            wintypes.HWND(hwnd), wintypes.HWND(HWND_TOPMOST),
            0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        _dwmapi.DwmExtendFrameIntoClientArea(
            wintypes.HWND(hwnd), ctypes.byref(MARGINS(-1, -1, -1, -1))
        )
        log.info("pet transparency applied: hwnd=%s", hwnd)
    except Exception:
        log.exception("transparency setup failed")


def get_window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rc = RECT()
    _user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rc))
    return rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top


def screen_size() -> tuple[int, int]:
    return (
        _user32.GetSystemMetrics(SM_CXSCREEN),
        _user32.GetSystemMetrics(SM_CYSCREEN),
    )


def virtual_screen() -> tuple[int, int, int, int]:
    """(x, y, width, height) of the whole virtual desktop (all monitors).

    v0.5.0: the previous code used SM_CXSCREEN/SM_CYSCREEN (primary monitor
    only), so a pet parked on a second monitor at a negative x - or a laptop
    screen to the left of an external display - was treated as "off-screen" and
    forcibly teleported to the primary centre at every launch.
    """
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    try:
        vx = int(_user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
        vy = int(_user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
        vw = int(_user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
        vh = int(_user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
        if vw > 0 and vh > 0:
            return (vx, vy, vw, vh)
    except Exception:
        log.exception("virtual screen metrics failed")
    sw, sh = screen_size()
    return (0, 0, sw, sh)


def dpi_scale(hwnd: int) -> float:
    """Effective DPI scale of a window (1.0 = 96 dpi, 1.5 = 150 % scaling).

    v0.5.0: the pet window is created with a fixed CSS size (260x340). On a
    125 %/150 % display the WebView viewport can shrink to 208/173 CSS px, which
    is why panels used to overflow. main.py measures the real viewport via JS and
    corrects the window size; this helper is used for logging and as a fallback.

    GetDpiForWindow exists since Windows 10 1607; WebView2 itself requires
    1803+, so the function is always available on a supported system.
    """
    if not IS_WINDOWS or not hwnd:
        return 1.0
    try:
        get_dpi = getattr(_user32, "GetDpiForWindow", None)
        if get_dpi is not None:
            value = int(get_dpi(wintypes.HWND(hwnd)))
            if value >= 48:
                return round(value / 96.0, 3)
    except Exception:
        log.debug("GetDpiForWindow failed", exc_info=True)
    return 1.0


def clamp_peek(x: int, y: int, w: int, h: int) -> tuple[int, int]:
    """Allow half-body off-screen at left/right edges (edge peek); clamp vertically."""
    vx, vy, vw, vh = virtual_screen()
    half = w // 2
    x = max(vx - half, min(x, vx + vw - w + half))
    y = max(vy, min(y, vy + vh - h))
    return x, y


def move_window_to(hwnd: int, x: int, y: int) -> tuple[int, int]:
    _user32.SetWindowPos(
        wintypes.HWND(hwnd), 0, x, y, 0, 0,
        SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE,
    )
    return x, y


def move_window_by(hwnd: int, dx: int, dy: int) -> tuple[int, int]:
    x, y, w, h = get_window_rect(hwnd)
    nx, ny = clamp_peek(x + dx, y + dy, w, h)
    return move_window_to(hwnd, nx, ny)


def center_position(w: int, h: int) -> tuple[int, int]:
    """Lower-right of screen center (avoids blocking the middle of the screen)."""
    vx, vy, vw, vh = virtual_screen()
    return vx + vw * 2 // 3 - w // 2, vy + vh * 2 // 3 - h // 2


def is_fullscreen_active(self_hwnd: int) -> bool:
    """Detect whether the foreground window is a fullscreen app (game/video) -> auto-hide pet."""
    if not IS_WINDOWS:
        return False
    try:
        fg = _user32.GetForegroundWindow()
        if not fg or fg == self_hwnd:
            return False
        rc = RECT()
        if not _user32.GetWindowRect(wintypes.HWND(fg), ctypes.byref(rc)):
            return False
        sw, sh = screen_size()
        return rc.left <= 0 and rc.top <= 0 and rc.right >= sw and rc.bottom >= sh
    except Exception:
        return False


# ── single instance guard (same policy as PhantomCheck v4.9.0) ──
_single_instance_handle = None


def acquire_single_instance(name: str = "PhantomShade_SingleInstance") -> bool:
    """Named-mutex double-launch guard; returns False when an instance is already running."""
    global _single_instance_handle
    if not IS_WINDOWS:
        return True
    try:
        handle = _kernel32.CreateMutexW(None, False, name)
        if not handle:
            log.warning("CreateMutexW returned NULL; allowing start")
            return True
        if _kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            # v0.5.0: release our handle immediately. Keeping it open kept the
            # mutex object alive, so a post-update relaunch that retries the
            # guard could never succeed.
            _kernel32.CloseHandle(handle)
            return False
        _single_instance_handle = handle
        return True
    except Exception:
        log.exception("single instance check failed; allowing start")
        return True


def release_single_instance() -> None:
    """Drop the mutex before relaunching a freshly downloaded exe (self-update)."""
    global _single_instance_handle
    if _single_instance_handle is None:
        return
    try:
        if IS_WINDOWS:
            _kernel32.CloseHandle(_single_instance_handle)
    except Exception:
        log.debug("CloseHandle failed", exc_info=True)
    finally:
        _single_instance_handle = None


# ── autostart (same HKCU Run policy as PhantomCheck v5.1.0) ────
def set_autostart(enable: bool, frozen: bool, exe_path: str, script_path: str = "") -> bool:
    """Write/remove the PhantomShade value under HKCU\\...\\Run."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        if enable:
            if frozen:
                cmd = f'"{exe_path}"'
            else:
                cmd = f'"{exe_path}" "{script_path}"'
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "PhantomShade", 0, winreg.REG_SZ, cmd)
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, "PhantomShade")
            except FileNotFoundError:
                pass
        return True
    except Exception:
        log.exception("autostart toggle failed")
        return False


def is_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, "PhantomShade")
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


# ── clipboard (for cross-device clipboard sync) ───────────────
def set_clipboard_text(text: str) -> bool:
    if not IS_WINDOWS or not text:
        return False
    data = text.encode("utf-16-le") + b"\x00\x00"
    try:
        if not _user32.OpenClipboard(0):
            return False
        try:
            _user32.EmptyClipboard()
            h = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return False
            p = _kernel32.GlobalLock(h)
            if not p:
                return False
            ctypes.memmove(p, data, len(data))
            _kernel32.GlobalUnlock(h)
            # After a successful SetClipboardData the handle belongs to the
            # system; it must NOT be GlobalFree'd
            return bool(_user32.SetClipboardData(CF_UNICODETEXT, h))
        finally:
            _user32.CloseClipboard()
    except Exception:
        log.exception("set clipboard failed")
        return False


def get_clipboard_text() -> str:
    if not IS_WINDOWS:
        return ""
    try:
        if not _user32.OpenClipboard(0):
            return ""
        try:
            h = _user32.GetClipboardData(CF_UNICODETEXT)
            if not h:
                return ""
            p = _kernel32.GlobalLock(h)
            if not p:
                return ""
            try:
                size = _kernel32.GlobalSize(h)
                raw = ctypes.string_at(p, size)
                return raw.decode("utf-16-le", errors="replace").rstrip("\x00")
            finally:
                _kernel32.GlobalUnlock(h)
        finally:
            _user32.CloseClipboard()
    except Exception:
        log.exception("get clipboard failed")
        return ""


# ── hardware keys / power / lock (v0.4.0 command intents) ─────
def send_vk_key(vk: int) -> bool:
    """Press and release a virtual key (volume/media keys)."""
    if not IS_WINDOWS:
        return False
    try:
        _user32.keybd_event(vk, 0, 0, 0)
        _user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        log.exception("keybd_event failed for vk=%s", vk)
        return False


def volume_step(direction: str, times: int = 3) -> bool:
    """direction: 'up' | 'down' | 'mute'; presses the key `times` (default 3 = ~6%)."""
    vk = {"up": VK_VOLUME_UP, "down": VK_VOLUME_DOWN, "mute": VK_VOLUME_MUTE}.get(direction)
    if vk is None:
        return False
    for _ in range(max(1, min(10, times))):
        if not send_vk_key(vk):
            return False
    return True


def media_key(key: str) -> bool:
    """key: 'playpause' | 'next' | 'prev' | 'stop'."""
    vk = {
        "playpause": VK_MEDIA_PLAY_PAUSE,
        "next": VK_MEDIA_NEXT,
        "prev": VK_MEDIA_PREV,
        "stop": VK_MEDIA_STOP,
    }.get(key)
    if vk is None:
        return False
    return send_vk_key(vk)


def lock_workstation() -> bool:
    """Lock the screen immediately (Win+L equivalent)."""
    if not IS_WINDOWS:
        return False
    try:
        return bool(_user32.LockWorkStation())
    except Exception:
        log.exception("LockWorkStation failed")
        return False


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("Reserved1", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def system_battery() -> dict:
    """Battery status via GetSystemPowerStatus: {percent, charging, present}."""
    if not IS_WINDOWS:
        return {"percent": -1, "charging": False, "present": False}
    try:
        ps = SYSTEM_POWER_STATUS()
        if not _kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
            return {"percent": -1, "charging": False, "present": False}
        percent = ps.BatteryLifePercent if 0 <= ps.BatteryLifePercent <= 100 else -1
        return {
            "percent": percent,
            "charging": ps.ACLineStatus == 1,
            "present": ps.BatteryFlag != 128 and percent >= 0,
        }
    except Exception:
        log.exception("GetSystemPowerStatus failed")
        return {"percent": -1, "charging": False, "present": False}


def is_position_visible(x: int, y: int, margin: int = 40) -> bool:
    """Whether a window position is (mostly) on the current virtual desktop.

    Guards against a saved position landing off-screen after the monitor
    layout changed (unplugged dock, resolution change) - v0.4.0 auto-fix.
    v0.5.0: uses the whole virtual desktop, so a second monitor with negative
    coordinates is no longer mistaken for "off-screen".
    """
    if not IS_WINDOWS:
        return True
    try:
        vx, vy, vw, vh = virtual_screen()
        return (vx - margin) <= x <= (vx + vw - margin) and (vy - margin) <= y <= (vy + vh - margin)
    except Exception:
        return True


# ── Shell 2: click-through, modifier keys, cursor, work area, foreground window, idle (#19-#24) ──

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
SPI_GETWORKAREA = 0x0030


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_long),
        ("y", ctypes.c_long),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def compute_exstyle_click_through(exstyle: int, enabled: bool) -> int:
    """Idempotently set or clear WS_EX_TRANSPARENT without disturbing other flags (#19)."""
    if enabled:
        return exstyle | WS_EX_TRANSPARENT
    return exstyle & ~WS_EX_TRANSPARENT


def set_click_through(hwnd: int, enabled: bool) -> bool:
    """Toggle WS_EX_TRANSPARENT idempotently, coexisting with apply_pet_transparency (#19)."""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        ex = _user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        new_ex = compute_exstyle_click_through(ex, bool(enabled))
        if new_ex != ex:
            _user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, new_ex)
            _user32.SetWindowPos(
                wintypes.HWND(hwnd),
                0,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
        return True
    except Exception:
        log.exception("set_click_through failed")
        return False


def is_modifier_pressed(modifier: str = "Alt") -> bool:
    """Check whether Alt / Ctrl / Shift is currently held via GetAsyncKeyState (#19)."""
    if not IS_WINDOWS:
        return False
    vk = {
        "Alt": VK_MENU,
        "Ctrl": VK_CONTROL,
        "Shift": VK_SHIFT,
    }.get(modifier, VK_MENU)
    try:
        return bool(_user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int] | None:
    """Return current screen cursor (x, y), or None on non-Windows (#21)."""
    if not IS_WINDOWS:
        return None
    try:
        pt = POINT()
        if _user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    except Exception:
        log.debug("GetCursorPos failed", exc_info=True)
    return None


def get_work_area() -> tuple[int, int, int, int]:
    """Return primary monitor work area (left, top, right, bottom) excluding taskbar (#21-#23)."""
    if not IS_WINDOWS:
        return (0, 0, 1920, 1040)
    try:
        rc = RECT()
        if _user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
            if rc.right > rc.left and rc.bottom > rc.top:
                return int(rc.left), int(rc.top), int(rc.right), int(rc.bottom)
    except Exception:
        log.debug("SPI_GETWORKAREA failed", exc_info=True)
    sw, sh = screen_size()
    return (0, 0, sw, max(100, sh - 40))


def get_foreground_window_rect(self_hwnd: int = 0) -> dict | None:
    """Return foreground window geometry excluding self_hwnd (#22).

    Returns None on non-Windows or when foreground is self/invalid.
    Includes 'minimized' and 'fullscreen' booleans so SitBehavior can fall back cleanly.
    """
    if not IS_WINDOWS:
        return None
    try:
        fg = int(_user32.GetForegroundWindow())
        if not fg or (self_hwnd and fg == self_hwnd):
            return None
        minimized = bool(_user32.IsIconic(wintypes.HWND(fg)))
        rc = RECT()
        if not _user32.GetWindowRect(wintypes.HWND(fg), ctypes.byref(rc)):
            return None
        w = int(rc.right - rc.left)
        h = int(rc.bottom - rc.top)
        if w <= 0 or h <= 0:
            return None
        sw, sh = screen_size()
        fullscreen = rc.left <= 0 and rc.top <= 0 and rc.right >= sw and rc.bottom >= sh
        return {
            "hwnd": fg,
            "left": int(rc.left),
            "top": int(rc.top),
            "right": int(rc.right),
            "bottom": int(rc.bottom),
            "width": w,
            "height": h,
            "minimized": minimized,
            "fullscreen": fullscreen,
        }
    except Exception:
        log.debug("get_foreground_window_rect failed", exc_info=True)
        return None


def get_idle_seconds() -> float | None:
    """Seconds since the last mouse/keyboard input via GetLastInputInfo (#24).

    Returns None on non-Windows (never crashes).
    """
    if not IS_WINDOWS:
        return None
    try:
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not _user32.GetLastInputInfo(ctypes.byref(lii)):
            return None
        now_ms = int(_kernel32.GetTickCount()) & 0xFFFFFFFF
        elapsed_ms = (now_ms - (int(lii.dwTime) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return elapsed_ms / 1000.0
    except Exception:
        log.debug("GetLastInputInfo failed", exc_info=True)
        return None

