"""Appearance & pet behavior settings persisted in %LOCALAPPDATA%/PhantomShade/appearance.json.

Atomic, thread-safe persistence following config.py's temp-file + os.replace pattern.
Never modifies config.py or config.json schema directly; reads/clamps petScale
compatibly with cfg.get("petScale", 1.0).
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

from .config import data_dir

log = logging.getLogger(__name__)

_save_lock = threading.RLock()

SCALE_MIN = 0.5
SCALE_MAX = 2.5
OPACITY_MIN = 0.2
OPACITY_MAX = 1.0
VALID_MODIFIERS = ("Alt", "Ctrl", "Shift")
VALID_DROP_MODES = ("stay", "edge", "gravity")
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

APPEARANCE_DEFAULTS: dict[str, Any] = {
    "activeSkin": "default",
    "scale": 1.0,
    "flipH": False,
    "idleOpacity": 1.0,
    "hoverOpacity": 1.0,
    "glowColor": "",
    "clickThrough": False,
    "clickThroughModifier": "Alt",
    "walkEnabled": False,
    "sitEnabled": False,
    "dropMode": "stay",
    "idleSleepMin": 10,
    "pomodoroEnabled": False,
    "focusMin": 25,
    "breakMin": 5,
    "soundVolume": 0.7,
    "soundMuted": False,
    "syncToPhone": True,
}


def appearance_path() -> Path:
    """Resolved lazily so tests can redirect data_dir() / LOCALAPPDATA."""
    return data_dir() / "appearance.json"


def clamp_scale(value: Any, default: float = 1.0) -> float:
    """Clamp pet scale to [0.5, 2.5] (#18 / #82)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return round(max(SCALE_MIN, min(SCALE_MAX, v)), 3)


def clamp_opacity(value: Any, default: float = 1.0) -> float:
    """Clamp opacity to [0.2, 1.0]."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:
        return default
    return round(max(OPACITY_MIN, min(OPACITY_MAX, v)), 3)


def clamp_volume(value: Any, default: float = 0.7) -> float:
    """Clamp audio volume to [0.0, 1.0]."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:
        return default
    return round(max(0.0, min(1.0, v)), 3)


def sanitize_glow_color(value: Any) -> str:
    """Accept empty string (use state default) or valid #RGB/#RRGGBB/#RRGGBBAA."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    return s if _HEX_COLOR_RE.match(s) else ""


def sanitize_appearance_patch(patch: dict[str, Any]) -> dict[str, Any]:
    """Validate and clamp a partial appearance update dictionary."""
    out: dict[str, Any] = {}
    if not isinstance(patch, dict):
        return out
    for k, v in patch.items():
        if k == "activeSkin":
            s = str(v or "").strip()
            if s:
                out[k] = s
        elif k == "scale":
            out[k] = clamp_scale(v)
        elif k in ("flipH", "clickThrough", "walkEnabled", "sitEnabled",
                   "pomodoroEnabled", "soundMuted", "syncToPhone"):
            out[k] = bool(v)
        elif k in ("idleOpacity", "hoverOpacity"):
            out[k] = clamp_opacity(v)
        elif k == "glowColor":
            out[k] = sanitize_glow_color(v)
        elif k == "clickThroughModifier":
            s = str(v or "").strip()
            if s in VALID_MODIFIERS:
                out[k] = s
        elif k == "dropMode":
            s = str(v or "").strip().lower()
            if s in VALID_DROP_MODES:
                out[k] = s
        elif k == "idleSleepMin":
            try:
                out[k] = max(0, min(120, int(v)))
            except (TypeError, ValueError):
                pass
        elif k == "focusMin":
            try:
                out[k] = max(1, min(180, int(v)))
            except (TypeError, ValueError):
                pass
        elif k == "breakMin":
            try:
                out[k] = max(1, min(60, int(v)))
            except (TypeError, ValueError):
                pass
        elif k == "soundVolume":
            out[k] = clamp_volume(v)
    return out


def load_appearance(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load appearance.json merged over defaults; falls back to cfg['petScale'] if unset."""
    data = json.loads(json.dumps(APPEARANCE_DEFAULTS))
    path = appearance_path()
    loaded_from_disk = False
    try:
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                data.update(sanitize_appearance_patch(stored))
                loaded_from_disk = True
    except Exception:
        log.exception("appearance load failed, using defaults")

    if not loaded_from_disk and isinstance(cfg, dict) and "petScale" in cfg:
        data["scale"] = clamp_scale(cfg.get("petScale", 1.0))

    return data


def save_appearance(data: dict[str, Any]) -> None:
    """Atomic, thread-safe persist to appearance.json (temp file + os.replace)."""
    with _save_lock:
        path = appearance_path()
        tmp = None
        try:
            clean = json.loads(json.dumps(APPEARANCE_DEFAULTS))
            clean.update(sanitize_appearance_patch(data))
            payload = json.dumps(clean, ensure_ascii=False, indent=2)
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="appearance.", suffix=".tmp", dir=str(path.parent)
            )
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, path)
            tmp = None
        except Exception:
            log.exception("appearance save failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
