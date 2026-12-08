"""JS-bridge fragment for Bidirectional Notes/Todos Sync (#47) & Clipboard History (#48).

Zero disk I/O or SQLite opens inside `install()`: stores are created lazily on first call.
Binds C6 WS handlers (`notes.sync`, `todo.sync`, `note.push`, `clipboard.history`,
`clipboard.sync`) automatically once `api.ws` is available.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable

from ..clipboard_history import (
    ClipboardHistoryStore,
    register_ws_handlers as register_clip_ws_handlers,
)
from ..notes_sync import (
    NotesSyncStore,
    register_ws_handlers as register_notes_ws_handlers,
)

log = logging.getLogger(__name__)


def _get_ws(api: Any) -> Any:
    ws = getattr(api, "ws", None)
    if ws is not None:
        return ws
    ch = getattr(api, "command_handler", None)
    return getattr(ch, "ws", None) if ch is not None else None


def _ensure_notes_store(api: Any) -> NotesSyncStore:
    store = getattr(api, "_notes_store", None)
    if store is None:
        cfg = getattr(api, "cfg", {}) or {}
        max_items = int((cfg.get("notes", {}) or {}).get("maxItems", 500) or 500)
        store = NotesSyncStore(max_items=max_items)
        api._notes_store = store
    return store


def _ensure_clip_store(api: Any) -> ClipboardHistoryStore:
    store = getattr(api, "_clipboard_store", None)
    if store is None:
        cfg = getattr(api, "cfg", None)
        store = ClipboardHistoryStore(cfg=cfg if isinstance(cfg, dict) else None)
        api._clipboard_store = store
    return store


def _bind_ws_if_ready(api: Any) -> Any:
    ws = _get_ws(api)
    if ws is None or not hasattr(ws, "register_handler"):
        return ws
    if getattr(api, "_shell4_notes_ws_bound", None) is ws:
        return ws

    notes_store = _ensure_notes_store(api)
    clip_store = _ensure_clip_store(api)
    register_notes_ws_handlers(ws, notes_store)
    register_clip_ws_handlers(ws, clip_store)
    api._shell4_notes_ws_bound = ws
    return ws


def _maybe_flush_offline(api: Any, ws: Any, notes_store: NotesSyncStore) -> int:
    if ws is None:
        return 0
    if notes_store.pending_queue_count() > 0:
        return notes_store.flush_offline_queue(ws)
    return 0


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Register Notes, Todos, and Clipboard History bridge methods."""

    # Bind immediately if tests injected `ws` into PetApi(..., ws=ws)
    _bind_ws_if_ready(api)

    # ── Notes (#47) ──────────────────────────────────────────
    def notes_list_all(self_api) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        _maybe_flush_offline(self_api, ws, store)
        return json.dumps(
            {
                "notes": store.list_notes(),
                "revision": store.get_revision(),
                "pendingQueue": store.pending_queue_count(),
            },
            ensure_ascii=False,
        )

    def notes_upsert(self_api, payload_json: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        try:
            data = json.loads(payload_json) if isinstance(payload_json, str) else payload_json
            if isinstance(data, str):
                data = {"content": data}
            if not isinstance(data, dict):
                return json.dumps({"ok": False, "error": "payload must be an object"})
            note = store.upsert_note(
                str(data.get("content") or ""),
                note_id=data.get("id") or None,
                pinned=data.get("pinned") if "pinned" in data else None,
            )
            sync_payload = store.build_notes_sync_payload(items=[note])
            sync_res = store.push_or_queue(ws, "notes.sync", sync_payload)
            return json.dumps({"ok": True, "note": note, "sync": sync_res}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def notes_toggle_pin(self_api, note_id: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        note = store.toggle_pin_note(note_id)
        if note is None:
            return json.dumps({"ok": False, "error": "Note not found"})
        sync_res = store.push_or_queue(ws, "notes.sync", store.build_notes_sync_payload(items=[note]))
        return json.dumps({"ok": True, "note": note, "sync": sync_res}, ensure_ascii=False)

    def notes_delete(self_api, note_id: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        deleted = store.delete_note(note_id)
        if deleted is None:
            return json.dumps({"ok": False, "error": "Note not found"})
        sync_res = store.push_or_queue(ws, "notes.sync", store.build_notes_sync_payload(items=[deleted]))
        return json.dumps({"ok": True, "note": deleted, "sync": sync_res}, ensure_ascii=False)

    def notes_reorder(self_api, ids_json: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        try:
            ids = json.loads(ids_json) if isinstance(ids_json, str) else list(ids_json or [])
            items = store.reorder_notes(ids)
            sync_res = store.push_or_queue(ws, "notes.sync", store.build_notes_sync_payload(full=False))
            return json.dumps({"ok": True, "notes": items, "sync": sync_res}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    # ── Todos (#47) ──────────────────────────────────────────
    def todos_list_all(self_api) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        _maybe_flush_offline(self_api, ws, store)
        return json.dumps(
            {
                "todos": store.list_todos(),
                "revision": store.get_revision(),
                "pendingQueue": store.pending_queue_count(),
            },
            ensure_ascii=False,
        )

    def todos_upsert(self_api, payload_json: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        try:
            data = json.loads(payload_json) if isinstance(payload_json, str) else payload_json
            if isinstance(data, str):
                data = {"title": data}
            if not isinstance(data, dict):
                return json.dumps({"ok": False, "error": "payload must be an object"})
            todo = store.upsert_todo(
                str(data.get("title") or ""),
                todo_id=data.get("id") or None,
                done=data.get("done") if "done" in data else None,
                due_at=data.get("dueAt") if "dueAt" in data else None,
                priority=data.get("priority") if "priority" in data else None,
            )
            sync_res = store.push_or_queue(ws, "todo.sync", store.build_todo_sync_payload(items=[todo]))
            return json.dumps({"ok": True, "todo": todo, "sync": sync_res}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def todos_toggle(self_api, todo_id: str, done: Any = None) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        todo = store.toggle_todo(todo_id, done=None if done is None else bool(done))
        if todo is None:
            return json.dumps({"ok": False, "error": "Todo not found"})
        sync_res = store.push_or_queue(ws, "todo.sync", store.build_todo_sync_payload(items=[todo]))
        return json.dumps({"ok": True, "todo": todo, "sync": sync_res}, ensure_ascii=False)

    def todos_delete(self_api, todo_id: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        deleted = store.delete_todo(todo_id)
        if deleted is None:
            return json.dumps({"ok": False, "error": "Todo not found"})
        sync_res = store.push_or_queue(ws, "todo.sync", store.build_todo_sync_payload(items=[deleted]))
        return json.dumps({"ok": True, "todo": deleted, "sync": sync_res}, ensure_ascii=False)

    def todos_reorder(self_api, ids_json: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        try:
            ids = json.loads(ids_json) if isinstance(ids_json, str) else list(ids_json or [])
            items = store.reorder_todos(ids)
            sync_res = store.push_or_queue(ws, "todo.sync", store.build_todo_sync_payload(full=False))
            return json.dumps({"ok": True, "todos": items, "sync": sync_res}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def notes_sync_now(self_api) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        flushed = _maybe_flush_offline(self_api, ws, store)
        r1 = store.push_or_queue(ws, "notes.sync", store.build_notes_sync_payload(full=True))
        r2 = store.push_or_queue(ws, "todo.sync", store.build_todo_sync_payload(full=True))
        return json.dumps(
            {
                "ok": bool(r1.get("sent") and r2.get("sent")),
                "flushed": flushed,
                "notesSync": r1,
                "todoSync": r2,
                "pendingQueue": store.pending_queue_count(),
                "revision": store.get_revision(),
            },
            ensure_ascii=False,
        )

    def notes_get_sync_status(self_api) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_notes_store(self_api)
        connected = NotesSyncStore._ws_has_clients(ws)
        flushed = _maybe_flush_offline(self_api, ws, store) if connected else 0
        return json.dumps(
            {
                "connected": connected,
                "pendingQueue": store.pending_queue_count(),
                "flushed": flushed,
                "revision": store.get_revision(),
            },
            ensure_ascii=False,
        )

    # ── Clipboard History & Image Transfer (#48) ─────────────
    def clipboard_get_history(self_api) -> str:
        _bind_ws_if_ready(self_api)
        store = _ensure_clip_store(self_api)
        return json.dumps(
            {
                "items": store.list_items(),
                "maxItems": store.get_max_items(),
                "otpGuard": store.get_otp_guard(),
            },
            ensure_ascii=False,
        )

    def clipboard_add_text(self_api, text: str) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_clip_store(self_api)
        item = store.add_text(text, src="desktop-win")
        if item is None:
            return json.dumps({"ok": False, "error": "Clipboard text cannot be empty"})
        if ws is not None and hasattr(ws, "broadcast") and NotesSyncStore._ws_has_clients(ws):
            try:
                ws.broadcast("clipboard.history", store.build_history_sync_payload())
            except Exception:
                pass
        return json.dumps({"ok": True, "item": item}, ensure_ascii=False)

    def clipboard_add_image(self_api, data_uri: str, label: str = "") -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_clip_store(self_api)
        try:
            item = store.add_image(data_uri=data_uri, label=label, src="desktop-win")
            if ws is not None and hasattr(ws, "broadcast") and NotesSyncStore._ws_has_clients(ws):
                try:
                    ws.broadcast("clipboard.history", store.build_history_sync_payload())
                except Exception:
                    pass
            return json.dumps({"ok": True, "item": item}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def clipboard_pick_image(self_api) -> str:
        win = getattr(self_api, "main_window", None) or getattr(self_api, "window", None)
        if win is None or not hasattr(win, "create_file_dialog"):
            return json.dumps({"ok": False, "error": "File dialog unavailable"})
        try:
            import webview

            selected = win.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=("Images (*.png;*.jpg;*.jpeg;*.webp;*.bmp)", "All files (*.*)"),
            )
            if not selected:
                return json.dumps({"ok": False, "cancelled": True})
            chosen = Path(selected[0] if isinstance(selected, (list, tuple)) else str(selected))
            raw_bytes = chosen.read_bytes()
            ext = chosen.suffix.lower().lstrip(".")
            mime = f"image/{'jpeg' if ext in ('jpg', 'jpeg') else (ext or 'png')}"
            store = _ensure_clip_store(self_api)
            item = store.add_image(raw_bytes=raw_bytes, mime_type=mime, label=chosen.name, src="desktop-win")
            return json.dumps({"ok": True, "item": item}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def clipboard_capture_local(self_api) -> str:
        store = _ensure_clip_store(self_api)
        try:
            from ..win32_utils import get_clipboard_text

            txt = get_clipboard_text()
        except Exception:
            txt = ""
        if not txt or not txt.strip():
            return json.dumps({"ok": False, "error": "Local clipboard has no text"})
        item = store.add_text(txt, src="desktop-win")
        return json.dumps({"ok": True, "item": item}, ensure_ascii=False)

    def clipboard_copy_item(self_api, item_id: str) -> str:
        store = _ensure_clip_store(self_api)
        item = store.get_item(item_id)
        if item is None:
            return json.dumps({"ok": False, "error": "Clipboard entry not found"})
        if item["kind"] == "text":
            copied = False
            try:
                from ..win32_utils import set_clipboard_text

                copied = bool(set_clipboard_text(item["text"]))
            except Exception:
                copied = False
            return json.dumps({"ok": True, "copiedToSystem": copied, "item": item}, ensure_ascii=False)
        return json.dumps({"ok": True, "copiedToSystem": False, "item": item}, ensure_ascii=False)

    def clipboard_push_item(self_api, item_id: str, force_otp: bool = False) -> str:
        ws = _bind_ws_if_ready(self_api)
        store = _ensure_clip_store(self_api)
        res = store.push_item_to_phone(ws, item_id, force_otp=bool(force_otp))
        return json.dumps(res, ensure_ascii=False)

    def clipboard_delete_item(self_api, item_id: str) -> str:
        store = _ensure_clip_store(self_api)
        return json.dumps({"ok": store.delete_item(item_id)}, ensure_ascii=False)

    def clipboard_clear_history(self_api) -> str:
        store = _ensure_clip_store(self_api)
        removed = store.clear()
        return json.dumps({"ok": True, "removed": removed}, ensure_ascii=False)

    def clipboard_set_max(self_api, max_items: int) -> str:
        store = _ensure_clip_store(self_api)
        cap = store.set_max_items(max_items)
        if callable(getattr(self_api, "set_setting", None)):
            try:
                self_api.set_setting("clipboard.historyMax", cap)
            except Exception:
                pass
        return json.dumps({"ok": True, "maxItems": cap, "items": store.list_items()}, ensure_ascii=False)

    # Also bind WS lazily when get_shell_state runs (main.py sets api.ws after PetApi.__init__)
    orig_shell_state = getattr(api, "get_shell_state", None)
    if callable(orig_shell_state):
        def _bind_on_shell_state(self_api) -> str:
            ws = _bind_ws_if_ready(self_api)
            if ws is not None and getattr(self_api, "_notes_store", None) is not None:
                _maybe_flush_offline(self_api, ws, self_api._notes_store)
            return orig_shell_state()

        register("get_shell_state", _bind_on_shell_state)

    for name, fn in (
        ("notes_list_all", notes_list_all),
        ("notes_upsert", notes_upsert),
        ("notes_toggle_pin", notes_toggle_pin),
        ("notes_delete", notes_delete),
        ("notes_reorder", notes_reorder),
        ("todos_list_all", todos_list_all),
        ("todos_upsert", todos_upsert),
        ("todos_toggle", todos_toggle),
        ("todos_delete", todos_delete),
        ("todos_reorder", todos_reorder),
        ("notes_sync_now", notes_sync_now),
        ("notes_get_sync_status", notes_get_sync_status),
        ("clipboard_get_history", clipboard_get_history),
        ("clipboard_add_text", clipboard_add_text),
        ("clipboard_add_image", clipboard_add_image),
        ("clipboard_pick_image", clipboard_pick_image),
        ("clipboard_capture_local", clipboard_capture_local),
        ("clipboard_copy_item", clipboard_copy_item),
        ("clipboard_push_item", clipboard_push_item),
        ("clipboard_delete_item", clipboard_delete_item),
        ("clipboard_clear_history", clipboard_clear_history),
        ("clipboard_set_max", clipboard_set_max),
    ):
        register(name, fn)
