"""Command pipeline: pet state machine (idle -> listening -> processing)
plus skeleton intent matching.

Command sources:
- Voice wake keyword hit (VoiceController.on_keyword) -> notify_listening()
- Pet double-click input box (PetApi.send_command) -> handle(text, "manual")
- Android cross-device forwarding (WsServer voice.command) -> handle(text, source)

Matching is an ordered regex cascade. The order matters: the first match wins,
so a broad pattern must never sit above a specific one. Tests in
tests/test_logic.py pin the important pairs ("update now" vs "check update",
"unmute" vs "mute", "download page" vs "download model", ...).

Every user-visible reply is English; the historical Chinese phrases are part of
the public interface (policy: never delete a language pattern, only add).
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
from urllib.parse import quote_plus

from .updater import check_update
from .version import APP_VERSION, RELEASES_URL, REPO_URL

log = logging.getLogger(__name__)

LISTEN_TIMEOUT_S = 15.0

SEARCH_ENGINE_URLS: dict[str, str] = {
    "google": "https://www.google.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
}


def is_hour12(cfg: dict | None) -> bool:
    """Read C1 `time.hour12` setting cleanly from nested or dotted cfg (#105)."""
    if not isinstance(cfg, dict):
        return False
    t_cfg = cfg.get("time")
    if isinstance(t_cfg, dict) and "hour12" in t_cfg:
        return bool(t_cfg.get("hour12"))
    if "time.hour12" in cfg:
        return bool(cfg.get("time.hour12"))
    return False


def format_time_string(tm: time.struct_time | None = None, hour12: bool = False) -> str:
    """Format current local time respecting C1 `time.hour12` consistently across platforms (#105)."""
    t = tm or time.localtime()
    if hour12:
        h12 = t.tm_hour % 12 or 12
        suffix = "AM" if t.tm_hour < 12 else "PM"
        return f"{h12}:{t.tm_min:02d} {suffix}"
    return time.strftime("%H:%M", t)


def format_date_string(tm: time.struct_time | None = None, hour12: bool = False) -> str:
    """Format current local date consistently with the SPA format (#105)."""
    t = tm or time.localtime()
    _ = hour12
    return time.strftime("%Y-%m-%d (%a)", t)


def build_search_url(query: str, engine: str = "google") -> tuple[str, str, str]:
    """Build search URL for Google or DuckDuckGo; returns (url, normalized_engine, label)."""
    eng = str(engine or "google").strip().lower()
    if eng in ("ddg", "duckduckgo"):
        eng = "duckduckgo"
        label = "DuckDuckGo"
    else:
        eng = "google"
        label = "Google"
    tmpl = SEARCH_ENGINE_URLS[eng]
    return tmpl.format(q=quote_plus(str(query or "").strip())), eng, label


class CommandHandler:
    def __init__(
        self,
        server,
        ws=None,
        on_download_model: Callable[[str], object] | None = None,
        cfg: dict | None = None,
        macro_engine=None,
        tts_engine=None,
        app_catalog_fn: Callable[[], list[dict[str, str]]] | None = None,
        app_launcher_fn: Callable[[dict[str, str]], tuple[bool, str]] | None = None,
        on_phone_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.server = server  # StateServer: push_state / push_bubble
        self.ws = ws  # WsServer (set later; broadcasts bubble.notify / pet.state)
        self.on_download_model = on_download_model
        self.cfg = cfg or {}  # reads update.channel / ws.port / time.hour12 / search.engine
        # v0.5.0: window actions are injected by main.py so voice/manual commands
        # can do everything the menu can (open console, hide/show the pet).
        self.on_open_console: Callable[[], object] | None = None
        self.on_hide_pet: Callable[[], object] | None = None
        self.on_show_pet: Callable[[], object] | None = None
        # v0.7.0 (Shell 3): Macro Studio, Alias Table, Voice History, and offline TTS.
        self.macro_engine = macro_engine
        self.tts_engine = tts_engine
        # v0.8.0 (Shell 3): Injectable catalog/launcher for pure-logic app launching tests (#41).
        self.app_catalog_fn = app_catalog_fn
        self.app_launcher_fn = app_launcher_fn
        self.on_phone_event = on_phone_event
        self.record_history = True
        self._last_matched_id: str = ""
        self._listening = False
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def _get_macro_engine(self):
        if self.macro_engine is None:
            from .macro_engine import MacroEngine

            self.macro_engine = MacroEngine(server=self.server)
        return self.macro_engine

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
        raw_text = (text or "").strip()
        if not raw_text:
            return ""
        with self._lock:
            self._listening = False
            if self._timer:
                self._timer.cancel()

        # #37: Alias normalization before dispatch (multi-to-one, case & Trad/Simp tolerant)
        normalized = raw_text
        try:
            from .macro_engine import normalize_with_aliases

            aliases = self._get_macro_engine().store.get_aliases()
            normalized = normalize_with_aliases(raw_text, aliases)
        except Exception:
            log.debug("alias normalization skipped", exc_info=True)

        self.set_state("processing", f"Running: {normalized}")
        self._last_matched_id = ""
        reply = ""
        bubble_level = "info"
        errored = False
        try:
            reply = self._dispatch(normalized)
        except Exception as exc:  # noqa: BLE001
            # #86: never leave the pet stuck in 'processing' when an intent raises
            errored = True
            bubble_level = "error"
            reply = f"⚠ Command failed: {exc}"
            log.exception("command dispatch failed (source=%s): %s", source, normalized)
        finally:
            # Return to idle BEFORE pushing the reply bubble. The frontend hides the
            # bubble on an idle state push, so pushing the reply first made it flash
            # for a single frame and vanish (second review round finding).
            self.set_state("idle", "")

        if reply:
            try:
                # push_bubble already forwards to the phone via
                # StateServer.on_message -> ws.broadcast_message; the explicit
                # ws.broadcast("bubble.notify") here duplicated every reply.
                self.server.push_bubble(reply, bubble_level, self._reply_ttl_ms())
            except Exception:
                log.exception("reply bubble failed")

        # #34: Optional offline TTS feedback (respects DND and voice.json toggles)
        if reply and self.tts_engine is not None:
            try:
                from .tts_engine import EVENT_COMMAND_DONE, EVENT_ERROR

                self.tts_engine.speak(reply, EVENT_ERROR if errored else EVENT_COMMAND_DONE)
            except Exception:
                log.debug("tts speak failed", exc_info=True)

        # #37: Record to voice_history.jsonl (500-entry ring buffer)
        if self.record_history:
            try:
                matched = self._last_matched_id or ("error" if errored else "builtin")
                self._get_macro_engine().store.append_history(
                    source=source,
                    raw_text=raw_text,
                    normalized_text=normalized,
                    matched=matched,
                    result=reply,
                )
            except Exception:
                log.debug("voice history append failed", exc_info=True)

        log.info("command handled (source=%s): %s -> %s", source, normalized, reply)
        return reply

    def _reply_ttl_ms(self) -> int:
        """Reply bubble duration follows the Settings bubble-duration slider
        (bubble.ttlSec, 3-20 s). The setting used to have no effect at all."""
        try:
            sec = int(self.cfg.get("bubble", {}).get("ttlSec", 7))
        except (TypeError, ValueError):
            sec = 7
        return max(3, min(20, sec)) * 1000

    def _pairing_text(self) -> str:
        from .netinfo import lan_ip, pairing_text

        return pairing_text(lan_ip(), self.cfg.get("ws", {}).get("port", 47826))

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

        # Pairing info (v0.5.0): the IP the phone must type, without ipconfig
        if re.search(
            r"\bmy\s*ip\b|\bip\s*address\b|\blan\s*ip\b|我的\s*ip|本機\s*ip|區域(?:網路|网路)?\s*ip|"
            r"ip\s*地址|ip\s*位址|\bpair(?:ing)?\b|how do i connect|connect my phone|配對|配对",
            low,
        ):
            return f"📡 {self._pairing_text()}"

        # ── v0.5.0 window control by command (voice can reach the menu too) ──
        if re.search(r"開啟?主控|打开主控|open (?:the )?console|show (?:the )?console|主控台|控制台", low):
            if self.on_open_console:
                try:
                    self.on_open_console()
                except Exception:
                    log.exception("open console from command failed")
                return "🖥 Opening the console"
            return "The console is not available in this session"

        if re.search(r"隱藏|隐藏|hide (?:the )?(?:pet|ghost|me)|go away", low):
            if self.on_hide_pet:
                try:
                    self.on_hide_pet()
                except Exception:
                    log.exception("hide pet from command failed")
                return "🙈 Hidden (restore me from the tray or the console)"
            return "Hiding needs the system tray; use the console instead"

        if re.search(r"顯示|显示|show (?:the )?(?:pet|ghost)|come back", low):
            if self.on_show_pet:
                try:
                    self.on_show_pet()
                except Exception:
                    log.exception("show pet from command failed")
                return "👻 Here I am"
            return "Show is not available in this session"

        # ── v0.4.0 in-app self-update: "update now" downloads + installs ──
        if re.search(
            r"取消更新|停止更新|cancel (?:the )?update|abort (?:the )?update", low
        ):
            from . import self_update

            ok = self_update.cancel_update()
            return "🛑 Update download cancelled" if ok else "Nothing is downloading right now"

        if re.search(
            r"更新並安裝|安装更新|安裝更新|install update|update now|self.?update|自動更新|自动更新|download (?:and )?install|直接更新", low
        ):
            threading.Thread(
                target=self._self_update_async, daemon=True, name="phantom-self-update"
            ).start()
            return "Starting the in-app update ⏳ (downloading the new build...)"

        # ── v0.4.0 hardware intents: volume / media / lock / battery / time ──
        # NOTE: "unmute" contains "mute" - it must be matched first (v0.5.0 fix:
        # saying "unmute" used to toggle mute ON).
        if re.search(r"取消靜音|取消静音|取消音量|解除靜音|unmute|un-mute|sound on", low):
            if sys.platform == "win32":
                from .win32_utils import volume_step

                volume_step("mute", 1)
                return "🔊 Unmuted"
            return "This command is Windows-only"

        if re.search(r"靜音|静音|mute(?! ?point)|turn (?:the )?sound off", low):
            if sys.platform == "win32":
                from .win32_utils import volume_step

                volume_step("mute", 1)
                return "🔇 Muted"
            return "This command is Windows-only"

        if re.search(r"音量[大加高]|調[高大]|调[高大]|volume up|louder|increase (?:the )?volume|turn (?:it )?up", low):
            if sys.platform == "win32":
                from .win32_utils import volume_step

                volume_step("up", 3)
                return "🔊 Volume up"
            return "This command is Windows-only"

        if re.search(r"音量[小減低]|調[小低]|调[小低]|volume down|quieter|decrease (?:the )?volume|lower (?:the )?volume|turn (?:it )?down", low):
            if sys.platform == "win32":
                from .win32_utils import volume_step

                volume_step("down", 3)
                return "🔉 Volume down"
            return "This command is Windows-only"

        if re.search(r"下一[首個曲]|next (?:song|track|video)|skip(?! ?.*back)", low):
            if sys.platform == "win32":
                from .win32_utils import media_key

                media_key("next")
                return "⏭ Next track"
            return "This command is Windows-only"

        if re.search(r"上一[首個曲]|previous (?:song|track|video)|prev(?!iew)|last (?:song|track)", low):
            if sys.platform == "win32":
                from .win32_utils import media_key

                media_key("prev")
                return "⏮ Previous track"
            return "This command is Windows-only"

        if re.search(r"播放暫停|暫停播放|暂停播放|继续播放|play ?pause|pause (?:music|playback)?|resume playback", low):
            if sys.platform == "win32":
                from .win32_utils import media_key

                media_key("playpause")
                return "⏯ Play/Pause toggled"
            return "This command is Windows-only"

        if re.search(r"鎖屏|锁屏|鎖定螢幕|锁定屏幕|lock (?:the )?(?:screen|pc|computer|windows)", low):
            if sys.platform == "win32":
                from .win32_utils import lock_workstation

                ok = lock_workstation()
                return "🔒 Locking the screen" if ok else "⚠ Could not lock the screen"
            return "This command is Windows-only"

        if re.search(r"電量|电量|battery(?! ?point)", low):
            if sys.platform == "win32":
                from .win32_utils import system_battery

                b = system_battery()
                if not b.get("present"):
                    return "🔌 No battery detected (running on AC power)"
                charging = " (charging ⚡)" if b.get("charging") else ""
                return f"🔋 Battery: {b.get('percent')}%{charging}"
            return "This command is Windows-only"

        if re.search(r"幾點|几点|什麼時間|什么时间|几点了|what time|current time|時間是|时间是", low):
            now = format_time_string(hour12=is_hour12(self.cfg))
            return f"🕐 It's {now}"

        if re.search(r"幾號|几号|日期|今天是|what(?:'?s| is) (?:the |today'?s )?date|today'?s date", low):
            today = format_date_string(hour12=is_hour12(self.cfg))
            return f"📅 Today is {today}"

        # Check for updates (runs in background; result arrives as a bubble)
        if re.search(r"检查更新|檢查更新|檢查版本|检查版本|有沒有更新|有没有更新|check.{0,8}update|updates?", low):
            threading.Thread(
                target=self._check_update_async, daemon=True, name="phantom-update-check"
            ).start()
            return "Checking for updates... ⏳"

        # Open the downloads page (GitHub Releases)
        if re.search(r"下載頁|下载页|打開下載|打开下载|releases?\b|下載程式|下载程序|download page", low):
            try:
                webbrowser.open(RELEASES_URL)
            except Exception:
                log.exception("open releases page failed")
            return f"Opened the downloads page 📦 ({RELEASES_URL})"

        # ── cross-device feature pack (PhantomCheck v5.0.0): find phone / note / URL / clipboard ──
        if re.search(r"找手機|找手机|尋找手機|寻找手机|find.{0,6}phone|手機在哪|手机在哪|where.{0,8}phone|ring my phone", low):
            if self.ws and self.ws.client_count:
                self.ws.broadcast("findmyphone.ring", {"durationSec": 15})
                if callable(self.on_phone_event):
                    try:
                        self.on_phone_event("find_phone", {"durationSec": 15})
                    except Exception:
                        pass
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
                "· Double-click me -> type a command, e.g.:\n"
                "    notepad / calculator / browser · open <app> · search <query>\n"
                "    good night · find phone · note <text> · clipboard\n"
                "    volume up / down / mute / unmute · next track / play pause · lock screen\n"
                "    battery · what time / what date · my ip · open console\n"
                "    check update · update now · cancel update\n"
                "· Drag me -> move (position is remembered, works across monitors)\n"
                "· Say the wake word -> voice command\n"
                "· Tray icon -> hide / show / console / quit"
            )

        if re.search(r"下載(喚醒)?模型|下载(唤醒)?模型|download.{0,12}model", low):
            if self.on_download_model:
                self.on_download_model("zh-en")
                return "Downloading the wake model ⏳ (zh-en bilingual, ~38 MB)"
            return "Model download is not available"

        if re.search(r"晚安|休息一下|睡覺|good night|sleep|bedtime", low):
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

        # v0.4.0: test notification (Console "Send a test bubble" button)
        if re.search(r"測試氣泡|测试气泡|test (?:bubble|notification)", low):
            return "✅ Test notification: if you can read this, bubbles are working!"

        # v0.8.0 (#41): Bilingual web search ("搜尋 天氣", "search google python", "search duckduckgo weather")
        search_reply = self._handle_web_search(text)
        if search_reply is not None:
            return search_reply

        # #35: Custom Macro Studio (matched after built-in intents, before generic open-app/unknown)
        engine = self._get_macro_engine()
        macro = engine.match(text)
        if macro is not None:
            self._last_matched_id = f"macro:{macro.get('id', '')}"
            return engine.execute(macro)

        # v0.8.0 (#41): Open any Start Menu / App Paths app ("開啟 chrome", "open chrome", "打開 vscode")
        app_reply = self._handle_open_app(text)
        if app_reply is not None:
            return app_reply

        self._last_matched_id = "unknown"
        return (
            f'🤔 Unknown command: {text}\n'
            'Type "help" to see everything I can do.'
        )

    def _handle_web_search(self, raw_text: str) -> str | None:
        m = re.match(
            r"^(?:"
            r"(?:(?:用\s*)?(google|duckduckgo|ddg)\s+)?(?:搜尋|搜索|上網查|上网查|查一下)\s*(\S.*)"
            r"|search\s+(google|duckduckgo|ddg|the\s+web|web)\s+(\S.*)"
            r"|(search|google|duckduckgo|ddg)\s+(\S.*)"
            r")$",
            raw_text.strip(),
            re.IGNORECASE,
        )
        if not m:
            return None

        explicit_eng = ""
        query = ""
        if m.group(2):
            explicit_eng = m.group(1) or ""
            query = m.group(2)
        elif m.group(4):
            explicit_eng = m.group(3) or ""
            query = m.group(4)
        elif m.group(6):
            explicit_eng = m.group(5) or ""
            query = m.group(6)

        query = query.strip()
        if not query:
            return None

        default_eng = "google"
        search_cfg = self.cfg.get("search")
        if isinstance(search_cfg, dict) and search_cfg.get("engine"):
            default_eng = str(search_cfg["engine"])
        low_exp = explicit_eng.strip().lower()
        chosen_eng = low_exp if low_exp in ("google", "duckduckgo", "ddg") else default_eng

        url, _norm_eng, label = build_search_url(query, chosen_eng)
        try:
            webbrowser.open(url)
        except Exception:
            log.exception("web search open failed")
        return f'🔍 Searching {label} for "{query}"'

    def _handle_open_app(self, raw_text: str) -> str | None:
        m = re.match(
            r"^(?:(?:開啟|打開|开启|打开|啟動|启动)\s*(\S.*)|(?:open|launch|start)\s+(\S.*))$",
            raw_text.strip(),
            re.IGNORECASE,
        )
        if not m:
            return None
        target = (m.group(1) or m.group(2) or "").strip()
        if not target:
            return None

        from . import pet_win32_ext

        candidates = (
            self.app_catalog_fn()
            if callable(self.app_catalog_fn)
            else pet_win32_ext.collect_installed_apps()
        )
        match_res = pet_win32_ext.fuzzy_match_app(target, candidates)
        matched = match_res.get("matched")
        if matched is not None:
            ok, err = (
                self.app_launcher_fn(matched)
                if callable(self.app_launcher_fn)
                else pet_win32_ext.launch_app_entry(matched)
            )
            if ok:
                return f"🚀 Opened {matched['name']}"
            if err == "Windows-only":
                return "This command is Windows-only"
            return f"⚠ Could not open {matched['name']}: {err}"

        suggestions = match_res.get("suggestions") or []
        if suggestions:
            names = ", ".join(str(s["name"]) for s in suggestions[:4])
            return f'🔍 Couldn\'t find "{target}". Did you mean: {names}?'
        return f'🔍 Couldn\'t find an installed app matching "{target}".'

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
            # Update notices are critical: they bypass DND (policy).
            # #73: push_bubble already forwards via StateServer.on_message -> ws.broadcast_message;
            # do not call ws.broadcast("bubble.notify") explicitly or phones receive duplicates.
            self.server.push_bubble(
                f"🎉 New version {result['latest']} available!\n{result['url']}", "success", 15000,
                bypass_dnd=True,
            )
        else:
            self.server.push_bubble(f"✅ Up to date (v{APP_VERSION})", "success", 6000)

    def _self_update_async(self) -> None:
        """v0.4.0 in-app self-update: check -> download -> verify (install on confirm)."""
        from . import self_update

        channel = self.cfg.get("update", {}).get("channel", "stable")
        result = check_update(channel)
        if result is None:
            self.server.push_bubble("⚠ Update check failed (offline or GitHub rate limit), try later", "warn", 8000)
            return
        if not result["isNewer"]:
            self.server.push_bubble(f"✅ Up to date (v{APP_VERSION})", "success", 6000)
            return
        if not result.get("exeUrl"):
            self.server.push_bubble(
                f"⚠ {result['latest']} has no in-app installer; open the download page instead", "warn", 10000
            )
            return
        self.server.push_bubble(
            f"⬇ Downloading {result['latest']} in the background...\n"
            "Watch the About panel or Console for progress.",
            "info",
            8000,
            bypass_dnd=True,
        )
        self_update.download_update(result)

