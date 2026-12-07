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


DEFAULTS: dict = {
    "x": 120,
    "y": 120,
    # Pet size scale (0.8 / 1.0 / 1.2)
    "petScale": 1.0,
    # Offline voice wake: models are downloaded via scripts/download_models.py
    # (or via the one-click download bubble at startup).
    # Empty path fields = auto-detect sherpa-onnx-kws-* models under models/.
    "voice": {
        "enabled": True,
        "modelsDir": "",
        "tokens": "",
        "encoder": "",
        "decoder": "",
        "keywordsFile": "",
        "keywordsThreshold": 0.25,
        "keywordsScore": 1.0,
        "numTrailingBlanks": 1,
    },
    # Cross-device WebSocket server (Android discovers it via mDNS _phantomshade._tcp.)
    "ws": {
        "enabled": True,
        "host": "0.0.0.0",
        "port": 47826,
    },
    # mDNS LAN broadcast
    "mdns": {
        "enabled": True,
    },
    # Update channel (same policy as PhantomCheck):
    #   stable -> only official releases (releases/latest, non-prerelease)
    #   beta   -> includes prereleases, picks the highest semver
    "update": {
        "channel": "stable",
        "autoCheck": True,
        # v0.4.0 in-app self-update: when a check finds a newer version,
        # start downloading it in the background automatically. The install
        # itself always asks for confirmation ("Restart to update").
        "autoDownload": True,
    },
    # Command input history (up/down arrows in the command box, newest last)
    "commandHistory": [],
    # Do Not Disturb (one-tap DND): bubbles are only recorded to history, never shown
    "dnd": False,
    # Bubble display duration (seconds, 3-20)
    "bubble": {
        "ttlSec": 8,
    },
    # Launch at Windows startup (HKCU Run; the actual registry key is managed
    # by win32_utils, this value stores the user's intent)
    "autostart": False,
    # System tray icon (pystray; auto-degrades when unavailable, hiding disabled)
    "tray": True,
    # Cross-device clipboard sync (default OFF, must be explicitly enabled)
    "clipboardSync": False,
    # Full-screen control console window.
    # showOnStart=False + introShown=False -> the console is opened once on the
    # very first launch (discoverability) and never again automatically.
    "console": {
        "showOnStart": False,
        "introShown": False,
        # v0.5.0 migration marker: v0.4.0 and earlier always persisted
        # showOnStart=true even though the user never chose it.
        "migrated": False,
    },
    # Desktop UI preferences (#39 splash, #45 locale, #46 theme + accent)
    "ui": {
        "locale": "en",
        "theme": "dark",
        "accent": "#2563eb",
        "splash": True,
    },
    # Global hotkey for Command Palette (#43)
    "hotkey": {
        "enabled": True,
        "modifiers": ["alt"],
        "vk": 0x20,
        "label": "Alt+Space",
    },
    # Optional floating mini control dock (#44)
    "miniDock": {
        "enabled": False,
    },
    # One-time onboarding bubbles (firewall hint / welcome hint)
    "hints": {
        "firewallShown": False,
        "welcomeShown": False,
    },
    # If set, /state, /say and /approval require the X-Phantom-Token header
    "token": "",
}


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))  # deep copy
    path = config_path()
    try:
        if path.is_file():
            stored = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                _deep_merge(cfg, stored)
    except Exception:
        log.exception("config load failed, using defaults")
    changed = _migrate(cfg)
    if not cfg.get("token"):
        cfg["token"] = uuid.uuid4().hex
        changed = True
    if changed:
        save_config(cfg)
    return cfg


def _migrate(cfg: dict) -> bool:
    """One-time rewrites of configs written by older versions. Returns True when changed."""
    changed = False
    console = cfg.setdefault("console", {})
    if not console.get("migrated"):
        # v0.4.0 and earlier wrote showOnStart=true into config.json on first
        # run, so every user "had" the maximised console opening on each boot
        # even though nobody chose it. Treat it as "not chosen" once.
        if console.get("showOnStart"):
            console["showOnStart"] = False
        console["migrated"] = True
        changed = True
    return changed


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
