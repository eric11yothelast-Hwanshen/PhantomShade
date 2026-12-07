"""Lightweight Win32 native splash screen (pure ctypes + GDI, no Tk/Qt/WebView).

Addresses PyInstaller single-file cold-start latency (3-6 s before WebView2 is
ready) by displaying a frameless rounded dark card with the PhantomShade ghost
emblem, version label, and "Loading..." text immediately at process startup.

- Runs its own Win32 message loop on a daemon thread so main.py can continue
  initializing servers, config, and pywebview without blocking.
- On `close()`, fades out smoothly via `SetLayeredWindowAttributes` and
  destroys the window.
- Completely safe to import and call on non-Windows platforms (`IS_WINDOWS` guard).
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform == "win32"

SPLASH_W = 320
SPLASH_H = 180

# Win32 constants
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002

WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_ERASEBKGND = 0x0014

SM_CXSCREEN = 0
SM_CYSCREEN = 1

TRANSPARENT = 1
DT_CENTER = 0x00000001
DT_SINGLELINE = 0x00000020
DT_VCENTER = 0x00000004
PS_SOLID = 0
FW_BOLD = 700
FW_NORMAL = 400


def _rgb(r: int, g: int, b: int) -> int:
    return (b << 16) | (g << 8) | r


class SplashWindow:
    """Native Win32 splash card shown during startup and faded out on `shown`."""

    def __init__(self, version: str = "", enabled: bool = True, subtitle: str = "Loading...") -> None:
        self.version = str(version or "")
        self.enabled = bool(enabled)
        self.subtitle = str(subtitle or "Loading...")
        self._hwnd: int = 0
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._closed = threading.Event()
        self._wndproc_ref = None

    @property
    def is_open(self) -> bool:
        return bool(self._hwnd) and not self._closed.is_set()

    def show(self) -> bool:
        """Show the splash window on a background thread. Returns False if skipped."""
        if not self.enabled or not IS_WINDOWS:
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._closed.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="phantom-splash")
        self._thread.start()
        self._ready.wait(timeout=1.5)
        return bool(self._hwnd)

    def close(self, fade: bool = True) -> None:
        """Fade out and destroy the splash window (idempotent, thread-safe)."""
        if self._closed.is_set():
            return
        self._closed.set()
        if not IS_WINDOWS or not self._hwnd:
            return
        hwnd = self._hwnd
        try:
            user32 = ctypes.windll.user32
            if fade:
                for alpha in (210, 160, 110, 60, 15):
                    try:
                        user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA)
                    except Exception:
                        break
                    time.sleep(0.025)
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        except Exception:
            log.debug("splash close failed", exc_info=True)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._hwnd = 0

    def _run_loop(self) -> None:  # pragma: no cover - Windows GDI path
        try:
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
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

            class PAINTSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("hdc", wintypes.HDC),
                    ("fErase", wintypes.BOOL),
                    ("rcPaint", wintypes.RECT),
                    ("fRestore", wintypes.BOOL),
                    ("fIncUpdate", wintypes.BOOL),
                    ("rgbReserved", ctypes.c_byte * 32),
                ]

            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            title_text = f"PhantomShade v{self.version}" if self.version else "PhantomShade"
            subtitle_text = self.subtitle

            def paint(hwnd: int) -> None:
                ps = PAINTSTRUCT()
                hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                if not hdc:
                    return
                try:
                    # Background dark brand card (#0f172a) with purple border (#a78bfa)
                    bg_brush = gdi32.CreateSolidBrush(_rgb(15, 23, 42))
                    border_pen = gdi32.CreatePen(PS_SOLID, 2, _rgb(167, 139, 250))
                    old_brush = gdi32.SelectObject(hdc, bg_brush)
                    old_pen = gdi32.SelectObject(hdc, border_pen)
                    gdi32.RoundRect(hdc, 1, 1, SPLASH_W - 1, SPLASH_H - 1, 20, 20)
                    gdi32.SelectObject(hdc, old_brush)
                    gdi32.SelectObject(hdc, old_pen)
                    gdi32.DeleteObject(bg_brush)
                    gdi32.DeleteObject(border_pen)

                    # Brand ghost silhouette centered at top
                    ghost_brush = gdi32.CreateSolidBrush(_rgb(167, 139, 250))
                    ghost_pen = gdi32.CreatePen(PS_SOLID, 1, _rgb(167, 139, 250))
                    old_b = gdi32.SelectObject(hdc, ghost_brush)
                    old_p = gdi32.SelectObject(hdc, ghost_pen)
                    cx = SPLASH_W // 2
                    gdi32.Ellipse(hdc, cx - 22, 20, cx + 22, 64)
                    gdi32.Rectangle(hdc, cx - 22, 42, cx + 22, 72)
                    pts = (POINT * 7)(
                        POINT(cx - 22, 72),
                        POINT(cx - 14, 65),
                        POINT(cx - 7, 72),
                        POINT(cx, 65),
                        POINT(cx + 7, 72),
                        POINT(cx + 14, 65),
                        POINT(cx + 22, 72),
                    )
                    gdi32.Polygon(hdc, pts, 7)
                    gdi32.SelectObject(hdc, old_b)
                    gdi32.SelectObject(hdc, old_p)
                    gdi32.DeleteObject(ghost_brush)
                    gdi32.DeleteObject(ghost_pen)

                    # Ghost eyes
                    eye_brush = gdi32.CreateSolidBrush(_rgb(15, 23, 42))
                    old_e = gdi32.SelectObject(hdc, eye_brush)
                    gdi32.Ellipse(hdc, cx - 10, 36, cx - 4, 42)
                    gdi32.Ellipse(hdc, cx + 4, 36, cx + 10, 42)
                    gdi32.SelectObject(hdc, old_e)
                    gdi32.DeleteObject(eye_brush)

                    # Title + subtitle
                    gdi32.SetBkMode(hdc, TRANSPARENT)
                    font_title = gdi32.CreateFontW(
                        22, 0, 0, 0, FW_BOLD, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI"
                    )
                    old_f = gdi32.SelectObject(hdc, font_title)
                    gdi32.SetTextColor(hdc, _rgb(226, 232, 240))
                    rc_title = wintypes.RECT(12, 88, SPLASH_W - 12, 122)
                    user32.DrawTextW(hdc, title_text, -1, ctypes.byref(rc_title), DT_CENTER | DT_SINGLELINE | DT_VCENTER)
                    gdi32.SelectObject(hdc, old_f)
                    gdi32.DeleteObject(font_title)

                    font_sub = gdi32.CreateFontW(
                        15, 0, 0, 0, FW_NORMAL, 0, 0, 0, 1, 0, 0, 0, 0, "Segoe UI"
                    )
                    old_f2 = gdi32.SelectObject(hdc, font_sub)
                    gdi32.SetTextColor(hdc, _rgb(148, 163, 184))
                    rc_sub = wintypes.RECT(12, 126, SPLASH_W - 12, 156)
                    user32.DrawTextW(hdc, subtitle_text, -1, ctypes.byref(rc_sub), DT_CENTER | DT_SINGLELINE | DT_VCENTER)
                    gdi32.SelectObject(hdc, old_f2)
                    gdi32.DeleteObject(font_sub)
                finally:
                    user32.EndPaint(hwnd, ctypes.byref(ps))

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_PAINT:
                    paint(hwnd)
                    return 0
                if msg == WM_ERASEBKGND:
                    return 1
                if msg == WM_CLOSE:
                    user32.DestroyWindow(hwnd)
                    return 0
                if msg == WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            self._wndproc_ref = WNDPROC(wndproc)
            hinst = kernel32.GetModuleHandleW(None)
            cls_name = f"PhantomShadeSplash_{id(self)}"
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            user32.RegisterClassW(ctypes.byref(wc))

            sw = user32.GetSystemMetrics(SM_CXSCREEN) or 1920
            sh = user32.GetSystemMetrics(SM_CYSCREEN) or 1080
            x = max(0, (sw - SPLASH_W) // 2)
            y = max(0, (sh - SPLASH_H) // 2)

            ex_style = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED
            hwnd = user32.CreateWindowExW(
                ex_style,
                cls_name,
                "PhantomShade",
                WS_POPUP | WS_VISIBLE,
                x,
                y,
                SPLASH_W,
                SPLASH_H,
                0,
                0,
                hinst,
                0,
            )
            if not hwnd:
                self._ready.set()
                return

            self._hwnd = int(hwnd)
            # Rounded window region + opaque alpha
            rgn = gdi32.CreateRoundRectRgn(0, 0, SPLASH_W + 1, SPLASH_H + 1, 20, 20)
            if rgn:
                user32.SetWindowRgn(hwnd, rgn, True)
            user32.SetLayeredWindowAttributes(hwnd, 0, 245, LWA_ALPHA)
            user32.ShowWindow(hwnd, 5)
            user32.UpdateWindow(hwnd)
            self._ready.set()

            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            log.debug("splash window failed", exc_info=True)
            self._ready.set()
        finally:
            self._hwnd = 0
            self._closed.set()
