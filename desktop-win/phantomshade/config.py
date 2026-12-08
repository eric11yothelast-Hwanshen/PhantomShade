"""Configuration load/save: position memory, voice wake settings, WebSocket / mDNS, HTTP token.

v0.5.0:
- save_config is now thread-safe and atomic (temp file + os.replace). Before this,
  the JS bridge, the HTTP server, the WebSocket thread, the tray and the updater
  could all call write_text() on the same path; an interleaved write truncated the
  JSON and the next launch silently fell back to DEFAULTS (lost position, lost
  token, lost settings).
- console.showOnStart now defaults to False; the console opens automatically on
  the first launch only (console.introShown), so an autostarted pet no longer
  throws a maximised window in the user's face on every boot.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

APP_DIR_NAME = "PhantomShade"

# Serialise writers: several threads mutate the same dict and persist it.
_save_lock = threading.RLock()


def data_dir() -> Path:
    """%LOCALAPPDATA%/PhantomShade (fallback: ~/.phantomshade)"""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(base) / APP_DIR_NAME
    if not base or str(Path.home()) == base:
        d = Path.home() / f".{APP_DIR_NAME.lower()}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    """Resolved lazily so tests can point the module at a temp directory."""
    return data_dir() / "config.json"


def log_path() -> Path:
    return data_dir() / "PhantomShade.log"


def history_db_path() -> Path:
    """SQLite notification history database path (%LOCALAPPDATA%/PhantomShade/history.db)."""
    return data_dir() / "history.db"


def exports_dir() -> Path:
    """Directory for exported history JSON and diagnostics ZIP archives."""
    d = data_dir() / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def backgrounds_dir() -> Path:
    """Directory for managed custom SPA background images (#07)."""
    d = data_dir() / "backgrounds"
    d.mkdir(parents=True, exist_ok=True)
    return d


from .config_schema import build_defaults, migrate_and_fill  # noqa: E402

DEFAULTS: dict = build_defaults()


def _detect_system_locale_safe() -> str:
    try:
        from . import i18n

        return i18n.detect_system_locale()
    except Exception:
        return "zh-TW"


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))  # deep copy
    path = config_path()
    raw_stored: dict | None = None
    try:
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                raw_stored = stored
                _deep_merge(cfg, stored)
    except Exception:
        log.exception("config load failed, using defaults")
    changed = migrate_and_fill(
        cfg,
        raw_stored=raw_stored,
        system_locale_fn=_detect_system_locale_safe,
    )
    if not cfg.get("token"):
        cfg["token"] = uuid.uuid4().hex
        changed = True
    if changed:
        save_config(cfg)
    return cfg


def _migrate(cfg: dict) -> bool:
    """Compatibility wrapper around config_schema.migrate_and_fill()."""
    return migrate_and_fill(cfg, system_locale_fn=_detect_system_locale_safe)


def save_config(cfg: dict) -> None:
    """Atomic, thread-safe persist (temp file in the same dir + os.replace)."""
    with _save_lock:
        path = config_path()
        tmp = None
        try:
            payload = json.dumps(cfg, ensure_ascii=False, indent=2)
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="config.", suffix=".tmp", dir=str(path.parent)
            )
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass  # some network/OneDrive volumes reject fsync; the write still landed
            os.replace(tmp, path)
            tmp = None
        except Exception:
            log.exception("config save failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass


def _deep_merge(base: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
