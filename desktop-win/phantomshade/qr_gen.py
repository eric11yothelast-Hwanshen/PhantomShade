"""Windows QR pairing payload builder & optional PNG generator (#05).

Design decision (no GUI dependencies):
- The pairing payload contract is a compact JSON object:
    {"v":1,"name":"<hostname>","ip":"<IPv4>","port":47826,"fp":"<64hex>","token":"<hex>"}
- If the optional `qrcode` package (with Pillow) is installed, `generate_qr_png()` returns
  PNG bytes for direct display or base64 embedding.
- Otherwise `pairing.html` renders the QR code natively on a `<canvas>` in pure JS (zero
  extra Python runtime dependencies, keeps the PyInstaller exe lean and avoids GUI libs).
"""
from __future__ import annotations

import base64
import io
import json
import platform
import re
from typing import Any

PAIRING_VERSION = 1

IPV4_RE = re.compile(
    r"^((25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$"
)
FP64_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
TOKEN_HEX_RE = re.compile(r"^[0-9a-fA-F]{16,128}$")


def build_pairing_payload(
    ip: str,
    port: int,
    fp: str,
    token: str,
    name: str | None = None,
    expires_at_ms: int | None = None,
) -> dict[str, Any]:
    """Build a validated v1 QR pairing payload dict.

    #22: `expires_at_ms` (optional, epoch ms) lets the phone reject stale QR codes while
    remaining fully backwards compatible — older phones simply ignore the extra `exp` field.
    """
    host_name = (name if name is not None else platform.node()).strip() or "PhantomShade-PC"
    payload: dict[str, Any] = {
        "v": PAIRING_VERSION,
        "name": host_name[:64],
        "ip": str(ip or "").strip(),
        "port": int(port),
        "fp": str(fp or "").strip().lower(),
        "token": str(token or "").strip().lower(),
    }
    if expires_at_ms is not None:
        payload["exp"] = int(expires_at_ms)
    ok, err = validate_pairing_payload(payload)
    if not ok:
        raise ValueError(f"Invalid pairing payload: {err}")
    return payload


def encode_pairing_payload(
    ip: str,
    port: int,
    fp: str,
    token: str,
    name: str | None = None,
    expires_at_ms: int | None = None,
) -> str:
    """Serialize pairing payload as compact JSON (no whitespace, optimal for QR density)."""
    payload = build_pairing_payload(
        ip=ip, port=port, fp=fp, token=token, name=name, expires_at_ms=expires_at_ms
    )
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def validate_pairing_payload(raw: str | dict[str, Any]) -> tuple[bool, str]:
    """Validate pairing payload matching Android's QrPairingParser rules."""
    if isinstance(raw, str):
        text = raw.strip()
        if not text or len(text) > 2048 or not text.startswith("{"):
            return False, "not_json"
        try:
            obj = json.loads(text)
        except Exception:
            return False, "malformed_json"
        if not isinstance(obj, dict):
            return False, "not_object"
    elif isinstance(raw, dict):
        obj = raw
    else:
        return False, "invalid_type"

    v = obj.get("v")
    if isinstance(v, bool) or not isinstance(v, int):
        return False, "missing_v"
    if v != PAIRING_VERSION:
        return False, "version_mismatch"

    name = obj.get("name")
    if not isinstance(name, str) or not name.strip():
        return False, "missing_name"

    ip = obj.get("ip")
    if not isinstance(ip, str) or not IPV4_RE.match(ip.strip()):
        return False, "invalid_ip"

    port = obj.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not (1024 <= port <= 65535):
        return False, "invalid_port"

    fp = obj.get("fp")
    if not isinstance(fp, str) or not FP64_HEX_RE.match(fp.strip()):
        return False, "invalid_fingerprint"

    token = obj.get("token")
    if not isinstance(token, str) or not TOKEN_HEX_RE.match(token.strip()):
        return False, "invalid_token"

    # #22: optional QR validity deadline (epoch ms); tolerated for backwards compatibility
    exp = obj.get("exp")
    if exp is not None:
        if isinstance(exp, bool) or not isinstance(exp, int) or exp <= 0:
            return False, "invalid_exp"

    return True, "ok"


def generate_qr_png(payload_json: str, box_size: int = 8, border: int = 2) -> bytes | None:
    """Return PNG bytes if the optional `qrcode` library is installed, else None."""
    try:
        import qrcode  # type: ignore[import-not-found]

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=box_size,
            border=border,
        )
        qr.add_data(payload_json)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def generate_qr_png_base64(payload_json: str) -> str | None:
    raw = generate_qr_png(payload_json)
    if raw is None:
        return None
    return base64.b64encode(raw).decode("ascii")
