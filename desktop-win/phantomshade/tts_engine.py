"""Offline Text-to-Speech (TTS) feedback engine (#34).

Backend priority on Windows:
1. WinRT SpeechSynthesizer (winrt.windows.media.speechsynthesis / winsdk)
2. pyttsx3 (SAPI5 on Windows, eSpeak/NSSpeech on other platforms)
3. silent (no-op fallback; never crashes)

Always respects Do Not Disturb (cfg.get("dnd")) and per-trigger toggles stored in
voice.json (ttsEnabled, ttsVolume, ttsOnCommandDone, ttsOnError, ttsOnRemoteNotify).
"""
from __future__ import annotations

import logging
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
    """Thread-safe offline TTS speaker with DND & trigger-event gating."""

    def __init__(
        self,
        cfg: dict | None = None,
        voice_cfg: dict | None = None,
        has_winrt: Callable[[], bool] = _probe_winrt,
        has_pyttsx3: Callable[[], bool] = _probe_pyttsx3,
        speaker_fn: Callable[[str, float, str], None] | None = None,
    ) -> None:
        self.cfg = cfg if cfg is not None else {}
        self._voice_cfg = voice_cfg
        self._backend = select_backend(has_winrt=has_winrt, has_pyttsx3=has_pyttsx3)
        self._speaker_fn = speaker_fn
        self._lock = threading.Lock()

    @property
    def backend(self) -> str:
        return self._backend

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

    def speak(self, text: str, event: str = EVENT_COMMAND_DONE, async_mode: bool = True) -> bool:
        """Speak text if enabled and not in DND. Returns True if queued/spoken."""
        clean = (text or "").strip()
        if not clean or not self.should_speak(event):
            return False
        vc = self._get_voice_cfg()
        volume = max(0.0, min(1.0, float(vc.get("ttsVolume", 0.85))))

        if self._speaker_fn is not None:
            self._speaker_fn(clean, volume, self._backend)
            return True

        if self._backend == BACKEND_SILENT:
            return False

        if async_mode:
            t = threading.Thread(
                target=self._speak_sync,
                args=(clean, volume),
                daemon=True,
                name="phantom-tts",
            )
            t.start()
        else:
            self._speak_sync(clean, volume)
        return True

    def _speak_sync(self, text: str, volume: float) -> None:
        with self._lock:
            if self._backend == BACKEND_WINRT:
                if self._speak_winrt(text, volume):
                    return
            if self._backend in (BACKEND_WINRT, BACKEND_PYTTSX3):
                self._speak_pyttsx3(text, volume)

    @staticmethod
    def _speak_winrt(text: str, volume: float) -> bool:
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
    def _speak_pyttsx3(text: str, volume: float) -> bool:
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("volume", volume)
            engine.say(text)
            engine.runAndWait()
            return True
        except Exception:
            log.debug("pyttsx3 TTS failed, staying silent", exc_info=True)
            return False
