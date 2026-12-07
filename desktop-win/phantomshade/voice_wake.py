"""Background voice wake: sherpa-onnx open-vocabulary Keyword Spotting + microphone streaming.

API verified against the official k2-fsa/sherpa-onnx examples
(python-api-examples/keyword-spotter-from-microphone.py):

    kws = sherpa_onnx.KeywordSpotter(tokens=..., encoder=..., decoder=...,
                                     joiner=..., keywords_file=...,
                                     num_threads=2, provider="cpu",
                                     keywords_score=1.0, keywords_threshold=0.25,
                                     num_trailing_blanks=1, max_active_paths=4)
    stream = kws.create_stream()
    with sd.InputStream(channels=1, dtype="float32", samplerate=16000) as mic:
        samples, _ = mic.read(1600)              # 0.1s blocking read
        stream.accept_waveform(16000, samples.reshape(-1))
        while kws.is_ready(stream):
            kws.decode_stream(stream)
            result = kws.get_result(stream)
            if result:
                kws.reset_stream(stream)          # must reset immediately after a hit

Model path auto-resolution (model_downloader.resolve_model_paths):
    models/keywords.txt (user-defined wake words, no retraining needed)
Does not crash when the model is missing: start() returns (False, "model"),
and main.py prompts a one-tap download via a bubble approval (api.download_models).
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

from .model_downloader import default_models_dir, resolve_model_paths

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
CHUNK_S = 0.1

# failure reason codes returned by start()
REASON_OK = "ok"
REASON_RUNNING = "running"
REASON_DISABLED = "disabled"
REASON_DEPS = "deps"
REASON_MODEL = "model"


class VoiceWakeThread(threading.Thread):
    """Single wake thread (lifecycle managed by VoiceController, restartable)."""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(daemon=True, name="phantom-voice")
        self.cfg = cfg.get("voice", {})
        self.on_keyword = on_keyword
        self.on_error = on_error
        self._running = threading.Event()
        self.last_message = ""

    @property
    def alive(self) -> bool:
        return self._running.is_set() and self.is_alive()

    def start_wake(self) -> tuple[bool, str]:
        """Returns (ok?, reason code); failure details go into self.last_message."""
        if not self.cfg.get("enabled", True):
            self.last_message = "voice.enabled = false (config.json)"
            return False, REASON_DISABLED
        if not self._check_deps():
            self.last_message = "Missing dependencies: pip install sherpa-onnx sounddevice"
            return False, REASON_DEPS
        paths = self._resolve_paths()
        if paths is None:
            self.last_message = "Wake model not downloaded yet (no sherpa-onnx-kws-* under models/)"
            return False, REASON_MODEL
        self._paths = paths
        self._running.set()
        self.start()
        return True, REASON_OK

    def stop(self) -> None:
        self._running.clear()

    def _resolve_paths(self) -> dict | None:
        v = self.cfg
        # 1) full paths explicitly set in config.json take priority
        if all(v.get(k) for k in ("tokens", "encoder", "decoder", "joiner")):
            return {
                "tokens": v["tokens"],
                "encoder": v["encoder"],
                "decoder": v["decoder"],
                "joiner": v["joiner"],
                "keywordsFile": v.get("keywordsFile", ""),
            }
        # 2) auto-detect under models/ (overridable via voice.modelsDir)
        root = v.get("modelsDir") or default_models_dir()
        return resolve_model_paths(root)

    @staticmethod
    def _check_deps() -> bool:
        try:
            import sherpa_onnx  # noqa: F401
            import sounddevice  # noqa: F401
            return True
        except Exception:
            return False

    def run(self) -> None:
        try:
            import sherpa_onnx
            import sounddevice as sd
        except Exception:
            return

        p = self._paths
        try:
            kws = sherpa_onnx.KeywordSpotter(
                tokens=p["tokens"],
                encoder=p["encoder"],
                decoder=p["decoder"],
                joiner=p["joiner"],
                num_threads=2,
                max_active_paths=4,
                keywords_file=p["keywordsFile"],
                keywords_score=float(self.cfg.get("keywordsScore", 1.0)),
                keywords_threshold=float(self.cfg.get("keywordsThreshold", 0.25)),
                num_trailing_blanks=int(self.cfg.get("numTrailingBlanks", 1)),
                provider="cpu",
            )
        except Exception:
            log.exception("KeywordSpotter init failed")
            if self.on_error:
                self.on_error("Failed to load the wake model; check the voice paths in config.json")
            return

        log.info("voice wake started (keywords=%s)", p["keywordsFile"])
        stream = kws.create_stream()
        chunk = int(CHUNK_S * SAMPLE_RATE)
        try:
            with sd.InputStream(channels=1, dtype="float32", samplerate=SAMPLE_RATE) as mic:
                while self._running.is_set():
                    samples, _ = mic.read(chunk)
                    stream.accept_waveform(SAMPLE_RATE, samples.reshape(-1))
                    while kws.is_ready(stream):
                        kws.decode_stream(stream)
                        result = kws.get_result(stream)
                        if result:
                            kws.reset_stream(stream)  # must reset immediately after a hit
                            log.info("keyword detected: %s", result)
                            try:
                                self.on_keyword(str(result))
                            except Exception:
                                log.exception("on_keyword callback failed")
        except Exception:
            log.exception("voice loop crashed")
        finally:
            log.info("voice wake stopped")


class VoiceController:
    """Manages the VoiceWakeThread lifecycle (restartable; start() is called by the API after a download)."""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.on_keyword = on_keyword
        self.on_error = on_error
        self._thread: VoiceWakeThread | None = None
        self._lock = threading.Lock()

    def start(self) -> tuple[bool, str, str]:
        """Returns (ok?, reason code, message)."""
        with self._lock:
            if self._thread and self._thread.alive:
                return True, REASON_RUNNING, "already running"
            t = VoiceWakeThread(self.cfg, self.on_keyword, self.on_error)
            ok, reason = t.start_wake()
            if ok:
                self._thread = t
                return True, REASON_OK, "voice wake started"
            return False, reason, t.last_message

    def stop(self) -> None:
        with self._lock:
            if self._thread:
                self._thread.stop()
                self._thread = None

    def status(self) -> dict:
        t = self._thread
        from .model_downloader import model_status

        ms = model_status()
        return {
            "running": bool(t and t.alive),
            "enabled": bool(self.cfg.get("voice", {}).get("enabled", True)),
            "installed": ms["installed"],
            "verified": ms["verified"],
            "modelsDir": ms["modelsDir"],
            "paths": ms["paths"],
        }
