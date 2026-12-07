"""Configuration load/save: position memory, voice wake settings, WebSocket / mDNS, HTTP token."""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

APP_DIR_NAME = "PhantomShade"


def data_dir() -> Path:
    """%LOCALAPPDATA%/PhantomShade (fallback: ~/.phantomshade)"""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(base) / APP_DIR_NAME
    if not base or str(Path.home()) == base:
        d = Path.home() / f".{APP_DIR_NAME.lower()}"
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = data_dir() / "config.json"

DEFAULTS: dict = {
    "x": 120,
    "y": 120,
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
        "joiner": "",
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
    # Pet size scale (0.8 / 1.0 / 1.2)
    "petScale": 1.0,
    # Launch at Windows startup (HKCU Run; the actual registry key is managed
    # by win32_utils, this value stores the user's intent)
    "autostart": False,
    # System tray icon (pystray; auto-degrades when unavailable, hiding disabled)
    "tray": True,
    # Cross-device clipboard sync (default OFF, must be explicitly enabled)
    "clipboardSync": False,
    # Full-screen control console window
    "console": {
        "showOnStart": True,
    },
    # If set, /state, /say and /approval require the X-Phantom-Token header
    "token": "",
}


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))  # deep copy
    try:
        if CONFIG_PATH.is_file():
            stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            _deep_merge(cfg, stored)
    except Exception:
        log.exception("config load failed, using defaults")
    if not cfg.get("token"):
        cfg["token"] = uuid.uuid4().hex
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        log.exception("config save failed")


def _deep_merge(base: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
