"""Main window size, position & maximized-state persistence (Contract C5 / #01).

Stores `%LOCALAPPDATA%/PhantomShade/window_state.json` atomically so first launch
opens maximized (modeled after PhantomCheck Main.kt rememberWindowState) and
subsequent launches restore the user's saved bounds with 880x560 minimum size.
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

MIN_WIDTH = 880
MIN_HEIGHT = 560
DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 800

_state_lock = threading.RLock()


def window_state_path() -> Path:
    """Resolved lazily so tests can override LOCALAPPDATA / config.data_dir()."""
    return data_dir() / "window_state.json"


def default_window_state() -> dict[str, Any]:
    return {
        "width": DEFAULT_WIDTH,
        "height": DEFAULT_HEIGHT,
        "x": None,
        "y": None,
        "maximized": True,
    }


def _sanitize_window_state(raw: dict[str, Any] | None) -> dict[str, Any]:
    out = default_window_state()
    if not isinstance(raw, dict):
        return out
    try:
        if raw.get("width") is not None:
            out["width"] = max(MIN_WIDTH, min(7680, int(raw["width"])))
    except (TypeError, ValueError):
        pass
    try:
        if raw.get("height") is not None:
            out["height"] = max(MIN_HEIGHT, min(4320, int(raw["height"])))
    except (TypeError, ValueError):
        pass
    for coord in ("x", "y"):
        val = raw.get(coord)
        if val is None:
            out[coord] = None
        else:
            try:
                iv = int(val)
                if -16384 <= iv <= 16384:
                    out[coord] = iv
            except (TypeError, ValueError):
                out[coord] = None
    if "maximized" in raw:
        out["maximized"] = bool(raw.get("maximized"))
    return out


def load_window_state(path: Path | None = None) -> dict[str, Any]:
    """Load persisted main window state; defaults to maximized=True when absent."""
    target = path if path is not None else window_state_path()
    if not target.is_file():
        return default_window_state()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return _sanitize_window_state(raw)
    except Exception:
        log.debug("window_state load failed; falling back to defaults", exc_info=True)
    return default_window_state()


def save_window_state(state: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Atomically persist sanitized window geometry & maximized state."""
    clean = _sanitize_window_state(state)
    with _state_lock:
        target = path if path is not None else window_state_path()
        tmp: Path | None = None
        try:
            payload = json.dumps(clean, ensure_ascii=False, indent=2)
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="window_state.", suffix=".tmp", dir=str(target.parent)
            )
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, target)
            tmp = None
        except Exception:
            log.exception("window_state save failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
    return clean


def capture_window_state(
    window: Any,
    *,
    maximized: bool | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Read geometry from a pywebview window (if available) and persist it."""
    current = load_window_state(path=path)
    if window is not None:
        try:
            w = getattr(window, "width", None)
            h = getattr(window, "height", None)
            x = getattr(window, "x", None)
            y = getattr(window, "y", None)
            if w is not None and int(w) >= MIN_WIDTH:
                current["width"] = int(w)
            if h is not None and int(h) >= MIN_HEIGHT:
                current["height"] = int(h)
            if x is not None:
                current["x"] = int(x)
            if y is not None:
                current["y"] = int(y)
        except Exception:
            pass
    if maximized is not None:
        current["maximized"] = bool(maximized)
    return save_window_state(current, path=path)
