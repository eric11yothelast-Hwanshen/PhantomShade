"""Offline Text-to-Speech (TTS) feedback engine (#34).

Backend priority on Windows:
1. WinRT SpeechSynthesizer (winrt.windows.media.speechsynthesis / winsdk)
2. pyttsx3 (SAPI5 on Windows, eSpeak/NSSpeech on other platforms)
3. silent (no-op fallback; never crashes)

Always respects Do Not Disturb (cfg.get("dnd")) and per-trigger toggles stored in
voice.json (ttsEnabled, ttsVolume, ttsOnCommandDone, ttsOnError, ttsOnRemoteNotify).
"""
from __future__ import annotations

import inspect
import logging
import math
import sys
import threading
from typing import Any, Callable

from .voice_config import load_voice_config

log = logging.getLogger(__name__)

BACKEND_WINRT = "winrt"
BACKEND_PYTTSX3 = "pyttsx3"
BACKEND_SILENT = "silent"

EVENT_COMMAND_DONE = "command_done"
EVENT_ERROR = "error"
EVENT_REMOTE_NOTIFY = "remote_notify"

DEFAULT_TTS_PROFILE: dict[str, Any] = {
    "voiceName": "",
    "rate": 1.0,
    "pitch": 1.0,
}


def normalize_tts_profile(raw: Any) -> dict[str, Any]:
    """Validate and clamp a character voice.ttsProfile dictionary (#42)."""
    if not isinstance(raw, dict):
        return dict(DEFAULT_TTS_PROFILE)
    voice_name = str(raw.get("voiceName") or "").strip()[:120]

    def _clamp_factor(val: Any, default: float = 1.0) -> float:
        try:
            fv = float(val)
            if not math.isfinite(fv):
                return default
            return round(max(0.5, min(2.0, fv)), 3)
        except (TypeError, ValueError):
            return default

    return {
        "voiceName": voice_name,
        "rate": _clamp_factor(raw.get("rate", 1.0), 1.0),
        "pitch": _clamp_factor(raw.get("pitch", 1.0), 1.0),
    }


def list_system_voices(pyttsx3_mod: Any = None) -> list[dict[str, str]]:
    """Enumerate installed system TTS voices cleanly; returns [] if unavailable."""
    voices_out: list[dict[str, str]] = []
    mod = pyttsx3_mod
    if mod is None:
        try:
            import pyttsx3 as _pyttsx3  # type: ignore[import-not-found]
            mod = _pyttsx3
        except Exception:
            mod = None
    if mod is not None:
        try:
            engine = mod.init()
            for v in engine.getProperty("voices") or []:
                name = str(getattr(v, "name", "") or getattr(v, "id", "") or "").strip()
                vid = str(getattr(v, "id", "") or name).strip()
                langs = getattr(v, "languages", None) or []
                lang = str(langs[0] if langs else "")
                if name:
                    voices_out.append({"id": vid, "name": name, "lang": lang, "backend": BACKEND_PYTTSX3})
        except Exception:
            log.debug("pyttsx3 voice enumeration failed", exc_info=True)
    return voices_out


def _probe_winrt() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winrt.windows.media.speechsynthesis  # noqa: F401
        return True
    except Exception:
        pass
    try:
        import winsdk.windows.media.speechsynthesis  # noqa: F401
        return True
    except Exception:
        return False


def _probe_pyttsx3() -> bool:
    try:
        import pyttsx3  # noqa: F401
        return True
    except Exception:
        return False


def select_backend(
    has_winrt: Callable[[], bool] = _probe_winrt,
    has_pyttsx3: Callable[[], bool] = _probe_pyttsx3,
) -> str:
    """Choose the best available TTS backend in priority order: winrt -> pyttsx3 -> silent."""
    try:
        if has_winrt():
            return BACKEND_WINRT
    except Exception:
        pass
    try:
        if has_pyttsx3():
            return BACKEND_PYTTSX3
    except Exception:
        pass
    return BACKEND_SILENT


class TtsEngine:
    """Thread-safe offline TTS speaker with DND, trigger-event gating & skin voice profiles."""

    def __init__(
        self,
        cfg: dict | None = None,
        voice_cfg: dict | None = None,
        has_winrt: Callable[[], bool] = _probe_winrt,
        has_pyttsx3: Callable[[], bool] = _probe_pyttsx3,
        speaker_fn: Callable[..., None] | None = None,
        profile_speaker_fn: Callable[[str, float, str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.cfg = cfg if cfg is not None else {}
        self._voice_cfg = voice_cfg
        self._backend = select_backend(has_winrt=has_winrt, has_pyttsx3=has_pyttsx3)
        self._speaker_fn = speaker_fn
        self._profile_speaker_fn = profile_speaker_fn
        self._active_profile: dict[str, Any] = dict(DEFAULT_TTS_PROFILE)
        self._lock = threading.Lock()

    @property
    def backend(self) -> str:
        return self._backend

    def apply_profile(self, profile: dict[str, Any] | None) -> dict[str, Any]:
        """Switch active character TTS profile; None or {} resets to global defaults (#42)."""
        norm = normalize_tts_profile(profile)
        with self._lock:
            self._active_profile = norm
        return dict(norm)

    def get_profile(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._active_profile)

    def _get_voice_cfg(self) -> dict[str, Any]:
        if self._voice_cfg is not None:
            return self._voice_cfg
        return load_voice_config()

    def should_speak(self, event: str = EVENT_COMMAND_DONE) -> bool:
        """Check DND, master ttsEnabled switch, and per-event trigger toggle."""
        if bool(self.cfg.get("dnd")):
            return False
        vc = self._get_voice_cfg()
        if not bool(vc.get("ttsEnabled", False)):
            return False
        if event == EVENT_COMMAND_DONE:
            return bool(vc.get("ttsOnCommandDone", True))
        if event == EVENT_ERROR:
            return bool(vc.get("ttsOnError", True))
        if event == EVENT_REMOTE_NOTIFY:
            return bool(vc.get("ttsOnRemoteNotify", False))
        return True

    def speak(
        self,
        text: str,
        event: str = EVENT_COMMAND_DONE,
        async_mode: bool = True,
        profile: dict[str, Any] | None = None,
    ) -> bool:
        """Speak text if enabled and not in DND. Returns True if queued/spoken."""
        clean = (text or "").strip()
        if not clean or not self.should_speak(event):
            return False
        vc = self._get_voice_cfg()
        volume = max(0.0, min(1.0, float(vc.get("ttsVolume", 0.85))))
        eff_profile = normalize_tts_profile(profile) if profile is not None else self.get_profile()

        if self._profile_speaker_fn is not None:
            self._profile_speaker_fn(clean, volume, self._backend, eff_profile)
            return True

        if self._speaker_fn is not None:
            # Preserve exact 3-arg contract for existing callbacks (`speaker_fn(text, vol, backend)`)
            try:
                sig = inspect.signature(self._speaker_fn)
                pos_params = [
                    p for p in sig.parameters.values()
                    if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                ]
                has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
                if len(pos_params) >= 4 or has_varargs:
                    self._speaker_fn(clean, volume, self._backend, eff_profile)
                else:
                    self._speaker_fn(clean, volume, self._backend)
            except Exception:
                self._speaker_fn(clean, volume, self._backend)
            return True

        if self._backend == BACKEND_SILENT:
            return False

        if async_mode:
            t = threading.Thread(
                target=self._speak_sync,
                args=(clean, volume, eff_profile),
                daemon=True,
                name="phantom-tts",
            )
            t.start()
        else:
            self._speak_sync(clean, volume, eff_profile)
        return True

    def _speak_sync(self, text: str, volume: float, profile: dict[str, Any] | None = None) -> None:
        eff = normalize_tts_profile(profile) if profile is not None else self.get_profile()
        with self._lock:
            if self._backend == BACKEND_WINRT:
                if self._speak_winrt(text, volume, eff):
                    return
            if self._backend in (BACKEND_WINRT, BACKEND_PYTTSX3):
                self._speak_pyttsx3(text, volume, eff)

    @staticmethod
    def _speak_winrt(text: str, volume: float, profile: dict[str, Any] | None = None) -> bool:
        eff = normalize_tts_profile(profile)
        try:
            import asyncio

            try:
                from winrt.windows.media.speechsynthesis import SpeechSynthesizer
                from winrt.windows.media.playback import MediaPlayer
                from winrt.windows.media.core import MediaSource
            except ImportError:
                from winsdk.windows.media.speechsynthesis import SpeechSynthesizer
                from winsdk.windows.media.playback import MediaPlayer
                from winsdk.windows.media.core import MediaSource

            async def _synth():
                synth = SpeechSynthesizer()
                want_voice = str(eff.get("voiceName") or "").lower()
                if want_voice:
                    try:
                        for v in SpeechSynthesizer.all_voices:
                            disp = str(getattr(v, "display_name", "") or "").lower()
                            vid = str(getattr(v, "id", "") or "").lower()
                            if want_voice in disp or want_voice == vid:
                                synth.voice = v
                                break
                    except Exception:
                        pass
                try:
                    opts = getattr(synth, "options", None)
                    if opts is not None:
                        if hasattr(opts, "speaking_rate"):
                            opts.speaking_rate = float(eff.get("rate", 1.0))
                        if hasattr(opts, "audio_pitch"):
                            opts.audio_pitch = float(eff.get("pitch", 1.0))
                except Exception:
                    pass
                stream = await synth.synthesize_text_to_stream_async(text)
                player = MediaPlayer()
                player.volume = volume
                player.source = MediaSource.create_from_stream(stream, stream.content_type)
                player.play()

            asyncio.run(_synth())
            return True
        except Exception:
            log.debug("WinRT TTS failed, falling back to pyttsx3", exc_info=True)
            return False

    @staticmethod
    def _speak_pyttsx3(text: str, volume: float, profile: dict[str, Any] | None = None) -> bool:
        eff = normalize_tts_profile(profile)
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("volume", volume)
            want_voice = str(eff.get("voiceName") or "").lower()
            if want_voice:
                try:
                    for v in engine.getProperty("voices") or []:
                        name = str(getattr(v, "name", "") or "").lower()
                        vid = str(getattr(v, "id", "") or "").lower()
                        if want_voice in name or want_voice == vid:
                            engine.setProperty("voice", v.id)
                            break
                except Exception:
                    pass
            try:
                base_rate = float(engine.getProperty("rate") or 200)
                engine.setProperty("rate", int(round(base_rate * float(eff.get("rate", 1.0)))))
            except Exception:
                pass
            engine.say(text)
            engine.runAndWait()
            return True
        except Exception:
            log.debug("pyttsx3 TTS failed, staying silent", exc_info=True)
            return False
