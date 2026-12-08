"""Advanced Notification Center, Audit Query & Approval Rule Engine (#54, #55, #100).

- `NotifCenter` queries `history.db` strictly READ-ONLY (`?mode=ro`) with date range,
  source, level, and text search, supports single/batch delete & N-day prune, and
  exports UTF-8-with-BOM CSV (Excel friendly) and JSON.
- `ApprovalRuleEngine` evaluates custom blacklist / whitelist rules persisted in
  `approval_rules.json` plus in-memory per-session tool approvals, and records all
  decisions into `approval_history.jsonl` and `AuditLog`.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audit_log import AuditLog, default_audit_log_path
from .config import data_dir, exports_dir, history_db_path

log = logging.getLogger(__name__)

MAX_APPROVAL_HISTORY = 500
DEFAULT_APPROVAL_RULES: dict[str, Any] = {
    "enabled": True,
    "blacklist": [],
    "whitelist": [],
}


def default_approval_rules_path() -> Path:
    return data_dir() / "approval_rules.json"


def default_approval_history_path() -> Path:
    return data_dir() / "approval_history.jsonl"


def _parse_date_bounds(date_from: str = "", date_to: str = "") -> tuple[int | None, int | None]:
    start_ms: int | None = None
    end_ms: int | None = None
    df = str(date_from or "").strip()
    dt = str(date_to or "").strip()
    if df:
        try:
            d0 = datetime.strptime(df[:10], "%Y-%m-%d")
            start_ms = int(d0.timestamp() * 1000)
        except ValueError:
            pass
    if dt:
        try:
            d1 = datetime.strptime(dt[:10], "%Y-%m-%d").replace(hour=23, minute=59, second=59, microsecond=999000)
            end_ms = int(d1.timestamp() * 1000)
        except ValueError:
            pass
    return start_ms, end_ms


def _atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


class NotifCenter:
    """Read-only advanced filter, batch cleanup, and CSV/JSON exporter for history.db."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        audit_path: Path | None = None,
    ) -> None:
        self._explicit_db = db_path
        self._explicit_audit = audit_path
        self._lock = threading.RLock()

    @property
    def db_path(self) -> Path:
        if self._explicit_db is not None:
            return Path(self._explicit_db)
        return history_db_path()

    @property
    def audit_path(self) -> Path:
        if self._explicit_audit is not None:
            return Path(self._explicit_audit)
        return default_audit_log_path()

    def _connect_ro(self) -> sqlite3.Connection | None:
        p = self.db_path
        if not p.is_file():
            return None
        uri = f"{p.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=2.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _connect_rw(self) -> sqlite3.Connection | None:
        p = self.db_path
        if not p.is_file():
            return None
        conn = sqlite3.connect(str(p), check_same_thread=False, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=3000;")
        return conn

    @staticmethod
    def _build_where(
        *,
        query: str = "",
        source: str = "",
        level: str = "",
        date_from: str = "",
        date_to: str = "",
        ts_from: int | None = None,
        ts_to: int | None = None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        q = str(query or "").strip().lower()
        if q:
            clauses.append("LOWER(text) LIKE ?")
            params.append(f"%{q}%")

        src_raw = str(source or "").strip()
        if src_raw and src_raw.lower() != "all":
            srcs = [s.strip() for s in src_raw.split(",") if s.strip() and s.strip().lower() != "all"]
            if len(srcs) == 1:
                clauses.append("source = ?")
                params.append(srcs[0])
            elif srcs:
                ph = ",".join("?" for _ in srcs)
                clauses.append(f"source IN ({ph})")
                params.extend(srcs)

        lvl_raw = str(level or "").strip()
        if lvl_raw and lvl_raw.lower() != "all":
            lvls = [lv.strip() for lv in lvl_raw.split(",") if lv.strip() and lv.strip().lower() != "all"]
            if len(lvls) == 1:
                clauses.append("level = ?")
                params.append(lvls[0])
            elif lvls:
                ph = ",".join("?" for _ in lvls)
                clauses.append(f"level IN ({ph})")
                params.extend(lvls)

        d_start, d_end = _parse_date_bounds(date_from, date_to)
        eff_start = int(ts_from) if ts_from is not None else d_start
        eff_end = int(ts_to) if ts_to is not None else d_end
        if eff_start is not None:
            clauses.append("ts >= ?")
            params.append(eff_start)
        if eff_end is not None:
            clauses.append("ts <= ?")
            params.append(eff_end)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return where, params

    def query_notifications(
        self,
        *,
        query: str = "",
        source: str = "",
        level: str = "",
        date_from: str = "",
        date_to: str = "",
        ts_from: int | None = None,
        ts_to: int | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> dict[str, Any]:
        lim = max(1, min(1000, int(limit or 200)))
        off = max(0, int(offset or 0))
        conn: sqlite3.Connection | None = None
        try:
            conn = self._connect_ro()
            if conn is None:
                return {"items": [], "total": 0, "filtered": 0, "limit": lim, "offset": off}

            total_row = conn.execute("SELECT COUNT(*) AS c FROM notifications").fetchone()
            total_all = int(total_row["c"]) if total_row else 0

            where, params = self._build_where(
                query=query,
                source=source,
                level=level,
                date_from=date_from,
                date_to=date_to,
                ts_from=ts_from,
                ts_to=ts_to,
            )
            flt_row = conn.execute(f"SELECT COUNT(*) AS c FROM notifications {where}", params).fetchone()
            filtered = int(flt_row["c"]) if flt_row else 0

            sql = f"SELECT id, ts, text, level, source FROM notifications {where} ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?"
            rows = conn.execute(sql, [*params, lim, off]).fetchall()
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
            return {"items": items, "total": total_all, "filtered": filtered, "limit": lim, "offset": off}
        except Exception:
            log.debug("query_notifications failed", exc_info=True)
            return {"items": [], "total": 0, "filtered": 0, "limit": lim, "offset": off}
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def delete_notification(self, row_id: int) -> bool:
        return self.delete_notifications_batch([int(row_id)]) > 0

    def delete_notifications_batch(self, row_ids: list[int]) -> int:
        ids = [int(x) for x in (row_ids or []) if str(x).strip().lstrip("-").isdigit()]
        if not ids:
            return 0
        with self._lock:
            conn: sqlite3.Connection | None = None
            try:
                conn = self._connect_rw()
                if conn is None:
                    return 0
                ph = ",".join("?" for _ in ids)
                cur = conn.execute(f"DELETE FROM notifications WHERE id IN ({ph})", ids)
                conn.commit()
                return int(cur.rowcount or 0)
            except Exception:
                log.exception("delete_notifications_batch failed")
                return 0
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def prune_older_than_days(self, days: int, *, now_ms: int | None = None) -> int:
        keep_days = max(0, int(days or 0))
        ref_ms = int(now_ms if now_ms is not None else time.time() * 1000)
        cutoff_ms = ref_ms - keep_days * 86400 * 1000
        with self._lock:
            conn: sqlite3.Connection | None = None
            try:
                conn = self._connect_rw()
                if conn is None:
                    return 0
                cur = conn.execute("DELETE FROM notifications WHERE ts < ?", (cutoff_ms,))
                conn.commit()
                return int(cur.rowcount or 0)
            except Exception:
                log.exception("prune_older_than_days failed")
                return 0
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def export_notifications(
        self,
        *,
        fmt: str = "csv",
        query: str = "",
        source: str = "",
        level: str = "",
        date_from: str = "",
        date_to: str = "",
        export_dir: Path | str | None = None,
    ) -> str:
        eff_fmt = str(fmt or "csv").strip().lower()
        if eff_fmt not in ("csv", "json"):
            raise ValueError(f"Unsupported export format: {fmt}")

        res = self.query_notifications(
            query=query,
            source=source,
            level=level,
            date_from=date_from,
            date_to=date_to,
            limit=1000,
            offset=0,
        )
        items = res["items"]
        target_dir = Path(export_dir) if export_dir is not None else exports_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")

        if eff_fmt == "json":
            out_path = target_dir / f"notifications-{stamp}.json"
            out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
            return str(out_path)

        out_path = target_dir / f"notifications-{stamp}.csv"
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "ts", "iso_time", "level", "source", "text"])
            for it in items:
                iso_t = datetime.fromtimestamp(int(it["ts"]) / 1000.0).strftime("%Y-%m-%d %H:%M:%S")
                writer.writerow([it["id"], it["ts"], iso_t, it["level"], it["source"], it["text"]])
        return str(out_path)

    def query_audit(
        self,
        *,
        limit: int = 200,
        result: str = "",
        device_id: str = "",
        msg_type: str = "",
        query: str = "",
        date_from: str = "",
        date_to: str = "",
    ) -> list[dict[str, Any]]:
        audit = AuditLog(path=self.audit_path)
        raw_items = audit.query(limit=500, device_id=device_id or None, result=result or None)
        d_start, d_end = _parse_date_bounds(date_from, date_to)
        q_low = str(query or "").strip().lower()
        mt = str(msg_type or "").strip().lower()

        filtered: list[dict[str, Any]] = []
        for it in raw_items:
            ts_v = int(it.get("ts") or 0)
            if d_start is not None and ts_v < d_start:
                continue
            if d_end is not None and ts_v > d_end:
                continue
            if mt and mt != "all" and str(it.get("type") or "").lower() != mt:
                continue
            if q_low:
                hay = f"{it.get('type', '')} {it.get('summary', '')} {it.get('deviceName', '')}".lower()
                if q_low not in hay:
                    continue
            filtered.append(it)
            if len(filtered) >= max(1, int(limit or 200)):
                break
        return filtered


# ── #55 High-Risk Approval History & Blacklist/Whitelist Rules ──

def _matches_pattern(pattern: str, haystack: str) -> bool:
    pat = str(pattern or "").strip()
    if not pat:
        return False
    if pat.startswith("re:"):
        expr = pat[3:].strip()
        if not expr:
            return False
        try:
            return bool(re.search(expr, haystack, re.IGNORECASE))
        except re.error:
            return expr.lower() in haystack.lower()
    return pat.lower() in haystack.lower()


def _normalize_rule_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        s = str(raw or "").strip()
        if not s:
            continue
        low = s.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(s[:200])
    return out


class ApprovalRuleEngine:
    """Evaluates blacklist/whitelist/session rules and records approval decisions."""

    def __init__(
        self,
        *,
        rules_path: Path | None = None,
        history_path: Path | None = None,
        audit_log: AuditLog | None = None,
    ) -> None:
        self._rules_path = rules_path
        self._history_path = history_path
        self._audit_log = audit_log
        self._lock = threading.RLock()
        self._session_allowed: set[str] = set()

    @property
    def rules_path(self) -> Path:
        return self._rules_path if self._rules_path is not None else default_approval_rules_path()

    @property
    def history_path(self) -> Path:
        return self._history_path if self._history_path is not None else default_approval_history_path()

    def _get_audit(self) -> AuditLog:
        return self._audit_log if self._audit_log is not None else AuditLog()

    def get_rules(self) -> dict[str, Any]:
        with self._lock:
            p = self.rules_path
            out = {
                "enabled": True,
                "blacklist": [],
                "whitelist": [],
            }
            if p.is_file():
                try:
                    loaded = json.loads(p.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        out["enabled"] = bool(loaded.get("enabled", True))
                        out["blacklist"] = _normalize_rule_list(loaded.get("blacklist"))
                        out["whitelist"] = _normalize_rule_list(loaded.get("whitelist"))
                except Exception:
                    log.debug("approval_rules.json load failed", exc_info=True)
            return out

    def save_rules(self, data: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("rules payload must be an object")
        with self._lock:
            cur = self.get_rules()
            cleaned = {
                "enabled": bool(data.get("enabled", cur["enabled"])),
                "blacklist": _normalize_rule_list(data.get("blacklist", cur["blacklist"])),
                "whitelist": _normalize_rule_list(data.get("whitelist", cur["whitelist"])),
            }
            _atomic_write_json(self.rules_path, cleaned)
            return cleaned

    def add_rule(self, list_type: str, pattern: str) -> dict[str, Any]:
        lt = "blacklist" if str(list_type).strip().lower() == "blacklist" else "whitelist"
        pat = str(pattern or "").strip()
        if not pat:
            raise ValueError("Rule pattern cannot be empty")
        rules = self.get_rules()
        rules[lt] = _normalize_rule_list([*rules[lt], pat])
        return self.save_rules(rules)

    def remove_rule(self, list_type: str, pattern: str) -> dict[str, Any]:
        lt = "blacklist" if str(list_type).strip().lower() == "blacklist" else "whitelist"
        pat_low = str(pattern or "").strip().lower()
        rules = self.get_rules()
        rules[lt] = [p for p in rules[lt] if p.lower() != pat_low]
        return self.save_rules(rules)

    @staticmethod
    def session_key(tool_name: str, summary_key: str = "") -> str:
        t = str(tool_name or "tool").strip().lower() or "tool"
        sk = str(summary_key or "").strip().lower()
        return f"{t}:{sk}" if sk else t

    def allow_for_session(self, tool_name: str, summary_key: str = "") -> str:
        key = self.session_key(tool_name, summary_key)
        with self._lock:
            self._session_allowed.add(key)
        return key

    def list_session_allowed(self) -> list[str]:
        with self._lock:
            return sorted(self._session_allowed)

    def clear_session_allowed(self) -> int:
        with self._lock:
            cnt = len(self._session_allowed)
            self._session_allowed.clear()
            return cnt

    def evaluate(self, tool_name: str, summary: str) -> dict[str, Any]:
        """Evaluate blacklist -> session allowlist -> whitelist -> interactive ask."""
        tname = str(tool_name or "tool").strip()
        summ = str(summary or "").strip()
        haystack = f"{tname} {summ}".strip()
        rules = self.get_rules()

        if rules.get("enabled", True):
            for pat in rules["blacklist"]:
                if _matches_pattern(pat, haystack):
                    return {
                        "decision": "deny",
                        "auto": True,
                        "ruleType": "blacklist",
                        "matchedRule": pat,
                        "reason": f"Matched blacklist rule: {pat}",
                    }

        with self._lock:
            sess_tool_key = self.session_key(tname)
            sess_full_key = self.session_key(tname, summ[:64])
            if sess_tool_key in self._session_allowed:
                return {
                    "decision": "allow",
                    "auto": True,
                    "ruleType": "session",
                    "matchedRule": sess_tool_key,
                    "reason": f"Session allowlist: {tname}",
                }
            if sess_full_key in self._session_allowed:
                return {
                    "decision": "allow",
                    "auto": True,
                    "ruleType": "session",
                    "matchedRule": sess_full_key,
                    "reason": f"Session allowlist: {sess_full_key}",
                }

        if rules.get("enabled", True):
            for pat in rules["whitelist"]:
                if _matches_pattern(pat, haystack):
                    return {
                        "decision": "allow",
                        "auto": True,
                        "ruleType": "whitelist",
                        "matchedRule": pat,
                        "reason": f"Matched whitelist rule: {pat}",
                    }

        return {
            "decision": "ask",
            "auto": False,
            "ruleType": "none",
            "matchedRule": "",
            "reason": "",
        }

    def record_decision(
        self,
        *,
        request_id: str,
        tool_name: str,
        summary: str,
        decision: str,
        rule_type: str = "manual",
        matched_rule: str = "",
        reason: str = "",
        source: str = "agent-hook",
        ts_ms: int | None = None,
    ) -> dict[str, Any]:
        ts = int(ts_ms if ts_ms is not None else time.time() * 1000)
        eff_dec = str(decision or "ask").strip().lower()
        entry = {
            "ts": ts,
            "requestId": str(request_id or ""),
            "toolName": str(tool_name or "tool")[:80],
            "summary": str(summary or "")[:300],
            "decision": eff_dec,
            "ruleType": str(rule_type or "manual"),
            "matchedRule": str(matched_rule or ""),
            "reason": str(reason or ""),
            "source": str(source or "agent-hook"),
        }
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock:
            p = self.history_path
            p.parent.mkdir(parents=True, exist_ok=True)
            lines: list[str] = []
            if p.is_file():
                try:
                    lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
                except Exception:
                    lines = []
            lines.append(line)
            if len(lines) > MAX_APPROVAL_HISTORY:
                lines = lines[-MAX_APPROVAL_HISTORY:]
                tmp: Path | None = None
                try:
                    fd, tmp_name = tempfile.mkstemp(prefix=p.stem + ".", suffix=".tmp", dir=str(p.parent))
                    tmp = Path(tmp_name)
                    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                        f.write("\n".join(lines) + "\n")
                        f.flush()
                    os.replace(tmp, p)
                    tmp = None
                finally:
                    if tmp is not None:
                        tmp.unlink(missing_ok=True)
            else:
                with p.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(line + "\n")

        # Always record into AuditLog so high-risk rule decisions are auditable
        try:
            audit_res = "rejected" if eff_dec == "deny" else ("allowed" if eff_dec == "allow" else "failed")
            self._get_audit().record(
                msg_type="approval.rule",
                result=audit_res,
                device_id=str(source or "agent-hook"),
                device_name=str(source or "agent-hook"),
                summary=f"{entry['toolName']} [{entry['ruleType']}] {entry['reason'] or entry['summary']}"[:160],
                ts=ts,
            )
        except Exception:
            log.debug("approval audit record skipped", exc_info=True)
        return entry

    def list_history(self, limit: int = 100, decision: str = "") -> list[dict[str, Any]]:
        p = self.history_path
        if not p.is_file():
            return []
        dec_f = str(decision or "").strip().lower()
        out: list[dict[str, Any]] = []
        with self._lock:
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except Exception:
                return []
        for raw in reversed(lines):
            s = raw.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if not isinstance(obj, dict):
                    continue
            except Exception:
                continue
            if dec_f and dec_f != "all" and str(obj.get("decision") or "").lower() != dec_f:
                continue
            out.append(obj)
            if len(out) >= max(1, int(limit or 100)):
                break
        return out

    def clear_history(self) -> None:
        with self._lock:
            p = self.history_path
            if p.is_file():
                p.unlink(missing_ok=True)
