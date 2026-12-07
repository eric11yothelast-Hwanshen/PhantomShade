"""幻影 PhantomShade — Windows 桌面端主程式

啟動流程：
1. 載入組態（記憶座標 / 語音設定 / token）
2. 啟動本地 HTTP 狀態伺服器 127.0.0.1:47825（/state /say /approval /health）
3. 建立 pywebview 透明無邊框置頂視窗（原生 HTML/CSS/JS 桌寵前端）
4. 視窗顯示後套用 Win32 透明樣式（WS_EX_NOREDIRECTIONBITMAP + DWM 玻璃化）
5. 啟動全螢幕偵測（前景全螢幕 → 桌寵自動隱藏）
6. （可選）啟動 sherpa-onnx 語音喚醒背景執行緒
"""
from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path

import webview

from phantomshade.api import PetApi
from phantomshade.config import load_config
from phantomshade.state_server import StateServer
from phantomshade.voice_wake import VoiceWakeThread
from phantomshade.win32_utils import apply_pet_transparency, hwnd_of, is_fullscreen_active

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("phantomshade")

WINDOW_W = 260
WINDOW_H = 340
FULLSCREEN_POLL_S = 2.0


def resource_dir() -> Path:
    """PyInstaller frozen 時資源在 sys._MEIPASS。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def main() -> None:
    cfg = load_config()
    server = StateServer(token=cfg.get("token", ""))
    api = PetApi(server, cfg)

    ui_path = resource_dir() / "ui" / "pet.html"
    window = webview.create_window(
        "幻影 PhantomShade",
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
        focus=False,
    )
    api.attach(window)
    server.attach(window)

    server.start()

    # ── 視窗顯示後：套用透明樣式 + 全螢幕偵測 ──────────────────
    def on_shown() -> None:
        hwnd = hwnd_of(window)
        apply_pet_transparency(hwnd)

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

    window.events.shown += on_shown

    # ── 語音喚醒（可選）──────────────────────────────────────
    voice = VoiceWakeThread(
        cfg,
        on_keyword=lambda kw: server.push_bubble(f"🎙 聽到「{kw}」，請說指令…", "success", 6000),
        on_error=lambda msg: server.push_bubble(msg, "warn", 6000),
    )
    voice.start_wake()

    log.info("幻影 PhantomShade 啟動")
    try:
        webview.start()  # 阻塞至視窗關閉
    finally:
        voice.stop()
        server.stop()
        log.info("幻影 PhantomShade 結束")


if __name__ == "__main__":
    main()
