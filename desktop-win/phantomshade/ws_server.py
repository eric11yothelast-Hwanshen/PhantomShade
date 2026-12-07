"""WebSocket cross-device server (shared-protocol v1; the Windows side is the server).

Envelope format per shared-protocol/PROTOCOL.md v1:
    {"v":1, "id":"msg-uuid", "type":"...", "ts":ms, "src":"desktop-win", "data":{...}}

Handled messages:
- hello / hello.ack (handshake; the v1 token is only logged as a warning, not enforced)
- ping / pong (heartbeat; websockets also does protocol-level ping/pong)
- voice.command (Android -> Windows: handed to CommandHandler)
- approval.response (Android bubble approval decision -> unblocks the local ApprovalRegistry)
- pet.state (cross-screen state switch -> notifies the local UI)
- url.open (Android -> desktop: open a URL on the desktop, PhantomCheck cross-device pack)
- clipboard.sync (Android -> desktop: clipboard sync, requires cfg.clipboardSync)
- device.status (Android -> desktop: device status, same as PhantomCheck DEVICE_STATUS)

Broadcasts: state.sync / bubble.notify (forwarded by StateServer.on_message).

Dependency pin websockets>=12,<13: handler signature is (websocket, path).
"""
from __future__ import annotations

import asyncio
import json
import logging
import platform
import threading
import time
import uuid
from typing import Callable

import websockets
from websockets.exceptions import ConnectionClosed

log = logging.getLogger(__name__)

WS_PORT = 47826
MAX_MESSAGE_BYTES = 1 << 20  # 1 MB


def envelope(type_: str, data: dict, src: str = "desktop-win",
             dst: str | None = None, reply_to: str | None = None) -> dict:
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


class WsServer:
    """Runs an asyncio loop on a background thread; broadcast() is callable from any thread (thread-safe)."""

    def __init__(
        self,
        cfg: dict,
        on_command: Callable[[str, str], None] | None = None,
        on_pet_state: Callable[[str, str], None] | None = None,
        on_approval_response: Callable[[str, str], None] | None = None,
    ) -> None:
        ws_cfg = cfg.get("ws", {})
        self.cfg = cfg  # reads clipboardSync etc. (applies immediately after api changes)
        self.host = str(ws_cfg.get("host", "0.0.0.0"))
        self.port = int(ws_cfg.get("port", WS_PORT))
        self.token = str(cfg.get("token", "") or "")
        self.on_command = on_command
        self.on_pet_state = on_pet_state
        self.on_approval_response = on_approval_response
        self.on_bubble: Callable[[str, str], None] = lambda text, level: None  # injected by main thread
        self._clients: set = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._srv = None
        self._thread: threading.Thread | None = None

    # ── lifecycle ───────────────────────────────────────────
    def start(self) -> int:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="phantom-ws"
        )
        self._thread.start()
        for _ in range(50):  # wait for the loop to come up
            if self._loop is not None:
                break
            time.sleep(0.1)
        log.info("ws server listening on ws://0.0.0.0:%s", self.port)
        return self.port

    def _run(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)

        async def handler(ws, path):  # websockets>=12,<13 signature
            await self._client_loop(ws)

        try:
            self._srv = self._loop.run_until_complete(
                websockets.serve(
                    handler, self.host, self.port,
                    ping_interval=20, ping_timeout=60,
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

    @property
    def client_count(self) -> int:
        return len(self._clients)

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
            self._clients.discard(ws)
            log.info("ws client disconnected: %s (clients=%d)", peer, len(self._clients))

    async def _send(self, ws, msg: dict) -> None:
        try:
            await ws.send(json.dumps(msg, ensure_ascii=False))
        except Exception:
            log.exception("ws send failed")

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
        src = str(msg.get("src", "unknown"))

        if mtype == "hello":
            if self.token and str(data.get("token", "")) != self.token:
                # v1 does not enforce (PROTOCOL.md: enforcement comes in a future version), just log
                log.warning("hello without/with-wrong token from %s", src)
            await self._send(ws, envelope(
                "hello.ack",
                {"device": platform.node(), "platform": "windows", "ok": True},
                reply_to=mid or None,
                dst=src,
            ))
        elif mtype == "ping":
            await self._send(ws, envelope("pong", {}, reply_to=mid or None))
        elif mtype == "voice.command":
            text = str(data.get("text", "")).strip()
            source = str(data.get("source", "manual"))
            if text and self.on_command:
                ok = False
                try:
                    # Command handling can block for seconds (webbrowser.open,
                    # clipboard, subprocess intents). It used to run inline in
                    # the asyncio loop, stalling every heartbeat and message for
                    # all connected phones; run it on the default executor.
                    await asyncio.get_running_loop().run_in_executor(
                        None, self.on_command, text, source
                    )
                    ok = True
                except Exception:
                    log.exception("voice.command handling failed")
                await self._send(ws, envelope("command.ack", {"ok": ok}, reply_to=mid or None))
        elif mtype == "approval.response":
            request_id = str(data.get("requestId", ""))
            decision = str(data.get("decision", ""))
            if request_id and decision in ("allow", "deny", "ask") and self.on_approval_response:
                try:
                    self.on_approval_response(request_id, decision)
                except Exception:
                    log.exception("approval.response handling failed")
        elif mtype == "pet.state":
            state = str(data.get("state", ""))
            reason = str(data.get("reason", ""))
            if state and self.on_pet_state:
                try:
                    self.on_pet_state(state, reason)
                except Exception:
                    log.exception("pet.state handling failed")
        elif mtype == "url.open":
            # Android -> desktop: open a URL here (PhantomCheck v5.0.0 cross-device pack)
            url = str(data.get("url", "")).strip()
            if url.startswith(("http://", "https://")):
                try:
                    import webbrowser

                    webbrowser.open(url[:500])
                except Exception:
                    log.exception("url.open failed")
        elif mtype == "clipboard.sync":
            # Android -> desktop: clipboard sync (requires cfg.clipboardSync enabled)
            text = str(data.get("text", ""))
            if text and self.cfg.get("clipboardSync"):
                try:
                    from .win32_utils import set_clipboard_text

                    if set_clipboard_text(text[:2000]):
                        self.on_bubble("📋 Clipboard received from phone", "info")
                except Exception:
                    log.exception("clipboard.sync failed")
        elif mtype == "device.status":
            # Android -> desktop: device status sync (same as PhantomCheck DEVICE_STATUS)
            battery = data.get("battery")
            charging = bool(data.get("charging", False))
            device = str(data.get("device", "phone"))
            if isinstance(battery, (int, float)):
                chg = " (charging ⚡)" if charging else ""
                self.on_bubble(f"📱 {device} battery {int(battery)}%{chg}", "info")
        else:
            log.debug("ws unhandled message type: %s", mtype)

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
        dead = []
        for ws in list(self._clients):
            try:
                await ws.send(raw)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)

