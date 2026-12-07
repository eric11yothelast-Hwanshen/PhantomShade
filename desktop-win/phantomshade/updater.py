"""GitHub Release update channel check (same policy as PhantomCheck).

- stable (default): GET /releases/latest -> only non-prerelease, non-draft releases
- beta: GET /releases?per_page=20 -> includes prereleases, picks the highest semver

Principles (PhantomCheck conventions):
- No token (anonymous 60 req/hour is plenty); 403/429 and offline failures
  return None silently
- A failed check is never marked as "checked"; the next launch retries naturally
- v0.5.0: successful results are cached briefly. The pet/console can check
  several times in a row ("update now" right after the startup check) and the
  in-app updater needs the asset URLs immediately; 60 s of caching keeps the
  anonymous request budget intact and makes those flows instant.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request

from .version import APP_VERSION, REPO_OWNER, REPO_NAME, RELEASES_URL

log = logging.getLogger(__name__)

API_BASE = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}"

CACHE_TTL_S = 60.0
_cache: dict[str, tuple[float, dict]] = {}
_cache_lock = threading.Lock()


def _fetch(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"PhantomShade/{APP_VERSION} (update-check)",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _semver(tag: str) -> tuple[int, int, int]:
    """'v0.1.1' -> (0, 1, 1); non-digit suffixes ignored."""
    nums: list[int] = []
    for part in tag.strip().lstrip("vV").split("."):
        digits = ""
        for ch in part:
            if ch.isdigit():
                digits += ch
            else:
                break
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _pick_assets(release: dict) -> dict:
    """Extract the Windows installer asset + its .sha256 sidecar from a release.

    Returns {"exeUrl", "sha256Url", "assetSize"}; urls are None when missing.
    """
    exe_url = sha_url = None
    size = 0
    for a in release.get("assets") or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name", ""))
        url = str(a.get("browser_download_url") or "")
        if not url:
            continue
        lower = name.lower()
        if lower.endswith(".sha256"):
            if "exe" in lower:
                sha_url = url
        elif lower.endswith(".exe"):
            # Prefer the plain PhantomShade-<ver>-win64.exe asset
            if exe_url is None or "phantomshade" in lower:
                exe_url = url
                try:
                    size = int(a.get("size") or 0)
                except (TypeError, ValueError):
                    size = 0
    return {"exeUrl": exe_url, "sha256Url": sha_url, "assetSize": size}


def clear_cache() -> None:
    """Drop cached results (tests / after an update was installed)."""
    with _cache_lock:
        _cache.clear()


def _cached(channel: str) -> dict | None:
    with _cache_lock:
        item = _cache.get(channel)
        if not item:
            return None
        stamp, value = item
        if time.time() - stamp > CACHE_TTL_S:
            _cache.pop(channel, None)
            return None
        return dict(value)


def _store(channel: str, value: dict) -> None:
    with _cache_lock:
        _cache[channel] = (time.time(), dict(value))


def check_update(channel: str = "stable", use_cache: bool = True) -> dict | None:
    """Returns {"latest", "url", "isNewer", "notes", "exeUrl", "sha256Url", "assetSize"}.

    exeUrl/sha256Url power the in-app self-update flow (v0.4.0); both are None
    when the release has no matching assets. Returns None silently on failure.
    """
    if use_cache:
        hit = _cached(channel)
        if hit is not None:
            return hit
    try:
        if channel == "beta":
            data = _fetch(f"{API_BASE}/releases?per_page=20")
            if not isinstance(data, list):
                return None
            candidates = [r for r in data if isinstance(r, dict) and not r.get("draft")]
            if not candidates:
                return None
            best = max(candidates, key=lambda r: _semver(str(r.get("tag_name", ""))))
        else:
            best = _fetch(f"{API_BASE}/releases/latest")
            if not isinstance(best, dict):
                return None
        latest = str(best.get("tag_name", ""))
        if not latest:
            return None
        body_text = str(best.get("body") or "")[:12000]
        info = {
            "latest": latest,
            "url": str(best.get("html_url") or RELEASES_URL),
            "isNewer": _semver(latest) > _semver(APP_VERSION),
            # Release notes (body), shown scrollable in the About panel & Console (#50: widened to 12000)
            "notes": body_text,
            "body": body_text,
        }
        info.update(_pick_assets(best))
        _store(channel, info)
        return info
    except Exception:
        log.debug("update check failed", exc_info=True)
        return None
