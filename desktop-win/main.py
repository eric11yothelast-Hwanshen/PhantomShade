"""幻影 PhantomShade — Windows 桌面端主程式

啟動流程：
1. 載入組態（記憶座標 / 語音 / WebSocket / mDNS / token）
2. 啟動本地 HTTP 狀態伺服器 127.0.0.1:47825（/state /say /approval /health）
3. 建立 pywebview 透明無邊框置頂視窗（原生 HTML/CSS/JS 桌寵前端）
4. 視窗顯示後套用 Win32 透明樣式（WS_EX_NOREDIRECTIONBITMAP + DWM 玻璃化）
5. 啟動跨端 WebSocket 服務端（0.0.0.0:47826）與 mDNS 廣播 _phantomshade._tcp.
6. 啟動離線語音喚醒（sherpa-onnx KWS）；模型未下載時氣泡提示一鍵下載
7. 啟動全螢幕偵測（前景全螢幕 → 桌寵自動隱藏）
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
from phantomshade.config import load_config
from phantomshade.mdns import MdnsBroadcaster
from phantomshade.state_server import StateServer
from phantomshade.voice_wake import VoiceController
from phantomshade.win32_utils import apply_pet_transparency, hwnd_of, is_fullscreen_active
from phantomshade.ws_server import WsServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("phantomshade")

WINDOW_W = 260
WINDOW_H = 340
FULLSCREEN_POLL_S = 2.0
MODEL_PROMPT_DELAY_S = 2.0
MODEL_PROMPT_TIMEOUT_S = 180.0


def resource_dir() -> Path:
    """PyInstaller frozen 時資源在 sys._MEIPASS。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def main() -> None:
    cfg = load_config()
    server = StateServer(token=cfg.get("token", ""))

    # ── 指令管線（狀態機：idle → listening → processing）─────
    router = CommandHandler(server)

    # ── 語音喚醒（模型未下載時不閃退，見下方 prompt）──────────
    def on_keyword(kw: str) -> None:
        router.notify_listening(kw)
        server.push_bubble(f"🎙 聽到「{kw}」，請說指令或雙擊輸入…", "success", 8000)

    def on_voice_error(msg: str) -> None:
        server.push_bubble(msg, "warn", 10000)

    voice = VoiceController(cfg, on_keyword=on_keyword, on_error=on_voice_error)

    api = PetApi(server, cfg, command_handler=router, voice=voice)
    router.on_download_model = api.download_models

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

    # ── 跨端 WebSocket 服務端 + mDNS 廣播 ──────────────────────
    ws: WsServer | None = None
    mdns: MdnsBroadcaster | None = None
    if cfg.get("ws", {}).get("enabled", True):
        ws = WsServer(
            cfg,
            on_command=lambda text, source: router.handle(text, source),
            on_pet_state=lambda state, reason: router.set_state(state, reason),
            on_approval_response=lambda rid, decision: server.approvals.resolve(rid, decision),
        )
        ws.start()
        router.ws = ws
        # HTTP /state、/say 事件 → 轉發所有已連線 Android 裝置
        server.on_message = ws.broadcast_message
        if cfg.get("mdns", {}).get("enabled", True):
            try:
                mdns = MdnsBroadcaster(ws.port)
                mdns.start()
            except Exception:
                log.exception("mDNS broadcast failed (zeroconf 未安裝？跨端需手動輸入 IP)")
                mdns = None

    # ── 語音喚醒；模型未下載 → 氣泡審批一鍵下載 ────────────────
    ok, reason, msg = voice.start()
    if not ok and reason == "model":
        log.info("wake model missing; prompting for one-click download")

        def prompt_download() -> None:
            time.sleep(MODEL_PROMPT_DELAY_S)  # 等視窗就緒
            request_id = uuid.uuid4().hex
            server.approvals.create(request_id)
            server.push_approval(
                {
                    "requestId": request_id,
                    "toolName": "download_models",
                    "summary": "離線語音喚醒模型尚未下載（zh-en 中英雙語，約 38 MB）。\n允許現在自動下載嗎？",
                }
            )
            decision = server.approvals.wait(request_id, MODEL_PROMPT_TIMEOUT_S)
            if decision == "allow":
                api.download_models("zh-en")
            else:
                server.push_bubble(
                    "已略過模型下載。之後可雙擊桌寵輸入「下載模型」，"
                    "或執行 python scripts/download_models.py",
                    "info",
                    12000,
                )

        threading.Thread(target=prompt_download, daemon=True, name="phantom-model-prompt").start()
    elif not ok and reason != "disabled":
        log.warning("voice wake not started: %s", msg)

    log.info("幻影 PhantomShade 啟動")
    try:
        webview.start()  # 阻塞至視窗關閉
    finally:
        voice.stop()
        if mdns:
            mdns.stop()
        if ws:
            ws.stop()
        server.stop()
        log.info("幻影 PhantomShade 結束")


if __name__ == "__main__":
    main()
