"""GitHub Release update channel check (same policy as PhantomCheck).

- stable (default): GET /releases/latest -> only non-prerelease, non-draft releases
- beta: GET /releases?per_page=20 -> includes prereleases, picks the highest semver

Principles (PhantomCheck conventions):
- No token (anonymous 60 req/hour is plenty); 403/429 and offline failures
  return None silently
- A failed check is never marked as "checked"; the next launch retries naturally
"""
from __future__ import annotations

import json
import logging
import urllib.request

from .version import APP_VERSION, REPO_OWNER, REPO_NAME, RELEASES_URL

log = logging.getLogger(__name__)

API_BASE = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}"


def _fetch(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"PhantomShade/{APP_VERSION} (update-check)",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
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


def check_update(channel: str = "stable") -> dict | None:
    """Returns {"latest", "url", "isNewer", "notes"}; returns None silently on failure."""
    try:
        if channel == "beta":
            data = _fetch(f"{API_BASE}/releases?per_page=20")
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
        return {
            "latest": latest,
            "url": str(best.get("html_url") or RELEASES_URL),
            "isNewer": _semver(latest) > _semver(APP_VERSION),
            # Release notes (body), shown scrollable in the About panel
            "notes": str(best.get("body") or "")[:4000],
        }
    except Exception:
        log.debug("update check failed", exc_info=True)
        return None
