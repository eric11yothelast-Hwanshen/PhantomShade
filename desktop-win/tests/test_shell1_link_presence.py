"""Shell 1 tests for issue #22 connection UX helpers (QR expiry + phone presence).

Kept side-effect free: no real WsServer instance is created (no LinkStore / audit log I/O),
only the pure helpers and unbound methods are exercised.
"""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from phantomshade.qr_gen import build_pairing_payload, encode_pairing_payload, validate_pairing_payload
from phantomshade.ws_server import WsServer, _presence_disconnect_reason

FP = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
TOKEN = "0123456789abcdef0123456789abcdef"


class QrExpiryTest(unittest.TestCase):
    def test_payload_without_exp_keeps_legacy_key_set(self) -> None:
        payload = build_pairing_payload(ip="192.168.1.10", port=47826, fp=FP, token=TOKEN, name="PC")
        self.assertEqual(set(payload.keys()), {"v", "name", "ip", "port", "fp", "token"})
        ok, reason = validate_pairing_payload(payload)
        self.assertTrue(ok, reason)

    def test_payload_with_exp_round_trips(self) -> None:
        encoded = encode_pairing_payload(
            ip="192.168.1.10", port=47826, fp=FP, token=TOKEN, name="PC", expires_at_ms=1_900_000_000_000
        )
        self.assertIn('"exp":1900000000000', encoded)
        ok, reason = validate_pairing_payload(encoded)
        self.assertTrue(ok, reason)

    def test_invalid_exp_is_rejected(self) -> None:
        bad = {
            "v": 1,
            "name": "PC",
            "ip": "192.168.1.10",
            "port": 47826,
            "fp": FP,
            "token": TOKEN,
            "exp": True,
        }
        ok, reason = validate_pairing_payload(bad)
        self.assertFalse(ok)
        self.assertEqual("invalid_exp", reason)


class _FakeWs:
    def __init__(self, code=None, reason=""):
        self.close_code = code
        self.close_reason = reason


class PresenceTest(unittest.TestCase):
    def _server_like(self):
        fake = types.SimpleNamespace(_device_presence={})
        return fake

    def test_disconnect_reason_classification(self) -> None:
        self.assertEqual("network error", _presence_disconnect_reason(_FakeWs(None)))
        self.assertEqual("unauthorized", _presence_disconnect_reason(_FakeWs(4001)))
        self.assertEqual("phone went away", _presence_disconnect_reason(_FakeWs(1001)))
        self.assertTrue(_presence_disconnect_reason(_FakeWs(1011)).startswith("error"))
        self.assertEqual("closed by phone", _presence_disconnect_reason(_FakeWs(1000)))

    def test_mark_presence_online_then_offline(self) -> None:
        fake = self._server_like()
        WsServer._mark_presence(fake, "dev-1", "Pixel", online=True, now_ms=1000)
        snap = WsServer.get_device_presence(fake)
        self.assertTrue(snap["dev-1"]["online"])
        self.assertEqual(1000, snap["dev-1"]["lastConnectedAt"])
        self.assertEqual("", snap["dev-1"]["lastDisconnectReason"])

        WsServer._mark_presence(fake, "dev-1", "Pixel", online=False, reason="network error", now_ms=2000)
        snap = WsServer.get_device_presence(fake)
        self.assertFalse(snap["dev-1"]["online"])
        self.assertEqual(2000, snap["dev-1"]["lastDisconnectedAt"])
        self.assertEqual("network error", snap["dev-1"]["lastDisconnectReason"])
        # lastSeen survives the disconnect
        self.assertEqual(1000, snap["dev-1"]["lastSeenAt"])

    def test_mark_presence_ignores_blank_device_id(self) -> None:
        fake = self._server_like()
        WsServer._mark_presence(fake, "", "Ghost", online=True, now_ms=10)
        self.assertEqual({}, WsServer.get_device_presence(fake))


if __name__ == "__main__":
    unittest.main(verbosity=2)
