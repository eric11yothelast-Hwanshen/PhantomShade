"""Desktop i18n subsystem (Contract C7 / #13 / #45 / #91 / #93 / #95).

- Supports "zh-TW" (factory default) and "en".
- Automatically detects system language on first run via Win32 GetUserDefaultUILanguage()
  (zh -> "zh-TW", otherwise -> "en").
- Multi-namespace locale bundles under `ui/locales/<ns>.<locale>.json`:
    console, app, pet, settings, studio, link, notif, common
  with 100% key parity between `en` and `zh-TW` and English fallback underneath.
- `tr(key, default=None, locale=None, **kwargs)` searches runtime `_MESSAGES` and
  all loaded JSON namespace bundles before falling back to `default` or `key`.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger(__name__)

SUPPORTED_LOCALES = ("zh-TW", "en")
DEFAULT_LOCALE = "zh-TW"
NAMESPACES: tuple[str, ...] = (
    "app",
    "pet",
    "settings",
    "studio",
    "link",
    "notif",
    "common",
    "console",  # kept last so legacy console.en/zh-TW keys like app.title remain intact
)

_current_locale: str = DEFAULT_LOCALE
_bundle_cache: dict[str, dict[str, str]] = {}

# Runtime bubble / tray / approval messages used by main.py, api.py, state_server.py
_MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "bubble.dnd_on": "🔕 DND on: bubbles go to history only",
        "bubble.dnd_off": "🔔 DND off: bubbles restored",
        "bubble.autostart_on": "🚀 Starts with Windows: ON",
        "bubble.autostart_off": "🚀 Starts with Windows: OFF",
        "bubble.autostart_failed": "⚠ Could not change the autostart registry key",
        "bubble.about": "👻 PhantomShade v{version} (open Settings / Check for updates from the tray menu)",
        "bubble.voice_heard": '🎙 Heard "{kw}", say a command or double-click to type...',
        "bubble.voice_not_started": "⚠ Voice wake not started: {msg}",
        "bubble.model_skipped": "Model download skipped. Later: double-click the pet and type 'download model', or run python scripts/download_models.py",
        "bubble.model_downloaded": "✅ Wake model ({model}) downloaded, starting voice wake...",
        "bubble.model_missing_after": "⚠ Model files still not found after download",
        "bubble.model_cancelled": "🛑 Model download cancelled",
        "bubble.model_failed": "⚠ Model download failed: {err}",
        "bubble.model_progress": "⏳ Downloading wake model {pct}% ({done_mb} / {total_mb} MB)",
        "bubble.firewall_hint": "📡 Cross-device link is listening on port 47826. When pairing a phone for the first time, if the Windows Firewall prompt appears, click 'Allow access', otherwise the phone cannot connect.",
        "bubble.update_available": "🎉 New version {latest} available! Single-click the pet -> 'About' to see the release notes",
        "bubble.update_ready": "✅ Update {version} downloaded and verified. Restart now to finish updating?",
        "bubble.update_apply_failed": "⚠ Could not apply the update: {err}\nOpen About to retry, or install from the downloads page.",
        "bubble.update_check_failed": "⚠ Update check failed (offline or GitHub rate limit)",
        "bubble.update_up_to_date": "✅ Up to date (v{version})",
        "bubble.update_no_asset": "⚠ {latest} has no in-app installer; use the downloads page",
        "bubble.update_downloading": "⬇ Downloading {latest} in the background...",
        "bubble.hotkey_conflict": "⚠ Global hotkey {label} is already in use by another app. Change it in Settings.",
        "bubble.phone_disconnected": "📱 Disconnected phone link",
        "bubble.display_repositioned": "🖥 Display changed — moved Phantom back onto the visible screen",
        "bubble.hook_test_sent": "🧪 Sent simulated Coding & Error states to local HTTP server",
        "bubble.minimized_to_tray": "👻 PhantomShade minimized to system tray. Floating pet & phone link remain active.",
        "approval.model_summary": "The offline voice wake model is not downloaded yet (zh-en bilingual, ~38 MB).\nDownload it automatically now?",
        "approval.update_summary": "PhantomShade {version} is downloaded and verified.\nRestart the app now to apply the update?",
    },
    "zh-TW": {
        "bubble.dnd_on": "🔕 勿擾已開啟：氣泡僅寫入歷史紀錄",
        "bubble.dnd_off": "🔔 勿擾已關閉：恢復顯示氣泡",
        "bubble.autostart_on": "🚀 開機自動啟動：已開啟",
        "bubble.autostart_off": "🚀 開機自動啟動：已關閉",
        "bubble.autostart_failed": "⚠ 無法變更開機自動啟動登錄機碼",
        "bubble.about": "👻 PhantomShade v{version}（可由系統匣選單開啟主視窗或檢查更新）",
        "bubble.voice_heard": "🎙 聽到「{kw}」，請說出指令或雙擊輸入...",
        "bubble.voice_not_started": "⚠ 語音喚醒未啟動：{msg}",
        "bubble.model_skipped": "已略過模型下載。之後可雙擊桌寵輸入 'download model'，或執行 python scripts/download_models.py",
        "bubble.model_downloaded": "✅ 喚醒模型（{model}）下載完成，正在啟動語音喚醒...",
        "bubble.model_missing_after": "⚠ 下載後仍找不到模型檔案",
        "bubble.model_cancelled": "🛑 已取消模型下載",
        "bubble.model_failed": "⚠ 模型下載失敗：{err}",
        "bubble.model_progress": "⏳ 正在下載喚醒模型 {pct}%（{done_mb} / {total_mb} MB）",
        "bubble.firewall_hint": "📡 跨裝置連線正在監聽 47826 埠。首次配對手機時，若跳出 Windows 防火牆提示，請點擊「允許存取」，否則手機將無法連線。",
        "bubble.update_available": "🎉 發現新版本 {latest}！單擊桌寵 →「關於」或在主視窗檢視更新日誌",
        "bubble.update_ready": "✅ 更新 {version} 已下載並完成校驗，要立即重新啟動套用嗎？",
        "bubble.update_apply_failed": "⚠ 無法套用更新：{err}\n請開啟主視窗重試，或前往下載頁面手動安裝。",
        "bubble.update_check_failed": "⚠ 檢查更新失敗（離線或 GitHub 速率限制）",
        "bubble.update_up_to_date": "✅ 已是最新版本（v{version}）",
        "bubble.update_no_asset": "⚠ {latest} 沒有內建安裝檔，請改用下載頁面",
        "bubble.update_downloading": "⬇ 正在背景下載 {latest}...",
        "bubble.hotkey_conflict": "⚠ 全域快捷鍵 {label} 與其他程式衝突，請在設定中心更改。",
        "bubble.phone_disconnected": "📱 已中斷手機連線",
        "bubble.display_repositioned": "🖥 螢幕設定變更 — 已將桌寵拉回可視區域",
        "bubble.hook_test_sent": "🧪 已向本機 HTTP 伺服器發送模擬 Coding 與 Error 狀態",
        "bubble.minimized_to_tray": "👻 PhantomShade 已縮小至系統匣，懸浮桌寵與手機連線仍保持運作。",
        "approval.model_summary": "尚未下載離線語音喚醒模型（中英雙語，約 38 MB）。\n要立即自動下載嗎？",
        "approval.update_summary": "PhantomShade {version} 已下載並驗證完成。\n要立即重新啟動以完成更新嗎？",
    },
}


def detect_system_locale(
    *,
    win_lang_id: int | None = None,
    env_lang: str | None = None,
) -> str:
    """Detect OS UI locale (zh -> 'zh-TW', other explicit non-zh -> 'en', fallback 'zh-TW')."""
    if win_lang_id is not None:
        return "zh-TW" if (int(win_lang_id) & 0x3FF) == 0x04 else "en"

    if sys.platform == "win32" and env_lang is None:
        try:
            lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            return "zh-TW" if (lang_id & 0x3FF) == 0x04 else "en"
        except Exception:
            log.debug("GetUserDefaultUILanguage failed", exc_info=True)

    raw_env = env_lang
    if raw_env is None:
        raw_env = (
            os.environ.get("LC_ALL")
            or os.environ.get("LC_MESSAGES")
            or os.environ.get("LANG")
            or ""
        )
    cleaned = str(raw_env or "").strip().lower()
    if not cleaned or cleaned in ("c", "posix", "c.utf-8", "c.utf8"):
        return DEFAULT_LOCALE
    if cleaned.startswith("zh"):
        return "zh-TW"
    return "en"


def normalize_locale(locale: str | None) -> str:
    raw = str(locale or "").strip()
    if not raw:
        return DEFAULT_LOCALE
    if raw.lower() in ("zh-tw", "zh_tw", "zh-hant", "zh_hant", "zh"):
        return "zh-TW"
    return "en"


def set_locale(locale: str | None) -> str:
    global _current_locale
    _current_locale = normalize_locale(locale)
    return _current_locale


def get_locale() -> str:
    return _current_locale


def clear_bundle_cache() -> None:
    _bundle_cache.clear()


def _locales_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", ".")) / "ui" / "locales"
    return Path(__file__).resolve().parent.parent / "ui" / "locales"


def load_namespace_bundle(namespace: str, locale: str | None = None) -> dict[str, str]:
    """Load one `<namespace>.<locale>.json` merged over `<namespace>.en.json`."""
    loc = normalize_locale(locale) if locale else _current_locale
    ns = str(namespace or "console").strip()
    base_dir = _locales_dir()

    en_data: dict[str, str] = {}
    try:
        en_file = base_dir / f"{ns}.en.json"
        if en_file.is_file():
            loaded = json.loads(en_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                en_data = {str(k): str(v) for k, v in loaded.items()}
    except Exception:
        log.debug("failed to load %s.en.json", ns, exc_info=True)

    if loc == "en":
        return dict(en_data)

    merged = dict(en_data)
    try:
        loc_file = base_dir / f"{ns}.{loc}.json"
        if loc_file.is_file():
            loc_data = json.loads(loc_file.read_text(encoding="utf-8"))
            if isinstance(loc_data, dict):
                for k, v in loc_data.items():
                    merged[str(k)] = str(v)
    except Exception:
        log.debug("failed to load %s.%s.json", ns, loc, exc_info=True)
    return merged


def load_all_bundles(locale: str | None = None, *, use_cache: bool = True) -> dict[str, str]:
    """Load and merge all UI locale namespaces (with English fallback underneath)."""
    loc = normalize_locale(locale) if locale else _current_locale
    if use_cache and loc in _bundle_cache:
        return dict(_bundle_cache[loc])

    merged: dict[str, str] = {}
    for ns in NAMESPACES:
        merged.update(load_namespace_bundle(ns, loc))
    if use_cache:
        _bundle_cache[loc] = dict(merged)
    return merged


def load_console_bundle(locale: str | None = None) -> dict[str, str]:
    """Load the full UI translation dictionary (all namespaces + legacy console keys)."""
    return load_all_bundles(locale)


def tr(key: str, default: str | None = None, locale: str | None = None, **kwargs) -> str:
    """Translate `key` in active/specified locale across runtime + JSON bundles with English fallback."""
    loc = normalize_locale(locale) if locale else _current_locale
    text = _MESSAGES.get(loc, {}).get(key)
    if text is None:
        text = load_all_bundles(loc).get(key)
    if text is None:
        text = _MESSAGES["en"].get(key)
    if text is None:
        text = load_all_bundles("en").get(key)
    if text is None:
        text = default if default is not None else key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
