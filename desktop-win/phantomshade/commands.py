"""Command pipeline: pet state machine (idle -> listening -> processing)
plus skeleton intent matching.

Command sources:
- Voice wake keyword hit (VoiceController.on_keyword) -> notify_listening()
- Pet double-click input box (PetApi.send_command) -> handle(text, "manual")
- Android cross-device forwarding (WsServer voice.command) -> handle(text, source)

Skeleton stage uses regex intent matching (open notepad/calculator/browser,
good-night sleep, download model, about, check update, open downloads page);
everything else echoes back. ASR is a later milestone.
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
        self.server = server  # StateServer: push_state / push_bubble
        self.ws = ws  # WsServer (set later; broadcasts bubble.notify / pet.state)
        self.on_download_model = on_download_model
        self.cfg = cfg or {}  # reads update.channel / ws.port (About card)
        self._listening = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    # ── state machine ───────────────────────────────────────
    def set_state(self, state: str, message: str = "") -> None:
        """Switch pet state (idle/listening/processing/...) and sync to frontend + cross-device."""
        try:
            self.server.push_state(
                {"state": state, "message": message, "ts": int(time.time() * 1000)}
            )
        except Exception:
            log.exception("set_state failed")

    def notify_listening(self, keyword: str = "") -> None:
        """Wake word hit -> listening; falls back to idle after LISTEN_TIMEOUT_S."""
        with self._lock:
            self._listening = True
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(LISTEN_TIMEOUT_S, self._back_to_idle)
            self._timer.daemon = True
            self._timer.start()
        self.set_state("listening", f'Heard "{keyword}", say a command...' if keyword else "Listening...")

    def _back_to_idle(self) -> None:
        with self._lock:
            if not self._listening:
                return
            self._listening = False
        self.set_state("idle", "")

    # ── command entry ───────────────────────────────────────
    def handle(self, text: str, source: str = "manual") -> str:
        text = (text or "").strip()
        if not text:
            return ""
        with self._lock:
            self._listening = False
            if self._timer:
                self._timer.cancel()
        self.set_state("processing", f"Running: {text}")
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
        log.info("command handled (source=%s): %s -> %s", source, text, reply)
        return reply

    # ── skeleton intent matching ─────────────────────────────
    def _dispatch(self, text: str) -> str:
        low = text.lower()

        # About (version / repo / update channel / service port)
        if re.search(r"关于|關於|版本資訊|版本信息|about|version info", low):
            channel = self.cfg.get("update", {}).get("channel", "stable")
            ws_port = self.cfg.get("ws", {}).get("port", 47826)
            return (
                f"👻 PhantomShade v{APP_VERSION}\n"
                f"Repo: {REPO_URL}\n"
                f"Update channel: {channel} · Cross-device WS port: {ws_port}"
            )

        # Check for updates (runs in background; result arrives as a bubble)
        if re.search(r"检查更新|檢查更新|檢查版本|检查版本|有沒有更新|有没有更新|check.{0,8}update|updates?", low):
            threading.Thread(
                target=self._check_update_async, daemon=True, name="phantom-update-check"
            ).start()
            return "Checking for updates... ⏳"

        # Open the downloads page (GitHub Releases)
        if re.search(r"下載頁|下载页|打開下載|打开下载|releases?|下載程式|下载程序|download page", low):
            try:
                webbrowser.open(RELEASES_URL)
            except Exception:
                log.exception("open releases page failed")
            return f"Opened the downloads page 📦 ({RELEASES_URL})"

        # ── cross-device feature pack (PhantomCheck v5.0.0): find phone / note / URL / clipboard ──
        if re.search(r"找手機|找手机|尋找手機|寻找手机|find.{0,6}phone|手機在哪|手机在哪|where.{0,8}phone|ring my phone", low):
            if self.ws and self.ws.client_count:
                self.ws.broadcast("findmyphone.ring", {"durationSec": 15})
                return "Ringing your phone 🔔 (15s)"
            return "No phone connected: link the desktop from the Android console first"

        m = re.search(r"筆記\s*(.+)|笔记\s*(.+)|note\s+(.+)|remind me to\s+(.+)", low)
        if m:
            note = (m.group(1) or m.group(2) or m.group(3) or m.group(4) or "").strip()
            if not note:
                return "Usage: note <content> (e.g. note buy milk)"
            if self.ws and self.ws.client_count:
                self.ws.broadcast("note.push", {"text": note[:300]})
                return f"Note sent to your phone 📝: {note[:60]}"
            return "No phone connected: link the desktop from the Android console first"

        m = re.search(r"(?:手機|手机)?(?:開|打開|开|打开)(?:這個)?網址\s*(\S+)|(?:手機|手机)?(?:開|打開|开|打开)网址\s*(\S+)|url\s+(\S+)|open (?:the )?url\s+(\S+)", low)
        if m:
            url = next(g for g in m.groups() if g) if any(m.groups()) else ""
            url = (url or "").strip()
            if not re.match(r"^https?://", url):
                url = "https://" + url
            if self.ws and self.ws.client_count:
                self.ws.broadcast("url.open", {"url": url[:500]})
                return f"Asked your phone to open 📱: {url[:80]}"
            return "No phone connected: link the desktop from the Android console first"

        if re.search(r"剪貼簿|剪贴板|clipboard|複製到手機|复制到手机|同步剪貼簿|copy to (?:my )?phone|sync clipboard", low):
            if not self.cfg.get("clipboardSync"):
                return "Clipboard sync is off: enable it in Settings"
            if sys.platform == "win32":
                from .win32_utils import get_clipboard_text

                clip = get_clipboard_text()
                if not clip:
                    return "The clipboard is empty"
                if self.ws and self.ws.client_count:
                    self.ws.broadcast("clipboard.sync", {"text": clip[:2000]})
                    return f"Clipboard sent to your phone 📋 ({len(clip)} chars)"
                return "No phone connected: link the desktop from the Android console first"
            return "This command is Windows-only"

        # Do Not Disturb (one-tap DND)
        if re.search(r"勿擾|勿扰|安靜|安静|quiet|do not disturb|dnd", low):
            return self._toggle_dnd()

        # Help / tutorial (beginner-friendly: full operation guide)
        if re.search(r"說明|说明|教學|教学|幫助|帮助|help|怎麼用|怎么用|指令|how to use|commands?", low):
            return (
                "👻 PhantomShade guide:\n"
                "· Single-click me -> quick menu (Settings / About / History / DND / Console)\n"
                "· Double-click me -> type a command (notepad / calculator / browser, good night, find phone, note <text>, check update)\n"
                "· Drag me -> move (position is remembered)\n"
                "· Say the wake word -> voice command\n"
                "· Tray icon -> hide / show / quit"
            )

        if re.search(r"下載(喚醒)?模型|下载(唤醒)?模型|download.{0,12}model", low):
            if self.on_download_model:
                self.on_download_model("zh-en")
                return "Downloading the wake model ⏳ (zh-en bilingual, ~38 MB)"
            return "Model download is not available"

        if re.search(r"晚安|休息一下|睡覺|good night|sleep|bedtime", text.lower()):
            if self.ws:
                self.ws.broadcast(
                    "pet.state", {"state": "sleep", "reason": "voice", "origin": "desktop"}
                )
            return "Good night~ resting now 👻 (say the wake word to bring me back)"

        if re.search(r"記事本|记事本|notepad", low):
            if sys.platform == "win32":
                try:
                    os.startfile("notepad")  # noqa: S606
                except Exception:
                    log.exception("start notepad failed")
                return "Opened Notepad 📝"
            return "This command is Windows-only"

        if re.search(r"計算機|計算器|小算盤|计算器|calculator|calc", low):
            if sys.platform == "win32":
                try:
                    os.startfile("calc")  # noqa: S606
                except Exception:
                    log.exception("start calc failed")
                return "Opened Calculator 🧮"
            return "This command is Windows-only"

        if re.search(r"瀏覽器|浏览器|browser|上網|上网|open browser", low):
            try:
                webbrowser.open("https://www.google.com")
            except Exception:
                log.exception("open browser failed")
            return "Opened the browser 🌐"

        # TODO: offline ASR after wake (sherpa-onnx zipformer) -> richer intent matching
        return f'Received: {text} (ASR intent matching is in development)'

    def _toggle_dnd(self) -> str:
        """Toggle Do Not Disturb and persist it."""
        from .config import save_config

        self.cfg["dnd"] = not bool(self.cfg.get("dnd"))
        try:
            save_config(self.cfg)
        except Exception:
            log.exception("save dnd failed")
        on = self.cfg["dnd"]
        return "🔕 DND on: bubbles go to history only" if on else "🔔 DND off: bubbles restored"

    def _check_update_async(self) -> None:
        """Background update check (stable -> releases/latest; beta -> highest incl. prereleases)."""
        channel = self.cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if result is None:
            self.server.push_bubble("⚠ Update check failed (offline or GitHub rate limit), try later", "warn", 8000)
        elif result["isNewer"]:
            self.server.push_bubble(
                f"🎉 New version {result['latest']} available!\n{result['url']}", "success", 15000
            )
            if self.ws:
                self.ws.broadcast(
                    "bubble.notify",
                    {"text": f"🎉 Desktop update available: {result['latest']}", "level": "success"},
                )
        else:
            self.server.push_bubble(f"✅ Up to date (v{APP_VERSION})", "success", 6000)
