"""Dedicated voice & TTS settings stored in %LOCALAPPDATA%/PhantomShade/voice.json.

Owned by Shell 3 so config.py does not need to be modified.
Reads existing voice.enabled / keywordsThreshold keys from cfg.get("voice", {})
while persisting new ASR / TTS / microphone preferences atomically here.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from .config import data_dir

log = logging.getLogger(__name__)

_lock = threading.RLock()

VOICE_DEFAULTS: dict[str, Any] = {
    "deviceIndex": None,  # None = system default microphone
    "keywordsThreshold": 0.25,
    "asrEnabled": True,
    "asrModel": "sensevoice-int8",
    "vadThreshold": 0.5,
    "vadMinSilenceSec": 0.5,
    "vadMinSpeechSec": 0.25,
    "vadMaxSpeechSec": 12.0,
    "ttsEnabled": False,
    "ttsVolume": 0.85,  # 0.0 .. 1.0
    "ttsOnCommandDone": True,
    "ttsOnError": True,
    "ttsOnRemoteNotify": False,
}


def voice_config_path() -> Path:
    return data_dir() / "voice.json"


def _deep_merge(base: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v


def load_voice_config(path: Path | None = None) -> dict[str, Any]:
    cfg = json.loads(json.dumps(VOICE_DEFAULTS))
    p = path or voice_config_path()
    try:
        if p.is_file():
            stored = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                _deep_merge(cfg, stored)
    except Exception:
        log.exception("voice.json load failed, using defaults")
    return cfg


def save_voice_config(cfg: dict[str, Any], path: Path | None = None) -> None:
    """Atomic, thread-safe write to voice.json (temp file + os.replace)."""
    with _lock:
        p = path or voice_config_path()
        tmp: Path | None = None
        try:
            payload = json.dumps(cfg, ensure_ascii=False, indent=2)
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="voice.", suffix=".tmp", dir=str(p.parent)
            )
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, p)
            tmp = None
        except Exception:
            log.exception("voice.json save failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass


def sanitize_voice_patch(patch: dict[str, Any]) -> dict[str, Any]:
    """Validate and clamp a partial voice.json update (#52)."""
    if not isinstance(patch, dict):
        raise ValueError("Voice settings patch must be an object")
    clean: dict[str, Any] = {}
    if "deviceIndex" in patch:
        raw_dev = patch["deviceIndex"]
        if raw_dev in (None, "", "default", -1, "-1"):
            clean["deviceIndex"] = None
        else:
            clean["deviceIndex"] = max(0, int(raw_dev))
    if "keywordsThreshold" in patch:
        clean["keywordsThreshold"] = round(max(0.1, min(0.6, float(patch["keywordsThreshold"]))), 3)
    if "asrEnabled" in patch:
        clean["asrEnabled"] = bool(patch["asrEnabled"])
    if "asrModel" in patch:
        clean["asrModel"] = str(patch["asrModel"] or "sensevoice-int8").strip() or "sensevoice-int8"
    if "vadThreshold" in patch:
        clean["vadThreshold"] = round(max(0.1, min(0.95, float(patch["vadThreshold"]))), 3)
    if "vadMinSilenceSec" in patch:
        clean["vadMinSilenceSec"] = round(max(0.1, min(3.0, float(patch["vadMinSilenceSec"]))), 2)
    if "vadMinSpeechSec" in patch:
        clean["vadMinSpeechSec"] = round(max(0.1, min(2.0, float(patch["vadMinSpeechSec"]))), 2)
    if "vadMaxSpeechSec" in patch:
        clean["vadMaxSpeechSec"] = round(max(2.0, min(60.0, float(patch["vadMaxSpeechSec"]))), 1)
    if "ttsEnabled" in patch:
        clean["ttsEnabled"] = bool(patch["ttsEnabled"])
    if "ttsVolume" in patch:
        clean["ttsVolume"] = round(max(0.0, min(1.0, float(patch["ttsVolume"]))), 2)
    for bkey in ("ttsOnCommandDone", "ttsOnError", "ttsOnRemoteNotify"):
        if bkey in patch:
            clean[bkey] = bool(patch[bkey])
    return clean
