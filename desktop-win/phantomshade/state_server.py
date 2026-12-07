"""Local HTTP state server (127.0.0.1:47825).

Endpoint design follows Wlaeg/antigravity-pet's hook-bridge mechanism:
  GET  /health    -> {"ok": true, "version": "..."} (agents check whether the pet is alive)
  POST /state     -> agent state push (idle/thinking/coding/building/error/done)
  POST /say       -> ad-hoc bubble notification (any text)
  POST /approval  -> high-risk command approval: shows bubble buttons and
                     blocks waiting for the decision (max 42s)

When config.token is non-empty, POST requests must carry X-Phantom-Token.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from .version import APP_VERSION

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 47825
APPROVAL_TIMEOUT_S = 42.0

VALID_STATES = {"idle", "thinking", "coding", "building", "error", "done"}
VALID_PHASES = {"thinking", "start", "end", "finishing", "error"}


class ApprovalRegistry:
    """request_id -> (threading.Event, decision): bubble buttons unblock the waiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}

    def create(self, request_id: str) -> None:
        with self._lock:
            self._items[request_id] = {"event": threading.Event(), "decision": None}

    def wait(self, request_id: str, timeout: float) -> str:
        item = self._items.get(request_id)
        if not item:
            return "ask"
        fired = item["event"].wait(timeout)
        with self._lock:
            self._items.pop(request_id, None)
        if not fired or not item["decision"]:
            return "ask"
        return item["decision"]

    def resolve(self, request_id: str, decision: str) -> None:
        item = self._items.get(request_id)
        if item:
            item["decision"] = decision
            item["event"].set()


class StateServer:
    """Bound to the pywebview pet window; pushes HTTP events into the frontend via evaluate_js."""

    def __init__(self, token: str = "", on_message: Callable[[dict], None] | None = None,
                 cfg: dict | None = None) -> None:
        self.token = token
        self.on_message = on_message  # reserved: forward to the WebSocket cross-device channel
        self.cfg = cfg or {}  # the shared config dict (api changes take effect immediately)
        self.window = None  # webview.Window (pet window)
        self.approvals = ApprovalRegistry()
        # Bubble history (simplified notification center): last 20 entries
        self.history: list[dict] = []
        self._history_lock = threading.Lock()
        # v0.5.0: evaluate_js is called from the HTTP thread, the WS thread, the
        # tray thread and the update thread. Concurrent injection can interleave
        # partial scripts inside WebView2, so every push is serialised.
        self._js_lock = threading.Lock()
        self._last_bubble: tuple[str, float] = ("", 0.0)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # ── lifecycle ───────────────────────────────────────────
    def attach(self, window) -> None:
        self.window = window

    def get_history(self, limit: int = 20) -> list[dict]:
        with self._history_lock:
            return list(self.history[-limit:])

    def clear_history(self) -> None:
        with self._history_lock:
            self.history.clear()

    def start(self, port: int = PORT) -> int:
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def _json(self, code: int, payload: dict) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_body(self) -> dict:
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length <= 0 or length > 1_000_000:
                        return {}
                    return json.loads(self.rfile.read(length).decode("utf-8"))
                except Exception:
                    return {}

            def _authorized(self) -> bool:
                if not server_ref.token:
                    return True
                return self.headers.get("X-Phantom-Token") == server_ref.token

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._json(200, {"ok": True, "version": APP_VERSION})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self) -> None:  # noqa: N802
                if not self._authorized():
                    self._json(401, {"error": "unauthorized"})
                    return
                body = self._read_body()
                if self.path == "/state":
                    state = str(body.get("state", "")).lower()
                    if state and state not in VALID_STATES:
                        self._json(400, {"error": f"invalid state: {state}"})
                        return
                    phase = str(body.get("toolPhase", "")).lower()
                    if phase and phase not in VALID_PHASES:
                        phase = ""
                    payload = {
                        "state": state or "idle",
                        "toolPhase": phase,
                        "message": str(body.get("message", ""))[:300],
                        "messageEn": str(body.get("messageEn", ""))[:200],
                        "title": str(body.get("title", ""))[:120],
                        "sessionId": str(body.get("sessionId", body.get("conversationId", "")))[:120],
                        "isBackground": bool(body.get("isBackground", False)),
                        "ts": int(time.time() * 1000),
                    }
                    server_ref.push_state(payload)
                    self._json(200, {"ok": True})
                elif self.path == "/say":
                    text = str(body.get("text", ""))[:500]
                    if not text:
                        self._json(400, {"error": "text required"})
                        return
                    # No explicit ttlMs -> follow the bubble.ttlSec setting
                    # (the hook/agents do not send one).
                    raw_ttl = body.get("ttlMs")
                    server_ref.push_bubble(
                        text,
                        level=str(body.get("level", "info")),
                        ttl_ms=int(raw_ttl) if raw_ttl is not None else None,
                    )
                    self._json(200, {"ok": True})
                elif self.path == "/approval":
                    request_id = str(body.get("requestId") or uuid.uuid4().hex)
                    server_ref.approvals.create(request_id)
                    server_ref.push_approval(
                        {
                            "requestId": request_id,
                            "toolName": str(body.get("toolName", "tool"))[:80],
                            "summary": str(body.get("summary", ""))[:300],
                        }
                    )
                    decision = server_ref.approvals.wait(request_id, APPROVAL_TIMEOUT_S)
                    self._json(200, {"requestId": request_id, "decision": decision})
                else:
                    self._json(404, {"error": "not found"})

            def log_message(self, fmt: str, *args: Any) -> None:  # silence
                log.debug("http: " + fmt, *args)

        self._httpd = ThreadingHTTPServer((HOST, port), Handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, daemon=True, name="phantom-http"
        )
        self._thread.start()
        log.info("state server listening on http://%s:%s", HOST, port)
        return port

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

    # ── push to frontend ────────────────────────────────────
    def _eval(self, js: str) -> None:
        if self.window is None:
            return
        with self._js_lock:
            try:
                self.window.evaluate_js(js)
            except Exception:
                log.exception("evaluate_js failed")

    def push_state(self, payload: dict) -> None:
        if self.on_message:
            try:
                self.on_message({"type": "state.sync", "data": payload})
            except Exception:
                pass
        self._eval(f"window.Phantom && window.Phantom.onState({json.dumps(payload, ensure_ascii=False)})")

    def push_bubble(self, text: str, level: str = "info", ttl_ms: int | None = None, bypass_dnd: bool = False) -> None:
        """Show a bubble + record history.

        v0.5.0:
        - identical consecutive bubbles within 5 s update the history timestamp
          instead of stacking (an agent error loop used to flush the whole
          history in a second);
        - DND now also silences the phone (v0.4.0 still forwarded to the
          Android link, so "Do Not Disturb" only muted the PC);
        - critical update notices pass bypass_dnd=True (policy: only those);
        - ttl_ms=None (the default) now resolves from the bubble.ttlSec setting
          (3-20 s) instead of a hardcoded 8000 ms, so the Settings slider
          actually applies. Explicit values (0 = persistent progress bubbles,
          fixed notice durations) keep their exact behaviour.
        """
        text = (text or "").strip()
        if text:
            now = time.time()
            with self._history_lock:
                last_text, last_at = self._last_bubble
                if text == last_text and now - last_at < 5.0 and self.history:
                    self.history[-1]["ts"] = int(now * 1000)
                else:
                    self.history.append(
                        {"text": text[:300], "level": level, "ts": int(now * 1000)}
                    )
                    del self.history[:-20]  # keep only the last 20 entries
                self._last_bubble = (text, now)

        # Do Not Disturb: never show the bubble (and never ring the phone),
        # history only. bypass_dnd=True is reserved for critical update notices.
        if self.cfg.get("dnd") and text and not bypass_dnd:
            log.info("bubble suppressed by DND: %s", text[:60])
            return

        if ttl_ms is None:
            try:
                ttl_ms = max(3, min(20, int(self.cfg.get("bubble", {}).get("ttlSec", 8)))) * 1000
            except (TypeError, ValueError):
                ttl_ms = 8000

        if self.on_message:
            try:
                self.on_message({"type": "bubble.notify", "data": {"text": text, "level": level, "ttlMs": ttl_ms}})
            except Exception:
                pass
        self._eval(
            "window.Phantom && window.Phantom.onSay(%s)"
            % json.dumps({"text": text, "level": level, "ttlMs": ttl_ms}, ensure_ascii=False)
        )

    def push_approval(self, payload: dict) -> None:
        self._eval(
            "window.Phantom && window.Phantom.onApproval(%s)"
            % json.dumps(payload, ensure_ascii=False)
        )

