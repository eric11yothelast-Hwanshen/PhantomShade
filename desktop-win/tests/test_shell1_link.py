"""Shell 1 functional tests: token auth, permissions, QR payload, firewall helper,
device.status throttling (#76), link.rtt (#11), and ext/link_ext.py contract.

Zero side effects: uses temporary directories and stubbed sockets/runners.
"""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from phantomshade.audit_log import AuditLog
from phantomshade.ext import link_ext
from phantomshade.firewall_helper import RULE_NAME, allow_firewall_rules, check_firewall
from phantomshade.link_store import LinkStore
from phantomshade.qr_gen import build_pairing_payload, encode_pairing_payload, validate_pairing_payload
from phantomshade.ws_server import CLOSE_CODE_UNAUTHORIZED, WsServer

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


class FakeWebSocket:
    def __init__(self, remote=("192.168.1.50", 54321)):
        self.remote_address = remote
        self.sent: list[dict] = []
        self.closed = False
        self.close_code: int | None = None
        self.close_reason: str = ""

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True
        self.close_code = code
        self.close_reason = reason


def make_env(tmp: Path, auth_mode: str = "strict"):
    store = LinkStore(path=tmp / "link_store.json")
    store.set_auth_mode(auth_mode)
    audit = AuditLog(path=tmp / "audit_log.jsonl")
    commands: list[tuple[str, str]] = []
    bubbles: list[tuple[str, str]] = []
    cfg = {"ws": {"port": 47826, "authMode": auth_mode, "tls": False}, "clipboardSync": True}
    srv = WsServer(
        cfg,
        on_command=lambda text, src: commands.append((text, src)),
        link_store=store,
        audit_log=audit,
        use_tls=False,
    )
    srv.on_bubble = lambda text, level: bubbles.append((text, level))
    return srv, store, audit, commands, bubbles


async def test_auth_cases() -> None:
    print("== #01 WebSocket token auth (strict + compatible) ==")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        srv, store, audit, _, _ = make_env(tmp, auth_mode="strict")
        valid_token = store.pairing_token

        # Case 1: wrong token -> ok:false + close(4001)
        ws1 = FakeWebSocket()
        await srv._handle(ws1, json.dumps({
            "v": 1, "id": "m1", "type": "hello", "ts": 1, "src": "android-app",
            "data": {"deviceId": "dev-1", "device": "Pixel", "token": "deadbeef" * 6},
        }))
        check("wrong token sends hello.ack ok:false", len(ws1.sent) == 1 and ws1.sent[0]["type"] == "hello.ack" and ws1.sent[0]["data"]["ok"] is False)
        check("wrong token closes socket with 4001", ws1.closed and ws1.close_code == CLOSE_CODE_UNAUTHORIZED)
        check("wrong token not in authenticated_clients", ws1 not in srv.authenticated_clients)

        # Case 2: missing token -> rejected
        ws2 = FakeWebSocket()
        await srv._handle(ws2, json.dumps({
            "v": 1, "id": "m2", "type": "hello", "ts": 2, "src": "android-app",
            "data": {"deviceId": "dev-2", "device": "Pixel"},
        }))
        check("missing token sends hello.ack ok:false", len(ws2.sent) == 1 and ws2.sent[0]["data"]["ok"] is False)
        check("missing token closes socket with 4001", ws2.closed and ws2.close_code == CLOSE_CODE_UNAUTHORIZED)

        # Case 3: valid token -> ok:true + authenticated
        ws3 = FakeWebSocket()
        await srv._handle(ws3, json.dumps({
            "v": 1, "id": "m3", "type": "hello", "ts": 3, "src": "android-app",
            "data": {"deviceId": "dev-3", "device": "Pixel 8", "token": valid_token},
        }))
        check("valid token sends hello.ack ok:true", len(ws3.sent) == 1 and ws3.sent[0]["data"]["ok"] is True)
        check("valid token keeps socket open", not ws3.closed)
        check("valid token in authenticated_clients", ws3 in srv.authenticated_clients)
        check("paired device persisted in link_store", store.get_device("dev-3") is not None)

        # Case 4: compatible mode allows missing token (#75)
        srv_compat, _, _, _, _ = make_env(tmp / "compat", auth_mode="compatible")
        ws4 = FakeWebSocket()
        await srv_compat._handle(ws4, json.dumps({
            "v": 1, "id": "m4", "type": "hello", "ts": 4, "src": "android-app",
            "data": {"device": "OldApp"},
        }))
        check("compatible mode allows legacy hello without token", len(ws4.sent) == 1 and ws4.sent[0]["data"]["ok"] is True and not ws4.closed)


async def test_permissions_rtt_and_battery_throttle() -> None:
    print("== #13 permissions, #11 link.rtt, #76 device.status throttling ==")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        srv, store, audit, commands, bubbles = make_env(tmp, auth_mode="strict")
        tok = store.pairing_token
        ws = FakeWebSocket()
        await srv._handle(ws, json.dumps({
            "v": 1, "id": "h1", "type": "hello", "ts": 1, "src": "android-app",
            "data": {"deviceId": "dev-perm", "device": "Pixel 9", "token": tok},
        }))
        ws.sent.clear()

        # #13: Disable allowUrlOpen -> url.open blocked-by-permission
        store.set_permissions("dev-perm", {"allowUrlOpen": False})
        await srv._handle(ws, json.dumps({
            "v": 1, "id": "u1", "type": "url.open", "ts": 2, "src": "android-app",
            "data": {"url": "https://example.com"},
        }))
        check("url.open denied sends error envelope", any(m["type"] == "error" and m["data"]["code"] == "permission_denied" for m in ws.sent))
        recent = audit.query(limit=5, result="blocked-by-permission")
        check("url.open denial recorded in audit log", len(recent) == 1 and recent[0]["type"] == "url.open")

        # #11: link.rtt returns clientTs + serverTs
        ws.sent.clear()
        await srv._handle(ws, json.dumps({
            "v": 1, "id": "r1", "type": "link.rtt", "ts": 100, "src": "android-app",
            "data": {"seq": 7, "clientTs": 123456789},
        }))
        check("link.rtt echoed with serverTs", len(ws.sent) == 1 and ws.sent[0]["type"] == "link.rtt" and ws.sent[0]["data"]["clientTs"] == 123456789 and ws.sent[0]["data"]["serverTs"] > 0)

        # #76: device.status bubble throttling (first shows, +/-2% suppressed, +/-5% or charging flip shows)
        bubbles.clear()
        for bat, chg in [(80, False), (79, False), (77, False), (75, False), (75, True)]:
            await srv._handle(ws, json.dumps({
                "v": 1, "type": "device.status", "ts": 200, "src": "android-app",
                "data": {"device": "Pixel 9", "battery": bat, "charging": chg},
            }))
        check("device.status only bubbles on first, >=5% delta, and charging flip (3 of 5)", len(bubbles) == 3, f"got {len(bubbles)}: {bubbles}")


def test_qr_firewall_and_ext() -> None:
    print("== #05 QR payload, #09 firewall helper, ext/link_ext.py contract ==")
    fp = "a1b2c3d4" * 8
    tok = "0123456789abcdef" * 3
    payload = build_pairing_payload(ip="192.168.1.10", port=47826, fp=fp, token=tok, name="Dev-PC")
    encoded = encode_pairing_payload(ip="192.168.1.10", port=47826, fp=fp, token=tok, name="Dev-PC")
    ok, reason = validate_pairing_payload(encoded)
    check("QR payload validates cleanly", ok and reason == "ok")
    check("QR payload has exact required keys", set(payload.keys()) == {"v", "name", "ip", "port", "fp", "token"})

    bad_ok, bad_reason = validate_pairing_payload(json.dumps({**payload, "port": 80}))
    check("QR validator rejects port < 1024", not bad_ok and bad_reason == "invalid_port")

    # #09 Firewall helper: non-Windows & non-elevated Windows
    fw_linux = check_firewall(47826, 5353, platform_name="linux")
    check("firewall rule name fixed to PhantomShade Link", fw_linux["ruleName"] == RULE_NAME == "PhantomShade Link")
    allow_linux = allow_firewall_rules(47826, 5353, platform_name="linux")
    check("non-Windows allow returns needsAdmin without crashing", allow_linux["ok"] is False and allow_linux["needsAdmin"] is True)

    def fake_denied_runner(cmd, timeout_s):
        return 1, "Access is denied"

    allow_win_denied = allow_firewall_rules(47826, 5353, platform_name="win32", runner=fake_denied_runner)
    check("unprivileged Windows allow reports admin required", allow_win_denied["ok"] is False and allow_win_denied["needsAdmin"] is True)

    # ext contract
    check("EXT_ID == pairing", link_ext.EXT_ID == "pairing")
    check("EXT_TITLE == PhantomShade Pairing", link_ext.EXT_TITLE == "PhantomShade Pairing")
    check("EXT_WINDOW_URL == ui/pairing.html", link_ext.EXT_WINDOW_URL == "ui/pairing.html")
    fake_api = SimpleNamespace(cfg={"ws": {"port": 47826}}, command_handler=None)
    link_ext.install(fake_api)
    for method in (
        "get_pairing_info", "reset_pairing_key", "set_auth_mode",
        "list_paired_devices", "revoke_device", "set_device_permissions",
        "get_firewall_status", "allow_firewall", "get_audit_log", "clear_audit_log",
    ):
        check(f"ext installed {method}", callable(getattr(fake_api, method, None)))


def main() -> int:
    asyncio.run(test_auth_cases())
    asyncio.run(test_permissions_rtt_and_battery_throttle())
    test_qr_firewall_and_ext()
    print(f"\nResult: {passed} passed / {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
