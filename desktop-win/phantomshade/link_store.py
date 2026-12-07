"""Trusted device pairing store & per-device permission matrix (#04, #13, #94).

Persists to %LOCALAPPDATA%/PhantomShade/link_store.json via atomic temp-file + os.replace
writes (matching config.py).

Design:
- Keeps cross-device pairing tokens strictly separate from config.json's HTTP hook token (#94).
- Each paired Android device has its own deviceId, name, per-device token, TLS fingerprint,
  pairedAt/lastSeen timestamps, and 4 independent permission switches (also stored as bitmask).
- Auth mode (#01, #75): defaults to "compatible" until the first device pairs (or explicitly
  overridden via cfg["ws"]["authMode"]), then automatically switches to "strict".
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .config import data_dir

log = logging.getLogger(__name__)

# Permission bitmask constants (#04, #13)
PERM_URL_OPEN = 1 << 0
PERM_CLIPBOARD_SYNC = 1 << 1
PERM_VOICE_COMMAND = 1 << 2
PERM_APPROVAL = 1 << 3
PERM_ALL = PERM_URL_OPEN | PERM_CLIPBOARD_SYNC | PERM_VOICE_COMMAND | PERM_APPROVAL

PERMISSION_KEYS: tuple[tuple[str, int], ...] = (
    ("allowUrlOpen", PERM_URL_OPEN),
    ("allowClipboardSync", PERM_CLIPBOARD_SYNC),
    ("allowVoiceCommand", PERM_VOICE_COMMAND),
    ("allowApproval", PERM_APPROVAL),
)

DEFAULT_PERMISSIONS: dict[str, bool] = {
    "allowUrlOpen": True,
    "allowClipboardSync": True,
    "allowVoiceCommand": True,
    "allowApproval": True,
}


def perms_to_bitmask(perms: dict[str, bool]) -> int:
    mask = 0
    for key, bit in PERMISSION_KEYS:
        if perms.get(key, True):
            mask |= bit
    return mask


def bitmask_to_perms(mask: int) -> dict[str, bool]:
    return {key: bool(mask & bit) for key, bit in PERMISSION_KEYS}


def _normalize_permissions(raw: dict[str, Any] | None, bitmask: int | None = None) -> tuple[dict[str, bool], int]:
    if isinstance(raw, dict):
        perms = {key: bool(raw.get(key, True)) for key, _ in PERMISSION_KEYS}
        return perms, perms_to_bitmask(perms)
    if isinstance(bitmask, int):
        perms = bitmask_to_perms(bitmask)
        return perms, perms_to_bitmask(perms)
    perms = dict(DEFAULT_PERMISSIONS)
    return perms, PERM_ALL


def default_link_store_path() -> Path:
    return data_dir() / "link_store.json"


def generate_token(num_bytes: int = 24) -> str:
    """Generate a cryptographically secure lowercase hex token (default 48 hex chars)."""
    return secrets.token_hex(num_bytes)


class LinkStore:
    """Thread-safe, atomically persisted store of trusted paired devices."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path if path is not None else default_link_store_path()
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {
            "version": 1,
            "pairingToken": "",
            "authMode": "compatible",
            "devices": {},
        }
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def pairing_token(self) -> str:
        with self._lock:
            if not self._data.get("pairingToken"):
                self._data["pairingToken"] = generate_token()
                self._save_locked()
            return str(self._data["pairingToken"])

    def load(self) -> None:
        with self._lock:
            changed = False
            if self._path.is_file():
                try:
                    raw = json.loads(self._path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self._data["version"] = int(raw.get("version", 1))
                        self._data["pairingToken"] = str(raw.get("pairingToken", "") or "")
                        mode = str(raw.get("authMode", "compatible") or "compatible")
                        self._data["authMode"] = mode if mode in ("strict", "compatible") else "compatible"
                        devices = raw.get("devices")
                        if isinstance(devices, dict):
                            cleaned: dict[str, dict[str, Any]] = {}
                            for dev_id, entry in devices.items():
                                if not isinstance(entry, dict) or not str(dev_id).strip():
                                    continue
                                perms, mask = _normalize_permissions(
                                    entry.get("permissions"), entry.get("permBitmask")
                                )
                                cleaned[str(dev_id)] = {
                                    "deviceId": str(dev_id),
                                    "name": str(entry.get("name", "Android")),
                                    "token": str(entry.get("token", "")),
                                    "fingerprint": str(entry.get("fingerprint", "")),
                                    "pairedAt": int(entry.get("pairedAt", 0) or 0),
                                    "lastSeen": int(entry.get("lastSeen", 0) or 0),
                                    "permissions": perms,
                                    "permBitmask": mask,
                                }
                            self._data["devices"] = cleaned
                except Exception:
                    log.exception("link_store load failed; initializing fresh store")
            if not self._data.get("pairingToken"):
                self._data["pairingToken"] = generate_token()
                changed = True
            if changed:
                self._save_locked()

    def _save_locked(self) -> None:
        tmp: Path | None = None
        try:
            payload = json.dumps(self._data, ensure_ascii=False, indent=2)
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="link_store.", suffix=".tmp", dir=str(self._path.parent)
            )
            tmp = Path(tmp_name)
            if os.name == "posix":
                try:
                    os.chmod(tmp, 0o600)
                except OSError:
                    pass
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, self._path)
            tmp = None
        except Exception:
            log.exception("link_store save failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass

    def get_auth_mode(self, cfg: dict | None = None) -> str:
        """Resolve effective auth mode: explicit cfg.ws.authMode wins, else link_store.authMode."""
        if isinstance(cfg, dict):
            ws_cfg = cfg.get("ws")
            if isinstance(ws_cfg, dict):
                cfg_mode = ws_cfg.get("authMode")
                if cfg_mode in ("strict", "compatible"):
                    return str(cfg_mode)
        with self._lock:
            mode = str(self._data.get("authMode", "compatible"))
            return mode if mode in ("strict", "compatible") else "compatible"

    def set_auth_mode(self, mode: str) -> str:
        if mode not in ("strict", "compatible"):
            raise ValueError(f"Unsupported authMode: {mode}")
        with self._lock:
            self._data["authMode"] = mode
            self._save_locked()
            return mode

    def reset_pairing_key(self) -> str:
        """Rotate the initial pairing token used in QR codes."""
        with self._lock:
            new_tok = generate_token()
            self._data["pairingToken"] = new_tok
            self._save_locked()
            return new_tok

    def list_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            devs = [json.loads(json.dumps(d)) for d in self._data["devices"].values()]
            devs.sort(key=lambda d: d.get("lastSeen", 0), reverse=True)
            return devs

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        if not device_id:
            return None
        with self._lock:
            dev = self._data["devices"].get(device_id)
            return json.loads(json.dumps(dev)) if dev is not None else None

    def upsert_device(
        self,
        device_id: str,
        name: str,
        token: str | None = None,
        fingerprint: str = "",
        permissions: dict[str, bool] | None = None,
        now_ms: int | None = None,
        auto_strict: bool = True,
    ) -> dict[str, Any]:
        dev_id = str(device_id or "").strip()
        if not dev_id:
            raise ValueError("device_id must not be empty")
        ts = int(now_ms if now_ms is not None else time.time() * 1000)
        with self._lock:
            existing = self._data["devices"].get(dev_id)
            if existing is not None:
                eff_token = str(token) if token else str(existing.get("token") or generate_token())
                eff_fp = fingerprint if fingerprint else str(existing.get("fingerprint", ""))
                perms, mask = _normalize_permissions(
                    permissions if permissions is not None else existing.get("permissions"),
                    existing.get("permBitmask"),
                )
                paired_at = int(existing.get("pairedAt") or ts)
            else:
                eff_token = str(token) if token else generate_token()
                eff_fp = str(fingerprint or "")
                perms, mask = _normalize_permissions(permissions, None)
                paired_at = ts

            record = {
                "deviceId": dev_id,
                "name": (str(name or "Android").strip() or "Android")[:64],
                "token": eff_token,
                "fingerprint": eff_fp,
                "pairedAt": paired_at,
                "lastSeen": ts,
                "permissions": perms,
                "permBitmask": mask,
            }
            self._data["devices"][dev_id] = record
            if auto_strict and self._data.get("authMode") != "strict":
                self._data["authMode"] = "strict"
            self._save_locked()
            return json.loads(json.dumps(record))

    def remove_device(self, device_id: str) -> bool:
        with self._lock:
            removed = self._data["devices"].pop(str(device_id), None)
            if removed is not None:
                self._save_locked()
                return True
            return False

    def update_last_seen(self, device_id: str, now_ms: int | None = None) -> bool:
        with self._lock:
            dev = self._data["devices"].get(str(device_id))
            if dev is None:
                return False
            dev["lastSeen"] = int(now_ms if now_ms is not None else time.time() * 1000)
            self._save_locked()
            return True

    def set_permissions(self, device_id: str, patch: dict[str, bool]) -> dict[str, Any] | None:
        with self._lock:
            dev = self._data["devices"].get(str(device_id))
            if dev is None:
                return None
            current = dict(dev.get("permissions") or DEFAULT_PERMISSIONS)
            for key, _ in PERMISSION_KEYS:
                if key in patch:
                    current[key] = bool(patch[key])
            perms, mask = _normalize_permissions(current, None)
            dev["permissions"] = perms
            dev["permBitmask"] = mask
            self._save_locked()
            return json.loads(json.dumps(dev))

    def get_permissions(self, device_id: str) -> dict[str, bool]:
        with self._lock:
            dev = self._data["devices"].get(str(device_id))
            if dev is None:
                return dict(DEFAULT_PERMISSIONS)
            perms, _ = _normalize_permissions(dev.get("permissions"), dev.get("permBitmask"))
            return perms

    def has_permission(self, device_id: str, perm_key: str) -> bool:
        perms = self.get_permissions(device_id)
        return bool(perms.get(perm_key, True))

    def authenticate(
        self,
        device_id: str,
        device_name: str,
        token: str,
        fingerprint: str = "",
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """Verify device token or initial pairing token.

        Returns (ok, reason, device_record).
        - If device_id is already paired: requires exact match with its per-device token.
        - If device_id is new and token matches pairingToken: auto-pairs the device
          with that token (or existing pairing token) and switches authMode -> strict.
        - Otherwise returns (False, "unauthorized", None).
        """
        tok = str(token or "").strip()
        dev_id = str(device_id or "").strip()
        if not tok:
            return False, "missing_token", None

        with self._lock:
            if dev_id and dev_id in self._data["devices"]:
                existing = self._data["devices"][dev_id]
                stored_tok = str(existing.get("token", ""))
                if stored_tok and hmac.compare_digest(tok, stored_tok):
                    existing["lastSeen"] = int(time.time() * 1000)
                    if device_name:
                        existing["name"] = str(device_name).strip()[:64] or existing["name"]
                    self._save_locked()
                    return True, "paired_device", json.loads(json.dumps(existing))
                # Also allow re-pairing with the current active pairingToken
                pair_tok = str(self._data.get("pairingToken", ""))
                if pair_tok and hmac.compare_digest(tok, pair_tok):
                    rec = self.upsert_device(
                        dev_id, device_name or existing.get("name", "Android"),
                        token=tok, fingerprint=fingerprint, auto_strict=True,
                    )
                    return True, "repaired", rec
                return False, "wrong_token", None

            pair_tok = str(self._data.get("pairingToken", ""))
            if pair_tok and hmac.compare_digest(tok, pair_tok):
                assigned_id = dev_id or f"dev-{secrets.token_hex(6)}"
                rec = self.upsert_device(
                    assigned_id, device_name or "Android",
                    token=tok, fingerprint=fingerprint, auto_strict=True,
                )
                return True, "paired", rec

            # Fallback: check if any paired device matches this token when device_id omitted
            if not dev_id:
                for did, existing in self._data["devices"].items():
                    stored_tok = str(existing.get("token", ""))
                    if stored_tok and hmac.compare_digest(tok, stored_tok):
                        existing["lastSeen"] = int(time.time() * 1000)
                        self._save_locked()
                        return True, "paired_device", json.loads(json.dumps(existing))

            return False, "unauthorized", None
