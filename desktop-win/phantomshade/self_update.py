"""In-app self-update: download the new exe, verify sha256, swap, restart.

Flow (v0.4.0, mirrors PhantomCheck's one-click update):
1. download_update(): stream the .exe asset to
   %LOCALAPPDATA%/PhantomShade/update/PhantomShade-<tag>.exe with a progress
   callback, plus the .sha256 sidecar (when published) for verification.
2. verify: compare the downloaded file's sha256 against the sidecar.
3. apply_update(): rename the running exe to PhantomShade.old.exe, move the
   staged file into its place, launch the new exe, exit the app.
4. On next launch, main.py deletes any leftover *.old.exe.

All state is kept in a module-level dict so the JS API can poll progress.
The download runs on a daemon thread; cancel_update() sets an abort flag.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Callable

from .config import data_dir

log = logging.getLogger(__name__)

# Optional hook set by main.py: called with the version string once a
# download finishes and verifies (phase -> "ready").
on_ready: Callable[[str], None] | None = None

UPDATE_DIR = data_dir() / "update"
CHUNK = 64 * 1024

# Shared state polled by the UI (get_update_state)
_state: dict = {
    "phase": "idle",  # idle | checking | downloading | ready | applying | error
    "progress": 0,  # 0-100
    "downloadedBytes": 0,
    "totalBytes": 0,
    "version": "",
    "error": "",
    "exePath": "",
}
_lock = threading.Lock()
_cancel = threading.Event()


def get_state() -> dict:
    with _lock:
        return dict(_state)


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)


def cancel_update() -> bool:
    """Abort an in-flight download; the partial file is removed."""
    if get_state()["phase"] != "downloading":
        return False
    _cancel.set()
    return True


def _download(url: str, dest: Path, progress: bool = True) -> bool:
    """Stream `url` to `dest`. Returns False on failure or cancel."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "PhantomShade-selfupdate"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            if progress:
                _set(totalBytes=total)
            done = 0
            while True:
                if _cancel.is_set():
                    f.close()
                    dest.unlink(missing_ok=True)
                    _set(phase="idle", progress=0, downloadedBytes=0)
                    return False
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    pct = int(done * 100 / total) if total else 0
                    _set(downloadedBytes=done, progress=min(pct, 99))
        return True
    except Exception as e:
        log.exception("download failed: %s", url)
        dest.unlink(missing_ok=True)
        _set(phase="error", error=f"Download failed: {e}")
        return False


def _verify_sha256(exe_path: Path, sha_url: str) -> bool:
    """Download the .sha256 sidecar and compare against the staged exe.

    Sidecar format (CI): "<hex>  <filename>" per line.
    """
    sidecar = exe_path.with_suffix(".exe.sha256")
    if not _download(sha_url, sidecar, progress=False):
        return False
    try:
        text = sidecar.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"\b([0-9a-fA-F]{64})\b", text)
        if not m:
            log.warning("sha256 sidecar has no digest: %s", text[:80])
            return False
        expected = m.group(1).lower()
        h = hashlib.sha256()
        with open(exe_path, "rb") as f:
            while True:
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                h.update(chunk)
        ok = h.hexdigest().lower() == expected
        if not ok:
            log.error("sha256 mismatch: expected %s got %s", expected, h.hexdigest())
        return ok
    except Exception:
        log.exception("sha256 verify failed")
        return False
    finally:
        sidecar.unlink(missing_ok=True)


def download_update(info: dict) -> bool:
    """Start the background download for an update info dict from updater.check_update.

    Returns True when the download thread was started. When it finishes and
    verifies, phase becomes "ready" and the UI offers "Restart to update".
    """
    exe_url = info.get("exeUrl")
    if not exe_url:
        _set(phase="error", error="This release has no Windows installer asset.")
        return False
    if get_state()["phase"] == "downloading":
        return False
    _cancel.clear()
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    tag = str(info.get("latest") or "new").lstrip("vV") or "new"
    safe = re.sub(r"[^0-9A-Za-z._-]", "_", tag)
    exe_path = UPDATE_DIR / f"PhantomShade-{safe}-win64.exe"
    _set(
        phase="downloading",
        progress=0,
        downloadedBytes=0,
        totalBytes=int(info.get("assetSize") or 0),
        version=str(info.get("latest") or ""),
        error="",
        exePath=str(exe_path),
    )

    def worker():
        if not _download(exe_url, exe_path):
            return
        sha_url = info.get("sha256Url")
        if sha_url and not _verify_sha256(exe_path, sha_url):
            exe_path.unlink(missing_ok=True)
            _set(phase="error", error="Checksum verification failed. Download aborted.")
            return
        _set(phase="ready", progress=100)
        try:
            if on_ready:
                on_ready(str(info.get("latest") or ""))
        except Exception:
            log.exception("on_ready hook failed")

    threading.Thread(target=worker, name="selfupdate-download", daemon=True).start()
    return True


def current_exe_path() -> Path:
    """Path of the running executable (frozen exe or python entry)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return Path(sys.argv[0]).resolve()


def apply_update() -> bool:
    """Swap in the staged exe and restart. Only valid in phase "ready".

    1. rename running exe -> PhantomShade.old.exe (same dir, allowed while running)
    2. move staged exe -> old exe location
    3. start the new exe, then exit the current process
    """
    st = get_state()
    if st["phase"] != "ready" or not st["exePath"]:
        return False
    staged = Path(st["exePath"])
    if not staged.is_file():
        _set(phase="error", error="Staged update file is missing.")
        return False
    _set(phase="applying")
    try:
        target = current_exe_path()
        old = target.with_name(target.name + ".old.exe")
        old.unlink(missing_ok=True)
        try:
            target.rename(old)
        except OSError:
            # Rename can fail if the file is locked; fall back to copy-then-
            # replace-on-next-launch via a small cmd shim is overkill - report.
            _set(phase="error", error="Could not replace the running file. Please install manually.")
            return False
        shutil.move(str(staged), str(target))
        # Launch the new build and exit
        subprocess.Popen(
            [str(target)],
            cwd=str(target.parent),
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        _set(phase="idle")
        return True
    except Exception as e:
        log.exception("apply_update failed")
        _set(phase="error", error=f"Apply failed: {e}")
        return False


def cleanup_old_files() -> None:
    """Delete leftover *.old.exe / staged files from previous updates (call at startup)."""
    try:
        exe_dir = current_exe_path().parent
        for p in exe_dir.glob("*.old.exe"):
            try:
                p.unlink()
                log.info("removed old update leftover: %s", p)
            except OSError:
                pass
        if UPDATE_DIR.is_dir():
            for p in UPDATE_DIR.iterdir():
                # keep nothing staged across launches; a fresh download is cheap
                try:
                    p.unlink()
                except OSError:
                    pass
    except Exception:
        log.exception("update cleanup failed")
