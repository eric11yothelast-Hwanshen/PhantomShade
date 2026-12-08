"""Protocol v2 schema & backwards/forward compatibility tests (#85, #102).

Pure Python stdlib Draft-07 schema validator (zero external package requirements)
verifying:
  1. All 6 v2 extension types (`notes.sync`, `todo.sync`, `macro.list`,
     `skin.thumb.sync`, `approval.push`, `clipboard.history`) pass `message-v2.json`
     while invalid payloads are rejected.
  2. All 20 v1 message types validate cleanly under BOTH `message-v1.json` and
     `message-v2.json` (100% backwards compatibility).
  3. Unknown future `type` identifiers pass `message-v2.json` envelope rules AND
     `WsServer._handle()` ignores them safely without crashing (forward compatibility).
  4. `PROTOCOL.md` documents §2.9 (`link.rtt`, `command.ack`, `error`, `macros.sync`)
     and §2.10 (all 6 v2 types, field tables, and sequence flow).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
DESKTOP_ROOT = TESTS_DIR.parent
REPO_ROOT = DESKTOP_ROOT.parent
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))
if str(REPO_ROOT / "shared-protocol" / "types") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "shared-protocol" / "types"))

import protocol as proto_py  # noqa: E402
from phantomshade import config_schema, ws_server  # noqa: E402
from phantomshade.audit_log import AuditLog  # noqa: E402
from phantomshade.link_store import LinkStore  # noqa: E402

SCHEMA_V1_PATH = REPO_ROOT / "shared-protocol" / "schema" / "message-v1.json"
SCHEMA_V2_PATH = REPO_ROOT / "shared-protocol" / "schema" / "message-v2.json"
PROTOCOL_MD_PATH = REPO_ROOT / "shared-protocol" / "PROTOCOL.md"
PROTOCOL_KT_PATH = REPO_ROOT / "shared-protocol" / "types" / "Protocol.kt"


def _matches_type(val: Any, expected_type: str) -> bool:
    if expected_type == "object":
        return isinstance(val, dict)
    if expected_type == "array":
        return isinstance(val, list)
    if expected_type == "string":
        return isinstance(val, str)
    if expected_type == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if expected_type == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if expected_type == "boolean":
        return isinstance(val, bool)
    if expected_type == "null":
        return val is None
    return True


def validate_draft07(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Minimal deterministic JSON Schema Draft-07 validator (pure stdlib)."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum {schema['enum']!r}")

    if "type" in schema:
        t_spec = schema["type"]
        allowed = t_spec if isinstance(t_spec, list) else [t_spec]
        if not any(_matches_type(instance, t) for t in allowed):
            errors.append(f"{path}: expected type {t_spec!r}, got {type(instance).__name__}")
            return errors

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < int(schema["minLength"]):
            errors.append(f"{path}: len {len(instance)} < minLength {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: {instance!r} does not match pattern {schema['pattern']!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        for k, v in instance.items():
            if k in props:
                errors.extend(validate_draft07(v, props[k], f"{path}.{k}"))

    if isinstance(instance, list) and "items" in schema:
        item_schema = schema["items"]
        for idx, item in enumerate(instance):
            errors.extend(validate_draft07(item, item_schema, f"{path}[{idx}]"))

    if "if" in schema and "then" in schema:
        if_errs = validate_draft07(instance, schema["if"], path)
        if not if_errs:
            errors.extend(validate_draft07(instance, schema["then"], path))

    for sub in schema.get("allOf", []):
        errors.extend(validate_draft07(instance, sub, path))

    return errors


def _v1_samples() -> list[dict[str, Any]]:
    base = {"v": 1, "id": "id-1", "ts": 1765080000123, "src": "desktop-win"}
    return [
        {**base, "type": "hello", "src": "android-app", "data": {"deviceId": "d1", "device": "Poco F7", "token": "tok"}},
        {**base, "type": "hello.ack", "data": {"device": "PC", "ok": True, "authMode": "strict"}},
        {**base, "type": "state.sync", "data": {"sessionId": "s1", "state": "coding", "toolPhase": "start", "message": "Edit"}},
        {**base, "type": "bubble.notify", "data": {"text": "Tests passed", "level": "success", "ttlMs": 5000}},
        {**base, "type": "voice.command", "src": "android-app", "dst": "desktop-win", "data": {"text": "open browser", "source": "asr", "confidence": 0.9}},
        {**base, "type": "command.ack", "replyTo": "cmd-1", "data": {"ok": True, "error": ""}},
        {**base, "type": "pet.state", "data": {"state": "sleep", "reason": "user-request", "origin": "desktop"}},
        {**base, "type": "approval.request", "data": {"requestId": "ap-1", "toolName": "run_command", "summary": "ls"}},
        {**base, "type": "approval.response", "src": "android-app", "data": {"requestId": "ap-1", "decision": "allow"}},
        {**base, "type": "ping", "data": {}},
        {**base, "type": "pong", "data": {}},
        {**base, "type": "link.rtt", "src": "android-app", "data": {"seq": 1, "clientTs": 1765080000000}},
        {**base, "type": "error", "data": {"code": "not_authenticated", "message": "hello required", "forType": "note.push"}},
        {**base, "type": "findmyphone.ring", "dst": "android-app", "data": {"durationSec": 30}},
        {**base, "type": "note.push", "dst": "android-app", "data": {"text": "Buy coffee"}},
        {**base, "type": "clipboard.sync", "dst": "android-app", "data": {"text": "hello"}},
        {**base, "type": "url.open", "dst": "android-app", "data": {"url": "https://github.com/eric11yothelast-Hwanshen/PhantomShade"}},
        {**base, "type": "macros.sync", "dst": "android-app", "data": {"macros": [{"id": "m1", "label": "Lock", "trigger": "lock"}]}},
        {**base, "type": "device.status", "src": "android-app", "dst": "desktop-win", "data": {"device": "Poco F7", "battery": 88, "charging": True}},
        {**base, "type": "device.status.request", "dst": "android-app", "data": {}},
    ]


def _v2_samples() -> list[dict[str, Any]]:
    base = {"v": 2, "id": "v2-1", "ts": 1765080100000, "src": "desktop-win", "dst": "android-app"}
    return [
        {
            **base,
            "type": "notes.sync",
            "data": {
                "notes": [{"id": "n1", "content": "Smoke check", "pinned": True, "updatedAt": 1765080099000}],
                "revision": 3,
                "full": False,
            },
        },
        {
            **base,
            "type": "todo.sync",
            "src": "android-app",
            "dst": "desktop-win",
            "data": {
                "todos": [{"id": "t1", "title": "Verify Poco F7", "done": False, "dueAt": None, "priority": "high", "updatedAt": 1765080100000}],
                "revision": 5,
                "full": True,
            },
        },
        {
            **base,
            "type": "macro.list",
            "data": {"macros": [{"id": "m1", "label": "Tests", "trigger": "run tests"}], "updatedAt": 1765080100000},
        },
        {
            **base,
            "type": "skin.thumb.sync",
            "data": {"skinId": "neko", "name": "Neko Pack", "mimeType": "image/png", "thumbBase64": "iVBORw0KGgo="},
        },
        {
            **base,
            "type": "approval.push",
            "data": {"requestId": "ap-9", "toolName": "run_command", "summary": "pytest", "expiresInSec": 45, "source": "agent-hook"},
        },
        {
            **base,
            "type": "clipboard.history",
            "data": {"items": [{"id": "c1", "text": "echo ok", "ts": 1765080100100, "src": "desktop-win"}], "maxItems": 50},
        },
    ]


class _DummyWsConn:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed: list[tuple[int, str]] = []

    async def send(self, payload: str) -> None:
        self.sent.append(payload)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed.append((code, reason))


class TestProtocolV2Compatibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema_v1 = json.loads(SCHEMA_V1_PATH.read_text(encoding="utf-8"))
        cls.schema_v2 = json.loads(SCHEMA_V2_PATH.read_text(encoding="utf-8"))

    def test_v2_schema_declarations_match_python_and_kotlin(self) -> None:
        self.assertEqual(self.schema_v2.get("x-v1Types"), self.schema_v1["properties"]["type"]["enum"])
        self.assertEqual(tuple(self.schema_v2.get("x-v2Types", [])), proto_py.V2_EXTENSION_TYPES)
        kt_text = PROTOCOL_KT_PATH.read_text(encoding="utf-8")
        for t in proto_py.V2_EXTENSION_TYPES:
            self.assertIn(f'"{t}"', kt_text)

    def test_all_6_v2_types_validate_and_reject_bad_payloads(self) -> None:
        samples = _v2_samples()
        self.assertEqual({s["type"] for s in samples}, set(proto_py.V2_EXTENSION_TYPES))
        for msg in samples:
            errs_v2 = validate_draft07(msg, self.schema_v2)
            self.assertEqual(errs_v2, [], msg=f"v2 sample failed: {msg['type']}: {errs_v2}")
            # Also validate with v: 1 envelope (C6 allows v:1 or v:2)
            msg_v1_env = {**msg, "v": 1}
            self.assertEqual(validate_draft07(msg_v1_env, self.schema_v2), [])

        bad_samples = [
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "notes.sync", "data": {}},
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "todo.sync", "data": {"todos": [{"id": "", "title": ""}]}},
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "macro.list", "data": {"macros": [{"id": "m1"}]}},
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "skin.thumb.sync", "data": {"skinId": "", "name": "Neko"}},
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "approval.push", "data": {"requestId": "x", "toolName": "t", "summary": "s", "expiresInSec": 999}},
            {"v": 2, "ts": 1, "src": "desktop-win", "type": "clipboard.history", "data": {"items": [], "maxItems": 9999}},
        ]
        for bad in bad_samples:
            errs = validate_draft07(bad, self.schema_v2)
            self.assertGreater(len(errs), 0, msg=f"bad sample unexpectedly passed: {bad['type']}")

    def test_all_20_v1_types_pass_v1_and_v2_schemas_backwards_compat(self) -> None:
        v1_msgs = _v1_samples()
        self.assertEqual({m["type"] for m in v1_msgs}, set(self.schema_v1["properties"]["type"]["enum"]))
        for msg in v1_msgs:
            e1 = validate_draft07(msg, self.schema_v1)
            e2 = validate_draft07(msg, self.schema_v2)
            self.assertEqual(e1, [], msg=f"v1 schema rejected {msg['type']}: {e1}")
            self.assertEqual(e2, [], msg=f"v2 schema broke backwards compat for {msg['type']}: {e2}")

    def test_unknown_future_type_forward_compatibility(self) -> None:
        future_msg = {
            "v": 2,
            "id": "fut-1",
            "type": "future.telemetry.ping",
            "ts": 1765080200000,
            "src": "android-app",
            "dst": "desktop-win",
            "data": {"experimental": True},
        }
        self.assertEqual(validate_draft07(future_msg, self.schema_v2), [])

        with tempfile.TemporaryDirectory(prefix="ps_proto_v2_") as td:
            tmp = Path(td)
            cfg = config_schema.build_defaults()
            srv = ws_server.WsServer(
                cfg,
                use_tls=False,
                link_store=LinkStore(tmp / "link_store.json"),
                audit_log=AuditLog(tmp / "audit.jsonl"),
            )
            conn = _DummyWsConn()
            srv._clients.add(conn)
            srv._authenticated_clients[conn] = {"deviceId": "dev-1", "deviceName": "Poco F7"}

            async def run_unknown() -> None:
                await srv._handle(conn, json.dumps(future_msg))

            asyncio.run(run_unknown())
            self.assertEqual(conn.closed, [], "unknown type must not disconnect socket")
            self.assertEqual(conn.sent, [], "unknown type should be ignored cleanly")

    def test_protocol_md_documents_29_and_210(self) -> None:
        md = PROTOCOL_MD_PATH.read_text(encoding="utf-8")
        self.assertIn("### 2.9", md)
        self.assertIn("### 2.10", md)
        for v1_extra in ("link.rtt", "command.ack", "error", "macros.sync"):
            self.assertIn(f"`{v1_extra}`", md)
        for v2_type in proto_py.V2_EXTENSION_TYPES:
            self.assertIn(f"`{v2_type}`", md)
        self.assertIn("Sequence Flows", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
