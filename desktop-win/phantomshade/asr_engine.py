"""Offline VAD + ASR engine (sherpa-onnx Silero VAD + SenseVoice-small / Zipformer).

Implements #29:
- Pure-logic VadSegmenter (energy/probability frame state machine) for unit-tested
  speech segmentation with configurable threshold (0.5), min_silence (0.5s),
  min_speech (0.25s), and max_speech (12.0s) cap.
- sherpa-onnx VoiceActivityDetector (Silero VAD) + OfflineRecognizer (SenseVoice-small
  int8 preferred, Zipformer transducer fallback).
- Graceful degradation when ASR model or sherpa-onnx is not installed: never crashes,
  reports availability so the UI can show a one-click download prompt.
"""
from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .model_downloader import default_models_dir, resolve_asr_paths, resolve_vad_path

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
DEFAULT_VAD_THRESHOLD = 0.5
DEFAULT_MIN_SILENCE_S = 0.5
DEFAULT_MIN_SPEECH_S = 0.25
DEFAULT_MAX_SPEECH_S = 12.0
DEFAULT_WAIT_SPEECH_TIMEOUT_S = 6.0


def compute_rms(samples: Sequence[float]) -> float:
    """Compute root-mean-square amplitude of float32 PCM samples in [-1.0, 1.0]."""
    n = len(samples)
    if n == 0:
        return 0.0
    total = 0.0
    for s in samples:
        v = float(s)
        total += v * v
    return math.sqrt(total / n)


def rms_to_db(rms: float, floor_db: float = -60.0) -> float:
    """Convert linear RMS [0..1] to decibels in [floor_db, 0.0]."""
    if rms <= 0.0:
        return floor_db
    db = 20.0 * math.log10(rms)
    return max(floor_db, min(0.0, db))


class VadSegmenter:
    """Pure-logic VAD speech-segment state machine.

    Feeds fixed-duration frames (e.g. 0.1s chunks) together with a speech score
    in [0.0, 1.0] (either from Silero VAD probability or normalized frame energy).
    Returns the accumulated speech samples once speech ends (min_silence_s of
    silence after at least min_speech_s of speech) or when max_speech_s is reached.
    """

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        threshold: float = DEFAULT_VAD_THRESHOLD,
        min_silence_s: float = DEFAULT_MIN_SILENCE_S,
        min_speech_s: float = DEFAULT_MIN_SPEECH_S,
        max_speech_s: float = DEFAULT_MAX_SPEECH_S,
        wait_timeout_s: float = DEFAULT_WAIT_SPEECH_TIMEOUT_S,
    ) -> None:
        self.sample_rate = sample_rate
        self.threshold = float(threshold)
        self.min_silence_s = float(min_silence_s)
        self.min_speech_s = float(min_speech_s)
        self.max_speech_s = float(max_speech_s)
        self.wait_timeout_s = float(wait_timeout_s)
        self.reset()

    def reset(self) -> None:
        self._in_speech = False
        self._speech_samples: list[float] = []
        self._speech_dur = 0.0
        self._silence_dur = 0.0
        self._idle_dur = 0.0
        self._timed_out = False

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def timed_out(self) -> bool:
        return self._timed_out

    def feed(
        self,
        samples: Sequence[float],
        speech_prob: float | None = None,
    ) -> list[float] | None:
        """Feed one audio chunk. Returns a completed speech segment (list[float]) or None."""
        n = len(samples)
        if n == 0:
            return None
        dur = n / float(self.sample_rate)
        score = float(speech_prob) if speech_prob is not None else min(1.0, compute_rms(samples) * 5.0)
        is_speech = score >= self.threshold

        if not self._in_speech:
            if is_speech:
                self._in_speech = True
                self._speech_samples = [float(x) for x in samples]
                self._speech_dur = dur
                self._silence_dur = 0.0
                if self._speech_dur >= self.max_speech_s:
                    seg = self._speech_samples
                    self.reset()
                    return seg
            else:
                self._idle_dur += dur
                if self._idle_dur >= self.wait_timeout_s:
                    self._timed_out = True
            return None

        # Currently inside a speech segment
        self._speech_samples.extend(float(x) for x in samples)
        if is_speech:
            self._speech_dur += dur
            self._silence_dur = 0.0
        else:
            self._silence_dur += dur

        total_dur = len(self._speech_samples) / float(self.sample_rate)
        if total_dur >= self.max_speech_s:
            seg = self._speech_samples
            self.reset()
            return seg

        if self._silence_dur >= self.min_silence_s:
            if self._speech_dur >= self.min_speech_s:
                seg = self._speech_samples
                self.reset()
                return seg
            # Too short (noise spike) -> discard and keep waiting
            self._in_speech = False
            self._speech_samples = []
            self._speech_dur = 0.0
            self._silence_dur = 0.0
        return None

    def flush(self) -> list[float] | None:
        """Force-emit any buffered speech >= min_speech_s."""
        if self._in_speech and self._speech_dur >= self.min_speech_s:
            seg = self._speech_samples
            self.reset()
            return seg
        self.reset()
        return None


class AsrEngine:
    """Offline ASR + Silero VAD wrapper around sherpa-onnx.

    Supports dependency injection of a custom recognizer function (e.g. in tests)
    so the wake -> VAD -> ASR -> CommandHandler pipeline can be tested without
    downloading ONNX weights or installing sherpa-onnx.
    """

    def __init__(
        self,
        models_dir: Path | None = None,
        vad_threshold: float = DEFAULT_VAD_THRESHOLD,
        min_silence_s: float = DEFAULT_MIN_SILENCE_S,
        min_speech_s: float = DEFAULT_MIN_SPEECH_S,
        max_speech_s: float = DEFAULT_MAX_SPEECH_S,
        recognizer_fn: Callable[[Sequence[float], int], str] | None = None,
    ) -> None:
        self.models_dir = Path(models_dir) if models_dir else None
        self.vad_threshold = float(vad_threshold)
        self.min_silence_s = float(min_silence_s)
        self.min_speech_s = float(min_speech_s)
        self.max_speech_s = float(max_speech_s)
        self._recognizer_fn = recognizer_fn
        self._recognizer = None
        self._silero_vad = None
        self._loaded = False

    def _root(self) -> Path:
        return self.models_dir or default_models_dir()

    def is_available(self) -> bool:
        """True if an injected recognizer or local ASR model files are ready."""
        if self._recognizer_fn is not None:
            return True
        return resolve_asr_paths(self._root()) is not None

    def has_silero_vad(self) -> bool:
        return resolve_vad_path(self._root()) is not None

    def create_segmenter(self) -> VadSegmenter:
        return VadSegmenter(
            sample_rate=SAMPLE_RATE,
            threshold=self.vad_threshold,
            min_silence_s=self.min_silence_s,
            min_speech_s=self.min_speech_s,
            max_speech_s=self.max_speech_s,
        )

    def _ensure_loaded(self) -> bool:
        if self._recognizer_fn is not None:
            return True
        if self._loaded:
            return self._recognizer is not None
        self._loaded = True
        paths = resolve_asr_paths(self._root())
        if not paths:
            return False
        try:
            import sherpa_onnx
        except Exception:
            log.warning("sherpa_onnx not installed; offline ASR unavailable")
            return False

        try:
            if paths["arch"] == "sensevoice":
                self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                    model=paths["model"],
                    tokens=paths["tokens"],
                    num_threads=2,
                    use_itn=True,
                    provider="cpu",
                )
            else:
                self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
                    encoder=paths["encoder"],
                    decoder=paths["decoder"],
                    joiner=paths["joiner"],
                    tokens=paths["tokens"],
                    num_threads=2,
                    provider="cpu",
                )
            vad_path = paths.get("vadModel") or resolve_vad_path(self._root())
            if vad_path:
                try:
                    vad_cfg = sherpa_onnx.VadModelConfig()
                    vad_cfg.silero_vad.model = vad_path
                    vad_cfg.silero_vad.threshold = self.vad_threshold
                    vad_cfg.silero_vad.min_silence_duration = self.min_silence_s
                    vad_cfg.silero_vad.min_speech_duration = self.min_speech_s
                    vad_cfg.silero_vad.max_speech_duration = self.max_speech_s
                    vad_cfg.sample_rate = SAMPLE_RATE
                    self._silero_vad = sherpa_onnx.VoiceActivityDetector(
                        vad_cfg, buffer_size_in_seconds=self.max_speech_s + 2.0
                    )
                except Exception:
                    log.exception("Silero VAD init failed; falling back to energy VAD")
                    self._silero_vad = None
            log.info("Offline ASR loaded (%s: %s)", paths["arch"], paths["modelDir"])
            return True
        except Exception:
            log.exception("Failed to initialize OfflineRecognizer")
            self._recognizer = None
            return False

    def create_native_vad(self):
        """Return a fresh/reset sherpa-onnx VoiceActivityDetector if available, else None."""
        self._ensure_loaded()
        if self._silero_vad is not None:
            try:
                self._silero_vad.reset()
            except Exception:
                pass
            return self._silero_vad
        return None

    def transcribe(self, samples: Sequence[float], sample_rate: int = SAMPLE_RATE) -> str:
        """Transcribe a speech segment into text. Returns '' when unavailable or empty."""
        if not samples:
            return ""
        if self._recognizer_fn is not None:
            return str(self._recognizer_fn(samples, sample_rate) or "").strip()
        if not self._ensure_loaded() or self._recognizer is None:
            return ""
        try:
            stream = self._recognizer.create_stream()
            stream.accept_waveform(sample_rate, samples)
            self._recognizer.decode_stream(stream)
            text = str(getattr(stream.result, "text", "") or "").strip()
            return text
        except Exception:
            log.exception("ASR transcription failed")
            return ""

    def reload(self) -> bool:
        """Reset cached recognizer so newly downloaded models are picked up."""
        self._recognizer = None
        self._silero_vad = None
        self._loaded = False
        return self._ensure_loaded()


def run_asr_session(
    frames: Iterable[Sequence[float]],
    engine: AsrEngine,
    on_result: Callable[[str], None],
    on_missing_model: Callable[[], None] | None = None,
    probs: Iterable[float | None] | None = None,
) -> str:
    """Run a wake -> VAD -> ASR -> callback session over an audio frame stream.

    Gracefully degrades when the ASR model is missing by calling on_missing_model()
    instead of crashing.
    """
    if not engine.is_available():
        if on_missing_model:
            on_missing_model()
        return ""

    segmenter = engine.create_segmenter()
    prob_iter = iter(probs) if probs is not None else None
    segment: list[float] | None = None

    for frame in frames:
        p = next(prob_iter, None) if prob_iter is not None else None
        segment = segmenter.feed(frame, speech_prob=p)
        if segment is not None:
            break
        if segmenter.timed_out:
            break

    if segment is None:
        segment = segmenter.flush()
    if not segment:
        return ""

    text = engine.transcribe(segment, SAMPLE_RATE)
    if text:
        on_result(text)
    return text
