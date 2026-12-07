"""本地 HTTP 狀態伺服器（127.0.0.1:47825）。

端點設計參考 Wlaeg/antigravity-pet 的 hook-bridge 機制：
  GET  /health    → {"ok": true, "version": "..."}（Agent hook 檢查桌寵是否存活）
  POST /state     → Agent 狀態推送（idle/thinking/coding/building/error/done）
  POST /say       → 主動氣泡通知（任意文字）
  POST /approval  → 高風險指令審批：顯示氣泡按鈕，阻塞等待決定（最長 42s）

若 config.token 非空，POST 請求需帶 X-Phantom-Token。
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
    """request_id → (threading.Event, decision)：氣泡按鈕解除阻塞。"""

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
    """綁定 pywebview 視窗，把 HTTP 事件以 evaluate_js 推進前端。"""

    def __init__(self, token: str = "", on_message: Callable[[dict], None] | None = None,
                 cfg: dict | None = None) -> None:
        self.token = token
        self.on_message = on_message  # 預留：轉發給 WebSocket 跨端通道
        self.cfg = cfg or {}  # 同一個 config dict（api 修改後即時生效）
        self.window = None  # webview.Window
        self.approvals = ApprovalRegistry()
        # 氣泡歷史（幻訊桌面對話串化/通知中心簡化版）：最近 20 則
        self.history: list[dict] = []
        self._history_lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # ── lifecycle ───────────────────────────────────────────
    def attach(self, window) -> None:
        self.window = window

    def get_history(self, limit: int = 20) -> list[dict]:
        with self._history_lock:
            return list(self.history[-limit:])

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
                    server_ref.push_bubble(
                        text,
                        level=str(body.get("level", "info")),
                        ttl_ms=int(body.get("ttlMs", 8000)),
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

            def log_message(self, fmt: str, *args: Any) -> None:  # 靜音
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
            self._httpd = None

    # ── 推送到前端 ───────────────────────────────────────────
    def _eval(self, js: str) -> None:
        if self.window is None:
            return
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

    def push_bubble(self, text: str, level: str = "info", ttl_ms: int = 8000) -> None:
        # 氣泡歷史（通知中心）：一律記錄（空字串=關閉氣泡不記錄）
        if text:
            with self._history_lock:
                self.history.append(
                    {"text": text[:300], "level": level, "ts": int(time.time() * 1000)}
                )
                del self.history[:-20]  # 只保留最近 20 則
        if self.on_message:
            try:
                self.on_message({"type": "bubble.notify", "data": {"text": text, "level": level}})
            except Exception:
                pass
        # 勿擾模式（幻訊一鍵勿擾）：不彈出氣泡，只進歷史記錄
        if self.cfg.get("dnd") and text:
            log.info("bubble suppressed by DND: %s", text[:60])
            return
        self._eval(
            "window.Phantom && window.Phantom.onSay(%s)"
            % json.dumps({"text": text, "level": level, "ttlMs": ttl_ms}, ensure_ascii=False)
        )

    def push_approval(self, payload: dict) -> None:
        self._eval(
            "window.Phantom && window.Phantom.onApproval(%s)"
            % json.dumps(payload, ensure_ascii=False)
        )
