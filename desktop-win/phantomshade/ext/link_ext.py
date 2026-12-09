"""Desktop extension module for cross-device Pairing, Permissions, Firewall & Audit Log.

Ext loader contract (Shell 1 / Shell 4):
- EXT_ID = "pairing"
- EXT_TITLE = "PhantomShade Pairing"
- EXT_WINDOW_URL = "ui/pairing.html"
- install(api): attaches JS-bridge methods onto the PetApi instance without editing api.py/main.py.
"""
from __future__ import annotations

import json
import logging
import platform
import time
import types
from typing import Any

from ..audit_log import AuditLog
from ..firewall_helper import allow_firewall_rules, check_firewall
from ..link_store import LinkStore
from ..netinfo import lan_ip
from ..qr_gen import encode_pairing_payload, generate_qr_png_base64
from ..tls_cert import load_or_create_tls

log = logging.getLogger(__name__)

EXT_ID = "pairing"
EXT_TITLE = "PhantomShade Pairing"
EXT_WINDOW_URL = "ui/pairing.html"

# #22: how long a displayed QR pairing code stays valid before the phone rejects it.
PAIRING_QR_TTL_MS = 10 * 60 * 1000


def _presence_map(api: Any) -> dict[str, dict[str, Any]]:
    ws = _resolve_ws(api)
    if ws is not None and hasattr(ws, "get_device_presence"):
        try:
            data = ws.get_device_presence()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}



def _resolve_ws(api: Any):
    ch = getattr(api, "command_handler", None)
    return getattr(ch, "ws", None) if ch is not None else None


def _resolve_store(api: Any) -> LinkStore:
    ws = _resolve_ws(api)
    if ws is not None and getattr(ws, "link_store", None) is not None:
        return ws.link_store
    cached = getattr(api, "_shell1_link_store", None)
    if cached is None:
        cached = LinkStore()
        api._shell1_link_store = cached
    return cached


def _resolve_audit(api: Any) -> AuditLog:
    ws = _resolve_ws(api)
    if ws is not None and getattr(ws, "audit_log", None) is not None:
        return ws.audit_log
    cached = getattr(api, "_shell1_audit_log", None)
    if cached is None:
        cached = AuditLog()
        api._shell1_audit_log = cached
    return cached


def _resolve_fingerprint(api: Any) -> str:
    ws = _resolve_ws(api)
    if ws is not None and getattr(ws, "tls_fingerprint", ""):
        return str(ws.tls_fingerprint)
    cached = getattr(api, "_shell1_tls_fp", None)
    if cached:
        return str(cached)
    try:
        mat = load_or_create_tls()
        api._shell1_tls_fp = mat.fingerprint
        return mat.fingerprint
    except Exception:
        log.exception("Failed to load/create TLS certificate for pairing")
        return ""


def install(api: Any) -> None:
    """Attach Shell 1 pairing/security JS-bridge methods onto a PetApi instance."""

    def get_pairing_info(self) -> str:
        store = _resolve_store(self)
        ws_cfg = self.cfg.get("ws", {}) if isinstance(self.cfg, dict) else {}
        port = int(ws_cfg.get("port", 47826))
        ip = lan_ip(refresh=True)
        fp = _resolve_fingerprint(self)
        token = store.pairing_token
        hostname = platform.node() or "PhantomShade-PC"
        auth_mode = store.get_auth_mode(self.cfg)

        qr_payload = ""
        qr_png_b64 = None
        payload_error = ""
        now_ms = int(time.time() * 1000)
        qr_expires_at = now_ms + PAIRING_QR_TTL_MS
        try:
            qr_payload = encode_pairing_payload(
                ip=ip,
                port=port,
                fp=fp,
                token=token,
                name=hostname,
                expires_at_ms=qr_expires_at,
            )
            qr_png_b64 = generate_qr_png_base64(qr_payload)
        except Exception as exc:
            payload_error = str(exc)
            qr_expires_at = 0

        ws = _resolve_ws(self)
        connected_ids = sorted(ws.get_connected_device_ids()) if ws is not None else []
        info = {
            "hostname": hostname,
            "lanIp": ip,
            "port": port,
            "fingerprint": fp,
            "pairingToken": token,
            "authMode": auth_mode,
            "qrPayload": qr_payload,
            "qrPngBase64": qr_png_b64,
            "payloadError": payload_error,
            "qrIssuedAt": now_ms,
            "qrExpiresAt": qr_expires_at,
            "qrTtlMs": PAIRING_QR_TTL_MS,
            "connectedDeviceIds": connected_ids,
            "devicePresence": _presence_map(self),
        }
        return json.dumps(info, ensure_ascii=False)

    def reset_pairing_key(self) -> str:
        store = _resolve_store(self)
        store.reset_pairing_key()
        return self.get_pairing_info()

    def set_auth_mode(self, mode: str) -> str:
        store = _resolve_store(self)
        try:
            new_mode = store.set_auth_mode(str(mode or "").strip())
            return json.dumps({"ok": True, "authMode": new_mode}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def list_paired_devices(self) -> str:
        store = _resolve_store(self)
        ws = _resolve_ws(self)
        online_ids = ws.get_connected_device_ids() if ws is not None else set()
        statuses = ws.get_device_statuses() if ws is not None else {}
        presence = _presence_map(self)
        devices = store.list_devices()
        for dev in devices:
            did = dev.get("deviceId", "")
            dev["online"] = did in online_ids
            if did in statuses:
                dev["status"] = statuses[did]
            # #22: expose presence so the UI can show offline reason & time
            p = presence.get(did) if isinstance(presence, dict) else None
            if isinstance(p, dict):
                dev["online"] = bool(p.get("online")) or dev["online"]
                dev["lastConnectedAt"] = int(p.get("lastConnectedAt") or 0)
                dev["lastDisconnectedAt"] = int(p.get("lastDisconnectedAt") or 0)
                dev["lastDisconnectReason"] = str(p.get("lastDisconnectReason") or "")
                dev["presenceLastSeenAt"] = int(p.get("lastSeenAt") or 0)
            # Never expose full token to UI list; show short masked prefix
            tok = str(dev.get("token", ""))
            dev["tokenPreview"] = f"{tok[:6]}…" if len(tok) >= 6 else ""
            dev.pop("token", None)
        return json.dumps(devices, ensure_ascii=False)

    def get_link_status(self) -> str:
        """#22 compact connection status used by the main window status bar & widget card."""
        ws = _resolve_ws(self)
        ws_cfg = self.cfg.get("ws", {}) if isinstance(self.cfg, dict) else {}
        port = int(ws_cfg.get("port", 47826))
        devices = []
        try:
            devices = json.loads(self.list_paired_devices())
        except Exception:
            devices = []
        online = [d for d in devices if d.get("online")]
        presence = _presence_map(self)
        last_reason = ""
        last_at = 0
        for entry in presence.values() if isinstance(presence, dict) else []:
            if not isinstance(entry, dict):
                continue
            at = int(entry.get("lastDisconnectedAt") or 0)
            if at >= last_at and entry.get("lastDisconnectReason"):
                last_at = at
                last_reason = str(entry.get("lastDisconnectReason"))
        payload = {
            "wsEnabled": bool(ws_cfg.get("enabled", True)),
            "port": port,
            "onlineCount": len(online),
            "authenticatedCount": int(getattr(ws, "authenticated_count", 0) or 0)
            if ws is not None
            else 0,
            "devices": devices,
            "lastDisconnectReason": last_reason,
            "lastDisconnectedAt": last_at,
        }
        return json.dumps(payload, ensure_ascii=False)


    def revoke_device(self, device_id: str) -> str:
        store = _resolve_store(self)
        ws = _resolve_ws(self)
        did = str(device_id or "").strip()
        removed = store.remove_device(did)
        disconnected = ws.disconnect_device(did) if (ws is not None and did) else 0
        return json.dumps(
            {"ok": removed, "deviceId": did, "disconnected": disconnected},
            ensure_ascii=False,
        )

    def set_device_permissions(self, device_id: str, perms_json: str) -> str:
        store = _resolve_store(self)
        try:
            patch = json.loads(perms_json) if isinstance(perms_json, str) else dict(perms_json)
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "invalid_permissions"})
            updated = store.set_permissions(str(device_id or "").strip(), patch)
            if updated is None:
                return json.dumps({"ok": False, "error": "device_not_found"})
            updated.pop("token", None)
            return json.dumps({"ok": True, "device": updated}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def get_firewall_status(self) -> str:
        ws_cfg = self.cfg.get("ws", {}) if isinstance(self.cfg, dict) else {}
        port = int(ws_cfg.get("port", 47826))
        return json.dumps(check_firewall(ws_port=port), ensure_ascii=False)

    def allow_firewall(self) -> str:
        ws_cfg = self.cfg.get("ws", {}) if isinstance(self.cfg, dict) else {}
        port = int(ws_cfg.get("port", 47826))
        return json.dumps(allow_firewall_rules(ws_port=port), ensure_ascii=False)

    def get_audit_log(self, limit: int = 100, device_id: str = "") -> str:
        audit = _resolve_audit(self)
        items = audit.query(limit=int(limit or 100), device_id=str(device_id or "").strip() or None)
        return json.dumps(items, ensure_ascii=False)

    def clear_audit_log(self) -> bool:
        try:
            _resolve_audit(self).clear()
            return True
        except Exception:
            log.exception("clear_audit_log failed")
            return False

    methods = {
        "get_pairing_info": get_pairing_info,
        "reset_pairing_key": reset_pairing_key,
        "set_auth_mode": set_auth_mode,
        "list_paired_devices": list_paired_devices,
        "get_link_status": get_link_status,
        "revoke_device": revoke_device,
        "set_device_permissions": set_device_permissions,
        "get_firewall_status": get_firewall_status,
        "allow_firewall": allow_firewall,
        "get_audit_log": get_audit_log,
        "clear_audit_log": clear_audit_log,
    }
    for name, fn in methods.items():
        setattr(api, name, types.MethodType(fn, api))
    log.info("Loaded ext module: %s (%d methods)", EXT_ID, len(methods))
