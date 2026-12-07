"""指令管線：桌寵狀態機（待機 idle → 聆聽中 listening → 處理中 processing）
與骨架意圖匹配。

指令來源：
- 語音喚醒詞命中（VoiceController.on_keyword）→ notify_listening()
- 桌寵雙擊輸入框（PetApi.send_command）→ handle(text, "manual")
- Android 端跨端轉發（WsServer voice.command）→ handle(text, source)

骨架階段採正則意圖匹配（開記事本/計算機/瀏覽器、晚安全端休眠、下載模型、
關於、檢查更新、打開下載頁），其餘指令回聲確認；ASR 為後續里程碑。
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
import time
import webbrowser
from typing import Callable

from .updater import check_update
from .version import APP_VERSION, RELEASES_URL, REPO_URL

log = logging.getLogger(__name__)

LISTEN_TIMEOUT_S = 15.0


class CommandHandler:
    def __init__(
        self,
        server,
        ws=None,
        on_download_model: Callable[[str], object] | None = None,
        cfg: dict | None = None,
    ) -> None:
        self.server = server  # StateServer：push_state / push_bubble
        self.ws = ws  # WsServer（可後設；廣播 bubble.notify / pet.state）
        self.on_download_model = on_download_model
        self.cfg = cfg or {}  # 讀 update.channel / ws.port（關於卡片用）
        self._listening = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    # ── 狀態機 ───────────────────────────────────────────────
    def set_state(self, state: str, message: str = "") -> None:
        """切換桌寵狀態（idle/listening/processing/...）並同步到前端與跨端。"""
        try:
            self.server.push_state(
                {"state": state, "message": message, "ts": int(time.time() * 1000)}
            )
        except Exception:
            log.exception("set_state failed")

    def notify_listening(self, keyword: str = "") -> None:
        """喚醒詞命中 → 聆聽中；LISTEN_TIMEOUT_S 內沒有指令則回到待機。"""
        with self._lock:
            self._listening = True
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(LISTEN_TIMEOUT_S, self._back_to_idle)
            self._timer.daemon = True
            self._timer.start()
        self.set_state("listening", f"聽到喚醒詞「{keyword}」，請說指令…" if keyword else "聆聽中…")

    def _back_to_idle(self) -> None:
        with self._lock:
            if not self._listening:
                return
            self._listening = False
        self.set_state("idle", "")

    # ── 指令入口 ─────────────────────────────────────────────
    def handle(self, text: str, source: str = "manual") -> str:
        text = (text or "").strip()
        if not text:
            return ""
        with self._lock:
            self._listening = False
            if self._timer:
                self._timer.cancel()
        self.set_state("processing", f"執行中：{text}")
        reply = self._dispatch(text)
        if reply:
            try:
                self.server.push_bubble(reply, "info", 7000)
                if self.ws:
                    self.ws.broadcast(
                        "bubble.notify",
                        {"text": reply, "level": "info", "ttlMs": 7000},
                    )
            except Exception:
                log.exception("reply bubble failed")
        self.set_state("idle", "")
        log.info("command handled (source=%s): %s → %s", source, text, reply)
        return reply

    # ── 骨架意圖匹配 ─────────────────────────────────────────
    def _dispatch(self, text: str) -> str:
        low = text.lower()

        # 關於（版本 / 倉庫 / 更新通道 / 服務埠）
        if re.search(r"關於|关于|版本資訊|版本信息|^關於|about", low):
            channel = self.cfg.get("update", {}).get("channel", "stable")
            ws_port = self.cfg.get("ws", {}).get("port", 47826)
            return (
                f"👻 幻影 PhantomShade v{APP_VERSION}\n"
                f"倉庫：{REPO_URL}\n"
                f"更新通道：{channel} · 跨端 WS 埠：{ws_port}"
            )

        # 檢查更新（背景執行，避免阻塞 WS 事件迴圈；結果直接氣泡）
        if re.search(r"檢查更新|检查更新|檢查版本|有沒有更新|有没有更新|check.{0,8}update", low):
            threading.Thread(
                target=self._check_update_async, daemon=True, name="phantom-update-check"
            ).start()
            return "正在檢查更新… ⏳"

        # 打開下載頁（GitHub Releases）
        if re.search(r"下載頁|下载页|打開下載|打开下载|releases?|下載程式|下载程序", low):
            try:
                webbrowser.open(RELEASES_URL)
            except Exception:
                log.exception("open releases page failed")
            return f"已開啟下載頁 📦（{RELEASES_URL}）"

        # ── 跨端功能包（幻訊 v5.0.0 同款：找手機/快速筆記/開網址/剪貼簿）──
        if re.search(r"找手機|找手机|尋找手機|寻找手机|find.{0,6}phone|手機在哪|手机在哪", low):
            if self.ws and self.ws.client_count:
                self.ws.broadcast("findmyphone.ring", {"durationSec": 15})
                return "已讓手機響鈴 🔔（15 秒）"
            return "手機尚未連線：請先在 Android 端主控台連結桌面端"

        m = re.search(r"筆記\s*(.+)|笔记\s*(.+)|note\s+(.+)", low)
        if m:
            note = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            if not note:
                return "用法：筆記 <內容>（例：筆記 買牛奶）"
            if self.ws and self.ws.client_count:
                self.ws.broadcast("note.push", {"text": note[:300]})
                return f"已把筆記傳到手機通知 📝：{note[:60]}"
            return "手機尚未連線：請先在 Android 端主控台連結桌面端"

        m = re.search(r"(?:手機|手机)?(?:開|打開|开|打开)(?:這個)?網址\s*(\S+)|url\s+(\S+)", low)
        if m:
            url = (m.group(1) or m.group(2) or "").strip()
            if not re.match(r"^https?://", url):
                url = "https://" + url
            if self.ws and self.ws.client_count:
                self.ws.broadcast("url.open", {"url": url[:500]})
                return f"已請手機開啟網址 📱：{url[:80]}"
            return "手機尚未連線：請先在 Android 端主控台連結桌面端"

        if re.search(r"剪貼簿|剪贴板|clipboard|複製到手機|复制到手机|同步剪貼簿", low):
            if not self.cfg.get("clipboardSync"):
                return "剪貼簿同步未開啟：請到「設定」開啟剪貼簿同步"
            if sys.platform == "win32":
                from .win32_utils import get_clipboard_text

                text = get_clipboard_text()
                if not text:
                    return "剪貼簿是空的"
                if self.ws and self.ws.client_count:
                    self.ws.broadcast("clipboard.sync", {"text": text[:2000]})
                    return f"已把剪貼簿內容傳到手機 📋（{len(text)} 字）"
                return "手機尚未連線：請先在 Android 端主控台連結桌面端"
            return "此指令僅支援 Windows"

        # 勿擾模式（幻訊一鍵勿擾）
        if re.search(r"勿擾|勿扰|安靜|安静|quiet", low):
            return self._toggle_dnd()

        # 說明 / 教學（外行人友善：完整操作指南）
        if re.search(r"說明|说明|教學|教学|幫助|帮助|help|怎麼用|怎么用|指令", low):
            return (
                "👻 幻影操作指南：\n"
                "· 單擊我 → 快捷選單（設定/關於/歷史/勿擾）\n"
                "· 雙擊我 → 輸入指令（開記事本/小算盤/瀏覽器、晚安、找手機、筆記 <內容>、檢查更新）\n"
                "· 拖我 → 移動位置（自動記憶）\n"
                "· 說喚醒詞 → 語音下指令\n"
                "· 系統匣圖示 → 隱藏/顯示/離開"
            )

        if re.search(r"下載(喚醒)?模型|download.{0,12}model", low):
            if self.on_download_model:
                self.on_download_model("zh-en")
                return "開始下載喚醒模型 ⏳（zh-en 中英雙語，約 38 MB）"
            return "模型下載功能未啟用"

        if re.search(r"晚安|休息一下|睡覺", text):
            if self.ws:
                self.ws.broadcast(
                    "pet.state", {"state": "sleep", "reason": "voice", "origin": "desktop"}
                )
            return "晚安～幻影先休息了 👻（說喚醒詞可再叫醒我）"

        if re.search(r"記事本|notepad", low):
            if sys.platform == "win32":
                try:
                    os.startfile("notepad")  # noqa: S606
                except Exception:
                    log.exception("start notepad failed")
                return "已開啟記事本 📝"
            return "此指令僅支援 Windows"

        if re.search(r"計算機|計算器|小算盤|calculator", low):
            if sys.platform == "win32":
                try:
                    os.startfile("calc")  # noqa: S606
                except Exception:
                    log.exception("start calc failed")
                return "已開啟小算盤 🧮"
            return "此指令僅支援 Windows"

        if re.search(r"瀏覽器|浏览器|browser|上網|上网", low):
            try:
                webbrowser.open("https://www.google.com")
            except Exception:
                log.exception("open browser failed")
            return "已開啟瀏覽器 🌐"

        # TODO: 喚醒後 ASR 離線轉文字（sherpa-onnx zipformer）→ 更完整意圖匹配
        return f"已收到指令：{text}（ASR 意圖匹配開發中）"

    def _toggle_dnd(self) -> str:
        """切換勿擾模式並持久化（幻訊一鍵勿擾）。"""
        from .config import save_config

        self.cfg["dnd"] = not bool(self.cfg.get("dnd"))
        try:
            save_config(self.cfg)
        except Exception:
            log.exception("save dnd failed")
        on = self.cfg["dnd"]
        return "🔕 勿擾模式已開啟：氣泡只進歷史記錄、不再彈出" if on else "🔔 勿擾模式已關閉：恢復氣泡通知"

    def _check_update_async(self) -> None:
        """背景檢查更新（stable→releases/latest；beta→含 prerelease 取最高版）。"""
        channel = self.cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if result is None:
            self.server.push_bubble("⚠ 檢查更新失敗（離線或 GitHub 限流），稍後再試", "warn", 8000)
        elif result["isNewer"]:
            self.server.push_bubble(
                f"🎉 發現新版本 {result['latest']}！\n{result['url']}", "success", 15000
            )
            if self.ws:
                self.ws.broadcast(
                    "bubble.notify",
                    {"text": f"🎉 桌面端有新版本 {result['latest']}", "level": "success"},
                )
        else:
            self.server.push_bubble(f"✅ 已是最新版本（v{APP_VERSION}）", "success", 6000)
