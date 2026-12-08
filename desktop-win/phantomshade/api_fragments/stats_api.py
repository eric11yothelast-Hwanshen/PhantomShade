"""JS-bridge fragment for 7-Day Visual Statistics Dashboard (#49).

Zero side effects inside `install()`: StatsStore is created lazily on first call.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from ..stats_store import StatsStore

log = logging.getLogger(__name__)


def _ensure_stats_store(api: Any) -> StatsStore:
    store = getattr(api, "_stats_store", None)
    if store is None:
        srv = getattr(api, "server", None)
        db_target = getattr(getattr(srv, "_store", None), "_db_target", None)
        h_db = None
        if db_target and db_target != ":memory:":
            from pathlib import Path

            h_db = Path(db_target)
        store = StatsStore(history_db=h_db)
        api._stats_store = store
    return store


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Register statistics bridge methods & lightweight state-transition recorder."""

    srv = getattr(api, "server", None)
    if srv is not None and callable(getattr(srv, "push_state", None)) and not getattr(srv, "_shell4_stats_wrapped", False):
        orig_push_state = srv.push_state

        def _wrapped_push_state(payload: dict) -> None:
            orig_push_state(payload)
            db_target = getattr(getattr(srv, "_store", None), "_db_target", ":memory:")
            if db_target != ":memory:" or getattr(api, "_stats_store", None) is not None:
                try:
                    st = str((payload or {}).get("state") or "idle")
                    ts = (payload or {}).get("ts")
                    _ensure_stats_store(api).record_state_transition(st, ts_ms=int(ts) if ts else None)
                except Exception:
                    pass

        srv.push_state = _wrapped_push_state
        srv._shell4_stats_wrapped = True

    def stats_get_7day(self_api) -> str:
        store = _ensure_stats_store(self_api)
        return json.dumps(store.get_7day_stats(), ensure_ascii=False)

    def stats_record_pomodoro(self_api, minutes: int = 25, phase: str = "focus") -> str:
        store = _ensure_stats_store(self_api)
        store.record_pomodoro_session(int(minutes or 25), phase=str(phase or "focus"))
        return json.dumps({"ok": True, "stats": store.get_7day_stats()}, ensure_ascii=False)

    for name, fn in (
        ("stats_get_7day", stats_get_7day),
        ("stats_record_pomodoro", stats_record_pomodoro),
    ):
        register(name, fn)
