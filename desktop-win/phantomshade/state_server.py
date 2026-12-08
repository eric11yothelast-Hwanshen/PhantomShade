"""Local HTTP state server (127.0.0.1:47825) + SQLite Notification Center (#42).

Endpoint design follows Wlaeg/antigravity-pet's hook-bridge mechanism:
  GET  /health    -> {"ok": true, "version": "..."} (agents check whether the pet is alive)
  POST /state     -> agent state push (idle/thinking/coding/building/error/done)
  POST /say       -> ad-hoc bubble notification (any text)
  POST /approval  -> high-risk command approval: shows bubble buttons and
                     blocks waiting for the decision (max 42s)

When config.token is non-empty, POST requests must carry X-Phantom-Token.

#42 Persistent Desktop Notification Center:
- Uses stdlib `sqlite3` (WAL mode on disk, `%LOCALAPPDATA%/PhantomShade/history.db`,
  or `:memory:` when `db_path` is omitted in isolated unit tests).
- Schema: `notifications(id, ts, text, level, source)` where source is one of
  `agent-hook` | `voice` | `phone` | `system`.
- Keeps the most recent 1000 rows; prunes entries older than 90 days on startup.
- DND semantics unchanged: suppressed bubbles are still recorded in SQLite.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from .version import APP_VERSION

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 47825
APPROVAL_TIMEOUT_S = 42.0

HISTORY_MAX_ROWS = 1000
HISTORY_RETENTION_DAYS = 90
VALID_SOURCES = {"agent-hook", "voice", "phone", "system"}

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


class NotificationStore:
    """Thread-safe SQLite store for desktop notification history (#42)."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._lock = threading.Lock()
        self._db_target = str(db_path) if db_path is not None else ":memory:"
        if self._db_target != ":memory:":
            Path(self._db_target).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_target, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            if self._db_target != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    level TEXT NOT NULL DEFAULT 'info',
                    source TEXT NOT NULL DEFAULT 'system'
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_ts ON notifications(ts)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_notifications_source ON notifications(source)")
            self._conn.commit()
        self.prune_old(HISTORY_RETENTION_DAYS)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass

    def prune_old(self, days: int = HISTORY_RETENTION_DAYS) -> int:
        cutoff_ms = int((time.time() - days * 86400) * 1000)
        with self._lock:
            cur = self._conn.execute("DELETE FROM notifications WHERE ts < ?", (cutoff_ms,))
            self._conn.commit()
            return cur.rowcount

    def add_or_touch(self, text: str, level: str = "info", source: str = "system", now: float | None = None) -> None:
        ts_s = now if now is not None else time.time()
        ts_ms = int(ts_s * 1000)
        src = source if source in VALID_SOURCES else "system"
        clipped = text[:300]
        with self._lock:
            row = self._conn.execute(
                "SELECT id, text, ts FROM notifications ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row and row["text"] == clipped and (ts_ms - int(row["ts"])) < 5000:
                self._conn.execute("UPDATE notifications SET ts = ? WHERE id = ?", (ts_ms, row["id"]))
            else:
                self._conn.execute(
                    "INSERT INTO notifications (ts, text, level, source) VALUES (?, ?, ?, ?)",
                    (ts_ms, clipped, level, src),
                )
                self._conn.execute(
                    """
                    DELETE FROM notifications
                    WHERE id NOT IN (
                        SELECT id FROM notifications ORDER BY id DESC LIMIT ?
                    )
                    """,
                    (HISTORY_MAX_ROWS,),
                )
            self._conn.commit()

    def query(self, query: str = "", source: str = "", limit: int = 20) -> list[dict]:
        """Return matching rows in chronological order (oldest -> newest)."""
        lim = max(1, min(HISTORY_MAX_ROWS, int(limit or 20)))
        clauses: list[str] = []
        params: list[Any] = []
        q = str(query or "").strip()
        if q:
            clauses.append("LOWER(text) LIKE ?")
            params.append(f"%{q.lower()}%")
        src = str(source or "").strip()
        if src and src != "all":
            clauses.append("source = ?")
            params.append(src)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT id, ts, text, level, source FROM notifications {where} ORDER BY id DESC LIMIT ?"
        params.append(lim)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        # Reverse so callers receive oldest -> newest (preserves legacy contract)
        return [
            {
                "id": int(r["id"]),
                "ts": int(r["ts"]),
                "text": str(r["text"]),
                "level": str(r["level"]),
                "source": str(r["source"]),
            }
            for r in reversed(rows)
        ]

    def query_advanced(
        self,
        *,
        query: str = "",
        source: str = "",
        level: str = "",
        since_ms: int = 0,
        until_ms: int = 0,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Newest-first paginated history search with source, level, and time-range filters."""
        lim = max(1, min(HISTORY_MAX_ROWS, int(limit or 50)))
        off = max(0, int(offset or 0))
        clauses: list[str] = []
        params: list[Any] = []

        q = str(query or "").strip()
        if q:
            clauses.append("LOWER(text) LIKE ?")
            params.append(f"%{q.lower()}%")
        src = str(source or "").strip()
        if src and src != "all":
            clauses.append("source = ?")
            params.append(src)
        lvl = str(level or "").strip().lower()
        if lvl and lvl != "all":
            clauses.append("LOWER(level) = ?")
            params.append(lvl)
        if int(since_ms or 0) > 0:
            clauses.append("ts >= ?")
            params.append(int(since_ms))
        if int(until_ms or 0) > 0:
            clauses.append("ts <= ?")
            params.append(int(until_ms))

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        count_sql = f"SELECT COUNT(*) AS c FROM notifications {where}"
        list_sql = (
            f"SELECT id, ts, text, level, source FROM notifications {where} "
            "ORDER BY id DESC LIMIT ? OFFSET ?"
        )
        with self._lock:
            total_row = self._conn.execute(count_sql, params).fetchone()
            total = int(total_row["c"]) if total_row else 0
            rows = self._conn.execute(list_sql, params + [lim, off]).fetchall()

        items = [
            {
                "id": int(r["id"]),
                "ts": int(r["ts"]),
                "text": str(r["text"]),
                "level": str(r["level"]),
                "source": str(r["source"]),
            }
            for r in rows
        ]
        return {"items": items, "total": total}

    def count_since(self, since_ms: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM notifications WHERE ts >= ?",
                (int(since_ms),),
            ).fetchone()
            return int(row["c"]) if row else 0

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM notifications").fetchone()
            return int(row["c"]) if row else 0

    def clear(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM notifications")
            self._conn.commit()


class StateServer:
    """Bound to the pywebview pet window; pushes HTTP events into the frontend via evaluate_js."""

    def __init__(
        self,
        token: str = "",
        on_message: Callable[[dict], None] | None = None,
        cfg: dict | None = None,
        db_path: Path | str | None = None,
    ) -> None:
        self.token = token
        self.on_message = on_message  # reserved: forward to the WebSocket cross-device channel
        self.cfg = cfg if cfg is not None else {}  # the shared config dict (api changes take effect immediately)
        self.window = None  # webview.Window (pet window)
        self.approvals = ApprovalRegistry()
        # #42: SQLite-backed persistent notification center
        self._store = NotificationStore(db_path=db_path)
        # v0.5.0: evaluate_js is called from the HTTP thread, the WS thread, the
        # tray thread and the update thread. Concurrent injection can interleave
        # partial scripts inside WebView2, so every push is serialised.
        self._js_lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        # v0.8.0 Shell 2: DND schedule/fullscreen probes, toast dispatcher & live stats
        self.dnd_clock: Callable[[], datetime] | None = None
        self.dnd_fullscreen_fn: Callable[[], bool] | None = None
        self.dnd_fg_process_fn: Callable[[], str] | None = None
        self.on_toast_dispatch: Callable[[dict[str, Any]], bool | dict[str, Any] | None] | None = None
        self._last_bubble: dict[str, Any] | None = None
        self._last_state: dict[str, Any] = {
            "state": "idle",
            "toolPhase": "",
            "message": "",
            "title": "",
            "ts": 0,
        }
        self._agent_task_date: str = ""
        self._today_agent_tasks: int = 0

    # ── lifecycle ───────────────────────────────────────────
    def attach(self, window) -> None:
        self.window = window

    def get_history(self, limit: int = 20, query: str = "", source: str = "") -> list[dict]:
        return self._store.query(query=query, source=source, limit=limit)

    def query_history_advanced(self, **kwargs: Any) -> dict[str, Any]:
        return self._store.query_advanced(**kwargs)

    def history_count(self) -> int:
        return self._store.count()

    def clear_history(self) -> None:
        self._store.clear()

    def export_history(self, export_dir: Path | str | None = None) -> str:
        """Export up to 1000 notifications as JSON into exports/ and return the path."""
        from .config import exports_dir

        target_dir = Path(export_dir) if export_dir is not None else exports_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        out_path = target_dir / f"history-{stamp}.json"
        items = self._store.query(limit=HISTORY_MAX_ROWS)
        out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(out_path)

    def get_dnd_status(self, now: datetime | None = None) -> dict[str, Any]:
        """Evaluate manual, scheduled, and fullscreen auto-DND state (#24)."""
        from .dnd import evaluate_dnd

        eff_now = now
        if eff_now is None and callable(self.dnd_clock):
            try:
                eff_now = self.dnd_clock()
            except Exception:
                eff_now = None
        return evaluate_dnd(
            self.cfg,
            now=eff_now,
            is_fullscreen_fn=self.dnd_fullscreen_fn,
            fg_process_fn=self.dnd_fg_process_fn,
        )

    def get_last_state(self) -> dict[str, Any]:
        return dict(self._last_state)

    def get_last_bubble(self) -> dict[str, Any] | None:
        return dict(self._last_bubble) if isinstance(self._last_bubble, dict) else None

    def get_today_agent_tasks(self) -> int:
        today_key = datetime.now().strftime("%Y-%m-%d")
        if self._agent_task_date != today_key:
            return 0
        return int(self._today_agent_tasks)

    def start(self, port: int = PORT) -> int:
        # #27: honour a user-requested HTTP state port (persisted in shell2 prefs)
        # when the caller did not pass an explicit port. Defaults to 47825, so
        # existing launches and tests are unaffected.
        if int(port) == PORT:
            try:
                from .dnd import load_shell2_prefs

                requested = int(load_shell2_prefs().get("httpPortRequested", PORT) or PORT)
                if 1024 <= requested <= 65535:
                    port = requested
            except Exception:
                log.debug("httpPortRequested lookup failed; using default", exc_info=True)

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
                        source=str(body.get("source", "agent-hook")),
                        title=str(body.get("title", ""))[:120],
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
        self._store.close()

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
        st_name = str((payload or {}).get("state", "idle")).lower()
        today_key = datetime.now().strftime("%Y-%m-%d")
        if self._agent_task_date != today_key:
            self._agent_task_date = today_key
            self._today_agent_tasks = 0
        if st_name in ("thinking", "coding", "building", "done"):
            self._today_agent_tasks += 1
        self._last_state = {
            "state": st_name,
            "toolPhase": str((payload or {}).get("toolPhase", "")),
            "message": str((payload or {}).get("message", "")),
            "messageEn": str((payload or {}).get("messageEn", "")),
            "title": str((payload or {}).get("title", "")),
            "ts": int((payload or {}).get("ts") or int(time.time() * 1000)),
        }
        if self.on_message:
            try:
                self.on_message({"type": "state.sync", "data": payload})
            except Exception:
                pass
        self._eval(f"window.Phantom && window.Phantom.onState({json.dumps(payload, ensure_ascii=False)})")

    def _preview_limit(self) -> int:
        try:
            time_cfg = self.cfg.get("time", {}) if isinstance(self.cfg, dict) else {}
            val = int(time_cfg.get("previewLength", 200))
            return max(40, min(1000, val))
        except (TypeError, ValueError):
            return 200

    def _truncate_preview(self, text: str) -> str:
        limit = self._preview_limit()
        if len(text) <= limit:
            return text
        return text[: max(1, limit - 1)].rstrip() + "…"

    def push_bubble(
        self,
        text: str,
        level: str = "info",
        ttl_ms: int | None = None,
        bypass_dnd: bool = False,
        source: str = "system",
        *,
        title: str = "",
        mirror_mode: str | None = None,
    ) -> None:
        """Show a bubble + record history in SQLite.

        Backward-compatible signature with optional `source`, `title`, and `mirror_mode`.
        """
        text = (text or "").strip()
        if text:
            try:
                self._store.add_or_touch(text, level=level, source=source)
            except Exception:
                log.exception("notification store write failed")

        # Do Not Disturb (manual / scheduled / fullscreen auto-DND):
        # never show the bubble (and never ring the phone), history only.
        # bypass_dnd=True is reserved for critical update notices.
        dnd_info = self.get_dnd_status()
        if dnd_info.get("active") and text and not bypass_dnd:
            log.info("bubble suppressed by DND (%s): %s", dnd_info.get("reason"), text[:60])
            return

        if ttl_ms is None:
            try:
                ttl_ms = max(3, min(30, int(self.cfg.get("bubble", {}).get("ttlSec", 8)))) * 1000
            except (TypeError, ValueError):
                ttl_ms = 8000

        display_text = self._truncate_preview(text) if text else ""
        if display_text:
            self._last_bubble = {
                "text": display_text,
                "fullText": text,
                "level": level,
                "source": source,
                "title": title,
                "ts": int(time.time() * 1000),
            }

        if self.on_message:
            try:
                self.on_message({"type": "bubble.notify", "data": {"text": display_text, "level": level, "ttlMs": ttl_ms}})
            except Exception:
                pass

        from .dnd import VALID_MIRROR_MODES, resolve_mirror_mode

        eff_mode = str(mirror_mode or "").strip().lower()
        if eff_mode not in VALID_MIRROR_MODES:
            eff_mode = resolve_mirror_mode(self.cfg)

        dispatched_ok = False
        if display_text and callable(self.on_toast_dispatch) and eff_mode in ("toast", "native", "both"):
            try:
                res = self.on_toast_dispatch(
                    {
                        "text": display_text,
                        "fullText": text,
                        "level": level,
                        "ttlMs": ttl_ms,
                        "source": source,
                        "title": title,
                        "mirrorMode": eff_mode,
                        "bypassDnd": bypass_dnd,
                    }
                )
                dispatched_ok = bool(res.get("ok")) if isinstance(res, dict) else bool(res)
            except Exception:
                log.debug("on_toast_dispatch failed; falling back silently", exc_info=True)
                dispatched_ok = False

        should_show_bubble = (
            not display_text
            or eff_mode in ("bubble", "both")
            or (eff_mode in ("native", "toast") and not dispatched_ok)
        )
        if should_show_bubble:
            self._eval(
                "window.Phantom && window.Phantom.onSay(%s)"
                % json.dumps({"text": display_text, "level": level, "ttlMs": ttl_ms}, ensure_ascii=False)
            )

    def push_approval(self, payload: dict) -> None:
        self._eval(
            "window.Phantom && window.Phantom.onApproval(%s)"
            % json.dumps(payload, ensure_ascii=False)
        )
