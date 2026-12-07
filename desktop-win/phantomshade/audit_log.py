"""Cross-device command audit log persisted as a 500-entry ring buffer JSONL (#10).

Each line in %LOCALAPPDATA%/PhantomShade/audit_log.jsonl is an independent JSON object:
    {"ts": 1765080000123, "deviceId": "...", "deviceName": "...", "type": "voice.command",
     "summary": "...", "result": "allowed"}

Valid results: "allowed" | "rejected" | "failed" | "blocked-by-permission".
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from .config import data_dir

log = logging.getLogger(__name__)

MAX_AUDIT_ENTRIES = 500
VALID_RESULTS = ("allowed", "rejected", "failed", "blocked-by-permission")


def default_audit_log_path() -> Path:
    return data_dir() / "audit_log.jsonl"


class AuditLog:
    """Thread-safe JSONL audit log with a 500-entry ring buffer."""

    def __init__(self, path: Path | None = None, max_entries: int = MAX_AUDIT_ENTRIES) -> None:
        self._path = path if path is not None else default_audit_log_path()
        self._max_entries = max(1, int(max_entries))
        self._lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    def record(
        self,
        msg_type: str,
        result: str,
        device_id: str = "",
        device_name: str = "",
        summary: str = "",
        ts: int | None = None,
    ) -> dict[str, Any]:
        eff_result = result if result in VALID_RESULTS else "failed"
        entry: dict[str, Any] = {
            "ts": int(ts if ts is not None else time.time() * 1000),
            "deviceId": str(device_id or "")[:64],
            "deviceName": str(device_name or "unknown")[:64],
            "type": str(msg_type or "unknown")[:64],
            "summary": str(summary or "")[:160],
            "result": eff_result,
        }
        line = json.dumps(entry, ensure_ascii=False)

        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            lines = self._read_lines_locked()
            lines.append(line)
            if len(lines) > self._max_entries:
                lines = lines[-self._max_entries :]
                self._write_lines_atomic_locked(lines)
            else:
                try:
                    with self._path.open("a", encoding="utf-8", newline="\n") as f:
                        f.write(line + "\n")
                except Exception:
                    log.exception("audit_log append failed")
        return entry

    def query(
        self,
        limit: int = 100,
        device_id: str | None = None,
        result: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return audit entries in reverse chronological order (newest first)."""
        with self._lock:
            lines = self._read_lines_locked()
        items: list[dict[str, Any]] = []
        for raw in reversed(lines):
            try:
                obj = json.loads(raw)
                if not isinstance(obj, dict):
                    continue
            except Exception:
                continue
            if device_id and obj.get("deviceId") != device_id and obj.get("deviceName") != device_id:
                continue
            if result and obj.get("result") != result:
                continue
            items.append(obj)
            if len(items) >= max(1, int(limit)):
                break
        return items

    def clear(self) -> None:
        with self._lock:
            self._write_lines_atomic_locked([])

    def _read_lines_locked(self) -> list[str]:
        if not self._path.is_file():
            return []
        try:
            text = self._path.read_text(encoding="utf-8", errors="replace")
            return [ln for ln in text.splitlines() if ln.strip()]
        except Exception:
            log.exception("audit_log read failed")
            return []

    def _write_lines_atomic_locked(self, lines: list[str]) -> None:
        tmp: Path | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix="audit_log.", suffix=".tmp", dir=str(self._path.parent)
            )
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                if lines:
                    f.write("\n".join(lines) + "\n")
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, self._path)
            tmp = None
        except Exception:
            log.exception("audit_log atomic write failed")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
