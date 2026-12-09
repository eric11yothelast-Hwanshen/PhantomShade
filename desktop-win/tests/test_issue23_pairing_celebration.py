"""Tests for Issue #23 item 1: QR pairing celebration feedback & toggle."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESKTOP_ROOT = REPO_ROOT / "desktop-win"
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from phantomshade import api as api_mod  # noqa: E402
from phantomshade import config_schema  # noqa: E402
from phantomshade.audit_log import AuditLog  # noqa: E402
from phantomshade.link_store import LinkStore  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402
from phantomshade.ws_server import WsServer, envelope  # noqa: E402


class _FakeWindow:
    def __init__(self) -> None:
        self.scripts: list[str] = []

    def evaluate_js(self, script: str) -> None:
        self.scripts.append(script)


class _FakeWs:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))


class TestIssue23PairingCelebration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_i23_cel_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_schema_default_and_validation(self) -> None:
        cfg = config_schema.build_defaults()
        self.assertIs(config_schema.get_by_path(cfg, "link.celebrationEnabled"), True)
        ok, err, coerced = config_schema.validate_value("link.celebrationEnabled", False)
        self.assertTrue(ok, msg=err)
        self.assertIs(coerced, False)

    def test_trigger_pairing_celebration_respects_toggle(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg, db_path=Path(self._tmp.name) / "hist.db")
        try:
            pa = api_mod.PetApi(srv, cfg)
            pet_win = _FakeWindow()
            toast_win = _FakeWindow()
            main_win = _FakeWindow()
            pa.window = pet_win
            pa.main_window = main_win
            pa.aux_windows["toast"] = toast_win
            pa.on_open_aux_window = lambda wid: toast_win if wid == "toast" else None

            res_on = json.loads(pa.trigger_pairing_celebration("Pixel 9 Pro"))
            self.assertTrue(res_on["ok"])
            self.assertFalse(res_on["skipped"])
            self.assertEqual(res_on["deviceName"], "Pixel 9 Pro")
            self.assertTrue(res_on["toast"]["celebration"])
            self.assertTrue(any("onPairingSuccess" in s for s in pet_win.scripts))
            self.assertTrue(any('"celebration": true' in s for s in toast_win.scripts))
            self.assertTrue(any("phantom.pairing_success" in s for s in main_win.scripts))

            # Disable toggle -> celebratory reaction skipped unless forced
            self.assertTrue(pa.set_setting("link.celebrationEnabled", False))
            pet_win.scripts.clear()
            toast_win.scripts.clear()
            res_off = json.loads(pa.trigger_pairing_celebration("Pixel 9 Pro"))
            self.assertTrue(res_off["ok"])
            self.assertTrue(res_off["skipped"])
            self.assertEqual(res_off["reason"], "disabled")
            self.assertEqual(pet_win.scripts, [])
            self.assertEqual(toast_win.scripts, [])

            # Force still triggers manual preview
            res_force = json.loads(pa.trigger_pairing_celebration("Pixel 9 Pro", True))
            self.assertFalse(res_force["skipped"])
            self.assertTrue(any("onPairingSuccess" in s for s in pet_win.scripts))
        finally:
            srv.stop()

    def test_ws_hello_triggers_on_device_paired_only_on_pairing(self) -> None:
        cfg = config_schema.build_defaults()
        tmp_dir = Path(self._tmp.name)
        store = LinkStore(tmp_dir / "link_security.json")
        audit = AuditLog(tmp_dir / "link_audit.db")
        paired_events: list[dict] = []

        srv = WsServer(
            cfg,
            link_store=store,
            audit_log=audit,
            use_tls=False,
            on_device_paired=lambda info: paired_events.append(info),
        )
        ws_conn = _FakeWs()

        async def _run() -> None:
            # First handshake with current pairing token -> reason == "paired"
            await srv._handle_hello(
                ws_conn,
                "mid-1",
                "android-app",
                {"deviceId": "dev-1", "device": "Poco F7", "token": store.pairing_token},
            )
            self.assertEqual(len(paired_events), 1)
            self.assertEqual(paired_events[0]["reason"], "paired")
            self.assertEqual(paired_events[0]["deviceName"], "Poco F7")

            # Subsequent reconnect using device token -> reason == "paired_device" (no duplicate confetti)
            dev_tok = store.list_devices()[0]["token"]
            await srv._handle_hello(
                ws_conn,
                "mid-2",
                "android-app",
                {"deviceId": "dev-1", "device": "Poco F7", "token": dev_tok},
            )
            self.assertEqual(len(paired_events), 1)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
