"""Shell 3 Win32 / OS extension helpers (#35, #36, #38, #40, #41).

Isolated from `win32_utils.py` per Shell 3 file-ownership rules:
- Multi-slot DPI scaling & transparent window setup (#36)
- Smooth edge-probe slide helper (#38)
- Start Menu .lnk & Windows App Paths discovery + fuzzy matching (#41)
- Optional read-only WASAPI loopback RMS sampler (#40, no recording/no files)
"""
from __future__ import annotations

import difflib
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .win32_utils import (
    IS_WINDOWS,
    apply_pet_transparency,
    clamp_peek,
    dpi_scale,
    get_window_rect,
    hwnd_of,
    move_window_by,
    move_window_to,
)

log = logging.getLogger(__name__)

# Common bilingual / shorthand aliases for Start Menu & App Paths discovery (#41)
APP_ALIASES: dict[str, tuple[str, ...]] = {
    "chrome": ("google chrome", "chrome", "谷歌瀏覽器", "谷歌浏览器"),
    "google chrome": ("google chrome", "chrome"),
    "edge": ("microsoft edge", "msedge"),
    "firefox": ("mozilla firefox", "firefox", "火狐"),
    "vscode": ("visual studio code", "code", "vs code"),
    "code": ("visual studio code", "code"),
    "terminal": ("windows terminal", "wt", "終端機", "终端"),
    "wt": ("windows terminal", "wt"),
    "cmd": ("command prompt", "cmd", "命令提示字元"),
    "powershell": ("windows powershell", "powershell"),
    "explorer": ("file explorer", "explorer", "檔案總管", "文件资源管理器"),
    "spotify": ("spotify",),
    "discord": ("discord",),
    "steam": ("steam",),
    "obs": ("obs studio", "obs64", "obs"),
    "word": ("word", "winword", "microsoft word"),
    "excel": ("excel", "microsoft excel"),
    "powerpoint": ("powerpoint", "powerpnt", "microsoft powerpoint"),
    "paint": ("paint", "mspaint", "小畫家", "画图"),
    "snipping": ("snipping tool", "剪取工具"),
    "taskmgr": ("task manager", "taskmgr", "工作管理員", "任务管理器"),
    "wechat": ("wechat", "weixin", "微信"),
    "line": ("line",),
    "telegram": ("telegram", "telegram desktop"),
    "notion": ("notion",),
    "obsidian": ("obsidian",),
}


# ── #36 Multi-Slot DPI & Window Helpers ───────────────────────

def compute_dpi_adjusted_size(
    base_w: int,
    base_h: int,
    viewport_w: float,
    viewport_h: float,
    dpi_ratio: float = 1.0,
) -> tuple[int, int] | None:
    """Return DPI-adjusted (w, h) if WebView viewport differs >6% from base CSS size."""
    try:
        iw = float(viewport_w or 0)
        ih = float(viewport_h or 0)
    except (TypeError, ValueError):
        return None
    if iw < 40 or ih < 40 or base_w <= 0 or base_h <= 0:
        return None
    ratio_w = float(base_w) / iw
    ratio_h = float(base_h) / ih
    ratio = max(ratio_w, ratio_h)
    if abs(ratio - 1.0) < 0.06:
        return None
    _ = max(float(dpi_ratio or 1.0), 1.0)
    new_w = max(180, min(int(round(base_w * ratio)), int(base_w * 3)))
    new_h = max(240, min(int(round(base_h * ratio)), int(base_h * 3)))
    return new_w, new_h


def get_slot_window_rect(win: Any) -> tuple[int, int, int, int] | None:
    """Return (x, y, w, h) for a pywebview window or fake test window."""
    if win is None:
        return None
    hwnd = hwnd_of(win) if IS_WINDOWS else 0
    if hwnd:
        try:
            return get_window_rect(hwnd)
        except Exception:
            pass
    if all(hasattr(win, attr) for attr in ("x", "y", "width", "height")):
        try:
            return (int(win.x), int(win.y), int(win.width), int(win.height))
        except Exception:
            return None
    return None


def move_slot_window_by(win: Any, dx: float, dy: float) -> list[int]:
    """Move a specific slot window by (dx, dy) respecting clamp_peek."""
    if win is None:
        return [0, 0]
    hwnd = hwnd_of(win) if IS_WINDOWS else 0
    if hwnd:
        try:
            x, y = move_window_by(hwnd, int(dx), int(dy))
            return [int(x), int(y)]
        except Exception:
            log.debug("move_slot_window_by failed", exc_info=True)
            return [0, 0]
    # Non-Windows / test window fallback
    if hasattr(win, "x") and hasattr(win, "y"):
        try:
            w = int(getattr(win, "width", 260))
            h = int(getattr(win, "height", 340))
            nx, ny = clamp_peek(int(win.x) + int(dx), int(win.y) + int(dy), w, h)
            win.x = nx
            win.y = ny
            return [int(nx), int(ny)]
        except Exception:
            pass
    return [0, 0]


def apply_slot_window_setup(
    win: Any,
    slot: int,
    base_w: int = 260,
    base_h: int = 340,
    on_ready: Callable[[int, Any], None] | None = None,
) -> None:
    """Apply transparency, DPI sizing, and clamp_peek to a companion/primary pet window."""
    if win is None:
        return
    try:
        hwnd = hwnd_of(win) if IS_WINDOWS else 0
        if IS_WINDOWS and hwnd:
            apply_pet_transparency(hwnd)

        def _adjust() -> None:
            try:
                if hasattr(win, "evaluate_js"):
                    iw = win.evaluate_js("window.innerWidth")
                    ih = win.evaluate_js("window.innerHeight")
                    scale = dpi_scale(hwnd) if hwnd else 1.0
                    adj = compute_dpi_adjusted_size(base_w, base_h, iw or 0, ih or 0, scale)
                    if adj is not None and hasattr(win, "resize"):
                        win.resize(adj[0], adj[1])
                        time.sleep(0.12)
                if IS_WINDOWS and hwnd:
                    x, y, w, h = get_window_rect(hwnd)
                    nx, ny = clamp_peek(x, y, w, h)
                    if (nx, ny) != (x, y):
                        move_window_to(hwnd, nx, ny)
            except Exception:
                log.debug("slot %s DPI adjustment skipped", slot, exc_info=True)
            if callable(on_ready):
                try:
                    on_ready(slot, win)
                except Exception:
                    log.debug("slot %s on_ready callback failed", slot, exc_info=True)

        if IS_WINDOWS and hwnd:
            threading.Thread(target=_adjust, daemon=True, name=f"phantom-slot-{slot}-dpi").start()
        elif callable(on_ready):
            on_ready(slot, win)
    except Exception:
        log.debug("apply_slot_window_setup failed for slot %s", slot, exc_info=True)


def smooth_move_window(
    hwnd: int,
    target_x: int,
    target_y: int,
    steps: int = 10,
    step_delay: float = 0.012,
    move_fn: Callable[[int, int, int], Any] | None = None,
    rect_fn: Callable[[int], tuple[int, int, int, int]] | None = None,
) -> tuple[int, int]:
    """Smooth cubic ease-out move to (target_x, target_y) for edge-probe tuck/reveal (#38)."""
    mover = move_fn or (move_window_to if IS_WINDOWS else None)
    reader = rect_fn or (get_window_rect if IS_WINDOWS else None)
    if mover is None or not hwnd:
        return int(target_x), int(target_y)
    try:
        if reader is not None:
            sx, sy, _w, _h = reader(hwnd)
        else:
            sx, sy = int(target_x), int(target_y)
    except Exception:
        sx, sy = int(target_x), int(target_y)

    n = max(1, int(steps))
    for i in range(1, n + 1):
        t = i / n
        ease = 1.0 - (1.0 - t) ** 3
        nx = int(round(sx + (target_x - sx) * ease))
        ny = int(round(sy + (target_y - sy) * ease))
        try:
            mover(hwnd, nx, ny)
        except Exception:
            break
        if step_delay > 0 and i < n:
            time.sleep(step_delay)
    return int(target_x), int(target_y)


# ── #41 Start Menu .lnk + App Paths Discovery & Fuzzy Launch ──

def default_start_menu_dirs() -> list[Path]:
    """Return standard Windows Start Menu Programs directories."""
    out: list[Path] = []
    appdata = os.environ.get("APPDATA", "")
    progdata = os.environ.get("PROGRAMDATA", "")
    if appdata:
        out.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    if progdata:
        out.append(Path(progdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return out


def discover_start_menu_shortcuts(
    dirs: list[Path] | None = None,
    max_items: int = 1200,
) -> list[dict[str, str]]:
    """Scan Start Menu directories for .lnk shortcuts safely."""
    roots = dirs if dirs is not None else default_start_menu_dirs()
    results: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for root in roots:
        if not root or not Path(root).is_dir():
            continue
        try:
            for item in Path(root).rglob("*.lnk"):
                if not item.is_file():
                    continue
                low_name = item.stem.lower()
                # Skip noisy uninstaller / help links
                if "uninstall" in low_name or "解除安裝" in low_name or "卸载" in low_name:
                    continue
                key = str(item).lower()
                if key in seen_paths:
                    continue
                seen_paths.add(key)
                results.append({
                    "name": item.stem,
                    "path": str(item),
                    "source": "start_menu",
                })
                if len(results) >= max_items:
                    return results
        except Exception:
            log.debug("start menu scan failed for %s", root, exc_info=True)
    return results


def discover_app_paths(
    registry_reader: Callable[[], list[dict[str, str]]] | None = None,
) -> list[dict[str, str]]:
    """Read registered App Paths executables from Windows Registry (or test stub)."""
    if callable(registry_reader):
        try:
            raw = registry_reader() or []
            out: list[dict[str, str]] = []
            for row in raw:
                if isinstance(row, dict) and row.get("name") and row.get("path"):
                    out.append({
                        "name": str(row["name"]).strip(),
                        "path": str(row["path"]).strip(),
                        "source": str(row.get("source") or "app_paths"),
                    })
            return out
        except Exception:
            log.debug("custom registry_reader failed", exc_info=True)
            return []

    if not IS_WINDOWS:
        return []

    entries: list[dict[str, str]] = []
    try:
        import winreg

        subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, subkey) as root_k:
                    idx = 0
                    while True:
                        try:
                            app_key_name = winreg.EnumKey(root_k, idx)
                            idx += 1
                        except OSError:
                            break
                        try:
                            with winreg.OpenKey(root_k, app_key_name) as ak:
                                exe_path, _ = winreg.QueryValueEx(ak, None)
                                clean_exe = str(exe_path or "").strip().strip('"')
                                if not clean_exe:
                                    continue
                                stem = Path(app_key_name).stem or Path(clean_exe).stem
                                entries.append({
                                    "name": stem,
                                    "path": clean_exe,
                                    "source": "app_paths",
                                })
                        except OSError:
                            continue
            except OSError:
                continue
    except Exception:
        log.debug("discover_app_paths failed", exc_info=True)
    return entries


def collect_installed_apps(
    start_menu_dirs: list[Path] | None = None,
    registry_reader: Callable[[], list[dict[str, str]]] | None = None,
) -> list[dict[str, str]]:
    """Collect deduplicated apps from Start Menu shortcuts + Windows App Paths."""
    combined = discover_start_menu_shortcuts(dirs=start_menu_dirs) + discover_app_paths(
        registry_reader=registry_reader
    )
    dedup: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in combined:
        name = str(item.get("name") or "").strip()
        path = str(item.get("path") or "").strip()
        if not name or not path:
            continue
        norm = f"{name.lower()}|{path.lower()}"
        if norm in seen:
            continue
        seen.add(norm)
        dedup.append({
            "name": name,
            "path": path,
            "source": str(item.get("source") or "app"),
        })
    return dedup


def _score_app_candidate(query_low: str, cand_name_low: str, cand_stem_low: str) -> float:
    if not query_low or not cand_name_low:
        return 0.0
    if query_low == cand_name_low or query_low == cand_stem_low:
        return 1.0

    # Check known aliases
    alias_terms = APP_ALIASES.get(query_low, ())
    for term in alias_terms:
        t = term.lower()
        if t == cand_name_low or t == cand_stem_low:
            return 0.96
        if t in cand_name_low:
            return 0.90

    if cand_name_low.startswith(query_low) or cand_stem_low.startswith(query_low):
        return 0.92
    if query_low in cand_name_low or query_low in cand_stem_low:
        # Favor compact matches over overly long names
        ratio = len(query_low) / max(len(cand_name_low), 1)
        return round(0.75 + 0.15 * min(1.0, ratio), 4)

    # Token overlap + SequenceMatcher fuzzy score
    q_tokens = set(query_low.replace("-", " ").replace("_", " ").split())
    c_tokens = set(cand_name_low.replace("-", " ").replace("_", " ").split())
    if q_tokens and q_tokens.issubset(c_tokens):
        return 0.86

    seq = difflib.SequenceMatcher(None, query_low, cand_name_low).ratio()
    seq_stem = difflib.SequenceMatcher(None, query_low, cand_stem_low).ratio()
    best_seq = max(seq, seq_stem)
    for term in alias_terms:
        best_seq = max(best_seq, difflib.SequenceMatcher(None, term.lower(), cand_name_low).ratio())
    return round(best_seq, 4)


def fuzzy_match_app(
    query: str,
    candidates: list[dict[str, str]],
    limit: int = 5,
    threshold: float = 0.55,
) -> dict[str, Any]:
    """Fuzzy-match `query` against installed apps; returns matched entry or suggestions."""
    clean_q = str(query or "").strip()
    if not clean_q or not candidates:
        return {"matched": None, "score": 0.0, "suggestions": []}

    q_low = clean_q.lower()
    scored: list[tuple[float, dict[str, str]]] = []
    for entry in candidates:
        name = str(entry.get("name") or "").strip()
        path = str(entry.get("path") or "").strip()
        if not name:
            continue
        stem = Path(path).stem.lower() if path else name.lower()
        sc = _score_app_candidate(q_low, name.lower(), stem)
        if sc > 0.25:
            scored.append((sc, entry))

    scored.sort(key=lambda pair: (-pair[0], len(pair[1].get("name", "")), pair[1].get("name", "").lower()))
    suggestions = [dict(entry, score=sc) for sc, entry in scored[: max(1, int(limit))]]
    if scored and scored[0][0] >= threshold:
        return {
            "matched": dict(scored[0][1]),
            "score": scored[0][0],
            "suggestions": suggestions,
        }
    return {
        "matched": None,
        "score": scored[0][0] if scored else 0.0,
        "suggestions": suggestions,
    }


def launch_app_entry(
    entry: dict[str, str],
    launcher: Callable[[str], Any] | None = None,
) -> tuple[bool, str]:
    """Launch a matched app entry via injected launcher or Windows os.startfile."""
    path = str(entry.get("path") or "").strip()
    if not path:
        return False, "Missing executable path"
    if callable(launcher):
        try:
            launcher(path)
            return True, ""
        except Exception as exc:
            return False, str(exc)
    if not IS_WINDOWS:
        return False, "Windows-only"
    try:
        os.startfile(path)  # noqa: S606
        return True, ""
    except Exception as exc:
        log.exception("launch_app_entry failed for %s", path)
        return False, str(exc)


# ── #40 Optional Read-Only WASAPI Loopback RMS Sampler ─────────

class WasapiLoopbackSampler:
    """Lightweight 500ms audio RMS / peak meter sampler (strictly read-only, zero recording/disk I/O).

    Supports injectable `rms_provider` for deterministic tests and degrades silently
    when pycaw / Windows CoreAudio / loopback hardware is unavailable.
    """

    def __init__(
        self,
        interval_sec: float = 0.5,
        rms_provider: Callable[[], float] | None = None,
    ) -> None:
        self.interval_sec = max(0.2, float(interval_sec))
        self._rms_provider = rms_provider
        self._meter: Any = None
        self._meter_init_attempted = False
        self._last_backend = "stub" if rms_provider is not None else "none"
        self._available = rms_provider is not None
        self._last_rms = 0.0

    @property
    def available(self) -> bool:
        return self._available

    @property
    def backend(self) -> str:
        return self._last_backend

    def _try_init_wasapi_meter(self) -> Any:
        if self._meter_init_attempted:
            return self._meter
        self._meter_init_attempted = True
        if not IS_WINDOWS:
            return None
        try:
            from ctypes import POINTER, cast
            from comtypes import CLSCTX_ALL  # type: ignore[import-not-found]
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation  # type: ignore[import-not-found]

            speakers = AudioUtilities.GetSpeakers()
            iface = speakers.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None)
            meter = cast(iface, POINTER(IAudioMeterInformation))
            self._meter = meter
            self._last_backend = "wasapi-meter"
            self._available = True
            return meter
        except Exception:
            self._meter = None
            self._last_backend = "unavailable"
            self._available = False
            return None

    def sample_once(self) -> dict[str, Any]:
        """Sample a single scalar RMS/peak amplitude in [0.0, 1.0]. Never raises."""
        now = time.time()
        if callable(self._rms_provider):
            try:
                val = float(self._rms_provider())
                if val != val:  # NaN guard
                    val = 0.0
                val = max(0.0, min(1.0, val))
                self._available = True
                self._last_backend = "provider"
                self._last_rms = round(val, 4)
                return {
                    "rms": self._last_rms,
                    "available": True,
                    "backend": self._last_backend,
                    "ts": now,
                }
            except Exception:
                self._available = False
                self._last_rms = 0.0
                return {
                    "rms": 0.0,
                    "available": False,
                    "backend": "degraded",
                    "ts": now,
                }

        meter = self._try_init_wasapi_meter()
        if meter is not None:
            try:
                peak = float(meter.GetPeakValue())
                peak = max(0.0, min(1.0, peak))
                self._available = True
                self._last_rms = round(peak, 4)
                return {
                    "rms": self._last_rms,
                    "available": True,
                    "backend": self._last_backend,
                    "ts": now,
                }
            except Exception:
                self._available = False

        self._last_rms = 0.0
        return {
            "rms": 0.0,
            "available": False,
            "backend": self._last_backend or "unavailable",
            "ts": now,
        }
