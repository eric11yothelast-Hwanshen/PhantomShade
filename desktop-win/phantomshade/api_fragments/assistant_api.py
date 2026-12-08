"""JS-bridge fragment for Optional BYOK AI Assistant, Floating Chat & Shell 4 i18n (#45, #46).

Zero side effects inside `install()`: stores are instantiated lazily on first call.
"""
from __future__ import annotations

import json
import logging
import sys
from typing import Any, Callable

from .. import i18n
from ..ai_chat import (
    FLOATING_CHAT_SIZES,
    PROVIDER_PRESETS,
    AiChatSession,
    ByokStore,
    load_floating_chat_prefs,
    save_floating_chat_prefs,
)

log = logging.getLogger(__name__)

SHELL4_NAMESPACES: tuple[str, ...] = (
    "chat",
    "notes",
    "stats",
    "tools",
    "voice",
    "macro",
)


def load_shell4_bundles(locale: str | None = None) -> dict[str, str]:
    """Load the 6 Shell 4 locale namespaces merged over their English fallbacks."""
    loc = i18n.normalize_locale(locale) if locale else i18n.get_locale()
    merged: dict[str, str] = {}
    for ns in SHELL4_NAMESPACES:
        merged.update(i18n.load_namespace_bundle(ns, loc))
    return merged


def _ensure_chat_session(api: Any) -> AiChatSession:
    sess = getattr(api, "_ai_chat_session", None)
    if sess is None:
        byok = getattr(api, "_byok_store", None)
        if byok is None:
            byok = ByokStore()
            api._byok_store = byok
        sess = AiChatSession(byok_store=byok)
        api._ai_chat_session = sess
    return sess


def _sync_floating_aux_spec(width: int, height: int) -> None:
    """Update in-memory AUX_WINDOW_SPECS['floating_chat'] to load ui/floating_chat.html."""
    for mod_name in ("__main__", "main"):
        mod = sys.modules.get(mod_name)
        specs = getattr(mod, "AUX_WINDOW_SPECS", None) if mod is not None else None
        if isinstance(specs, dict) and "floating_chat" in specs:
            specs["floating_chat"].update(
                {
                    "path": "ui/floating_chat.html",
                    "hash": "",
                    "width": int(width),
                    "height": int(height),
                    "frameless": True,
                    "on_top": True,
                    "resizable": True,
                    "focus": True,
                }
            )


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Register AI assistant, floating chat, and Shell 4 i18n bridge methods."""

    # ── BYOK Config (#45) ────────────────────────────────────
    def ai_get_config(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps(sess.byok.get_public_config(), ensure_ascii=False)

    def ai_save_config(self_api, patch_json: str) -> str:
        sess = _ensure_chat_session(self_api)
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "patch must be an object"})
            pub = sess.byok.save_config(patch)
            with sess._lock:
                sess._bump_locked()
            return json.dumps({"ok": True, "config": pub}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def ai_clear_api_key(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        pub = sess.byok.clear_api_key()
        with sess._lock:
            sess._bump_locked()
        return json.dumps({"ok": True, "config": pub}, ensure_ascii=False)

    def ai_get_presets(self_api) -> str:
        return json.dumps(PROVIDER_PRESETS, ensure_ascii=False)

    def ai_test_connection(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps(sess.test_connection(), ensure_ascii=False)

    # ── Shared Chat Session & SSE Streaming (#45, #46) ───────
    def chat_get_state(self_api, since_version: int = 0) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps(sess.get_state(since_version=int(since_version or 0)), ensure_ascii=False)

    def chat_send_message(self_api, text: str) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps(sess.send_message(text), ensure_ascii=False)

    def chat_cancel_stream(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps({"ok": sess.cancel_stream()}, ensure_ascii=False)

    def chat_retry_last(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps(sess.retry_last(), ensure_ascii=False)

    def chat_clear_history(self_api) -> str:
        sess = _ensure_chat_session(self_api)
        return json.dumps({"ok": sess.clear_history()}, ensure_ascii=False)

    # ── Floating Chat Aux Window & Double-Click (#46) ────────
    def chat_get_floating_size(self_api) -> str:
        return json.dumps(load_floating_chat_prefs(), ensure_ascii=False)

    def chat_set_floating_size(self_api, size: str) -> str:
        prefs = save_floating_chat_prefs(size)
        _sync_floating_aux_spec(prefs["width"], prefs["height"])
        aux = getattr(self_api, "aux_windows", None)
        win = aux.get("floating_chat") if isinstance(aux, dict) else None
        if win is not None and hasattr(win, "resize"):
            try:
                win.resize(int(prefs["width"]), int(prefs["height"]))
            except Exception:
                log.debug("floating_chat window resize skipped", exc_info=True)
        return json.dumps({"ok": True, **prefs}, ensure_ascii=False)

    def open_floating_chat(self_api, size: str | None = None) -> str:
        prefs = save_floating_chat_prefs(size) if size else load_floating_chat_prefs()
        _sync_floating_aux_spec(prefs["width"], prefs["height"])
        opened = False
        if callable(getattr(self_api, "open_aux_window", None)):
            try:
                opened = bool(self_api.open_aux_window("floating_chat"))
            except Exception:
                log.debug("open_aux_window(floating_chat) failed", exc_info=True)
        return json.dumps({"ok": opened, **prefs}, ensure_ascii=False)

    def close_floating_chat(self_api) -> bool:
        aux = getattr(self_api, "aux_windows", None)
        win = aux.get("floating_chat") if isinstance(aux, dict) else None
        if win is not None:
            try:
                if hasattr(win, "hide"):
                    win.hide()
                elif hasattr(win, "close"):
                    win.close()
                return True
            except Exception:
                pass
        return False

    def handle_pet_double_click(self_api) -> str:
        """Honor pet.doubleClickAction contract (`open_chat` -> open floating chat)."""
        cfg = getattr(self_api, "cfg", {}) or {}
        pet_cfg = cfg.get("pet", {}) if isinstance(cfg, dict) else {}
        action = str(pet_cfg.get("doubleClickAction", "command_input") or "command_input")
        if action == "open_chat":
            res = json.loads(open_floating_chat(self_api))
            return json.dumps({"action": "open_chat", "ok": bool(res.get("ok"))}, ensure_ascii=False)
        if action == "open_main" and callable(getattr(self_api, "open_console", None)):
            self_api.open_console()
            return json.dumps({"action": "open_main", "ok": True})
        if action == "open_palette" and callable(getattr(self_api, "open_palette", None)):
            self_api.open_palette()
            return json.dumps({"action": "open_palette", "ok": True})
        return json.dumps({"action": action, "ok": True})

    # ── Shell 4 i18n Namespace Bridge ────────────────────────
    def get_shell4_i18n_bundle(self_api, locale: str = "") -> str:
        loc = locale or (getattr(self_api, "cfg", {}) or {}).get("ui", {}).get("locale", i18n.get_locale())
        return json.dumps(load_shell4_bundles(loc), ensure_ascii=False)

    orig_get_i18n_bundle = getattr(api, "get_i18n_bundle", None)

    def wrapped_get_i18n_bundle(self_api, locale: str = "") -> str:
        loc = locale or (getattr(self_api, "cfg", {}) or {}).get("ui", {}).get("locale", i18n.get_locale())
        base: dict[str, str] = {}
        if callable(orig_get_i18n_bundle):
            try:
                loaded = json.loads(orig_get_i18n_bundle(loc))
                if isinstance(loaded, dict):
                    base.update(loaded)
            except Exception:
                pass
        s4 = load_shell4_bundles(loc)
        for k, v in s4.items():
            base.setdefault(k, v)
        return json.dumps(base, ensure_ascii=False)

    orig_get_shell_state = getattr(api, "get_shell_state", None)

    def wrapped_get_shell_state(self_api) -> str:
        raw = orig_get_shell_state() if callable(orig_get_shell_state) else "{}"
        try:
            snap = json.loads(raw)
        except Exception:
            return raw
        if isinstance(snap, dict):
            loc = snap.get("locale") or i18n.get_locale()
            bundle = snap.get("i18nBundle")
            if isinstance(bundle, dict):
                s4 = load_shell4_bundles(loc)
                for k, v in s4.items():
                    bundle.setdefault(k, v)
            sess = _ensure_chat_session(self_api)
            snap["ai"] = {
                "configured": sess.byok.is_configured(),
                "floatingSizes": {k: list(v) for k, v in FLOATING_CHAT_SIZES.items()},
            }
            return json.dumps(snap, ensure_ascii=False)
        return raw

    def wrapped_broadcast_i18n_changed(self_api, locale: str | None = None) -> int:
        loc = i18n.normalize_locale(locale or i18n.get_locale())
        merged_bundle = i18n.load_all_bundles(loc)
        for k, v in load_shell4_bundles(loc).items():
            merged_bundle.setdefault(k, v)
        payload = json.dumps({"locale": loc, "bundle": merged_bundle}, ensure_ascii=False)
        script = (
            "(function(d){"
            "try{window.dispatchEvent(new CustomEvent('i18n.changed',{detail:d}));}catch(_){}"
            "try{if(window.PhantomI18n&&window.PhantomI18n.apply){window.PhantomI18n.apply(d);}}catch(_){}"
            "try{if(window.Phantom&&window.Phantom.onI18nChanged){window.Phantom.onI18nChanged(d);}}catch(_){}"
            f"}})({payload});"
        )
        targets: list[Any] = []
        seen_ids: set[int] = set()

        def _add(win: Any) -> None:
            if win is not None and id(win) not in seen_ids:
                seen_ids.add(id(win))
                targets.append(win)

        _add(getattr(self_api, "main_window", None))
        _add(getattr(self_api, "console_window", None))
        _add(getattr(self_api, "window", None))
        pm = getattr(self_api, "pet_manager", None)
        if pm is not None and hasattr(pm, "active_windows"):
            try:
                for pw in pm.active_windows():
                    _add(pw)
            except Exception:
                pass
        _add(getattr(self_api, "palette_window", None))
        _add(getattr(self_api, "mini_dock_window", None))
        for aw in list((getattr(self_api, "aux_windows", None) or {}).values()):
            _add(aw)
        for ew in list((getattr(self_api, "ext_windows", None) or {}).values()):
            _add(ew)

        notified = 0
        for win in targets:
            eval_fn = getattr(win, "evaluate_js", None)
            if callable(eval_fn):
                try:
                    eval_fn(script)
                    notified += 1
                except Exception:
                    log.debug("i18n broadcast skipped for closed window", exc_info=True)
        return notified

    for name, fn in (
        ("ai_get_config", ai_get_config),
        ("ai_save_config", ai_save_config),
        ("ai_clear_api_key", ai_clear_api_key),
        ("ai_get_presets", ai_get_presets),
        ("ai_test_connection", ai_test_connection),
        ("chat_get_state", chat_get_state),
        ("chat_send_message", chat_send_message),
        ("chat_cancel_stream", chat_cancel_stream),
        ("chat_retry_last", chat_retry_last),
        ("chat_clear_history", chat_clear_history),
        ("chat_get_floating_size", chat_get_floating_size),
        ("chat_set_floating_size", chat_set_floating_size),
        ("open_floating_chat", open_floating_chat),
        ("close_floating_chat", close_floating_chat),
        ("handle_pet_double_click", handle_pet_double_click),
        ("get_shell4_i18n_bundle", get_shell4_i18n_bundle),
        ("get_i18n_bundle", wrapped_get_i18n_bundle),
        ("get_shell_state", wrapped_get_shell_state),
        ("broadcast_i18n_changed", wrapped_broadcast_i18n_changed),
    ):
        register(name, fn)
