"""#66 Shell 1 Security Test Suite (zero side effects: tempdir + stubbed sockets).

Covers:
- #01 WebSocket token enforcement (wrong token, valid token, missing token)
- #02 Unauthenticated command interception before `hello` (no callback + rejected audit)
- #03 Self-signed TLS certificate generation, reload, SSLContext, and 64-hex SHA-256 fingerprint
- #04/#94 link_store.json atomic writes, upsert/lastSeen, per-device token separation, revocation
- #10 Audit log 500-entry ring buffer cap and valid standalone JSONL lines
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import tempfile
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from phantomshade.audit_log import AuditLog
from phantomshade.link_store import LinkStore
from phantomshade.tls_cert import compute_pem_fingerprint, load_or_create_tls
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


class StubWs:
    def __init__(self):
        self.remote_address = ("127.0.0.1", 55555)
        self.sent: list[dict] = []
        self.closed = False
        self.close_code: int | None = None

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True
        self.close_code = code


async def test_unauthenticated_and_auth_enforcement() -> None:
    print("== #01 token auth & #02 unauthenticated command interception ==")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        store = LinkStore(path=tmp / "link_store.json")
        store.set_auth_mode("strict")
        audit = AuditLog(path=tmp / "audit_log.jsonl")
        executed: list[str] = []

        # #94: config.token is different from link_store pairing_token
        cfg = {"token": "http-hook-only-secret", "ws": {"port": 47826, "authMode": "strict", "tls": False}}
        srv = WsServer(
            cfg,
            on_command=lambda text, src: executed.append(text),
            link_store=store,
            audit_log=audit,
            use_tls=False,
        )

        # #02: Send voice.command WITHOUT hello -> must NOT trigger on_command + record rejected audit
        ws_unauth = StubWs()
        await srv._handle(ws_unauth, json.dumps({
            "v": 1, "id": "c1", "type": "voice.command", "ts": 1, "src": "android-app",
            "data": {"text": "open browser", "source": "manual"},
        }))
        check("unauthenticated voice.command does not trigger on_command", len(executed) == 0)
        check("unauthenticated voice.command receives error envelope", len(ws_unauth.sent) == 1 and ws_unauth.sent[0]["type"] == "error")
        rejected_logs = audit.query(limit=10, result="rejected")
        check("unauthenticated voice.command logged as rejected", len(rejected_logs) == 1 and rejected_logs[0]["type"] == "voice.command")

        # #94: Using HTTP hook config.token for WS hello must be REJECTED in strict mode
        ws_hook_tok = StubWs()
        await srv._handle(ws_hook_tok, json.dumps({
            "v": 1, "id": "h0", "type": "hello", "ts": 2, "src": "android-app",
            "data": {"deviceId": "dev-x", "device": "Phone", "token": "http-hook-only-secret"},
        }))
        check("HTTP hook token rejected on WS hello (#94)", ws_hook_tok.closed and ws_hook_tok.close_code == CLOSE_CODE_UNAUTHORIZED)

        # #01: Missing token rejected
        ws_empty = StubWs()
        await srv._handle(ws_empty, json.dumps({
            "v": 1, "id": "h1", "type": "hello", "ts": 3, "src": "android-app",
            "data": {"deviceId": "dev-empty", "device": "Phone", "token": ""},
        }))
        check("empty token rejected + closed 4001", ws_empty.closed and ws_empty.close_code == CLOSE_CODE_UNAUTHORIZED)

        # #01: Valid pairing token accepted -> voice.command succeeds
        ws_ok = StubWs()
        await srv._handle(ws_ok, json.dumps({
            "v": 1, "id": "h2", "type": "hello", "ts": 4, "src": "android-app",
            "data": {"deviceId": "dev-good", "device": "Pixel", "token": store.pairing_token},
        }))
        check("valid token accepted", not ws_ok.closed and ws_ok.sent[-1]["data"]["ok"] is True)
        await srv._handle(ws_ok, json.dumps({
            "v": 1, "id": "c2", "type": "voice.command", "ts": 5, "src": "android-app",
            "data": {"text": "hello pet", "source": "manual"},
        }))
        check("authenticated voice.command executes on_command", executed == ["hello pet"])
        check("command.ack sent after voice.command", any(m["type"] == "command.ack" and m["data"]["ok"] is True for m in ws_ok.sent))


def test_tls_cert_generation() -> None:
    print("== #03 TLS self-signed cert generation & SHA-256 fingerprint ==")
    with tempfile.TemporaryDirectory() as td:
        tls_dir = Path(td) / "tls"
        mat1 = load_or_create_tls(tls_dir=tls_dir, extra_ips=["192.168.1.99"])
        check("cert and key files created", mat1.cert_path.is_file() and mat1.key_path.is_file())
        check("fingerprint is 64 lowercase hex", bool(re.match(r"^[0-9a-f]{64}$", mat1.fingerprint)))
        check("compute_pem_fingerprint matches material", compute_pem_fingerprint(mat1.cert_path.read_bytes()) == mat1.fingerprint)
        ctx = mat1.create_ssl_context()
        check("SSLContext created cleanly", ctx is not None)

        # Reloading returns the exact same fingerprint (no regeneration)
        mat2 = load_or_create_tls(tls_dir=tls_dir)
        check("reload preserves fingerprint", mat2.fingerprint == mat1.fingerprint)
        leftovers = list(tls_dir.glob("*.tmp"))
        check("no temp files left behind", len(leftovers) == 0)


def test_link_store_atomic_and_revocation() -> None:
    print("== #04 link_store.json atomic write, upsert, lastSeen & revocation ==")
    with tempfile.TemporaryDirectory() as td:
        store_path = Path(td) / "link_store.json"
        store = LinkStore(path=store_path)
        rec = store.upsert_device("dev-a", "Pixel 8", token="aabbccdd" * 4, fingerprint="11" * 32, now_ms=1000)
        check("upsert creates device record", rec["deviceId"] == "dev-a" and rec["permBitmask"] == 15)
        check("pairing auto-switches authMode to strict", store.get_auth_mode() == "strict")

        store.update_last_seen("dev-a", now_ms=5000)
        reloaded = LinkStore(path=store_path)
        dev = reloaded.get_device("dev-a")
        check("lastSeen persisted across reload", dev is not None and dev["lastSeen"] == 5000)
        check("no .tmp files left after atomic write", len(list(Path(td).glob("*.tmp"))) == 0)

        removed = reloaded.remove_device("dev-a")
        check("remove_device revokes device", removed and reloaded.get_device("dev-a") is None)
        ok, reason, _ = reloaded.authenticate("dev-a", "Pixel 8", "aabbccdd" * 4)
        check("revoked device token rejected", not ok and reason == "unauthorized")


def test_audit_log_ring_buffer() -> None:
    print("== #10 audit_log.jsonl 500-entry ring buffer cap ==")
    with tempfile.TemporaryDirectory() as td:
        log_path = Path(td) / "audit_log.jsonl"
        audit = AuditLog(path=log_path, max_entries=500)
        for i in range(520):
            audit.record(
                msg_type="voice.command",
                result="allowed",
                device_id="dev-1",
                device_name="Pixel",
                summary=f"cmd-{i}",
                ts=1000 + i,
            )
        raw_lines = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        check("ring buffer capped at 500 lines", len(raw_lines) == 500, f"got {len(raw_lines)}")
        parsed = [json.loads(ln) for ln in raw_lines]
        check("every JSONL line parses independently", len(parsed) == 500)
        check("oldest 20 entries evicted (starts at cmd-20)", parsed[0]["summary"] == "cmd-20")
        check("newest entry is cmd-519", parsed[-1]["summary"] == "cmd-519")
        queried = audit.query(limit=5)
        check("query returns reverse chronological order", queried[0]["summary"] == "cmd-519")


def main() -> int:
    asyncio.run(test_unauthenticated_and_auth_enforcement())
    test_tls_cert_generation()
    test_link_store_atomic_and_revocation()
    test_audit_log_ring_buffer()
    print(f"\nResult: {passed} passed / {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
