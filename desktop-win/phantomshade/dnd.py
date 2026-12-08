"""Do Not Disturb schedule, fullscreen auto-DND whitelist, and Shell 2 prefs (#24, #21-#26).

Provides:
- `SHELL2_PREFS_DEFAULTS` atomic JSON sidecar (`%LOCALAPPDATA%/PhantomShade/shell2_prefs.json`)
  storing additive Wave 2 preferences without mutating `config_schema.py` or `config.py`.
- `parse_hhmm`, `is_within_schedule`: same-day and cross-midnight (e.g. 23:00-08:00) quiet hours.
- `normalize_whitelist`, `is_process_whitelisted`: foreground executable whitelist matching.
- `evaluate_dnd`: unified manual + scheduled + fullscreen-auto DND evaluation with injectable clock
  and fullscreen/foreground probes for deterministic unit testing.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .config import data_dir

log = logging.getLogger(__name__)

_prefs_lock = threading.RLock()
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

VALID_MIRROR_MODES: tuple[str, ...] = ("bubble", "native", "toast", "both")
VALID_DOCK_EDGES: tuple[str, ...] = ("left", "right", "top")

SHELL2_PREFS_DEFAULTS: dict[str, Any] = {
    "hoverCustomText": "",
    "clickActionExt": "",
    "doubleClickActionExt": "",
    "middleClickActionExt": "",
    "wheelRequiresCtrl": True,
    "notifyMonitorIndex": -1,
    "toastPositionExt": "",
    "mirrorMode": "both",
    "fullscreenAutoDnd": False,
    "dndWhitelist": [],
    "widgetCardEnabled": False,
    "widgetCardLocked": False,
    "widgetCardPinned": True,
    "widgetCardX": None,
    "widgetCardY": None,
    "miniDockEdge": "right",
    "miniDockY": None,
    "miniDockAutoCollapse": True,
    "miniDockPinned": False,
    "httpPortRequested": 47825,
}


def shell2_prefs_path() -> Path:
    """Resolved lazily so tests can redirect LOCALAPPDATA / data_dir()."""
    return data_dir() / "shell2_prefs.json"


def _coerce_opt_int(val: Any, min_val: int | None = None, max_val: int | None = None) -> int | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return None
    try:
        iv = int(round(float(val))) if isinstance(val, str) and "." in val else int(val)
    except (TypeError, ValueError):
        return None
    if min_val is not None:
        iv = max(min_val, iv)
    if max_val is not None:
        iv = min(max_val, iv)
    return iv


def sanitize_shell2_prefs(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and normalize a full or partial `shell2_prefs` dictionary."""
    out: dict[str, Any] = {}
    if not isinstance(raw, dict):
        return out

    if "hoverCustomText" in raw:
        out["hoverCustomText"] = str(raw.get("hoverCustomText") or "").strip()[:120]
    for k in ("clickActionExt", "doubleClickActionExt", "middleClickActionExt"):
        if k in raw:
            out[k] = str(raw.get(k) or "").strip()[:48]
    for bk in (
        "wheelRequiresCtrl",
        "fullscreenAutoDnd",
        "widgetCardEnabled",
        "widgetCardLocked",
        "widgetCardPinned",
        "miniDockAutoCollapse",
        "miniDockPinned",
    ):
        if bk in raw:
            out[bk] = bool(raw.get(bk))
    if "notifyMonitorIndex" in raw:
        idx = _coerce_opt_int(raw.get("notifyMonitorIndex"), -1, 32)
        out["notifyMonitorIndex"] = -1 if idx is None else idx
    if "toastPositionExt" in raw:
        pos = str(raw.get("toastPositionExt") or "").strip().lower()
        out["toastPositionExt"] = pos if pos in ("", "above_pet", "top_left", "top_right", "bottom_left", "bottom_right") else ""
    if "mirrorMode" in raw:
        mm = str(raw.get("mirrorMode") or "both").strip().lower()
        out["mirrorMode"] = mm if mm in VALID_MIRROR_MODES else "both"
    if "dndWhitelist" in raw:
        out["dndWhitelist"] = normalize_whitelist(raw.get("dndWhitelist"))
    for coord in ("widgetCardX", "widgetCardY", "miniDockY"):
        if coord in raw:
            out[coord] = _coerce_opt_int(raw.get(coord), -16384, 16384)
    if "miniDockEdge" in raw:
        edge = str(raw.get("miniDockEdge") or "right").strip().lower()
        out["miniDockEdge"] = edge if edge in VALID_DOCK_EDGES else "right"
    if "httpPortRequested" in raw:
        port = _coerce_opt_int(raw.get("httpPortRequested"), 1024, 65535)
        if port is not None:
            out["httpPortRequested"] = port
    return out


def load_shell2_prefs(*, create_if_missing: bool = False) -> dict[str, Any]:
    """Load `shell2_prefs.json` merged over defaults without throwing."""
    data = json.loads(json.dumps(SHELL2_PREFS_DEFAULTS))
    try:
        path = shell2_prefs_path()
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(sanitize_shell2_prefs(loaded))
        elif create_if_missing:
            save_shell2_prefs(data)
    except Exception:
        log.debug("load_shell2_prefs failed; using defaults", exc_info=True)
    return data


def save_shell2_prefs(prefs: dict[str, Any]) -> dict[str, Any]:
    """Atomically persist `shell2_prefs.json` using temp file + os.replace."""
    clean = json.loads(json.dumps(SHELL2_PREFS_DEFAULTS))
    clean.update(sanitize_shell2_prefs(prefs))
    with _prefs_lock:
        path = shell2_prefs_path()
        tmp: Path | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix="shell2_prefs.", suffix=".tmp", dir=str(path.parent))
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(clean, ensure_ascii=False, indent=2))
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, path)
            tmp = None
        except Exception:
            log.exception("save_shell2_prefs failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
    return clean


def update_shell2_prefs(patch: dict[str, Any]) -> dict[str, Any]:
    """Merge `patch` into `shell2_prefs.json` atomically and return updated prefs."""
    with _prefs_lock:
        cur = load_shell2_prefs()
        cur.update(sanitize_shell2_prefs(patch))
        return save_shell2_prefs(cur)


def resolve_mirror_mode(cfg: dict[str, Any] | None, prefs: dict[str, Any] | None = None) -> str:
    """Resolve effective notification mirror mode (`bubble` | `native` | `toast` | `both`)."""
    p = prefs if isinstance(prefs, dict) else load_shell2_prefs()
    mm = str(p.get("mirrorMode") or "").strip().lower()
    if mm in VALID_MIRROR_MODES:
        return mm
    c = cfg if isinstance(cfg, dict) else {}
    toast_on = bool(c.get("toast", {}).get("enabled", True)) if isinstance(c.get("toast"), dict) else True
    native_on = bool(c.get("notify", {}).get("nativeEnabled", True)) if isinstance(c.get("notify"), dict) else True
    if toast_on and native_on:
        return "both"
    if toast_on:
        return "toast"
    if native_on:
        return "native"
    return "bubble"


# ── DND Schedule & Fullscreen Auto-DND (#24) ─────────────────

def parse_hhmm(value: str | None) -> tuple[int, int] | None:
    """Parse `HH:MM` (00:00–23:59) into `(hour, minute)` or None if invalid."""
    m = _HHMM_RE.fullmatch(str(value or "").strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def is_within_schedule(
    start_hhmm: str,
    end_hhmm: str,
    now: datetime | None = None,
) -> bool:
    """Return True if `now` falls within `[start_hhmm, end_hhmm)`, supporting cross-midnight."""
    start = parse_hhmm(start_hhmm)
    end = parse_hhmm(end_hhmm)
    if start is None or end is None:
        return False
    start_min = start[0] * 60 + start[1]
    end_min = end[0] * 60 + end[1]
    if start_min == end_min:
        return False
    dt = now if now is not None else datetime.now()
    cur_min = dt.hour * 60 + dt.minute
    if start_min < end_min:
        return start_min <= cur_min < end_min
    # Cross-midnight (e.g. 23:00 -> 08:00)
    return cur_min >= start_min or cur_min < end_min


def normalize_whitelist(raw: list[str] | str | None) -> list[str]:
    """Normalize process whitelist from list or comma/newline string."""
    if raw is None:
        return []
    if isinstance(raw, str):
        items = re.split(r"[,;\r\n]+", raw)
    elif isinstance(raw, (list, tuple, set)):
        items = [str(x) for x in raw]
    else:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = item.strip().lower()
        if not clean or clean in seen:
            continue
        seen.add(clean)
        out.append(clean[:120])
    return out


def is_process_whitelisted(proc_name: str, whitelist: list[str]) -> bool:
    """True if foreground process name matches any whitelist entry (with or without .exe)."""
    proc = str(proc_name or "").strip().lower()
    if not proc or not whitelist:
        return False
    proc_stem = proc[:-4] if proc.endswith(".exe") else proc
    for entry in whitelist:
        e = str(entry or "").strip().lower()
        if not e:
            continue
        e_stem = e[:-4] if e.endswith(".exe") else e
        if proc == e or proc_stem == e_stem:
            return True
    return False


def evaluate_dnd(
    cfg: dict[str, Any] | None,
    *,
    prefs: dict[str, Any] | None = None,
    now: datetime | None = None,
    is_fullscreen_fn: Callable[[], bool] | None = None,
    fg_process_fn: Callable[[], str] | None = None,
) -> dict[str, Any]:
    """Evaluate manual, scheduled, and fullscreen auto-DND state (#24)."""
    c = cfg if isinstance(cfg, dict) else {}
    p = prefs if isinstance(prefs, dict) else load_shell2_prefs()

    manual = bool(c.get("dnd", False))
    sched = c.get("dndSchedule", {}) if isinstance(c.get("dndSchedule"), dict) else {}
    sched_enabled = bool(sched.get("enabled", False))
    sched_start = str(sched.get("scheduleStart", "23:00") or "23:00")
    sched_end = str(sched.get("scheduleEnd", "07:00") or "07:00")
    scheduled = sched_enabled and is_within_schedule(sched_start, sched_end, now=now)

    fs_auto = bool(p.get("fullscreenAutoDnd", sched.get("fullscreenAutoDnd", False)))
    whitelist = normalize_whitelist(p.get("dndWhitelist") or sched.get("whitelist"))

    fullscreen_active = False
    fullscreen_whitelisted = False
    fg_process = ""

    if fs_auto:
        try:
            if is_fullscreen_fn is not None:
                is_fs = bool(is_fullscreen_fn())
            else:
                from .display_guard import is_fullscreen_on_monitor

                is_fs = bool(is_fullscreen_on_monitor(0))
        except Exception:
            is_fs = False

        if is_fs:
            try:
                if fg_process_fn is not None:
                    fg_process = str(fg_process_fn() or "").strip().lower()
                else:
                    from .win32_utils import get_foreground_process_name

                    fg_process = get_foreground_process_name(0)
            except Exception:
                fg_process = ""
            if is_process_whitelisted(fg_process, whitelist):
                fullscreen_whitelisted = True
            else:
                fullscreen_active = True

    active = manual or scheduled or fullscreen_active
    if manual:
        reason = "manual"
    elif scheduled:
        reason = "schedule"
    elif fullscreen_active:
        reason = "fullscreen"
    else:
        reason = "off"

    return {
        "active": active,
        "reason": reason,
        "manual": manual,
        "scheduled": scheduled,
        "fullscreen": fullscreen_active,
        "fullscreenAutoDnd": fs_auto,
        "fullscreenWhitelisted": fullscreen_whitelisted,
        "fgProcess": fg_process,
        "whitelist": whitelist,
        "scheduleEnabled": sched_enabled,
        "scheduleStart": sched_start,
        "scheduleEnd": sched_end,
    }
