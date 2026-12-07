"""#12 Automated cross-platform protocol consistency test.

Verifies:
1. `shared-protocol/schema/message-v1.json` type enum ==
   `shared-protocol/types/protocol.py` MessageType Literal ==
   `shared-protocol/types/Protocol.kt` MsgType wire strings.
2. Every message type literal referenced in `desktop-win/phantomshade/ws_server.py`
   (envelope("...") / mtype == "...") and
   `android-app/.../link/LinkClient.kt` (when (msg.optString("type")) branches / put("type", "..."))
   is declared in the v1 JSON schema.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "shared-protocol" / "schema" / "message-v1.json"
PY_TYPES_PATH = ROOT / "shared-protocol" / "types" / "protocol.py"
KT_TYPES_PATH = ROOT / "shared-protocol" / "types" / "Protocol.kt"
WS_SERVER_PATH = ROOT / "desktop-win" / "phantomshade" / "ws_server.py"
LINK_CLIENT_PATH = (
    ROOT / "android-app" / "app" / "src" / "main" / "java" / "com" / "hwanshen" / "phantomshade" / "link" / "LinkClient.kt"
)
LINK_PROTOCOL_KT_PATH = (
    ROOT / "android-app" / "app" / "src" / "main" / "java" / "com" / "hwanshen" / "phantomshade" / "link" / "LinkProtocol.kt"
)

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        print(f"  ok  {name}")
        passed += 1
    else:
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))
        failed += 1


def load_schema_types(path: Path = SCHEMA_PATH) -> set[str]:
    schema = json.loads(path.read_text(encoding="utf-8"))
    enum = schema["properties"]["type"]["enum"]
    return set(enum)


def load_python_literal_types(path: Path = PY_TYPES_PATH) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "MessageType":
                    sub = node.value
                    if isinstance(sub, ast.Subscript):
                        sl = sub.slice
                        elts = sl.elts if isinstance(sl, ast.Tuple) else [sl]
                        return {
                            e.value
                            for e in elts
                            if isinstance(e, ast.Constant) and isinstance(e.value, str)
                        }
    raise RuntimeError("MessageType Literal not found in protocol.py")


def load_kotlin_wire_types(path: Path = KT_TYPES_PATH) -> set[str]:
    text = path.read_text(encoding="utf-8")
    # Match `ENUM_NAME -> "wire.string"` inside MsgType
    m = re.search(r"enum\s+class\s+MsgType\s*\{(.*?)\n\}", text, re.S)
    if not m:
        raise RuntimeError("MsgType enum not found in Protocol.kt")
    body = m.group(1)
    return set(re.findall(r'->\s*"([a-z0-9._-]+)"', body))


def load_android_link_protocol_types(path: Path = LINK_PROTOCOL_KT_PATH) -> set[str]:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"enum\s+class\s+MsgType\s*\([^)]*\)\s*\{(.*?);", text, re.S)
    if not m:
        raise RuntimeError("MsgType enum not found in LinkProtocol.kt")
    return set(re.findall(r'[A-Z0-9_]+\s*\(\s*"([a-z0-9._-]+)"\s*\)', m.group(1)))


def scan_ws_server_types(path: Path = WS_SERVER_PATH) -> set[str]:
    text = path.read_text(encoding="utf-8")
    found: set[str] = set()
    # envelope("type", ...)
    found.update(re.findall(r'envelope\(\s*"([a-z0-9._-]+)"', text))
    # mtype == "type"
    found.update(re.findall(r'mtype\s*==\s*"([a-z0-9._-]+)"', text))
    return found


def scan_link_client_types(path: Path = LINK_CLIENT_PATH) -> set[str]:
    text = path.read_text(encoding="utf-8")
    found: set[str] = set()
    # Extract full balanced-brace body of `when (msg.optString("type")) { ... }`
    m = re.search(r'when\s*\(\s*msg\.optString\("type"\)\s*\)\s*\{', text)
    if m:
        depth = 1
        idx = m.end()
        while idx < len(text) and depth > 0:
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        body = text[m.end() : idx - 1]
        found.update(re.findall(r'^\s*"([a-z0-9._-]+)"\s*->', body, re.M))
    # put("type", "foo")
    found.update(re.findall(r'put\(\s*"type"\s*,\s*"([a-z0-9._-]+)"\s*\)', text))
    return found


def main() -> int:
    print("== protocol schema / python / kotlin three-way equality ==")
    schema_types = load_schema_types()
    py_types = load_python_literal_types()
    kt_types = load_kotlin_wire_types()
    android_kt_types = load_android_link_protocol_types()

    check("schema has >= 18 types", len(schema_types) >= 18, f"got {len(schema_types)}")
    check("schema includes command.ack (#74)", "command.ack" in schema_types)
    check("schema includes link.rtt (#11)", "link.rtt" in schema_types)
    check("schema includes error (#02)", "error" in schema_types)
    check(
        "schema == protocol.py MessageType",
        schema_types == py_types,
        f"diff: schema-py={schema_types - py_types}, py-schema={py_types - schema_types}",
    )
    check(
        "schema == Protocol.kt MsgType.wire",
        schema_types == kt_types,
        f"diff: schema-kt={schema_types - kt_types}, kt-schema={kt_types - schema_types}",
    )
    check(
        "schema == Android LinkProtocol.kt MsgType.wire",
        schema_types == android_kt_types,
        f"diff: schema-android={schema_types - android_kt_types}, android-schema={android_kt_types - schema_types}",
    )

    print("== source code literal scan (ws_server.py & LinkClient.kt) ==")
    ws_types = scan_ws_server_types()
    lc_types = scan_link_client_types()
    check("ws_server.py uses >= 8 message types", len(ws_types) >= 8, f"got {sorted(ws_types)}")
    check("LinkClient.kt uses >= 10 message types", len(lc_types) >= 10, f"got {sorted(lc_types)}")

    undeclared_ws = ws_types - schema_types
    undeclared_lc = lc_types - schema_types
    check(
        "all ws_server.py message types declared in schema",
        len(undeclared_ws) == 0,
        f"undeclared: {sorted(undeclared_ws)}",
    )
    check(
        "all LinkClient.kt message types declared in schema",
        len(undeclared_lc) == 0,
        f"undeclared: {sorted(undeclared_lc)}",
    )

    print(f"\nResult: {passed} passed / {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
