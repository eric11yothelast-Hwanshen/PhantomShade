"""Win32 工具：透明置頂無邊框視窗、拖拽與貼邊半隱藏、全螢幕偵測。

純 ctypes 實作，不依賴 pywin32。
透明機制參考 laijliang/desktop-pet-agent 的 _win32_transparency.py：
WebView2 以 DirectComposition 渲染，但 WinForms 預設的 GDI redirection
surface 會擋住桌面；設 WS_EX_NOREDIRECTIONBITMAP 讓 GDI surface 完全不建立，
再以 DwmExtendFrameIntoClientArea(MARGINS(-1,-1,-1,-1)) 讓整個 client area
成為 per-pixel alpha 的「玻璃」，alpha=0 處即透出桌面。

v0.1.0 實測教訓（點擊完全穿透的根因）：
- 只設 WS_EX_LAYERED 而從未呼叫 SetLayeredWindowAttributes / UpdateLayeredWindow
  時，DWM 把整個視窗當成 alpha=0 的分層視窗 → 視覺上全透明、所有滑鼠點擊
  落到下方的應用程式（連氣泡按鈕都按不到）。
  修正：完全不用 WS_EX_LAYERED；透明交給 NOREDIRECTIONBITMAP + DWM 玻璃化
  （per-pixel alpha，視窗本身仍正常接收輸入）。
- WS_EX_NOACTIVATE 會讓視窗永遠無法取得鍵盤焦點（指令輸入框打不了字）。
  pywebview 的 focus=False 也會自動加此樣式，因此建窗一律 focus=True，
  這裡同時主動清除兩個樣式位元，確保先前版本殘留的設定被復原。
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
else:  # pragma: no cover - 開發期跨平台檢查用
    _user32 = None
    _dwmapi = None

# ── constants ────────────────────────────────────────────────
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOREDIRECTIONBITMAP = 0x00200000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

HWND_TOPMOST = -1

SM_CXSCREEN = 0
SM_CYSCREEN = 1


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
    """從 pywebview 視窗取得原生 HWND（WinForms backend）。"""
    try:
        return int(window.native.Handle.ToInt32())
    except Exception:
        try:
            return int(window.native.Handle)
        except Exception:
            log.exception("failed to obtain native window handle")
            return 0


def apply_pet_transparency(hwnd: int) -> None:
    """透明 + 置頂 + 不顯示在工作列（可點擊、可取得鍵盤焦點）。"""
    if not IS_WINDOWS or not hwnd:
        return
    try:
        ex = _user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        # 清除 v0.1.0 造成點擊穿透 / 無法打字的兩個樣式（冪等，重複呼叫安全）
        ex &= ~(WS_EX_LAYERED | WS_EX_NOACTIVATE)
        ex |= WS_EX_NOREDIRECTIONBITMAP | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        _user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, ex)
        _user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_TOPMOST),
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


def clamp_peek(x: int, y: int, w: int, h: int) -> tuple[int, int]:
    """允許左右貼邊時半身出界（貼邊半隱藏），上下不出界。"""
    sw, sh = screen_size()
    half = w // 2
    x = max(-half, min(x, sw - w + half))
    y = max(0, min(y, sh - h))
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


def is_fullscreen_active(self_hwnd: int) -> bool:
    """偵測前景視窗是否為全螢幕應用（遊戲/影片）→ 桌寵自動隱藏。"""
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
