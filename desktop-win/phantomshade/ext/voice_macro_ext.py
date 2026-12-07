"""Shell 3 extension: Voice & Macro Studio JS-bridge and runtime wiring (#29-#37).

Extension contract:
- EXT_ID = "voice-studio"
- EXT_TITLE = "Voice & Macro Studio"
- EXT_WINDOW_URL = "ui/voice_studio.html"
- install(api): attaches all Voice Studio, Wake Word Editor, ASR/TTS, Macro Studio,
  Alias Table, and Voice History bridge methods directly onto PetApi without
  modifying api.py or main.py.
"""
from __future__ import annotations

import json
import logging
import threading
import types
import uuid
from pathlib import Path
from typing import Any

from ..asr_engine import AsrEngine
from ..keywords_editor import phrase_to_tokens, read_keywords_file, write_keywords_file
from ..macro_engine import (
    MacroEngine,
    MacroStore,
    broadcast_macros_sync,
    build_macros_sync_payload,
)
from ..model_downloader import (
    DownloadCancelled,
    asr_status,
    default_models_dir,
    download_asr_bundle,
    reset_cancel,
    resolve_model_paths,
)
from ..tts_engine import TtsEngine
from ..voice_config import load_voice_config, save_voice_config
from ..voice_wake import list_input_devices

log = logging.getLogger(__name__)

EXT_ID = "voice-studio"
EXT_TITLE = "Voice & Macro Studio"
EXT_WINDOW_URL = "ui/voice_studio.html"


def _keywords_file_path(api) -> Path:
    voice_cfg = (api.cfg or {}).get("voice", {}) if hasattr(api, "cfg") else {}
    explicit = voice_cfg.get("keywordsFile")
    if explicit:
        return Path(explicit)
    root = Path(voice_cfg.get("modelsDir") or default_models_dir())
    resolved = resolve_model_paths(root)
    if resolved and resolved.get("keywordsFile"):
        return Path(resolved["keywordsFile"])
    return root / "keywords.txt"


def install(api) -> dict[str, Any]:
    """Install Voice & Macro Studio methods onto `api` and wire ASR/TTS/Macro hooks."""
    store = MacroStore()
    macro_engine = MacroEngine(store=store, server=getattr(api, "server", None))
    tts_engine = TtsEngine(cfg=getattr(api, "cfg", {}))
    asr_dl_lock = threading.Lock()
    asr_dl_thread: dict[str, threading.Thread | None] = {"t": None}

    # Wire into CommandHandler
    handler = getattr(api, "command_handler", None)
    if handler is not None:
        handler.macro_engine = macro_engine
        handler.tts_engine = tts_engine

    # Helper: download ASR bundle in background
    def _start_asr_download() -> str:
        with asr_dl_lock:
            t = asr_dl_thread["t"]
            if t and t.is_alive():
                return "busy"

            def worker() -> None:
                try:
                    reset_cancel()
                    server = getattr(api, "server", None)
                    if server:
                        server.push_bubble(
                            "⏳ Downloading offline ASR model (SenseVoice-small int8 + Silero VAD)...",
                            "info",
                            6000,
                        )
                    res = download_asr_bundle()
                    if res:
                        voice = getattr(api, "voice", None)
                        if voice and getattr(voice, "asr_engine", None):
                            voice.asr_engine.reload()
                        if server:
                            server.push_bubble(
                                "✅ Offline ASR model ready! Say the wake word and speak a command.",
                                "success",
                                8000,
                            )
                except DownloadCancelled:
                    server = getattr(api, "server", None)
                    if server:
                        server.push_bubble("🛑 ASR model download cancelled", "warn", 6000)
                except Exception as exc:  # noqa: BLE001
                    log.exception("ASR model download failed")
                    server = getattr(api, "server", None)
                    if server:
                        server.push_bubble(f"⚠ ASR model download failed: {exc}", "error", 10000)

            nt = threading.Thread(target=worker, daemon=True, name="phantom-asr-dl")
            asr_dl_thread["t"] = nt
            nt.start()
            return "started"

    # Wire into VoiceController (#29)
    voice = getattr(api, "voice", None)
    if voice is not None:
        if getattr(voice, "asr_engine", None) is None:
            voice.asr_engine = AsrEngine()

        def _on_asr_result(text: str) -> None:
            if handler is not None:
                handler.handle(text, "asr")

        def _on_asr_missing() -> None:
            server = getattr(api, "server", None)
            if server is None:
                return
            server.push_bubble(
                "🎙 Download the offline ASR model to speak full commands after wake.",
                "info",
                8000,
            )

            def _prompt() -> None:
                req_id = uuid.uuid4().hex
                server.approvals.create(req_id)
                server.push_approval({
                    "requestId": req_id,
                    "toolName": "download_asr",
                    "summary": (
                        "Download offline ASR model (SenseVoice-small int8 + Silero VAD, ~156 MB) "
                        "to speak full commands after wake?"
                    ),
                })
                decision = server.approvals.wait(req_id, 60.0)
                if decision == "allow":
                    _start_asr_download()

            threading.Thread(target=_prompt, daemon=True, name="phantom-asr-prompt").start()

        voice.on_asr_result = _on_asr_result
        voice.on_asr_missing = _on_asr_missing

    # ── JS-bridge methods bound to api ───────────────────────
    def voice_list_devices(self) -> str:
        return json.dumps(list_input_devices(), ensure_ascii=False)

    def voice_get_level(self) -> str:
        v = getattr(self, "voice", None)
        if v is None:
            return json.dumps({"rms": 0.0, "db": -60.0})
        return json.dumps(v.get_level(), ensure_ascii=False)

    def voice_get_settings(self) -> str:
        vcfg = load_voice_config()
        vcfg["ttsBackend"] = tts_engine.backend
        vcfg["asr"] = asr_status()
        v = getattr(self, "voice", None)
        vcfg["voiceRunning"] = bool(v and v.status().get("running"))
        return json.dumps(vcfg, ensure_ascii=False)

    def voice_save_settings(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "invalid payload"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        vcfg = load_voice_config()
        need_restart = False
        for key in (
            "deviceIndex",
            "keywordsThreshold",
            "asrEnabled",
            "asrModel",
            "vadThreshold",
            "vadMinSilenceSec",
            "vadMinSpeechSec",
            "vadMaxSpeechSec",
            "ttsEnabled",
            "ttsVolume",
            "ttsOnCommandDone",
            "ttsOnError",
            "ttsOnRemoteNotify",
        ):
            if key in patch:
                val = patch[key]
                if key == "keywordsThreshold":
                    val = max(0.1, min(0.6, float(val)))
                elif key == "ttsVolume":
                    val = max(0.0, min(1.0, float(val)))
                elif key == "deviceIndex":
                    val = None if val in (None, "", "default") else int(val)
                if key in ("deviceIndex", "keywordsThreshold") and vcfg.get(key) != val:
                    need_restart = True
                vcfg[key] = val

        save_voice_config(vcfg)
        # Hot-reload KeywordSpotter if device or threshold changed (#30)
        restarted = False
        v = getattr(self, "voice", None)
        if need_restart and v is not None and v.status().get("running"):
            ok, _reason, _msg = v.restart()
            restarted = ok
        return json.dumps({"ok": True, "restarted": restarted, "settings": vcfg}, ensure_ascii=False)

    def voice_get_asr_status(self) -> str:
        return json.dumps(asr_status(), ensure_ascii=False)

    def voice_download_asr(self) -> str:
        return _start_asr_download()

    def voice_phrase_to_tokens(self, phrase: str) -> str:
        return json.dumps(phrase_to_tokens(phrase), ensure_ascii=False)

    def voice_get_keywords(self) -> str:
        kw_path = _keywords_file_path(self)
        return json.dumps({
            "path": str(kw_path),
            "entries": read_keywords_file(kw_path),
        }, ensure_ascii=False)

    def voice_save_keywords(self, entries_json: str) -> str:
        try:
            entries = json.loads(entries_json) if isinstance(entries_json, str) else entries_json
            if not isinstance(entries, list):
                return json.dumps({"ok": False, "error": "entries must be a list"})
            kw_path = _keywords_file_path(self)
            saved = write_keywords_file(kw_path, entries)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        # #31: Hot-reload KeywordSpotter after saving keywords.txt (uses #85 join-on-stop)
        restarted = False
        v = getattr(self, "voice", None)
        if v is not None and v.status().get("running"):
            ok, _reason, _msg = v.restart()
            restarted = ok
        return json.dumps({"ok": True, "restarted": restarted, "entries": saved}, ensure_ascii=False)

    def voice_test_tts(self, text: str = "PhantomShade voice feedback is ready.") -> bool:
        return tts_engine.speak(text or "PhantomShade voice feedback is ready.")

    def macro_list(self) -> str:
        return json.dumps(store.get_macros(), ensure_ascii=False)

    def macro_save_all(self, macros_json: str) -> str:
        try:
            items = json.loads(macros_json) if isinstance(macros_json, str) else macros_json
            if not isinstance(items, list):
                return json.dumps({"ok": False, "error": "macros must be a list"})
            saved = store.set_macros(items)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        ws = getattr(handler, "ws", None) if handler is not None else None
        broadcast_macros_sync(ws, saved)
        return json.dumps({
            "ok": True,
            "macros": saved,
            "syncPayload": build_macros_sync_payload(saved),
        }, ensure_ascii=False)

    def macro_run_test(self, macro_id: str) -> str:
        for m in store.get_macros():
            if m.get("id") == macro_id:
                reply = macro_engine.execute(m)
                return json.dumps({"ok": True, "reply": reply}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": "macro not found"}, ensure_ascii=False)

    def macro_sync_now(self) -> bool:
        ws = getattr(handler, "ws", None) if handler is not None else None
        return broadcast_macros_sync(ws, store.get_macros())

    def alias_list(self) -> str:
        return json.dumps(store.get_aliases(), ensure_ascii=False)

    def alias_save_all(self, aliases_json: str) -> str:
        try:
            items = json.loads(aliases_json) if isinstance(aliases_json, str) else aliases_json
            if not isinstance(items, dict):
                return json.dumps({"ok": False, "error": "aliases must be an object"})
            saved = store.set_aliases(items)
            return json.dumps({"ok": True, "aliases": saved}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

    def alias_add(self, heard: str, canonical: str) -> str:
        saved = store.add_alias(heard, canonical)
        return json.dumps({"ok": True, "aliases": saved}, ensure_ascii=False)

    def voice_history_list(self, limit: int = 100) -> str:
        return json.dumps(store.get_history(limit=int(limit)), ensure_ascii=False)

    def voice_history_clear(self) -> bool:
        store.clear_history()
        return True

    methods = {
        "voice_list_devices": voice_list_devices,
        "voice_get_level": voice_get_level,
        "voice_get_settings": voice_get_settings,
        "voice_save_settings": voice_save_settings,
        "voice_get_asr_status": voice_get_asr_status,
        "voice_download_asr": voice_download_asr,
        "voice_phrase_to_tokens": voice_phrase_to_tokens,
        "voice_get_keywords": voice_get_keywords,
        "voice_save_keywords": voice_save_keywords,
        "voice_test_tts": voice_test_tts,
        "macro_list": macro_list,
        "macro_save_all": macro_save_all,
        "macro_run_test": macro_run_test,
        "macro_sync_now": macro_sync_now,
        "alias_list": alias_list,
        "alias_save_all": alias_save_all,
        "alias_add": alias_add,
        "voice_history_list": voice_history_list,
        "voice_history_clear": voice_history_clear,
    }
    for name, fn in methods.items():
        setattr(api, name, types.MethodType(fn, api))

    log.info("Installed extension %s (%d methods)", EXT_ID, len(methods))
    return {
        "id": EXT_ID,
        "title": EXT_TITLE,
        "url": EXT_WINDOW_URL,
        "methods": sorted(methods),
    }
