"""JS-bridge fragment for non-blocking Voice & Macro Hot-Reload (#52, C6 macro.list).

Uses distinct async method names so `ext/voice_macro_ext.py` never shadows them.
Zero disk I/O or threads inside `install()`.
"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from ..keywords_editor import read_keywords_file, validate_keyword_entry, write_keywords_file
from ..macro_engine import (
    MacroStore,
    broadcast_macro_list_v2,
    broadcast_macros_sync,
    build_macro_list_v2_payload,
    build_macros_sync_payload,
)
from ..model_downloader import asr_status, default_models_dir, resolve_model_paths
from ..voice_config import load_voice_config, sanitize_voice_patch, save_voice_config
from ..voice_wake import list_input_devices, probe_microphones

log = logging.getLogger(__name__)


def _get_ws(api: Any) -> Any:
    ws = getattr(api, "ws", None)
    if ws is not None:
        return ws
    ch = getattr(api, "command_handler", None)
    return getattr(ch, "ws", None) if ch is not None else None


def _ensure_macro_store(api: Any) -> MacroStore:
    st = getattr(api, "_shell4_macro_store", None)
    if st is None:
        st = MacroStore()
        api._shell4_macro_store = st
    return st


def _keywords_file_path(api: Any) -> Path:
    voice_cfg = (getattr(api, "cfg", None) or {}).get("voice", {})
    explicit = voice_cfg.get("keywordsFile")
    if explicit:
        return Path(explicit)
    root = Path(voice_cfg.get("modelsDir") or default_models_dir())
    resolved = resolve_model_paths(root)
    if resolved and resolved.get("keywordsFile"):
        return Path(resolved["keywordsFile"])
    return root / "keywords.txt"


def _bind_macro_ws_if_ready(api: Any) -> Any:
    ws = _get_ws(api)
    if ws is None or not hasattr(ws, "register_handler"):
        return ws
    if getattr(api, "_shell4_macro_ws_bound", None) is ws:
        return ws

    store = _ensure_macro_store(api)

    def _on_macro_list(ws_conn: Any, mid: str, _src: str, _data: dict[str, Any], _meta: dict[str, Any] | None) -> Any:
        payload = build_macro_list_v2_payload(store.get_macros())
        send_fn = getattr(ws, "_send", None)
        if callable(send_fn) and ws_conn is not None:
            from ..ws_server import envelope

            return send_fn(ws_conn, envelope("macro.list", payload, reply_to=mid or None))
        if hasattr(ws, "broadcast"):
            ws.broadcast("macro.list", payload)
        return None

    ws.register_handler("macro.list", _on_macro_list, require_auth=True)
    api._shell4_macro_ws_bound = ws
    return ws


def _broadcast_macros_bg(api: Any, macros: list[dict[str, Any]]) -> None:
    ws = _bind_macro_ws_if_ready(api)
    if ws is None:
        return

    def _send() -> None:
        try:
            broadcast_macros_sync(ws, macros)
            broadcast_macro_list_v2(ws, macros)
        except Exception:
            log.debug("background macro broadcast skipped", exc_info=True)

    threading.Thread(target=_send, daemon=True, name="phantom-macro-sync").start()


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Register non-blocking Voice & Macro studio bridge methods."""

    _bind_macro_ws_if_ready(api)

    def voice_probe_hardware(self_api) -> str:
        _bind_macro_ws_if_ready(self_api)
        v = getattr(self_api, "voice", None)
        list_fn = getattr(v, "list_input_devices", None) if v is not None else None
        probe = probe_microphones(list_fn if callable(list_fn) else list_input_devices)
        st = v.status() if v is not None and hasattr(v, "status") else {}
        reload_st = v.reload_status() if v is not None and hasattr(v, "reload_status") else {}
        return json.dumps(
            {
                "micCount": probe["count"],
                "noMic": not probe["available"],
                "devices": probe["devices"],
                "running": bool(st.get("running", False)),
                "enabled": bool(st.get("enabled", True)),
                "installed": bool(st.get("installed", False)),
                "asrInstalled": bool(st.get("asrInstalled", False)),
                "asr": asr_status(),
                "restarting": bool(reload_st.get("restarting", False)),
            },
            ensure_ascii=False,
        )

    def voice_save_settings_async(self_api, patch_json: str) -> str:
        try:
            raw_patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            clean = sanitize_voice_patch(raw_patch)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

        vcfg = load_voice_config()
        need_restart = False
        for k, val in clean.items():
            if k in ("deviceIndex", "keywordsThreshold", "asrEnabled", "vadThreshold") and vcfg.get(k) != val:
                need_restart = True
            vcfg[k] = val
        save_voice_config(vcfg)

        v = getattr(self_api, "voice", None)
        list_fn = getattr(v, "list_input_devices", None) if v is not None else None
        probe = probe_microphones(list_fn if callable(list_fn) else list_input_devices)
        restarting = False
        if probe["available"] and need_restart and v is not None:
            running = bool(v.status().get("running")) if hasattr(v, "status") else False
            if running and hasattr(v, "restart_async"):
                v.restart_async()
                restarting = True
        return json.dumps(
            {
                "ok": True,
                "restarting": restarting,
                "micCount": probe["count"],
                "noMic": not probe["available"],
                "settings": vcfg,
            },
            ensure_ascii=False,
        )

    def voice_save_keywords_async(self_api, entries_json: str) -> str:
        try:
            entries = json.loads(entries_json) if isinstance(entries_json, str) else entries_json
            if not isinstance(entries, list):
                return json.dumps({"ok": False, "error": "entries must be a list"})
            for item in entries:
                ok_v, err_v = validate_keyword_entry(item)
                if not ok_v:
                    return json.dumps({"ok": False, "error": err_v}, ensure_ascii=False)
            kw_path = _keywords_file_path(self_api)
            saved = write_keywords_file(kw_path, entries)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

        v = getattr(self_api, "voice", None)
        list_fn = getattr(v, "list_input_devices", None) if v is not None else None
        probe = probe_microphones(list_fn if callable(list_fn) else list_input_devices)
        restarting = False
        if probe["available"] and v is not None:
            running = bool(v.status().get("running")) if hasattr(v, "status") else False
            if running and hasattr(v, "restart_async"):
                v.restart_async()
                restarting = True
        return json.dumps(
            {
                "ok": True,
                "restarting": restarting,
                "micCount": probe["count"],
                "noMic": not probe["available"],
                "entries": saved,
            },
            ensure_ascii=False,
        )

    def voice_restart_async(self_api) -> str:
        v = getattr(self_api, "voice", None)
        if v is None:
            return json.dumps({"ok": False, "restarting": False, "error": "Voice controller unavailable"})
        list_fn = getattr(v, "list_input_devices", None)
        probe = probe_microphones(list_fn if callable(list_fn) else list_input_devices)
        if not probe["available"]:
            return json.dumps({"ok": False, "restarting": False, "noMic": True, "micCount": 0})
        if hasattr(v, "restart_async"):
            v.restart_async()
            return json.dumps({"ok": True, "restarting": True, "noMic": False, "micCount": probe["count"]})
        return json.dumps({"ok": False, "restarting": False, "error": "restart_async unsupported"})

    def voice_get_reload_status(self_api) -> str:
        v = getattr(self_api, "voice", None)
        list_fn = getattr(v, "list_input_devices", None) if v is not None else None
        probe = probe_microphones(list_fn if callable(list_fn) else list_input_devices)
        st = (
            v.reload_status()
            if v is not None and hasattr(v, "reload_status")
            else {"restarting": False, "lastReloadOk": None, "lastReloadReason": "", "lastReloadMessage": "", "lastReloadTs": 0}
        )
        st["micCount"] = probe["count"]
        st["noMic"] = not probe["available"]
        st["running"] = bool(v and hasattr(v, "status") and v.status().get("running"))
        return json.dumps(st, ensure_ascii=False)

    def macro_save_and_sync(self_api, macros_json: str) -> str:
        store = _ensure_macro_store(self_api)
        try:
            items = json.loads(macros_json) if isinstance(macros_json, str) else macros_json
            if not isinstance(items, list):
                return json.dumps({"ok": False, "error": "macros must be a list"})
            saved = store.set_macros(items)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

        _broadcast_macros_bg(self_api, saved)
        return json.dumps(
            {
                "ok": True,
                "macros": saved,
                "syncPayload": build_macros_sync_payload(saved),
                "v2Payload": build_macro_list_v2_payload(saved),
            },
            ensure_ascii=False,
        )

    def macro_upsert(self_api, macro_json: str) -> str:
        store = _ensure_macro_store(self_api)
        try:
            item = json.loads(macro_json) if isinstance(macro_json, str) else macro_json
            if not isinstance(item, dict):
                return json.dumps({"ok": False, "error": "macro must be an object"})
            mid = str(item.get("id") or f"macro-{uuid.uuid4().hex[:8]}").strip()
            item = {**item, "id": mid}
            cur = store.get_macros()
            replaced = False
            next_list: list[dict[str, Any]] = []
            for m in cur:
                if m.get("id") == mid:
                    next_list.append(item)
                    replaced = True
                else:
                    next_list.append(m)
            if not replaced:
                next_list.append(item)
            saved = store.set_macros(next_list)
            _broadcast_macros_bg(self_api, saved)
            return json.dumps({"ok": True, "macros": saved}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def macro_delete(self_api, macro_id: str) -> str:
        store = _ensure_macro_store(self_api)
        mid = str(macro_id or "").strip()
        cur = store.get_macros()
        filtered = [m for m in cur if m.get("id") != mid]
        saved = store.set_macros(filtered)
        _broadcast_macros_bg(self_api, saved)
        return json.dumps({"ok": True, "macros": saved, "removed": len(filtered) != len(cur)}, ensure_ascii=False)

    def alias_delete(self_api, heard: str) -> str:
        store = _ensure_macro_store(self_api)
        aliases = store.get_aliases()
        removed = aliases.pop(str(heard or "").strip(), None) is not None
        saved = store.set_aliases(aliases)
        return json.dumps({"ok": True, "removed": removed, "aliases": saved}, ensure_ascii=False)

    for name, fn in (
        ("voice_probe_hardware", voice_probe_hardware),
        ("voice_save_settings_async", voice_save_settings_async),
        ("voice_save_keywords_async", voice_save_keywords_async),
        ("voice_restart_async", voice_restart_async),
        ("voice_get_reload_status", voice_get_reload_status),
        ("macro_save_and_sync", macro_save_and_sync),
        ("macro_upsert", macro_upsert),
        ("macro_delete", macro_delete),
        ("alias_delete", alias_delete),
    ):
        register(name, fn)
