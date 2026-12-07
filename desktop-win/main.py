"""幻影 PhantomShade — Windows 桌面端主程式

啟動流程：
1. 單實例防雙開（Named Mutex，幻訊 v4.9.0 同款）
2. 載入組態（記憶座標 / 語音 / WebSocket / mDNS / 更新通道 / 勿擾 / token）
3. 啟動本地 HTTP 狀態伺服器 127.0.0.1:47825（/state /say /approval /health）
4. 建立 pywebview 透明無邊框置頂視窗（focus=True：指令輸入框需要鍵盤焦點）
5. 視窗顯示後（shown 事件）才：套用 Win32 透明樣式、啟動語音喚醒與
   模型下載詢問、顯示防火牆提示、背景檢查更新
6. 啟動跨端 WebSocket 服務端（0.0.0.0:47826）與 mDNS 廣播 _phantomshade._tcp.
7. 系統托盤圖示（pystray，選配：不可用時自動降級，隱藏功能停用）
8. 全螢幕偵測（前景全螢幕 → 桌寵自動隱藏）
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
from phantomshade.config import load_config, save_config
from phantomshade.mdns import MdnsBroadcaster
from phantomshade.state_server import StateServer
from phantomshade.updater import check_update
from phantomshade.version import APP_VERSION
from phantomshade.voice_wake import VoiceController
from phantomshade.win32_utils import (
    acquire_single_instance,
    apply_pet_transparency,
    hwnd_of,
    is_autostart_enabled,
    is_fullscreen_active,
    set_autostart,
)
from phantomshade.ws_server import WsServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
log = logging.getLogger("phantomshade")

WINDOW_W = 260
WINDOW_H = 340
FULLSCREEN_POLL_S = 2.0
MODEL_PROMPT_DELAY_S = 2.0
MODEL_PROMPT_TIMEOUT_S = 180.0
UPDATE_CHECK_DELAY_S = 4.0


def resource_dir() -> Path:
    """PyInstaller frozen 時資源在 sys._MEIPASS。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "."))
    return Path(__file__).resolve().parent


def _make_tray_icon_image():
    """以 Pillow 畫一顆幽靈圖示（免外部圖檔）。"""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 頭部圓 + 身體 + 波浪底 + 眼睛
    d.ellipse((10, 8, 54, 52), fill=(167, 139, 250, 255))
    d.rectangle((10, 30, 54, 52), fill=(167, 139, 250, 255))
    d.polygon([(10, 52), (18, 44), (26, 52), (34, 44), (42, 52), (50, 44), (54, 52), (54, 58), (10, 58)], fill=(167, 139, 250, 255))
    d.ellipse((22, 24, 28, 30), fill=(15, 23, 42, 255))
    d.ellipse((36, 24, 42, 30), fill=(15, 23, 42, 255))
    return img


def _start_tray(api, server, cfg) -> object | None:
    """啟動系統托盤（幻訊桌面端同款制度）；失敗回 None 自動降級。"""
    if not cfg.get("tray", True):
        return None
    try:
        import pystray

        def toggle_dnd(icon, item):
            cfg["dnd"] = not bool(cfg.get("dnd"))
            save_config(cfg)
            server.push_bubble(
                "🔕 勿擾開啟：氣泡只進歷史" if cfg["dnd"] else "🔔 勿擾關閉：恢復氣泡",
                "info", 5000,
            )

        def show(icon, item):
            api.window.show()
            hwnd = hwnd_of(api.window)
            if hwnd:
                apply_pet_transparency(hwnd)

        def hide(icon, item):
            api.window.hide()

        def check_upd(icon, item):
            api.check_update()

        def about(icon, item):
            server.push_bubble(f"👻 幻影 PhantomShade v{APP_VERSION}（托盤選單可開設定/檢查更新）", "info", 8000)

        def quit_(icon, item):
            api.window.destroy()

        menu = pystray.Menu(
            pystray.MenuItem("顯示幻影", show, default=True),
            pystray.MenuItem("隱藏幻影", hide),
            pystray.MenuItem("勿擾模式", toggle_dnd, checked=lambda item: bool(cfg.get("dnd"))),
            pystray.MenuItem("檢查更新", check_upd),
            pystray.MenuItem("關於", about),
            pystray.MenuItem("離開", quit_),
        )
        icon = pystray.Icon("PhantomShade", _make_tray_icon_image(), "幻影 PhantomShade", menu)
        icon.run_daemon()
        api.has_tray = True
        log.info("tray icon started")
        return icon
    except Exception:
        log.exception("tray unavailable (pystray/Pillow 未安裝？)；隱藏功能停用")
        return None


def main() -> None:
    # ── 單實例防雙開 ─────────────────────────────────────────
    if not acquire_single_instance():
        log.warning("PhantomShade 已在執行中（單實例檢查），本程式結束")
        print("幻影 PhantomShade 已經在執行了（請看系統匣或桌面上的幽靈）")
        return

    log.info("幻影 PhantomShade v%s 啟動中…", APP_VERSION)
    cfg = load_config()
    server = StateServer(token=cfg.get("token", ""), cfg=cfg)

    # ── 開機自啟同步（exe 搬位置/重灌後自動補寫機碼）──────────
    if cfg.get("autostart") and sys.platform == "win32" and not is_autostart_enabled():
        set_autostart(
            True,
            frozen=bool(getattr(sys, "frozen", False)),
            exe_path=sys.executable,
            script_path=str(Path(__file__).resolve()),
        )

    # ── 指令管線（狀態機：idle → listening → processing）─────
    router = CommandHandler(server, cfg=cfg)

    # ── 語音喚醒（模型未下載時不閃退，見 on_shown 的提示）─────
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
        focus=True,  # v0.1.0 教訓：focus=False → WS_EX_NOACTIVATE → 無法打字
    )
    api.attach(window)
    server.attach(window)

    server.start()

    # ── 跨端 WebSocket 服務端 + mDNS 廣播（須在 on_shown 前就緒）─
    ws: WsServer | None = None
    mdns: MdnsBroadcaster | None = None
    if cfg.get("ws", {}).get("enabled", True):
        ws = WsServer(
            cfg,
            on_command=lambda text, source: router.handle(text, source),
            on_pet_state=lambda state, reason: router.set_state(state, reason),
            on_approval_response=lambda rid, decision: server.approvals.resolve(rid, decision),
        )
        ws.on_bubble = lambda text, level: server.push_bubble(text, level, 8000)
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

    # ── 視窗就緒後才做的事（evaluate_js 需等前端載入完成）─────
    def start_voice_and_prompt() -> None:
        time.sleep(MODEL_PROMPT_DELAY_S)
        ok, reason, msg = voice.start()
        if ok:
            return
        if reason == "model":
            log.info("wake model missing; prompting for one-click download")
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
        elif reason not in ("disabled", "running"):
            log.warning("voice wake not started: %s", msg)
            server.push_bubble(f"⚠ 語音喚醒未啟動：{msg}", "warn", 10000)

    def firewall_hint() -> None:
        """WS 服務端首次對外監聽，提示使用者允許防火牆（僅一次）。"""
        time.sleep(MODEL_PROMPT_DELAY_S + 1.0)
        server.push_bubble(
            "📡 跨端連線已開放（埠 47826）。首次配對手機時，"
            "若 Windows 防火牆彈窗，請點「允許存取」，否則手機會連不上。",
            "info",
            15000,
        )

    def auto_update_check() -> None:
        """啟動後背景檢查更新（幻訊制度：失敗靜默、僅新版本才通知）。"""
        time.sleep(UPDATE_CHECK_DELAY_S)
        if not cfg.get("update", {}).get("autoCheck", True):
            return
        channel = cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if result and result.get("isNewer"):
            server.push_bubble(
                f"🎉 有新版本 {result['latest']} 可用！單擊桌寵 →「關於」可看更新內容",
                "success",
                15000,
            )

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
        threading.Thread(target=start_voice_and_prompt, daemon=True, name="phantom-voice-start").start()
        if ws:
            threading.Thread(target=firewall_hint, daemon=True, name="phantom-fw-hint").start()
        threading.Thread(target=auto_update_check, daemon=True, name="phantom-update-check").start()

    window.events.shown += on_shown

    # ── 系統托盤（pystray 選配）───────────────────────────────
    tray_icon = _start_tray(api, server, cfg)

    log.info("幻影 PhantomShade 啟動")
    try:
        webview.start()  # 阻塞至視窗關閉
    finally:
        voice.stop()
        if tray_icon:
            try:
                tray_icon.stop()
            except Exception:
                pass
        if mdns:
            mdns.stop()
        if ws:
            ws.stop()
        server.stop()
        log.info("幻影 PhantomShade 結束")


if __name__ == "__main__":
    main()
