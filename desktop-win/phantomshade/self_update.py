"""In-app self-update: download the new exe, verify sha256, swap, restart.

Flow (v0.4.0, mirrors PhantomCheck's one-click update):
1. download_update(): stream the .exe asset to
   %LOCALAPPDATA%/PhantomShade/update/PhantomShade-<tag>.exe with a progress
   callback, plus the .sha256 sidecar (when published) for verification.
2. verify: compare the downloaded file's sha256 against the sidecar.
3. apply_update(): rename the running exe to PhantomShade.old.exe, move the
   staged file into its place, launch the new exe with --updated, exit the app.
4. On next launch, main.py deletes any leftover *.old.exe.

v0.5.0 hardening (the owner-reported "the app disappears after updating"):
- The relaunched exe is started with ``--updated``; main.py retries the
  single-instance mutex for ~20 s. Previously the new process hit the mutex
  still held by the dying process and exited immediately, so the app vanished.
- The mutex is released here right before the relaunch (win32_utils.
  release_single_instance) and our own failed acquire no longer leaks a handle.
- The swap now rolls back: if moving the staged file into place fails after the
  running exe was renamed, the original is renamed back instead of leaving the
  installation without any exe.
- apply_update() refuses to run in a source checkout (it would rename main.py)
  and refuses to install a zero-byte staged file.
- cancel_update() clears the previous error/version so the UI goes back to idle.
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
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .config import data_dir

log = logging.getLogger(__name__)

# Optional hook set by main.py: called with the version string once a
# download finishes and verifies (phase -> "ready").
on_ready: Callable[[str], None] | None = None

UPDATE_DIR_NAME = "update"
CHUNK = 64 * 1024
RELAUNCH_FLAG = "--updated"


def update_dir() -> Path:
    """Staging directory, resolved lazily (importing this module must not create
    folders in the user profile - the test suite imports it)."""
    return data_dir() / UPDATE_DIR_NAME

# Shared state polled by the UI (get_update_state)
_state: dict = {
    "phase": "idle",  # idle | checking | downloading | ready | applying | error
    "progress": 0,  # 0-100
    "downloadedBytes": 0,
    "totalBytes": 0,
    "version": "",
    "error": "",
    "exePath": "",
    "sha256Verified": None,  # True | False | None (not verified yet / no sidecar)
}
_lock = threading.Lock()
_cancel = threading.Event()

# Download URLs come from the GitHub Releases API, but the same config file a
# malicious patch could reach also feeds this downloader. Only GitHub hosts are
# ever allowed (same policy as PhantomCheck's isAllowedGitHubDownloadUrl).
_ALLOWED_DOWNLOAD_HOSTS = (
    "github.com",
    "githubusercontent.com",
    "githubassets.com",
    "github-releases.com",
)


def _assert_allowed_url(url: str) -> None:
    """Reject any download URL whose host is not GitHub-owned."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not host or not any(
        host == h or host.endswith("." + h) for h in _ALLOWED_DOWNLOAD_HOSTS
    ):
        raise ValueError(f"refusing non-GitHub download host: {host or '(none)'}")


def get_state() -> dict:
    with _lock:
        return dict(_state)


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)


def _reset_idle() -> None:
    _set(phase="idle", progress=0, downloadedBytes=0, error="", version="", exePath="", sha256Verified=None)


def cancel_update() -> bool:
    """Abort an in-flight download; the partial file is removed."""
    if get_state()["phase"] != "downloading":
        return False
    _cancel.set()
    return True


def _download(url: str, dest: Path, progress: bool = True) -> bool:
    """Stream `url` to `dest`. Returns False on failure or cancel."""
    try:
        _assert_allowed_url(url)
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
                    _reset_idle()
                    log.info("self-update download cancelled")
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
        if not _cancel.is_set():  # a cancel already reset the state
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


def sanitize_tag(tag: str) -> str:
    """Filesystem-safe version tag ('v0.5.0-rc1' -> '0.5.0-rc1')."""
    tag = str(tag or "new").lstrip("vV") or "new"
    return re.sub(r"[^0-9A-Za-z._-]", "_", tag)


def staged_exe_path(version: str) -> Path:
    return update_dir() / f"PhantomShade-{sanitize_tag(version)}-win64.exe"


def download_update(info: dict) -> bool:
    """Start the background download for an update info dict from updater.check_update.

    Returns True when the download thread was started. When it finishes and
    verifies, phase becomes "ready" and the UI offers "Restart to update".
    """
    exe_url = info.get("exeUrl")
    if not exe_url:
        _set(phase="error", error="This release has no Windows installer asset.")
        return False
    if get_state()["phase"] in ("downloading", "applying"):
        return False
    _cancel.clear()
    update_dir().mkdir(parents=True, exist_ok=True)
    exe_path = staged_exe_path(str(info.get("latest") or "new"))
    _set(
        phase="downloading",
        progress=0,
        downloadedBytes=0,
        totalBytes=int(info.get("assetSize") or 0),
        version=str(info.get("latest") or ""),
        error="",
        exePath=str(exe_path),
        sha256Verified=None,
    )

    def worker():
        if not _download(exe_url, exe_path):
            return
        sha_url = info.get("sha256Url")
        if sha_url:
            if not _verify_sha256(exe_path, sha_url):
                if _cancel.is_set():
                    exe_path.unlink(missing_ok=True)
                    _reset_idle()
                    return
                exe_path.unlink(missing_ok=True)
                _set(phase="error", sha256Verified=False, error="Checksum verification failed. Download aborted.")
                return
            _set(sha256Verified=True)
        try:
            if exe_path.stat().st_size <= 0:
                exe_path.unlink(missing_ok=True)
                _set(phase="error", error="The downloaded installer is empty. Download aborted.")
                return
        except OSError:
            _set(phase="error", error="The downloaded installer is missing. Download aborted.")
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


def can_self_update() -> bool:
    """True only for the packaged build; a source checkout must never be renamed."""
    return bool(getattr(sys, "frozen", False))


def apply_update() -> bool:
    """Swap in the staged exe and restart. Only valid in phase "ready".

    1. rename running exe -> PhantomShade.old.exe (same dir, allowed while running)
    2. move staged exe -> old exe location
    3. release the single-instance mutex, start the new exe with --updated, exit
    """
    st = get_state()
    if st["phase"] != "ready" or not st["exePath"]:
        return False
    if not can_self_update():
        _set(phase="error", error="In-app self-update needs the packaged .exe build.")
        return False
    staged = Path(st["exePath"])
    if not staged.is_file():
        _set(phase="error", error="Staged update file is missing.")
        return False
    try:
        if staged.stat().st_size <= 0:
            _set(phase="error", error="Staged update file is empty.")
            return False
    except OSError:
        _set(phase="error", error="Staged update file is unreadable.")
        return False

    target = current_exe_path()
    if staged.resolve() == target.resolve():
        _set(phase="error", error="Staged update file already replaced the running build.")
        return False

    _set(phase="applying")
    old = target.with_name(target.name + ".old.exe")
    try:
        old.unlink(missing_ok=True)
    except OSError:
        # A leftover .old.exe that antivirus still has open cannot be deleted;
        # Windows refuses to rename onto an existing file, so use a unique name
        # instead of failing the whole swap (cleanup removes it next launch).
        old = target.with_name(f"{target.name}.{os.getpid()}.old.exe")
        log.warning("previous .old.exe is locked; using %s", old.name)

    try:
        target.rename(old)
    except OSError:
        # Rename fails when the file is locked (antivirus, another user session).
        _set(
            phase="error",
            error="Could not replace the running file (it is locked). "
            "Close any antivirus scan and retry, or install manually.",
        )
        return False

    try:
        shutil.move(str(staged), str(target))
    except Exception as e:
        # v0.5.0 rollback: put the original back so the app still starts.
        log.exception("staged move failed; rolling back")
        try:
            old.rename(target)
        except Exception:
            log.exception("rollback failed - the installation needs a manual reinstall")
            _set(
                phase="error",
                error="Update failed and the original build could not be restored "
                "(see PhantomShade.old.exe). Reinstall from the downloads page.",
            )
            return False
        _set(phase="error", error=f"Update failed, previous version restored: {e}")
        return False

    try:
        # Release the mutex first: the relaunched process retries for ~20 s,
        # but releasing makes the takeover immediate and race-free.
        from .win32_utils import release_single_instance

        release_single_instance()
    except Exception:
        log.debug("mutex release failed", exc_info=True)

    try:
        subprocess.Popen(
            [str(target), RELAUNCH_FLAG],
            cwd=str(target.parent),
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except Exception as e:
        log.exception("relaunch failed")
        _set(phase="error", error=f"The new build is installed but could not be started: {e}")
        return False

    _set(phase="idle")
    log.info("self-update applied; relaunched %s", target)
    return True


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
        if update_dir().is_dir():
            for p in update_dir().iterdir():
                # keep nothing staged across launches; a fresh download is cheap
                if p.is_dir():
                    continue
                try:
                    p.unlink()
                except OSError:
                    pass
    except Exception:
        log.exception("update cleanup failed")

