"""Background voice wake + post-wake VAD/ASR closed loop (#29, #30, #31, #85).

API verified against the official k2-fsa/sherpa-onnx examples
(python-api-examples/keyword-spotter-from-microphone.py and vad-asr):
- Uses a SINGLE sounddevice.InputStream (never reopens the mic after wake).
- On keyword hit:
  1. Immediately resets the KWS stream and calls on_keyword(result).
  2. If an offline ASR model is installed (AsrEngine.is_available()), switches the
     same audio loop into VAD recording mode (Silero VAD / VadSegmenter:
     threshold=0.5, min_silence=0.5s, min_speech=0.25s, max_speech=12s).
  3. Sends the completed speech segment to offline ASR (SenseVoice-small / Zipformer)
     and dispatches the recognized text to on_asr_result(text) -> CommandHandler.handle(text, "asr").
  4. If the ASR model is missing, degrades gracefully via on_asr_missing() without crashing.
- #30: Supports deviceIndex selection, list_input_devices(), and 100ms RMS/dB VU meter.
- #85: VoiceController.stop() joins the worker thread (timeout 2.0s) before returning
  so an immediate stop()->start() never double-opens PortAudio InputStream.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .asr_engine import AsrEngine, SAMPLE_RATE, compute_rms, rms_to_db
from .model_downloader import default_models_dir, model_status, resolve_model_paths
from .voice_config import load_voice_config

log = logging.getLogger(__name__)

CHUNK_S = 0.1
STOP_JOIN_TIMEOUT_S = 2.0

# failure reason codes returned by start()
REASON_OK = "ok"
REASON_RUNNING = "running"
REASON_DISABLED = "disabled"
REASON_DEPS = "deps"
REASON_MODEL = "model"
REASON_NO_MIC = "no_mic"


def list_input_devices() -> list[dict[str, Any]]:
    """Return available audio input devices (max_input_channels > 0).

    Returns [] cleanly when sounddevice/PortAudio is unavailable.
    """
    try:
        import sounddevice as sd

        raw_devices = sd.query_devices()
    except Exception:
        return []

    devices: list[dict[str, Any]] = []
    try:
        for idx, dev in enumerate(raw_devices):
            if not isinstance(dev, dict):
                continue
            max_in = int(dev.get("max_input_channels", 0) or 0)
            if max_in > 0:
                devices.append({
                    "index": idx,
                    "name": str(dev.get("name", f"Device {idx}")),
                    "channels": max_in,
                    "defaultSampleRate": float(dev.get("default_samplerate", SAMPLE_RATE) or SAMPLE_RATE),
                })
    except Exception:
        log.debug("list_input_devices iteration failed", exc_info=True)
        return []
    return devices


def probe_microphones(list_fn: Callable[[], list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """Probe available microphone hardware without raising exceptions (#52)."""
    try:
        devs = list_fn() if list_fn is not None else list_input_devices()
    except Exception:
        devs = []
    clean = [d for d in (devs or []) if isinstance(d, dict)]
    return {
        "count": len(clean),
        "available": len(clean) > 0,
        "devices": clean,
    }


class VoiceWakeThread(threading.Thread):
    """Single wake + post-wake VAD/ASR thread (lifecycle managed by VoiceController)."""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
        on_asr_result: Callable[[str], None] | None = None,
        on_asr_missing: Callable[[], None] | None = None,
        on_level: Callable[[float, float], None] | None = None,
        asr_engine: AsrEngine | None = None,
    ) -> None:
        super().__init__(daemon=True, name="phantom-voice")
        self.cfg = cfg.get("voice", {})
        self.on_keyword = on_keyword
        self.on_error = on_error
        self.on_asr_result = on_asr_result
        self.on_asr_missing = on_asr_missing
        self.on_level = on_level
        self.asr_engine = asr_engine
        self._running = threading.Event()
        self.last_message = ""
        self.last_rms: float = 0.0
        self.last_db: float = -60.0
        self._paths: dict[str, Any] = {}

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
        try:
            import sounddevice as sd
            from collections.abc import Sequence

            qfn = getattr(sd, "query_devices", None)
            if callable(qfn):
                raw_devs = qfn()
                if isinstance(raw_devs, Sequence) and not isinstance(raw_devs, (str, bytes)):
                    in_cnt = sum(
                        1
                        for d in raw_devs
                        if isinstance(d, dict) and int(d.get("max_input_channels", 0) or 0) > 0
                    )
                    if in_cnt == 0:
                        self.last_message = "No microphone input device detected"
                        return False, REASON_NO_MIC
        except Exception:
            pass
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

    def _effective_voice_settings(self) -> dict[str, Any]:
        vcfg = load_voice_config()
        # Prefer explicit voice.json values, fallback to config.json voice section
        device_idx = vcfg.get("deviceIndex")
        if device_idx is None:
            device_idx = self.cfg.get("deviceIndex")
        threshold = vcfg.get("keywordsThreshold")
        if threshold is None:
            threshold = self.cfg.get("keywordsThreshold", 0.25)
        return {
            "deviceIndex": device_idx,
            "keywordsThreshold": float(threshold),
            "asrEnabled": bool(vcfg.get("asrEnabled", True)),
            "vadThreshold": float(vcfg.get("vadThreshold", 0.5)),
            "vadMinSilenceSec": float(vcfg.get("vadMinSilenceSec", 0.5)),
            "vadMinSpeechSec": float(vcfg.get("vadMinSpeechSec", 0.25)),
            "vadMaxSpeechSec": float(vcfg.get("vadMaxSpeechSec", 12.0)),
        }

    @staticmethod
    def _check_deps() -> bool:
        try:
            import sherpa_onnx  # noqa: F401
            import sounddevice  # noqa: F401
            return True
        except Exception:
            return False

    def _get_asr_engine(self, settings: dict[str, Any]) -> AsrEngine:
        if self.asr_engine is not None:
            return self.asr_engine
        root = self.cfg.get("modelsDir") or default_models_dir()
        self.asr_engine = AsrEngine(
            models_dir=root,
            vad_threshold=settings["vadThreshold"],
            min_silence_s=settings["vadMinSilenceSec"],
            min_speech_s=settings["vadMinSpeechSec"],
            max_speech_s=settings["vadMaxSpeechSec"],
        )
        return self.asr_engine

    def run(self) -> None:
        try:
            import sherpa_onnx
            import sounddevice as sd
        except Exception:
            return

        settings = self._effective_voice_settings()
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
                keywords_threshold=float(settings["keywordsThreshold"]),
                num_trailing_blanks=int(self.cfg.get("numTrailingBlanks", 1)),
                provider="cpu",
            )
        except Exception:
            log.exception("KeywordSpotter init failed")
            if self.on_error:
                self.on_error("Failed to load the wake model; check the voice paths in config.json")
            return

        log.info(
            "voice wake started (keywords=%s, device=%s, threshold=%.2f)",
            p["keywordsFile"],
            settings["deviceIndex"],
            settings["keywordsThreshold"],
        )
        stream = kws.create_stream()
        chunk = int(CHUNK_S * SAMPLE_RATE)

        asr_active = False
        segmenter = None
        native_vad = None
        asr_started_at = 0.0
        asr_engine = self._get_asr_engine(settings)

        stream_kwargs: dict[str, Any] = {
            "channels": 1,
            "dtype": "float32",
            "samplerate": SAMPLE_RATE,
        }
        if settings["deviceIndex"] is not None:
            stream_kwargs["device"] = int(settings["deviceIndex"])

        try:
            with sd.InputStream(**stream_kwargs) as mic:
                while self._running.is_set():
                    samples, _ = mic.read(chunk)
                    flat = samples.reshape(-1)

                    # #30: live RMS / dB level metering every 100ms chunk
                    rms = compute_rms(flat)
                    db = rms_to_db(rms)
                    self.last_rms = rms
                    self.last_db = db
                    if self.on_level:
                        try:
                            self.on_level(rms, db)
                        except Exception:
                            pass

                    # #29: Post-wake VAD + ASR capture on the SAME InputStream
                    if asr_active:
                        segment: list[float] | None = None
                        if native_vad is not None:
                            try:
                                native_vad.accept_waveform(flat)
                                if not native_vad.empty():
                                    seg_obj = native_vad.front
                                    segment = list(seg_obj.samples)
                                    native_vad.pop()
                                elif (time.monotonic() - asr_started_at) >= settings["vadMaxSpeechSec"]:
                                    native_vad.flush()
                                    if not native_vad.empty():
                                        segment = list(native_vad.front.samples)
                                        native_vad.pop()
                                    asr_active = False
                            except Exception:
                                log.debug("Silero VAD feed failed, switching to energy VAD", exc_info=True)
                                native_vad = None
                        if native_vad is None and segmenter is not None:
                            segment = segmenter.feed(flat)
                            if segmenter.timed_out:
                                asr_active = False

                        if segment:
                            asr_active = False
                            text = asr_engine.transcribe(segment, SAMPLE_RATE)
                            if text:
                                log.info("ASR recognized: %s", text)
                                if self.on_asr_result:
                                    try:
                                        self.on_asr_result(text)
                                    except Exception:
                                        log.exception("on_asr_result callback failed")
                        continue

                    # Normal KWS wake-word detection mode
                    stream.accept_waveform(SAMPLE_RATE, flat)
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

                            # Transition into VAD+ASR recording if enabled & model available
                            if settings["asrEnabled"]:
                                if asr_engine.is_available():
                                    asr_active = True
                                    asr_started_at = time.monotonic()
                                    native_vad = asr_engine.create_native_vad()
                                    segmenter = asr_engine.create_segmenter()
                                elif self.on_asr_missing:
                                    try:
                                        self.on_asr_missing()
                                    except Exception:
                                        log.exception("on_asr_missing callback failed")
        except Exception:
            log.exception("voice loop crashed")
            if self.on_error:
                try:
                    self.on_error("Voice microphone stream stopped unexpectedly; check audio device settings")
                except Exception:
                    pass
        finally:
            self.last_rms = 0.0
            self.last_db = -60.0
            log.info("voice wake stopped")


class VoiceController:
    """Manages the VoiceWakeThread lifecycle (restartable; start() is called by the API after a download)."""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
        on_asr_result: Callable[[str], None] | None = None,
        on_asr_missing: Callable[[], None] | None = None,
        on_level: Callable[[float, float], None] | None = None,
        asr_engine: AsrEngine | None = None,
    ) -> None:
        self.cfg = cfg
        self.on_keyword = on_keyword
        self.on_error = on_error
        self.on_asr_result = on_asr_result
        self.on_asr_missing = on_asr_missing
        self.on_level = on_level
        self.asr_engine = asr_engine
        self._thread: VoiceWakeThread | None = None
        self._lock = threading.Lock()
        self._restart_lock = threading.Lock()
        self._restarting = False
        self._restart_pending = False
        self._last_reload_ok: bool | None = None
        self._last_reload_reason = ""
        self._last_reload_message = ""
        self._last_reload_ts = 0

    def start(self) -> tuple[bool, str, str]:
        """Returns (ok?, reason code, message)."""
        with self._lock:
            if self._thread and self._thread.alive:
                return True, REASON_RUNNING, "already running"
            t = VoiceWakeThread(
                self.cfg,
                self.on_keyword,
                self.on_error,
                on_asr_result=self.on_asr_result,
                on_asr_missing=self.on_asr_missing,
                on_level=self.on_level,
                asr_engine=self.asr_engine,
            )
            ok, reason = t.start_wake()
            if ok:
                self._thread = t
                return True, REASON_OK, "voice wake started"
            return False, reason, t.last_message

    def stop(self, timeout: float = STOP_JOIN_TIMEOUT_S) -> None:
        """Stop the wake thread and join (timeout 2s) to prevent PortAudio busy on immediate restart (#85)."""
        with self._lock:
            t = self._thread
            self._thread = None
        if t is not None:
            t.stop()
            if t.is_alive() and threading.current_thread() is not t:
                t.join(timeout=timeout)

    def restart(self) -> tuple[bool, str, str]:
        """Hot-reload voice wake (e.g. after keywords.txt, deviceIndex, or threshold change)."""
        self.stop()
        return self.start()

    def restart_async(
        self,
        on_done: Callable[[bool, str, str], None] | None = None,
        restart_fn: Callable[[], tuple[bool, str, str]] | None = None,
    ) -> bool:
        """Coalescing non-blocking voice hot-reload on a daemon thread (#52).

        Returns True if a background reload worker was spawned, False if coalesced into
        an already-running reload.
        """
        with self._restart_lock:
            if self._restarting:
                self._restart_pending = True
                return False
            self._restarting = True
            self._restart_pending = False

        fn = restart_fn or self.restart

        def worker() -> None:
            ok, reason, msg = False, "", ""
            try:
                while True:
                    ok, reason, msg = fn()
                    with self._restart_lock:
                        self._last_reload_ok = bool(ok)
                        self._last_reload_reason = str(reason or "")
                        self._last_reload_message = str(msg or "")
                        self._last_reload_ts = int(time.time() * 1000)
                        if self._restart_pending:
                            self._restart_pending = False
                            continue
                        self._restarting = False
                        break
            except Exception as exc:
                log.exception("restart_async worker failed")
                with self._restart_lock:
                    self._last_reload_ok = False
                    self._last_reload_reason = "error"
                    self._last_reload_message = str(exc)
                    self._last_reload_ts = int(time.time() * 1000)
                    self._restart_pending = False
                    self._restarting = False
            if callable(on_done):
                try:
                    on_done(ok, reason, msg)
                except Exception:
                    log.debug("restart_async on_done callback failed", exc_info=True)

        threading.Thread(target=worker, daemon=True, name="phantom-voice-reload").start()
        return True

    def reload_status(self) -> dict[str, Any]:
        with self._restart_lock:
            return {
                "restarting": bool(self._restarting),
                "lastReloadOk": self._last_reload_ok,
                "lastReloadReason": self._last_reload_reason,
                "lastReloadMessage": self._last_reload_message,
                "lastReloadTs": self._last_reload_ts,
            }

    def get_level(self) -> dict[str, float]:
        """Current 100ms microphone RMS & dB level for the VU meter (#30)."""
        t = self._thread
        if t and t.alive:
            return {"rms": round(t.last_rms, 5), "db": round(t.last_db, 1)}
        return {"rms": 0.0, "db": -60.0}

    def list_input_devices(self) -> list[dict[str, Any]]:
        return list_input_devices()

    def status(self) -> dict:
        t = self._thread
        ms = model_status()
        vcfg = load_voice_config()
        mic_probe = probe_microphones(self.list_input_devices)
        return {
            "running": bool(t and t.alive),
            "enabled": bool(self.cfg.get("voice", {}).get("enabled", True)),
            "installed": ms["installed"],
            "verified": ms["verified"],
            "asrInstalled": ms.get("asrInstalled", False),
            "vadInstalled": ms.get("vadInstalled", False),
            "modelsDir": ms["modelsDir"],
            "paths": ms["paths"],
            "deviceIndex": vcfg.get("deviceIndex", self.cfg.get("voice", {}).get("deviceIndex")),
            "keywordsThreshold": vcfg.get("keywordsThreshold", self.cfg.get("voice", {}).get("keywordsThreshold", 0.25)),
            "micCount": mic_probe["count"],
            "noMic": not mic_probe["available"],
            "restarting": bool(self._restarting),
        }
