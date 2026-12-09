"""WebSocket cross-device server (shared-protocol v1 + extensible handler registry).

Envelope format per shared-protocol/PROTOCOL.md v1:
    {"v":1, "id":"msg-uuid", "type":"...", "ts":ms, "src":"desktop-win", "data":{...}}

v0.7.0 Security Shell (Shell 1):
- #01 Enforced token auth on `hello` (`strict` vs `compatible` migration mode;
  invalid/missing token in strict mode replies `hello.ack` ok:false + closes with 4001)
- #02 Blocks any command before `hello` authentication completes (replies `error` + audit)
- #03 Self-signed TLS (`wss://`) via `tls_cert.load_or_create_tls()`, logs 64-hex SHA-256 fp
- #04/#94 Per-device tokens stored in `link_store.json` (separate from HTTP hook `config.token`)
- #10 Audit log (`audit_log.jsonl`) on all remote trigger paths
- #11 `link.rtt` (and `ping`/`pong`) latency measurement with server timestamp
- #13 Per-device permission switches (allowUrlOpen / allowClipboardSync / allowVoiceCommand / allowApproval)
- #76 `device.status` bubble throttling (only on >=5% battery delta or charging flip)

v0.8.0 Contract C6 & #99:
- Pluggable message handler registry: `register_handler(msg_type, fn, *, require_auth=True)`
  with all 11 existing v1 message types registered as default handlers.
- Parameterized `link.pingIntervalSec`, `link.pingTimeoutSec`, `link.maxBackoffSec` read from config.

Dependency pin websockets>=12,<13: handler signature is (websocket, path).
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import platform
import threading
import time
import uuid
from typing import Any, Callable

try:
    import websockets
    from websockets.exceptions import ConnectionClosed
except ImportError:  # pragma: no cover - allows pure-logic tests without websockets installed
    websockets = None  # type: ignore[assignment]

    class ConnectionClosed(Exception):
        """Fallback exception when websockets is absent."""

from .audit_log import AuditLog
from .link_store import LinkStore
from .tls_cert import TlsMaterial, load_or_create_tls

log = logging.getLogger(__name__)

WS_PORT = 47826
MAX_MESSAGE_BYTES = 1 << 20  # 1 MB
CLOSE_CODE_UNAUTHORIZED = 4001
CLOSE_CODE_REVOKED = 4003

# Message types that require a completed `hello` handshake (#02)
PROTECTED_TYPES = frozenset(
    {
        "voice.command",
        "url.open",
        "clipboard.sync",
        "approval.response",
        "device.status",
        "pet.state",
        "findmyphone.ring",
        "note.push",
    }
)

# Map message type -> permission key in LinkStore (#13)
PERMISSION_MAP = {
    "url.open": "allowUrlOpen",
    "clipboard.sync": "allowClipboardSync",
    "voice.command": "allowVoiceCommand",
    "approval.response": "allowApproval",
}


def envelope(
    type_: str,
    data: dict,
    src: str = "desktop-win",
    dst: str | None = None,
    reply_to: str | None = None,
) -> dict:
    msg: dict = {
        "v": 1,
        "id": uuid.uuid4().hex,
        "type": type_,
        "ts": int(time.time() * 1000),
        "src": src,
        "data": data,
    }
    if dst:
        msg["dst"] = dst
    if reply_to:
        msg["replyTo"] = reply_to
    return msg


def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return default


def _presence_disconnect_reason(ws: Any) -> str:
    """#22: best-effort human-readable reason for why a phone link dropped."""
    code = getattr(ws, "close_code", None)
    reason = str(getattr(ws, "close_reason", "") or "").strip()
    if code is None:
        return "network error"
    try:
        code_int = int(code)
    except (TypeError, ValueError):
        return "network error"
    if code_int in (4001, 4003):
        return "unauthorized"
    if code_int == 1000:
        return "closed by phone" if not reason else f"closed by phone: {reason}"[:64]
    if code_int == 1001:
        return "phone went away"
    return f"error {code_int}"


class WsServer:
    """Runs an asyncio loop on a background thread; broadcast() is callable from any thread (thread-safe)."""

    def __init__(
        self,
        cfg: dict,
        on_command: Callable[[str, str], None] | None = None,
        on_pet_state: Callable[[str, str], None] | None = None,
        on_approval_response: Callable[[str, str], None] | None = None,
        *,
        link_store: LinkStore | None = None,
        audit_log: AuditLog | None = None,
        tls_material: TlsMaterial | None = None,
        use_tls: bool | None = None,
    ) -> None:
        ws_cfg = cfg.get("ws", {}) if isinstance(cfg, dict) else {}
        link_cfg = cfg.get("link", {}) if isinstance(cfg, dict) else {}
        self.cfg = cfg  # reads clipboardSync / ws.authMode / link.* dynamically
        self.host = str(ws_cfg.get("host", "0.0.0.0"))
        self.port = int(ws_cfg.get("port", link_cfg.get("port", WS_PORT)) or WS_PORT)
        self.ping_interval = _clamp_int(link_cfg.get("pingIntervalSec", 20), 20, 5, 120)
        self.ping_timeout = _clamp_int(link_cfg.get("pingTimeoutSec", 60), 60, 10, 300)
        self.max_backoff_sec = _clamp_int(link_cfg.get("maxBackoffSec", 30), 30, 5, 300)

        # #94: config.token is reserved for local HTTP hooks; WS uses LinkStore per-device tokens
        self.link_store: LinkStore = link_store if link_store is not None else LinkStore()
        self.audit_log: AuditLog = audit_log if audit_log is not None else AuditLog()
        self._use_tls: bool = bool(ws_cfg.get("tls", True)) if use_tls is None else bool(use_tls)
        self.tls_material: TlsMaterial | None = tls_material

        self.on_command = on_command
        self.on_pet_state = on_pet_state
        self.on_approval_response = on_approval_response
        self.on_bubble: Callable[[str, str], None] = lambda text, level: None  # injected by main thread

        self._clients: set = set()
        self._authenticated_clients: dict[Any, dict[str, Any]] = {}
        self._last_device_status: dict[str, tuple[int, bool]] = {}
        self._device_status_map: dict[str, dict[str, Any]] = {}
        self._device_rtt_map: dict[str, dict[str, Any]] = {}
        # #22 connection UX: per-device presence (online + last disconnect reason/time)
        self._device_presence: dict[str, dict[str, Any]] = {}
        self._handlers: dict[str, tuple[Callable[..., Any], bool]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._srv = None
        self._thread: threading.Thread | None = None

        self._register_default_handlers()

    def register_handler(
        self,
        msg_type: str,
        fn: Callable[..., Any],
        *,
        require_auth: bool = True,
    ) -> None:
        """Register (or override) a message handler for `msg_type` (Contract C6).

        Handler signature: `fn(ws, mid, src, data, client_meta)` (sync or async).
        """
        mtype = str(msg_type or "").strip()
        if not mtype:
            raise ValueError("msg_type must not be empty")
        if not callable(fn):
            raise TypeError("handler must be callable")
        self._handlers[mtype] = (fn, bool(require_auth))

    def unregister_handler(self, msg_type: str) -> bool:
        """Remove a registered handler by message type."""
        return self._handlers.pop(str(msg_type or "").strip(), None) is not None

    def list_handlers(self) -> list[str]:
        """Return registered message types in registration order."""
        return list(self._handlers.keys())

    def _register_default_handlers(self) -> None:
        self.register_handler("ping", self._handle_ping, require_auth=False)
        self.register_handler("link.rtt", self._handle_link_rtt, require_auth=False)
        self.register_handler("hello", self._handle_hello_msg, require_auth=False)
        self.register_handler("voice.command", self._handle_voice_command, require_auth=True)
        self.register_handler("approval.response", self._handle_approval_response, require_auth=True)
        self.register_handler("pet.state", self._handle_pet_state, require_auth=True)
        self.register_handler("url.open", self._handle_url_open, require_auth=True)
        self.register_handler("clipboard.sync", self._handle_clipboard_sync, require_auth=True)
        self.register_handler("findmyphone.ring", self._handle_findmyphone_ring, require_auth=True)
        self.register_handler("device.status", self._handle_device_status, require_auth=True)
        self.register_handler("note.push", self._handle_note_push, require_auth=True)

    @property
    def tls_fingerprint(self) -> str:
        if self.tls_material is not None:
            return self.tls_material.fingerprint
        return ""

    @property
    def authenticated_clients(self) -> set:
        return set(self._authenticated_clients.keys())

    @property
    def client_count(self) -> int:
        return len(self._clients)

    @property
    def authenticated_count(self) -> int:
        return len(self._authenticated_clients)

    def get_device_statuses(self) -> dict[str, dict[str, Any]]:
        return dict(self._device_status_map)

    def get_device_presence(self) -> dict[str, dict[str, Any]]:
        """#22: per-device online flag plus last connect/disconnect reason & timestamps."""
        return {did: dict(info) for did, info in self._device_presence.items()}

    def _mark_presence(self, device_id: str, device_name: str, online: bool,
                       reason: str = "", now_ms: int | None = None) -> None:
        did = str(device_id or "").strip()
        if not did:
            return
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        entry = self._device_presence.setdefault(
            did,
            {
                "deviceId": did,
                "name": "",
                "online": False,
                "lastSeenAt": 0,
                "lastConnectedAt": 0,
                "lastDisconnectedAt": 0,
                "lastDisconnectReason": "",
            },
        )
        if device_name:
            entry["name"] = str(device_name)[:64]
        entry["online"] = bool(online)
        if online:
            entry["lastConnectedAt"] = now
            entry["lastSeenAt"] = now
            entry["lastDisconnectReason"] = ""
        else:
            entry["lastDisconnectedAt"] = now
            entry["lastDisconnectReason"] = str(reason or "closed")[:64]

    def get_rtt_summary(self) -> dict[str, dict[str, Any]]:
        return dict(self._device_rtt_map)

    def get_connected_device_ids(self) -> set[str]:
        return {
            str(meta.get("deviceId", ""))
            for meta in self._authenticated_clients.values()
            if meta.get("deviceId")
        }

    def _ensure_tls(self) -> TlsMaterial | None:
        if not self._use_tls:
            return None
        if self.tls_material is None:
            try:
                self.tls_material = load_or_create_tls()
            except Exception:
                log.exception("TLS certificate initialization failed; falling back to plain ws://")
                return None
        return self.tls_material

    # ── lifecycle ───────────────────────────────────────────
    def start(self) -> int:
        if websockets is None:
            raise RuntimeError("websockets package is required to start WsServer")
        mat = self._ensure_tls()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="phantom-ws"
        )
        self._thread.start()
        for _ in range(50):  # wait for the loop to come up
            if self._loop is not None:
                break
            time.sleep(0.1)
        scheme = "wss" if mat is not None else "ws"
        if mat is not None:
            log.info(
                "ws server listening on %s://%s:%s (fingerprint=%s, ping=%ss/%ss)",
                scheme,
                self.host,
                self.port,
                mat.fingerprint,
                self.ping_interval,
                self.ping_timeout,
            )
        else:
            log.info(
                "ws server listening on %s://%s:%s (ping=%ss/%ss)",
                scheme,
                self.host,
                self.port,
                self.ping_interval,
                self.ping_timeout,
            )
        return self.port

    def _run(self) -> None:
        if websockets is None:
            log.error("websockets package unavailable; WsServer cannot listen")
            return
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        async def handler(ws, path):  # websockets>=12,<13 signature
            await self._client_loop(ws)

        ssl_ctx = None
        if self.tls_material is not None:
            try:
                ssl_ctx = self.tls_material.create_ssl_context()
            except Exception:
                log.exception("Failed to create SSLContext; falling back to plain ws://")

        try:
            self._srv = self._loop.run_until_complete(
                websockets.serve(
                    handler,
                    self.host,
                    self.port,
                    ssl=ssl_ctx,
                    ping_interval=self.ping_interval,
                    ping_timeout=self.ping_timeout,
                    max_size=MAX_MESSAGE_BYTES,
                )
            )
            self._loop.run_forever()
        except Exception:
            log.exception("ws server crashed")
        finally:
            if self._srv:
                self._srv.close()
                try:
                    self._loop.run_until_complete(self._srv.wait_closed())
                except Exception:
                    pass
            self._loop.close()

    def stop(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=3.0)

    def disconnect_device(self, device_id: str) -> int:
        """Force-disconnect all active connections belonging to a revoked device (#04)."""
        targets = [
            ws
            for ws, meta in list(self._authenticated_clients.items())
            if meta.get("deviceId") == device_id
        ]
        if not targets:
            return 0
        for ws in targets:
            meta = self._authenticated_clients.pop(ws, None)
            self._clients.discard(ws)
            if meta and meta.get("deviceId"):
                self._mark_presence(
                    str(meta.get("deviceId")),
                    str(meta.get("deviceName", "")),
                    online=False,
                    reason="revoked",
                )
            loop = self._loop
            if loop is not None and loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    self._safe_close(ws, CLOSE_CODE_REVOKED, "revoked"), loop
                )
        return len(targets)

    async def _safe_close(self, ws, code: int, reason: str) -> None:
        try:
            await ws.close(code=code, reason=reason)
        except Exception:
            pass

    # ── client / message handling ────────────────────────────
    async def _client_loop(self, ws) -> None:
        peer = getattr(ws, "remote_address", None)
        self._clients.add(ws)
        log.info("ws client connected: %s (clients=%d)", peer, len(self._clients))
        try:
            async for raw in ws:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                await self._handle(ws, raw)
        except ConnectionClosed:
            pass
        except Exception:
            log.exception("ws client loop error")
        finally:
            meta = self._authenticated_clients.pop(ws, None)
            self._clients.discard(ws)
            if meta and meta.get("deviceId"):
                did = str(meta.get("deviceId"))
                existing = self._device_presence.get(did)
                # A revocation path already marked the device offline with a precise reason
                if not existing or existing.get("online"):
                    self._mark_presence(
                        did,
                        str(meta.get("deviceName", "")),
                        online=False,
                        reason=_presence_disconnect_reason(ws),
                    )
            log.info("ws client disconnected: %s (clients=%d)", peer, len(self._clients))

    async def _send(self, ws, msg: dict) -> None:
        try:
            await ws.send(json.dumps(msg, ensure_ascii=False))
        except Exception:
            log.exception("ws send failed")

    def _auth_mode(self) -> str:
        return self.link_store.get_auth_mode(self.cfg)

    async def _invoke_handler(
        self,
        fn: Callable[..., Any],
        ws: Any,
        mid: str,
        src: str,
        data: dict[str, Any],
        client_meta: dict[str, Any] | None,
    ) -> None:
        res = fn(ws, mid, src, data, client_meta)
        if inspect.isawaitable(res):
            await res

    async def _handle(self, ws, raw: str) -> None:
        try:
            msg = json.loads(raw)
            if not isinstance(msg, dict):
                return
        except Exception:
            log.debug("ws non-JSON message dropped")
            return

        mtype = str(msg.get("type", ""))
        mid = str(msg.get("id", ""))
        data = msg.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        src = str(msg.get("src", "unknown"))

        entry = self._handlers.get(mtype)

        # ── 1. Pre-auth handlers (ping / link.rtt / hello) ───
        if mtype == "ping" or mtype == "link.rtt" or mtype == "hello" or (entry is not None and not entry[1]):
            if entry is not None and not entry[1]:
                await self._invoke_handler(entry[0], ws, mid, src, data, self._authenticated_clients.get(ws))
                return

        # ── 2. Unauthenticated command gate (#02) ────────────
        client_meta = self._authenticated_clients.get(ws)
        if client_meta is None:
            if mtype in PROTECTED_TYPES or mtype:
                self.audit_log.record(
                    msg_type=mtype,
                    result="rejected",
                    device_id="",
                    device_name=src,
                    summary="unauthenticated command before hello",
                )
                await self._send(
                    ws,
                    envelope(
                        "error",
                        {
                            "code": "not_authenticated",
                            "message": "hello handshake required",
                            "forType": mtype,
                        },
                        reply_to=mid or None,
                    ),
                )
            return

        dev_id = str(client_meta.get("deviceId", ""))
        dev_name = str(client_meta.get("deviceName", src))

        # Update lastSeen on activity
        if dev_id:
            self.link_store.update_last_seen(dev_id)
            presence = self._device_presence.get(dev_id)
            if presence is not None:
                presence["lastSeenAt"] = int(time.time() * 1000)

        # ── 3. Per-device permission matrix (#13) ────────────
        perm_key = PERMISSION_MAP.get(mtype)
        if perm_key and dev_id and not self.link_store.has_permission(dev_id, perm_key):
            self.audit_log.record(
                msg_type=mtype,
                result="blocked-by-permission",
                device_id=dev_id,
                device_name=dev_name,
                summary=f"blocked by {perm_key}=false",
            )
            await self._send(
                ws,
                envelope(
                    "error",
                    {
                        "code": "permission_denied",
                        "message": f"Permission denied ({perm_key})",
                        "forType": mtype,
                    },
                    reply_to=mid or None,
                ),
            )
            if mtype == "voice.command":
                await self._send(
                    ws,
                    envelope(
                        "command.ack",
                        {"ok": False, "error": "permission_denied"},
                        reply_to=mid or None,
                    ),
                )
            return

        # ── 4. Dispatch authenticated message via registry ───
        if entry is not None:
            await self._invoke_handler(entry[0], ws, mid, src, data, client_meta)
        else:
            log.debug("ws unhandled message type: %s", mtype)

    # ── default v1 message handlers ──────────────────────────
    async def _handle_ping(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], _meta: dict[str, Any] | None
    ) -> None:
        await self._send(
            ws,
            envelope(
                "pong",
                {
                    "clientTs": data.get("clientTs", 0),
                    "serverTs": int(time.time() * 1000),
                },
                reply_to=mid or None,
            ),
        )

    async def _handle_link_rtt(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        now_ms = int(time.time() * 1000)
        client_ts = int(data.get("clientTs", 0) or 0)
        seq = int(data.get("seq", 0) or 0)
        dev_id = str((meta or {}).get("deviceId") or src or "")
        if dev_id:
            rtt_sample = data.get("lastRttMs")
            entry: dict[str, Any] = {"seq": seq, "clientTs": client_ts, "serverTs": now_ms}
            if isinstance(rtt_sample, (int, float)) and rtt_sample >= 0:
                entry["rttMs"] = int(rtt_sample)
            self._device_rtt_map[dev_id] = entry
        await self._send(
            ws,
            envelope(
                "link.rtt",
                {
                    "seq": seq,
                    "clientTs": client_ts,
                    "serverTs": now_ms,
                },
                reply_to=mid or None,
            ),
        )

    async def _handle_hello_msg(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], _meta: dict[str, Any] | None
    ) -> None:
        await self._handle_hello(ws, mid, src, data)

    async def _handle_voice_command(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        text = str(data.get("text", "")).strip()
        source = str(data.get("source", "manual"))
        if text and self.on_command:
            ok = False
            err_msg = ""
            try:
                await asyncio.get_running_loop().run_in_executor(
                    None, self.on_command, text, source
                )
                ok = True
            except Exception as exc:
                err_msg = str(exc)[:120]
                log.exception("voice.command handling failed")
            self.audit_log.record(
                msg_type="voice.command",
                result="allowed" if ok else "failed",
                device_id=dev_id,
                device_name=dev_name,
                summary=text[:120],
            )
            ack_data: dict[str, Any] = {"ok": ok}
            if err_msg:
                ack_data["error"] = err_msg
            await self._send(
                ws, envelope("command.ack", ack_data, reply_to=mid or None)
            )
        else:
            self.audit_log.record(
                msg_type="voice.command",
                result="failed",
                device_id=dev_id,
                device_name=dev_name,
                summary="empty command or no handler",
            )
            await self._send(
                ws,
                envelope("command.ack", {"ok": False, "error": "empty_command"}, reply_to=mid or None),
            )

    async def _handle_approval_response(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        request_id = str(data.get("requestId", ""))
        decision = str(data.get("decision", ""))
        if request_id and decision in ("allow", "deny", "ask") and self.on_approval_response:
            ok = False
            try:
                self.on_approval_response(request_id, decision)
                ok = True
            except Exception:
                log.exception("approval.response handling failed")
            self.audit_log.record(
                msg_type="approval.response",
                result="allowed" if ok else "failed",
                device_id=dev_id,
                device_name=dev_name,
                summary=f"{request_id}:{decision}",
            )

    async def _handle_pet_state(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], _meta: dict[str, Any] | None
    ) -> None:
        state = str(data.get("state", ""))
        reason = str(data.get("reason", ""))
        if state and self.on_pet_state:
            try:
                self.on_pet_state(state, reason)
            except Exception:
                log.exception("pet.state handling failed")

    async def _handle_url_open(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        url = str(data.get("url", "")).strip()
        if url.startswith(("http://", "https://")):
            ok = False
            try:
                import webbrowser

                webbrowser.open(url[:500])
                ok = True
            except Exception:
                log.exception("url.open failed")
            self.audit_log.record(
                msg_type="url.open",
                result="allowed" if ok else "failed",
                device_id=dev_id,
                device_name=dev_name,
                summary=url[:120],
            )
        else:
            self.audit_log.record(
                msg_type="url.open",
                result="rejected",
                device_id=dev_id,
                device_name=dev_name,
                summary=f"invalid scheme: {url[:60]}",
            )

    async def _handle_clipboard_sync(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        text = str(data.get("text", ""))
        if text and self.cfg.get("clipboardSync"):
            ok = False
            try:
                from .win32_utils import set_clipboard_text

                if set_clipboard_text(text[:2000]):
                    self.on_bubble("📋 Clipboard received from phone", "info")
                    ok = True
            except Exception:
                log.exception("clipboard.sync failed")
            self.audit_log.record(
                msg_type="clipboard.sync",
                result="allowed" if ok else "failed",
                device_id=dev_id,
                device_name=dev_name,
                summary=f"{len(text)} chars",
            )
        else:
            self.audit_log.record(
                msg_type="clipboard.sync",
                result="rejected",
                device_id=dev_id,
                device_name=dev_name,
                summary="clipboardSync disabled or empty",
            )

    async def _handle_findmyphone_ring(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        self.audit_log.record(
            msg_type="findmyphone.ring",
            result="allowed",
            device_id=dev_id,
            device_name=dev_name,
            summary=f"durationSec={data.get('durationSec', 30)}",
        )

    async def _handle_device_status(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        # #76: Only show bubble when battery delta >= 5% or charging state flips
        battery = data.get("battery")
        charging = bool(data.get("charging", False))
        device = str(data.get("device", dev_name or "phone"))
        status_key = dev_id or device
        if isinstance(battery, (int, float)):
            bat_int = int(battery)
            self._device_status_map[status_key] = {
                "deviceId": dev_id,
                "device": device,
                "battery": bat_int,
                "charging": charging,
                "ts": int(time.time() * 1000),
            }
            prev = self._last_device_status.get(status_key)
            should_bubble = (
                prev is None
                or abs(bat_int - prev[0]) >= 5
                or charging != prev[1]
            )
            if should_bubble:
                self._last_device_status[status_key] = (bat_int, charging)
                chg = " (charging ⚡)" if charging else ""
                self.on_bubble(f"📱 {device} battery {bat_int}%{chg}", "info")
            self.audit_log.record(
                msg_type="device.status",
                result="allowed",
                device_id=dev_id,
                device_name=device,
                summary=f"battery={bat_int}% charging={charging}",
            )

    async def _handle_note_push(
        self, ws: Any, mid: str, src: str, data: dict[str, Any], meta: dict[str, Any] | None
    ) -> None:
        dev_id = str((meta or {}).get("deviceId", ""))
        dev_name = str((meta or {}).get("deviceName", src))
        text = str(data.get("text", "")).strip()
        if text:
            self.audit_log.record(
                msg_type="note.push",
                result="allowed",
                device_id=dev_id,
                device_name=dev_name,
                summary=text[:120],
            )
            self.on_bubble(f"📝 {text[:120]}", "info")

    async def _handle_hello(self, ws, mid: str, src: str, data: dict[str, Any]) -> None:
        device_id = str(data.get("deviceId", "") or "").strip()
        device_name = str(data.get("device", src) or src).strip()[:64]
        token = str(data.get("token", "") or "").strip()
        auth_mode = self._auth_mode()

        ok, reason, rec = self.link_store.authenticate(
            device_id=device_id,
            device_name=device_name,
            token=token,
            fingerprint=self.tls_fingerprint,
        )

        if ok and rec is not None:
            eff_id = rec["deviceId"]
            self._authenticated_clients[ws] = {
                "deviceId": eff_id,
                "deviceName": rec.get("name", device_name),
                "authenticated": True,
                "mode": auth_mode,
            }
            self.audit_log.record(
                msg_type="hello",
                result="allowed",
                device_id=eff_id,
                device_name=rec.get("name", device_name),
                summary=f"authenticated ({reason})",
            )
            self._mark_presence(eff_id, str(rec.get("name", device_name)), online=True)
            await self._send(
                ws,
                envelope(
                    "hello.ack",
                    {
                        "device": platform.node(),
                        "platform": "windows",
                        "ok": True,
                        "authMode": self._auth_mode(),
                        "permissions": rec.get("permissions", {}),
                    },
                    reply_to=mid or None,
                    dst=src,
                ),
            )
            return

        if auth_mode == "compatible":
            log.warning("hello without valid token from %s (allowed in compatible mode)", device_name)
            compat_id = device_id or f"legacy-{src}"
            self._authenticated_clients[ws] = {
                "deviceId": compat_id,
                "deviceName": device_name,
                "authenticated": True,
                "mode": "compatible",
            }
            self.audit_log.record(
                msg_type="hello",
                result="allowed",
                device_id=compat_id,
                device_name=device_name,
                summary=f"compatible mode ({reason})",
            )
            self._mark_presence(compat_id, device_name, online=True)
            await self._send(
                ws,
                envelope(
                    "hello.ack",
                    {
                        "device": platform.node(),
                        "platform": "windows",
                        "ok": True,
                        "authMode": "compatible",
                        "permissions": self.link_store.get_permissions(compat_id),
                    },
                    reply_to=mid or None,
                    dst=src,
                ),
            )
            return

        # Strict mode rejection (#01)
        log.warning("hello rejected (%s) from %s", reason, device_name)
        self.audit_log.record(
            msg_type="hello",
            result="rejected",
            device_id=device_id,
            device_name=device_name,
            summary=f"unauthorized ({reason})",
        )
        await self._send(
            ws,
            envelope(
                "hello.ack",
                {
                    "device": platform.node(),
                    "platform": "windows",
                    "ok": False,
                    "error": "unauthorized",
                },
                reply_to=mid or None,
                dst=src,
            ),
        )
        await self._safe_close(ws, CLOSE_CODE_UNAUTHORIZED, "unauthorized")

    # ── broadcast (callable from any thread) ──────────────────
    def broadcast(self, type_: str, data: dict, dst: str | None = None) -> None:
        self.broadcast_raw(envelope(type_, data, dst=dst))

    def broadcast_message(self, msg: dict) -> None:
        """StateServer.on_message adapter: {"type": ..., "data": ...} -> full envelope."""
        if not msg or not msg.get("type"):
            return
        self.broadcast_raw(envelope(str(msg["type"]), msg.get("data") or {}))

    def broadcast_raw(self, msg: dict) -> None:
        loop = self._loop
        if loop is None or not self._clients:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(msg), loop)

    async def _broadcast(self, msg: dict) -> None:
        raw = json.dumps(msg, ensure_ascii=False)
        # Only broadcast to authenticated clients when strict, or all connected when compatible
        targets = (
            list(self._authenticated_clients.keys())
            if self._auth_mode() == "strict"
            else list(self._clients)
        )
        dead = []
        for ws in targets:
            try:
                await ws.send(raw)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._authenticated_clients.pop(ws, None)
            self._clients.discard(ws)
