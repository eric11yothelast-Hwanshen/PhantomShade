"""Read-only 7-day analytics & activity aggregator (#49).

Aggregates local telemetry with zero cloud uploads:
- `history.db` opened strictly READ-ONLY (`?mode=ro` URI, closed immediately)
- `audit_log.jsonl` (cross-device commands)
- `voice_history.jsonl` (voice/manual command ranking)
- `state_events.jsonl` (ring-buffered Coding / Building / Thinking / Error / Done durations)
- `pomodoro_sessions.jsonl` (recorded focus minutes)
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .audit_log import default_audit_log_path
from .config import data_dir, history_db_path

log = logging.getLogger(__name__)

MAX_STATE_EVENTS = 2000
MAX_POMODORO_EVENTS = 1000
MAX_SPAN_SEC = 1800.0  # cap any single state span at 30 min (prevents overnight skew)
TRACKED_STATES = ("coding", "building", "thinking", "error", "done", "idle")
_POMODORO_RE = re.compile(r"(\d+)\s*(?:min|分鐘|分钟)", re.IGNORECASE)


def default_state_events_path() -> Path:
    return data_dir() / "state_events.jsonl"


def default_pomodoro_path() -> Path:
    return data_dir() / "pomodoro_sessions.jsonl"


def default_voice_history_path() -> Path:
    return data_dir() / "voice_history.jsonl"


def _append_ring_jsonl(path: Path, entry: dict[str, Any], max_lines: int, lock: threading.RLock) -> None:
    line = json.dumps(entry, ensure_ascii=False)
    with lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        if path.is_file():
            try:
                lines = [ln for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            except Exception:
                lines = []
        lines.append(line)
        if len(lines) > max_lines:
            lines = lines[-max_lines:]
            tmp: Path | None = None
            try:
                fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=str(path.parent))
                tmp = Path(tmp_name)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lines) + "\n")
                    f.flush()
                os.replace(tmp, path)
                tmp = None
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
        else:
            with path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = ln.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    out.append(obj)
            except Exception:
                continue
    except Exception:
        log.debug("failed reading jsonl %s", path, exc_info=True)
    return out


class StatsStore:
    """Thread-safe 7-day stats aggregator with strict read-only SQLite access."""

    def __init__(
        self,
        *,
        history_db: Path | None = None,
        audit_path: Path | None = None,
        voice_history_path: Path | None = None,
        state_events_path: Path | None = None,
        pomodoro_path: Path | None = None,
    ) -> None:
        self._history_db = history_db
        self._audit_path = audit_path
        self._voice_history_path = voice_history_path
        self._state_events_path = state_events_path
        self._pomodoro_path = pomodoro_path
        self._lock = threading.RLock()

    def _p_history(self) -> Path:
        return self._history_db if self._history_db is not None else history_db_path()

    def _p_audit(self) -> Path:
        return self._audit_path if self._audit_path is not None else default_audit_log_path()

    def _p_voice(self) -> Path:
        return self._voice_history_path if self._voice_history_path is not None else default_voice_history_path()

    def _p_states(self) -> Path:
        return self._state_events_path if self._state_events_path is not None else default_state_events_path()

    def _p_pomodoro(self) -> Path:
        return self._pomodoro_path if self._pomodoro_path is not None else default_pomodoro_path()

    def record_state_transition(self, state: str, ts_ms: int | None = None) -> None:
        st = str(state or "idle").strip().lower()
        if st not in TRACKED_STATES:
            st = "thinking" if st in ("listening", "processing") else "idle"
        ts = int(ts_ms if ts_ms is not None else time.time() * 1000)
        try:
            _append_ring_jsonl(self._p_states(), {"ts": ts, "state": st}, MAX_STATE_EVENTS, self._lock)
        except Exception:
            log.debug("record_state_transition skipped", exc_info=True)

    def record_pomodoro_session(self, minutes: int, phase: str = "focus", ts_ms: int | None = None) -> None:
        mins = max(1, min(180, int(minutes or 25)))
        ts = int(ts_ms if ts_ms is not None else time.time() * 1000)
        try:
            _append_ring_jsonl(
                self._p_pomodoro(),
                {"ts": ts, "minutes": mins, "phase": str(phase or "focus")},
                MAX_POMODORO_EVENTS,
                self._lock,
            )
        except Exception:
            log.debug("record_pomodoro_session skipped", exc_info=True)

    def _read_notifications_ro(self, since_ms: int) -> list[dict[str, Any]]:
        dbp = self._p_history()
        if not dbp.is_file():
            return []
        conn: sqlite3.Connection | None = None
        try:
            uri = f"{dbp.resolve().as_uri()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=2.0)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, ts, text, level, source FROM notifications WHERE ts >= ? ORDER BY ts ASC",
                (int(since_ms),),
            ).fetchall()
            return [
                {
                    "id": int(r["id"]),
                    "ts": int(r["ts"]),
                    "text": str(r["text"]),
                    "level": str(r["level"]),
                    "source": str(r["source"]),
                }
                for r in rows
            ]
        except Exception:
            log.debug("stats read-only query failed", exc_info=True)
            return []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def get_7day_stats(self, now_ms: int | None = None) -> dict[str, Any]:
        now_s = (now_ms / 1000.0) if now_ms is not None else time.time()
        now_dt = datetime.fromtimestamp(now_s)
        today = now_dt.date()
        start_day = today - timedelta(days=6)
        start_dt = datetime(start_day.year, start_day.month, start_day.day)
        since_ms = int(start_dt.timestamp() * 1000)
        end_ms = int((now_dt + timedelta(days=1)).timestamp() * 1000)

        day_keys: list[str] = []
        day_buckets: dict[str, dict[str, Any]] = {}
        for i in range(7):
            d = start_day + timedelta(days=i)
            key = d.strftime("%Y-%m-%d")
            day_keys.append(key)
            day_buckets[key] = {
                "date": key,
                "label": d.strftime("%m/%d"),
                "voiceWakes": 0,
                "notifications": 0,
                "pomodoroMinutes": 0,
            }

        def _day_for_ts(ts_val: int) -> str | None:
            if ts_val < since_ms or ts_val > end_ms:
                return None
            return datetime.fromtimestamp(ts_val / 1000.0).strftime("%Y-%m-%d")

        # 1. Notifications (voice wakes, errors, fallback pomodoro)
        notifs = self._read_notifications_ro(since_ms)
        error_count = 0
        for n in notifs:
            ts_v = int(n.get("ts") or 0)
            dk = _day_for_ts(ts_v)
            if not dk or dk not in day_buckets:
                continue
            day_buckets[dk]["notifications"] += 1
            src = str(n.get("source") or "")
            lvl = str(n.get("level") or "")
            txt = str(n.get("text") or "")
            if src == "voice" and ("wake" in txt.lower() or "heard" in txt.lower() or "聽到" in txt):
                day_buckets[dk]["voiceWakes"] += 1
            if lvl == "error":
                error_count += 1

        # 2. Voice history + Audit log -> wakes & top commands
        cmd_counter: Counter[str] = Counter()
        cmd_last_ts: dict[str, int] = {}

        voice_rows = _read_jsonl(self._p_voice())
        for vr in voice_rows:
            ts_v = int(vr.get("ts") or 0)
            dk = _day_for_ts(ts_v)
            if not dk:
                continue
            src = str(vr.get("source") or "")
            if src in ("kws", "asr") and dk in day_buckets:
                day_buckets[dk]["voiceWakes"] += 1
            cmd_txt = str(vr.get("normalizedText") or vr.get("rawText") or "").strip()
            if cmd_txt:
                cmd_counter[cmd_txt] += 1
                cmd_last_ts[cmd_txt] = max(cmd_last_ts.get(cmd_txt, 0), ts_v)

        audit_rows = _read_jsonl(self._p_audit())
        for ar in audit_rows:
            ts_v = int(ar.get("ts") or 0)
            dk = _day_for_ts(ts_v)
            if not dk:
                continue
            if str(ar.get("type") or "") == "voice.command":
                summary = str(ar.get("summary") or "").strip()
                if summary:
                    cmd_counter[summary] += 1
                    cmd_last_ts[summary] = max(cmd_last_ts.get(summary, 0), ts_v)

        # 3. Agent state durations from state_events.jsonl
        state_durations: dict[str, float] = {k: 0.0 for k in TRACKED_STATES}
        state_rows = [
            r for r in _read_jsonl(self._p_states())
            if since_ms <= int(r.get("ts") or 0) <= end_ms
        ]
        state_rows.sort(key=lambda r: int(r.get("ts") or 0))
        for idx, ev in enumerate(state_rows):
            st = str(ev.get("state") or "idle").lower()
            if st not in state_durations:
                st = "idle"
            t0 = int(ev.get("ts") or 0)
            t1 = int(state_rows[idx + 1].get("ts") or t0) if idx + 1 < len(state_rows) else int(now_s * 1000)
            dt_sec = max(0.0, min(MAX_SPAN_SEC, (t1 - t0) / 1000.0))
            state_durations[st] += dt_sec
            if st == "error" and idx == len(state_rows) - 1:
                error_count += 0

        # Also count error transitions explicitly
        error_transitions = sum(1 for ev in state_rows if str(ev.get("state") or "").lower() == "error")
        total_error_count = max(error_count, error_transitions)

        active_states = ("coding", "building", "thinking", "error", "done")
        active_total_sec = sum(state_durations[k] for k in active_states)
        state_percentages = {
            k: round((state_durations[k] * 100.0 / active_total_sec), 1) if active_total_sec > 0 else 0.0
            for k in active_states
        }

        # 4. Pomodoro focus minutes
        pomo_rows = _read_jsonl(self._p_pomodoro())
        pomo_sessions = 0
        for pr in pomo_rows:
            ts_v = int(pr.get("ts") or 0)
            dk = _day_for_ts(ts_v)
            if not dk or dk not in day_buckets:
                continue
            if str(pr.get("phase") or "focus") != "focus":
                continue
            mins = max(0, int(pr.get("minutes") or 0))
            day_buckets[dk]["pomodoroMinutes"] += mins
            pomo_sessions += 1

        # Fallback: extract pomodoro completion bubbles if no explicit pomodoro log existed for that notif
        if pomo_sessions == 0:
            for n in notifs:
                txt = str(n.get("text") or "")
                if "pomodoro" in txt.lower() or "番茄" in txt:
                    dk = _day_for_ts(int(n.get("ts") or 0))
                    if dk and dk in day_buckets:
                        m = _POMODORO_RE.search(txt)
                        mins = int(m.group(1)) if m else 25
                        day_buckets[dk]["pomodoroMinutes"] += mins
                        pomo_sessions += 1

        days_list = [day_buckets[k] for k in day_keys]
        total_wakes = sum(d["voiceWakes"] for d in days_list)
        total_notifs = sum(d["notifications"] for d in days_list)
        total_pomo_mins = sum(d["pomodoroMinutes"] for d in days_list)
        total_cmds = sum(cmd_counter.values())

        top_commands = [
            {"command": cmd, "count": cnt, "lastTs": cmd_last_ts.get(cmd, 0)}
            for cmd, cnt in cmd_counter.most_common(8)
        ]

        has_data = any([
            total_wakes > 0,
            total_notifs > 0,
            total_cmds > 0,
            total_pomo_mins > 0,
            active_total_sec > 0,
        ])

        return {
            "hasData": has_data,
            "days": days_list,
            "stateDurations": {k: round(v, 1) for k, v in state_durations.items()},
            "statePercentages": state_percentages,
            "topCommands": top_commands,
            "pomodoro": {
                "totalMinutes7d": total_pomo_mins,
                "sessions7d": pomo_sessions,
                "todayMinutes": day_buckets[day_keys[-1]]["pomodoroMinutes"],
                "avgDailyMinutes": round(total_pomo_mins / 7.0, 1),
            },
            "kpi": {
                "totalWakes7d": total_wakes,
                "totalCommands7d": total_cmds,
                "totalNotifications7d": total_notifs,
                "focusMinutes7d": total_pomo_mins,
                "errorCount7d": total_error_count,
            },
        }
