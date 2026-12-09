"""Unit and UI contract tests for Issue #23 PR 2: Desktop Pet <-> Phone Linked Reactions."""
from __future__ import annotations

import asyncio
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

_TEMP_HOME = tempfile.TemporaryDirectory(prefix="ps_phone_react_")
os.environ["LOCALAPPDATA"] = _TEMP_HOME.name

from phantomshade import i18n  # noqa: E402
from phantomshade.api import PetApi  # noqa: E402
from phantomshade.api_fragments.pet_panel_api import (  # noqa: E402
    build_phone_reaction_payload,
    dispatch_phone_reaction,
)
from phantomshade.commands import CommandHandler  # noqa: E402
from phantomshade.config import DEFAULTS  # noqa: E402
from phantomshade.ws_server import WsServer  # noqa: E402


class _FakeWindow:
    def __init__(self, name: str = "main") -> None:
        self.name = name
        self.scripts: list[str] = []

    def evaluate_js(self, script: str) -> None:
        self.scripts.append(script)


class _FakePetManager:
    def __init__(self, wins: list[_FakeWindow]) -> None:
        self._wins = wins

    def active_windows(self) -> list[_FakeWindow]:
        return list(self._wins)


class _FakeWs:
    def __init__(self, clients: int = 1) -> None:
        self.client_count = clients
        self.broadcasts: list[tuple[str, dict]] = []

    def broadcast(self, mtype: str, data: dict) -> None:
        self.broadcasts.append((mtype, data))


class PetPhoneReactionsTests(unittest.TestCase):
    def setUp(self) -> None:
        i18n.set_locale("zh-TW")

    def test_build_phone_reaction_payload_variants(self) -> None:
        find_p = build_phone_reaction_payload("find_phone", device_name="Poco F7 Ultra", duration_sec=20)
        self.assertEqual(find_p["type"], "phone_reaction")
        self.assertEqual(find_p["event"], "find_phone")
        self.assertEqual(find_p["badge"], "📡")
        self.assertIn("Poco F7 Ultra", find_p["message"])
        self.assertLessEqual(find_p["durationMs"], 8000)

        call_named = build_phone_reaction_payload("incoming_call", caller="Alice", duration_sec=25)
        self.assertEqual(call_named["event"], "incoming_call")
        self.assertEqual(call_named["badge"], "📞")
        self.assertIn("Alice", call_named["message"])

        call_anon = build_phone_reaction_payload("incoming_call", caller="")
        self.assertEqual(call_anon["event"], "incoming_call")
        self.assertTrue(len(call_anon["message"]) > 0)

        ended = build_phone_reaction_payload("call_ended")
        self.assertEqual(ended["event"], "call_ended")
        self.assertEqual(ended["durationMs"], 0)

    def test_dispatch_phone_reaction_pushes_to_all_pet_slots_and_clears(self) -> None:
        win1 = _FakeWindow("slot1")
        win2 = _FakeWindow("slot2")
        fake_api = types.SimpleNamespace(
            window=win1,
            pet_manager=_FakePetManager([win1, win2]),
            _active_phone_event=None,
        )
        payload = dispatch_phone_reaction(fake_api, "find_phone", device_name="Pixel 9", duration_sec=12)
        self.assertEqual(payload["event"], "find_phone")
        self.assertIsNotNone(fake_api._active_phone_event)
        self.assertEqual(len(win1.scripts), 1)
        self.assertEqual(len(win2.scripts), 1)
        self.assertIn("window.Phantom.onInteractionHook", win1.scripts[0])
        self.assertIn("Pixel 9", win2.scripts[0])

        dispatch_phone_reaction(fake_api, "call_ended")
        self.assertIsNone(fake_api._active_phone_event)
        self.assertEqual(len(win1.scripts), 2)
        self.assertIn("call_ended", win1.scripts[1])

    def test_command_handler_find_phone_bilingual_hooks_pet_reaction(self) -> None:
        cfg = copy.deepcopy(DEFAULTS)
        ws = _FakeWs(clients=1)
        srv = mock.MagicMock(name="StateServer")
        events: list[tuple[str, dict]] = []
        handler = CommandHandler(
            srv,
            ws=ws,
            cfg=cfg,
            on_phone_event=lambda ev, meta: events.append((ev, meta)),
        )
        res_zh = handler.handle("找手機", source="pet")
        self.assertEqual(res_zh, "Ringing your phone 🔔 (15s)")
        res_en = handler.handle("find my phone", source="voice")
        self.assertEqual(res_en, "Ringing your phone 🔔 (15s)")

        self.assertEqual(
            ws.broadcasts,
            [
                ("findmyphone.ring", {"durationSec": 15}),
                ("findmyphone.ring", {"durationSec": 15}),
            ],
        )
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0][0], "find_phone")
        self.assertEqual(events[0][1]["durationSec"], 15)

    def test_tools_find_my_phone_triggers_pet_reaction_and_hover_card(self) -> None:
        cfg = copy.deepcopy(DEFAULTS)
        ws = _FakeWs(clients=1)
        srv = mock.MagicMock(name="StateServer")
        win = _FakeWindow("slot1")
        api = PetApi(srv, cfg, command_handler=CommandHandler(srv, ws=ws, cfg=cfg), ws=ws)
        api.attach(win)

        out = json.loads(api.tools_find_my_phone(12))
        self.assertTrue(out["ok"])
        self.assertEqual(ws.broadcasts[-1], ("findmyphone.ring", {"durationSec": 12}))
        self.assertTrue(any("onInteractionHook" in s and "find_phone" in s for s in win.scripts))

        hover = json.loads(api.get_pet_hover_info("connection_battery"))
        self.assertTrue(hover["visible"])
        self.assertEqual(hover["data"]["phoneEvent"]["event"], "find_phone")
        self.assertIn("📡", hover["text"])

        # Expired phone event should clear cleanly
        api._active_phone_event["expiresAt"] = time.time() - 5
        hover_expired = json.loads(api.get_pet_hover_info("connection_battery"))
        self.assertIsNone(hover_expired["data"]["phoneEvent"])

    def test_ws_server_phone_reaction_handlers(self) -> None:
        cfg = copy.deepcopy(DEFAULTS)
        events: list[tuple[str, dict]] = []
        ws_srv = WsServer(
            cfg,
            on_command=lambda *_: "",
            on_phone_event=lambda ev, meta: events.append((ev, meta)),
        )
        meta = {"deviceId": "dev-1", "deviceName": "Poco F7 Ultra"}

        async def _run() -> None:
            await ws_srv._handle_findmyphone_ring(None, "m1", "phone", {"durationSec": 18}, meta)
            await ws_srv._handle_phone_call(None, "m2", "phone", {"state": "ringing", "caller": "Bob"}, meta)
            await ws_srv._handle_phone_call(None, "m3", "phone", {"state": "ended", "caller": "Bob"}, meta)
            await ws_srv._handle_pet_state(None, "m4", "phone", {"state": "incoming_call", "reason": "Mom"}, meta)
            await ws_srv._handle_device_status(
                None, "m5", "phone", {"battery": 88, "charging": True, "callState": "ringing", "caller": "Office"}, meta
            )
            await ws_srv._handle_device_status(
                None, "m6", "phone", {"battery": 88, "charging": True, "callState": "ended"}, meta
            )

        asyncio.run(_run())
        self.assertEqual(
            [e[0] for e in events],
            ["find_phone", "incoming_call", "call_ended", "incoming_call", "incoming_call", "call_ended"],
        )
        self.assertEqual(events[0][1]["deviceName"], "Poco F7 Ultra")
        self.assertEqual(events[1][1]["caller"], "Bob")
        self.assertEqual(events[3][1]["caller"], "Mom")
        self.assertEqual(events[4][1]["caller"], "Office")

    def test_pet_frontend_contract_and_runtime_hook(self) -> None:
        pet_html = (DESKTOP_ROOT / "ui" / "pet.html").read_text(encoding="utf-8")
        pet_css = (DESKTOP_ROOT / "ui" / "pet.css").read_text(encoding="utf-8")
        pet_js = (DESKTOP_ROOT / "ui" / "pet.js").read_text(encoding="utf-8")

        self.assertIn('id="reaction-ring"', pet_html)
        self.assertIn('id="reaction-badge"', pet_html)
        self.assertIn('body[data-reaction="find_phone"]', pet_css)
        self.assertIn('body[data-reaction="incoming_call"]', pet_css)
        self.assertIn("@keyframes sonarRing", pet_css)
        self.assertIn("@keyframes petCallWiggle", pet_css)
        self.assertIn("onInteractionHook", pet_js)
        self.assertLessEqual(pet_js.count("setInterval("), 1, "Do not introduce new setInterval in pet.js")

        node = shutil.which("node")
        if node:
            js_probe = r"""
const fs = require("fs");
const code = fs.readFileSync(process.argv[1], "utf8");
function mkEl(id) {
  const classes = new Set(["hidden"]);
  const listeners = {};
  return {
    id,
    textContent: "",
    innerHTML: "",
    style: { setProperty() {} },
    dataset: {},
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, on) { if (on === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (on) classes.add(c); else classes.delete(c); },
      contains(c) { return classes.has(c); }
    },
    addEventListener(ev, fn) { listeners[ev] = fn; },
    querySelectorAll() { return []; },
    getAttribute() { return ""; },
    setAttribute() {}
  };
}
const els = new Map();
const getEl = (id) => { if (!els.has(id)) els.set(id, mkEl(id)); return els.get(id); };
global.window = {
  pywebview: { api: {
    get_pet_interaction_config: async () => "{}",
    get_appearance: async () => "{}",
    get_active_skin: async () => "{}",
    get_pet_rect: async () => "{}"
  }},
  addEventListener() {},
  removeEventListener() {},
  requestAnimationFrame() { return 1; },
  cancelAnimationFrame() {}
};
global.document = {
  documentElement: { lang: "zh-TW", style: { setProperty() {} } },
  body: { dataset: {}, classList: mkEl("body").classList },
  getElementById: getEl,
  querySelectorAll() { return []; },
  addEventListener() {}
};
global.navigator = { language: "zh-TW" };
eval(code);
if (!global.window.Phantom || typeof global.window.Phantom.onInteractionHook !== "function") {
  throw new Error("missing window.Phantom.onInteractionHook");
}
global.window.Phantom.onInteractionHook({
  type: "phone_reaction",
  event: "find_phone",
  badge: "📡",
  message: "Ringing!",
  durationMs: 4000
});
if (global.document.body.dataset.reaction !== "find_phone") {
  throw new Error("find_phone did not set body.dataset.reaction");
}
if (getEl("reaction-ring").classList.contains("hidden")) {
  throw new Error("reaction-ring stayed hidden");
}
if (getEl("reaction-badge").textContent !== "📡") {
  throw new Error("reaction-badge missing emoji");
}
global.window.Phantom.onInteractionHook({
  type: "phone_reaction",
  event: "incoming_call",
  badge: "📞",
  message: "Alice",
  durationMs: 4000
});
if (global.document.body.dataset.reaction !== "incoming_call") {
  throw new Error("incoming_call did not set body.dataset.reaction");
}
global.window.Phantom.onInteractionHook({
  type: "phone_reaction",
  event: "call_ended"
});
if (global.document.body.dataset.reaction !== undefined) {
  throw new Error("call_ended did not clear body.dataset.reaction");
}
if (!getEl("reaction-ring").classList.contains("hidden")) {
  throw new Error("reaction-ring not re-hidden on call_ended");
}
console.log("OK");
"""
            res = subprocess.run(
                [node, "-e", js_probe, str(DESKTOP_ROOT / "ui" / "pet.js")],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res.returncode, 0, msg=f"stderr: {res.stderr}\nstdout: {res.stdout}")


if __name__ == "__main__":
    unittest.main()
