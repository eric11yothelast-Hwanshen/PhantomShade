"""Cross-device bidirectional Notes & Todos sync store (#47, C6 v2 protocol).

Persists in `%LOCALAPPDATA%/PhantomShade/notes.db` (SQLite WAL mode):
- `notes(id, content, pinned, sort_order, updated_at, deleted)`
- `todos(id, title, done, due_at, priority, sort_order, updated_at, deleted)`
- `sync_meta(key, value)` (monotonic sync revision counter)
- `offline_queue(seq, msg_type, payload_json, created_at)` (FIFO queue when offline)

Protocol v2 C6 integration:
- Registers `notes.sync`, `todo.sync`, and enhances `note.push` via `WsServer.register_handler`.
- Last-Write-Wins (LWW) conflict resolution on `updatedAt` timestamps.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from .config import data_dir

log = logging.getLogger(__name__)

MAX_NOTES_ITEMS = 500
MAX_OFFLINE_QUEUE = 200


def notes_db_path() -> Path:
    return data_dir() / "notes.db"


class NotesSyncStore:
    """Thread-safe SQLite store for notes, todos, LWW merge, and offline sync queue."""

    def __init__(self, db_path: Path | str | None = None, max_items: int = MAX_NOTES_ITEMS) -> None:
        self._lock = threading.RLock()
        self._explicit_path = db_path
        self._max_items = max(50, int(max_items or MAX_NOTES_ITEMS))
        self._mem_conn: sqlite3.Connection | None = None
        self._initialized_target: str | None = None

    @property
    def db_target(self) -> str:
        if self._explicit_path is None:
            return str(notes_db_path())
        return str(self._explicit_path)

    @contextmanager
    def _conn_ctx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            target = self.db_target
            if target == ":memory:":
                if self._mem_conn is None:
                    self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
                    self._mem_conn.row_factory = sqlite3.Row
                    self._init_schema(self._mem_conn, is_memory=True)
                yield self._mem_conn
                return

            Path(target).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(target, check_same_thread=False, timeout=5.0)
            conn.row_factory = sqlite3.Row
            try:
                if self._initialized_target != target:
                    self._init_schema(conn, is_memory=False)
                    self._initialized_target = target
                yield conn
            finally:
                conn.close()

    def _init_schema(self, conn: sqlite3.Connection, *, is_memory: bool) -> None:
        if not is_memory:
            conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                pinned INTEGER NOT NULL DEFAULT 0,
                sort_order INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                due_at INTEGER,
                priority INTEGER NOT NULL DEFAULT 0,
                sort_order INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL,
                deleted INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS offline_queue (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                msg_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_notes_order ON notes(pinned DESC, sort_order ASC, updated_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_todos_order ON todos(done ASC, sort_order ASC, updated_at DESC)")
        conn.commit()

    def close(self) -> None:
        with self._lock:
            if self._mem_conn is not None:
                try:
                    self._mem_conn.close()
                except Exception:
                    pass
                self._mem_conn = None

    def __enter__(self) -> "NotesSyncStore":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()

    def _next_revision_locked(self, conn: sqlite3.Connection) -> int:
        row = conn.execute("SELECT value FROM sync_meta WHERE key = 'revision'").fetchone()
        cur = int(row["value"]) if row else 0
        nxt = cur + 1
        conn.execute(
            "INSERT INTO sync_meta (key, value) VALUES ('revision', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(nxt),),
        )
        return nxt

    def get_revision(self) -> int:
        with self._conn_ctx() as conn:
            row = conn.execute("SELECT value FROM sync_meta WHERE key = 'revision'").fetchone()
            return int(row["value"]) if row else 0

    # ── Notes CRUD ───────────────────────────────────────────

    @staticmethod
    def _row_to_note(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "content": str(r["content"]),
            "pinned": bool(r["pinned"]),
            "sortOrder": int(r["sort_order"]),
            "updatedAt": int(r["updated_at"]),
            "deleted": bool(r["deleted"]),
        }

    def list_notes(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        where = "" if include_deleted else "WHERE deleted = 0"
        sql = f"SELECT id, content, pinned, sort_order, updated_at, deleted FROM notes {where} ORDER BY pinned DESC, sort_order ASC, updated_at DESC"
        with self._conn_ctx() as conn:
            rows = conn.execute(sql).fetchall()
            return [self._row_to_note(r) for r in rows]

    def upsert_note(
        self,
        content: str,
        *,
        note_id: str | None = None,
        pinned: bool | None = None,
        updated_at: int | None = None,
    ) -> dict[str, Any]:
        text = str(content or "").strip()
        if not text:
            raise ValueError("Note content cannot be empty")
        nid = str(note_id or uuid.uuid4().hex[:12]).strip()
        ts = int(updated_at if updated_at is not None else time.time() * 1000)

        with self._conn_ctx() as conn:
            existing = conn.execute(
                "SELECT id, pinned, sort_order FROM notes WHERE id = ?", (nid,)
            ).fetchone()
            if existing is None:
                min_row = conn.execute("SELECT MIN(sort_order) AS m FROM notes").fetchone()
                sort_order = (int(min_row["m"]) - 1) if (min_row and min_row["m"] is not None) else 0
                eff_pinned = 1 if pinned else 0
            else:
                sort_order = int(existing["sort_order"])
                eff_pinned = int(existing["pinned"]) if pinned is None else (1 if pinned else 0)

            conn.execute(
                """
                INSERT INTO notes (id, content, pinned, sort_order, updated_at, deleted)
                VALUES (?, ?, ?, ?, ?, 0)
                ON CONFLICT(id) DO UPDATE SET
                    content = excluded.content,
                    pinned = excluded.pinned,
                    updated_at = excluded.updated_at,
                    deleted = 0
                """,
                (nid, text[:5000], eff_pinned, sort_order, ts),
            )
            self._prune_notes_locked(conn)
            self._next_revision_locked(conn)
            conn.commit()
            row = conn.execute(
                "SELECT id, content, pinned, sort_order, updated_at, deleted FROM notes WHERE id = ?",
                (nid,),
            ).fetchone()
            return self._row_to_note(row)

    def _prune_notes_locked(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            DELETE FROM notes
            WHERE id NOT IN (
                SELECT id FROM notes
                ORDER BY deleted ASC, pinned DESC, updated_at DESC
                LIMIT ?
            )
            """,
            (self._max_items,),
        )

    def toggle_pin_note(self, note_id: str) -> dict[str, Any] | None:
        nid = str(note_id or "").strip()
        if not nid:
            return None
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            row = conn.execute(
                "SELECT id, pinned FROM notes WHERE id = ? AND deleted = 0", (nid,)
            ).fetchone()
            if row is None:
                return None
            new_pin = 0 if int(row["pinned"]) else 1
            conn.execute(
                "UPDATE notes SET pinned = ?, updated_at = ? WHERE id = ?",
                (new_pin, ts, nid),
            )
            self._next_revision_locked(conn)
            conn.commit()
            updated = conn.execute(
                "SELECT id, content, pinned, sort_order, updated_at, deleted FROM notes WHERE id = ?",
                (nid,),
            ).fetchone()
            return self._row_to_note(updated) if updated else None

    def delete_note(self, note_id: str) -> dict[str, Any] | None:
        nid = str(note_id or "").strip()
        if not nid:
            return None
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            row = conn.execute(
                "SELECT id, content, pinned, sort_order, updated_at, deleted FROM notes WHERE id = ?",
                (nid,),
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE notes SET deleted = 1, updated_at = ? WHERE id = ?",
                (ts, nid),
            )
            self._next_revision_locked(conn)
            conn.commit()
            out = self._row_to_note(row)
            out["deleted"] = True
            out["updatedAt"] = ts
            return out

    def reorder_notes(self, ordered_ids: list[str]) -> list[dict[str, Any]]:
        clean = [str(x).strip() for x in (ordered_ids or []) if str(x).strip()]
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            for idx, nid in enumerate(clean):
                conn.execute(
                    "UPDATE notes SET sort_order = ?, updated_at = ? WHERE id = ? AND deleted = 0",
                    (idx, ts, nid),
                )
            self._next_revision_locked(conn)
            conn.commit()
        return self.list_notes()

    # ── Todos CRUD ───────────────────────────────────────────

    @staticmethod
    def _row_to_todo(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(r["id"]),
            "title": str(r["title"]),
            "done": bool(r["done"]),
            "dueAt": int(r["due_at"]) if r["due_at"] is not None else None,
            "priority": int(r["priority"]),
            "sortOrder": int(r["sort_order"]),
            "updatedAt": int(r["updated_at"]),
            "deleted": bool(r["deleted"]),
        }

    def list_todos(self, include_deleted: bool = False) -> list[dict[str, Any]]:
        where = "" if include_deleted else "WHERE deleted = 0"
        sql = f"SELECT id, title, done, due_at, priority, sort_order, updated_at, deleted FROM todos {where} ORDER BY done ASC, sort_order ASC, updated_at DESC"
        with self._conn_ctx() as conn:
            rows = conn.execute(sql).fetchall()
            return [self._row_to_todo(r) for r in rows]

    def upsert_todo(
        self,
        title: str,
        *,
        todo_id: str | None = None,
        done: bool | None = None,
        due_at: int | None = None,
        priority: int | None = None,
        updated_at: int | None = None,
    ) -> dict[str, Any]:
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("Todo title cannot be empty")
        tid = str(todo_id or uuid.uuid4().hex[:12]).strip()
        ts = int(updated_at if updated_at is not None else time.time() * 1000)

        with self._conn_ctx() as conn:
            existing = conn.execute(
                "SELECT id, done, due_at, priority, sort_order FROM todos WHERE id = ?",
                (tid,),
            ).fetchone()
            if existing is None:
                min_row = conn.execute("SELECT MIN(sort_order) AS m FROM todos").fetchone()
                sort_order = (int(min_row["m"]) - 1) if (min_row and min_row["m"] is not None) else 0
                eff_done = 1 if done else 0
                eff_due = int(due_at) if due_at is not None else None
                eff_prio = max(0, min(2, int(priority or 0)))
            else:
                sort_order = int(existing["sort_order"])
                eff_done = int(existing["done"]) if done is None else (1 if done else 0)
                eff_due = int(due_at) if due_at is not None else existing["due_at"]
                eff_prio = max(0, min(2, int(priority))) if priority is not None else int(existing["priority"])

            conn.execute(
                """
                INSERT INTO todos (id, title, done, due_at, priority, sort_order, updated_at, deleted)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    done = excluded.done,
                    due_at = excluded.due_at,
                    priority = excluded.priority,
                    updated_at = excluded.updated_at,
                    deleted = 0
                """,
                (tid, clean_title[:500], eff_done, eff_due, eff_prio, sort_order, ts),
            )
            self._next_revision_locked(conn)
            conn.commit()
            row = conn.execute(
                "SELECT id, title, done, due_at, priority, sort_order, updated_at, deleted FROM todos WHERE id = ?",
                (tid,),
            ).fetchone()
            return self._row_to_todo(row)

    def toggle_todo(self, todo_id: str, done: bool | None = None) -> dict[str, Any] | None:
        tid = str(todo_id or "").strip()
        if not tid:
            return None
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            row = conn.execute(
                "SELECT id, done FROM todos WHERE id = ? AND deleted = 0", (tid,)
            ).fetchone()
            if row is None:
                return None
            new_done = (1 if done else 0) if done is not None else (0 if int(row["done"]) else 1)
            conn.execute(
                "UPDATE todos SET done = ?, updated_at = ? WHERE id = ?",
                (new_done, ts, tid),
            )
            self._next_revision_locked(conn)
            conn.commit()
            updated = conn.execute(
                "SELECT id, title, done, due_at, priority, sort_order, updated_at, deleted FROM todos WHERE id = ?",
                (tid,),
            ).fetchone()
            return self._row_to_todo(updated) if updated else None

    def delete_todo(self, todo_id: str) -> dict[str, Any] | None:
        tid = str(todo_id or "").strip()
        if not tid:
            return None
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            row = conn.execute(
                "SELECT id, title, done, due_at, priority, sort_order, updated_at, deleted FROM todos WHERE id = ?",
                (tid,),
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "UPDATE todos SET deleted = 1, updated_at = ? WHERE id = ?",
                (ts, tid),
            )
            self._next_revision_locked(conn)
            conn.commit()
            out = self._row_to_todo(row)
            out["deleted"] = True
            out["updatedAt"] = ts
            return out

    def reorder_todos(self, ordered_ids: list[str]) -> list[dict[str, Any]]:
        clean = [str(x).strip() for x in (ordered_ids or []) if str(x).strip()]
        ts = int(time.time() * 1000)
        with self._conn_ctx() as conn:
            for idx, tid in enumerate(clean):
                conn.execute(
                    "UPDATE todos SET sort_order = ?, updated_at = ? WHERE id = ? AND deleted = 0",
                    (idx, ts, tid),
                )
            self._next_revision_locked(conn)
            conn.commit()
        return self.list_todos()

    # ── Protocol v2 C6 Payloads & LWW Merge ──────────────────

    def build_notes_sync_payload(
        self,
        *,
        full: bool = False,
        items: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        notes = items if items is not None else self.list_notes(include_deleted=full)
        return {
            "notes": [
                {
                    "id": str(n.get("id") or ""),
                    "content": str(n.get("content") or ""),
                    "pinned": bool(n.get("pinned", False)),
                    "updatedAt": int(n.get("updatedAt") or 0),
                    "sortOrder": int(n.get("sortOrder", 0)),
                    "deleted": bool(n.get("deleted", False)),
                }
                for n in notes
            ],
            "revision": self.get_revision(),
            "full": bool(full),
        }

    def build_todo_sync_payload(
        self,
        *,
        full: bool = False,
        items: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        todos = items if items is not None else self.list_todos(include_deleted=full)
        return {
            "todos": [
                {
                    "id": str(t.get("id") or ""),
                    "title": str(t.get("title") or ""),
                    "done": bool(t.get("done", False)),
                    "dueAt": t.get("dueAt"),
                    "priority": int(t.get("priority", 0)),
                    "updatedAt": int(t.get("updatedAt") or 0),
                    "sortOrder": int(t.get("sortOrder", 0)),
                    "deleted": bool(t.get("deleted", False)),
                }
                for t in todos
            ],
            "revision": self.get_revision(),
            "full": bool(full),
        }

    def apply_remote_notes_sync(self, data: dict[str, Any]) -> dict[str, Any]:
        incoming = data.get("notes") if isinstance(data, dict) else None
        if not isinstance(incoming, list):
            return {"applied": 0, "skipped": 0, "revision": self.get_revision()}

        applied = 0
        skipped = 0
        with self._conn_ctx() as conn:
            for item in incoming:
                if not isinstance(item, dict):
                    continue
                nid = str(item.get("id") or "").strip()
                if not nid:
                    continue
                remote_ts = int(item.get("updatedAt") or 0)
                if remote_ts <= 0:
                    remote_ts = int(time.time() * 1000)
                existing = conn.execute(
                    "SELECT updated_at FROM notes WHERE id = ?", (nid,)
                ).fetchone()
                if existing is not None and int(existing["updated_at"]) > remote_ts:
                    skipped += 1
                    continue

                deleted = 1 if bool(item.get("deleted", False)) else 0
                content = str(item.get("content") or "")
                pinned = 1 if bool(item.get("pinned", False)) else 0
                sort_order = int(item.get("sortOrder", 0) or 0)
                conn.execute(
                    """
                    INSERT INTO notes (id, content, pinned, sort_order, updated_at, deleted)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        content = excluded.content,
                        pinned = excluded.pinned,
                        sort_order = excluded.sort_order,
                        updated_at = excluded.updated_at,
                        deleted = excluded.deleted
                    """,
                    (nid, content[:5000], pinned, sort_order, remote_ts, deleted),
                )
                applied += 1

            rev = self._next_revision_locked(conn) if applied else self.get_revision()
            conn.commit()
        return {"applied": applied, "skipped": skipped, "revision": rev}

    def apply_remote_todo_sync(self, data: dict[str, Any]) -> dict[str, Any]:
        incoming = data.get("todos") if isinstance(data, dict) else None
        if not isinstance(incoming, list):
            return {"applied": 0, "skipped": 0, "revision": self.get_revision()}

        applied = 0
        skipped = 0
        with self._conn_ctx() as conn:
            for item in incoming:
                if not isinstance(item, dict):
                    continue
                tid = str(item.get("id") or "").strip()
                if not tid:
                    continue
                remote_ts = int(item.get("updatedAt") or 0)
                if remote_ts <= 0:
                    remote_ts = int(time.time() * 1000)
                existing = conn.execute(
                    "SELECT updated_at FROM todos WHERE id = ?", (tid,)
                ).fetchone()
                if existing is not None and int(existing["updated_at"]) > remote_ts:
                    skipped += 1
                    continue

                deleted = 1 if bool(item.get("deleted", False)) else 0
                title = str(item.get("title") or "")
                done = 1 if bool(item.get("done", False)) else 0
                raw_due = item.get("dueAt")
                due_at = int(raw_due) if raw_due is not None else None
                priority = max(0, min(2, int(item.get("priority", 0) or 0)))
                sort_order = int(item.get("sortOrder", 0) or 0)
                conn.execute(
                    """
                    INSERT INTO todos (id, title, done, due_at, priority, sort_order, updated_at, deleted)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        done = excluded.done,
                        due_at = excluded.due_at,
                        priority = excluded.priority,
                        sort_order = excluded.sort_order,
                        updated_at = excluded.updated_at,
                        deleted = excluded.deleted
                    """,
                    (tid, title[:500], done, due_at, priority, sort_order, remote_ts, deleted),
                )
                applied += 1

            rev = self._next_revision_locked(conn) if applied else self.get_revision()
            conn.commit()
        return {"applied": applied, "skipped": skipped, "revision": rev}

    def apply_legacy_note_push(self, text: str, ts_ms: int | None = None) -> dict[str, Any] | None:
        clean = str(text or "").strip()
        if not clean:
            return None
        return self.upsert_note(clean, updated_at=ts_ms)

    # ── Offline Queue & Reconnect Flush ──────────────────────

    def enqueue_sync(self, msg_type: str, payload: dict[str, Any]) -> int:
        ts = int(time.time() * 1000)
        raw_json = json.dumps(payload, ensure_ascii=False)
        with self._conn_ctx() as conn:
            conn.execute(
                "INSERT INTO offline_queue (msg_type, payload_json, created_at) VALUES (?, ?, ?)",
                (str(msg_type), raw_json, ts),
            )
            conn.execute(
                """
                DELETE FROM offline_queue
                WHERE seq NOT IN (
                    SELECT seq FROM offline_queue ORDER BY seq DESC LIMIT ?
                )
                """,
                (MAX_OFFLINE_QUEUE,),
            )
            conn.commit()
            row = conn.execute("SELECT COUNT(*) AS c FROM offline_queue").fetchone()
            return int(row["c"]) if row else 0

    def pending_queue_count(self) -> int:
        with self._conn_ctx() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM offline_queue").fetchone()
            return int(row["c"]) if row else 0

    def list_offline_queue(self) -> list[dict[str, Any]]:
        with self._conn_ctx() as conn:
            rows = conn.execute(
                "SELECT seq, msg_type, payload_json, created_at FROM offline_queue ORDER BY seq ASC"
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    payload = json.loads(r["payload_json"])
                except Exception:
                    payload = {}
                out.append({
                    "seq": int(r["seq"]),
                    "type": str(r["msg_type"]),
                    "data": payload,
                    "createdAt": int(r["created_at"]),
                })
            return out

    @staticmethod
    def _ws_has_clients(ws: Any) -> bool:
        if ws is None:
            return False
        auth_cnt = int(getattr(ws, "authenticated_count", 0) or 0)
        cli_cnt = int(getattr(ws, "client_count", 0) or 0)
        return auth_cnt > 0 or cli_cnt > 0

    def flush_offline_queue(self, ws: Any) -> int:
        if not self._ws_has_clients(ws) or not hasattr(ws, "broadcast"):
            return 0
        flushed = 0
        with self._conn_ctx() as conn:
            rows = conn.execute(
                "SELECT seq, msg_type, payload_json FROM offline_queue ORDER BY seq ASC"
            ).fetchall()
            if not rows:
                return 0
            sent_seqs: list[int] = []
            for r in rows:
                try:
                    payload = json.loads(r["payload_json"])
                    ws.broadcast(str(r["msg_type"]), payload)
                    sent_seqs.append(int(r["seq"]))
                    flushed += 1
                except Exception:
                    log.debug("flush_offline_queue stopped on broadcast error", exc_info=True)
                    break
            if sent_seqs:
                placeholders = ",".join("?" for _ in sent_seqs)
                conn.execute(f"DELETE FROM offline_queue WHERE seq IN ({placeholders})", sent_seqs)
                conn.commit()
        return flushed

    def push_or_queue(self, ws: Any, msg_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if self._ws_has_clients(ws) and hasattr(ws, "broadcast"):
            flushed = self.flush_offline_queue(ws)
            try:
                ws.broadcast(msg_type, payload)
                return {
                    "sent": True,
                    "queued": False,
                    "flushed": flushed,
                    "queueSize": self.pending_queue_count(),
                }
            except Exception:
                log.debug("ws broadcast failed; falling back to offline queue", exc_info=True)
        q_size = self.enqueue_sync(msg_type, payload)
        return {"sent": False, "queued": True, "flushed": 0, "queueSize": q_size}


def register_ws_handlers(
    ws: Any,
    store: NotesSyncStore,
    *,
    on_change: Callable[[str, dict[str, Any]], None] | None = None,
    on_bubble: Callable[[str, str], None] | None = None,
) -> None:
    """Register C6 `notes.sync`, `todo.sync`, and enhanced `note.push` on `WsServer`."""
    if ws is None or not hasattr(ws, "register_handler"):
        return

    def _audit(ws_obj: Any, mtype: str, result: str, meta: dict[str, Any] | None, summary: str) -> None:
        audit = getattr(ws_obj, "audit_log", None)
        if audit is not None and hasattr(audit, "record"):
            try:
                audit.record(
                    msg_type=mtype,
                    result=result,
                    device_id=str((meta or {}).get("deviceId", "")),
                    device_name=str((meta or {}).get("deviceName", "")),
                    summary=summary[:120],
                )
            except Exception:
                pass

    def _on_notes_sync(_ws_conn: Any, _mid: str, _src: str, data: dict[str, Any], meta: dict[str, Any] | None) -> None:
        res = store.apply_remote_notes_sync(data or {})
        _audit(ws, "notes.sync", "allowed", meta, f"applied={res['applied']} skipped={res['skipped']}")
        if callable(on_change):
            try:
                on_change("notes.sync", res)
            except Exception:
                pass

    def _on_todo_sync(_ws_conn: Any, _mid: str, _src: str, data: dict[str, Any], meta: dict[str, Any] | None) -> None:
        res = store.apply_remote_todo_sync(data or {})
        _audit(ws, "todo.sync", "allowed", meta, f"applied={res['applied']} skipped={res['skipped']}")
        if callable(on_change):
            try:
                on_change("todo.sync", res)
            except Exception:
                pass

    def _on_note_push(_ws_conn: Any, _mid: str, _src: str, data: dict[str, Any], meta: dict[str, Any] | None) -> None:
        text = str((data or {}).get("text") or "").strip()
        if text:
            store.apply_legacy_note_push(text)
            if callable(on_bubble):
                on_bubble(f"📝 Note from phone: {text[:120]}", "info")
            elif callable(getattr(ws, "on_bubble", None)):
                ws.on_bubble(f"📝 Note from phone: {text[:120]}", "info")
            _audit(ws, "note.push", "allowed", meta, text[:120])
            if callable(on_change):
                try:
                    on_change("note.push", {"text": text})
                except Exception:
                    pass
        else:
            _audit(ws, "note.push", "failed", meta, "empty text")

    ws.register_handler("notes.sync", _on_notes_sync, require_auth=True)
    ws.register_handler("todo.sync", _on_todo_sync, require_auth=True)
    ws.register_handler("note.push", _on_note_push, require_auth=True)
