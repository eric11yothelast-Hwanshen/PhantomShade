"""Win32 工具：透明置頂無邊框視窗、拖拽與貼邊半隱藏、全螢幕偵測、
剪貼簿、單實例防雙開、開機自啟（HKCU Run）。

純 ctypes 實作，不依賴 pywin32。
透明機制參考 laijliang/desktop-pet-agent 的 _win32_transparency.py：
WebView2 以 DirectComposition 渲染，但 WinForms 預設的 GDI redirection
surface 會擋住桌面；設 WS_EX_NOREDIRECTIONBITMAP 讓 GDI surface 完全不建立，
再以 DwmExtendFrameIntoClientArea(MARGINS(-1,-1,-1,-1)) 讓整個 client area
成為 per-pixel alpha 的「玻璃」，alpha=0 處即透出桌面。

v0.1.0 實測教訓（點擊完全穿透的根因）：
- 只設 WS_EX_LAYERED 而未呼叫 SetLayeredWindowAttributes / UpdateLayeredWindow
  時，DWM 把整個視窗當成 alpha=0 的分層視窗 → 視覺上全透明、所有滑鼠點擊
  落到下方的應用程式（連氣泡按鈕都按不到）。
  修正：完全不用 WS_EX_LAYERED；透明交給 NOREDIRECTIONBITMAP + DWM 玻璃化
  （per-pixel alpha，視窗本身仍正常接收輸入）。
- WS_EX_NOACTIVATE 會讓視窗永遠無法取得鍵盤焦點（指令輸入框打不了字）。
  pywebview 的 focus=False 也會自動加此樣式，因此建窗一律 focus=True。
- v0.2.0 防禦加碼：WS_EX_TRANSPARENT（0x20，hit-testing 透明）是另一個
  會讓點擊落到下方視窗的位元，與 LAYERED 不同；三個位元全部主動清除
  （冪等，重複呼叫安全），確保任何來源殘留的點擊穿透樣式都被復原。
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
else:  # pragma: no cover - 開發期跨平台檢查用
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
WS_EX_TRANSPARENT = 0x00000020  # hit-testing 透明：點擊落到下方視窗

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

HWND_TOPMOST = -1

SM_CXSCREEN = 0
SM_CYSCREEN = 1

ERROR_ALREADY_EXISTS = 183

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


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
        # 清除所有會造成點擊穿透 / 無法打字的樣式（冪等，重複呼叫安全）
        ex &= ~(WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT)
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


def center_position(w: int, h: int) -> tuple[int, int]:
    """畫面中央偏右下（避免正中間擋視線）。"""
    sw, sh = screen_size()
    return sw * 2 // 3 - w // 2, sh * 2 // 3 - h // 2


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


# ── 單實例防雙開（幻訊 v4.9.0 同款制度）──────────────────────
_single_instance_mutex = None


def acquire_single_instance(name: str = "PhantomShade_SingleInstance") -> bool:
    """以 Named Mutex 防雙開；已有實例在跑時回 False（呼叫端退出）。"""
    global _single_instance_mutex
    if not IS_WINDOWS:
        return True
    try:
        _kernel32.CreateMutexW(None, False, name)
        if _kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return False
        _single_instance_mutex = name  # 持有參考避免 GC
        return True
    except Exception:
        log.exception("single instance check failed; allowing start")
        return True


# ── 開機自啟（幻訊 v5.1.0 HKCU Run 同款制度）─────────────────
def set_autostart(enable: bool, frozen: bool, exe_path: str, script_path: str = "") -> bool:
    """寫入/移除 HKCU\\...\\Run 的 PhantomShade 機碼。"""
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


# ── 剪貼簿（跨端剪貼簿同步用）────────────────────────────────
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
            # 成功 SetClipboardData 後 handle 歸系統所有，不可 GlobalFree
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
