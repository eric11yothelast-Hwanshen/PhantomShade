"""GitHub Release 更新通道檢查（沿用幻訊 PhantomCheck 更新制度）。

- stable（預設）：GET /releases/latest → 只回「非 prerelease、非 draft」的正式版
- beta：GET /releases?per_page=20 → 含 prerelease，取 semver 最高者

原則（幻訊慣例）：
- 無 token（匿名 60 次/小時足夠），403/429 與離線一律靜默失敗回 None
- 失敗不標記「已檢查」，下次啟動自然重查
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
    """'v0.1.1' → (0, 1, 1)；非數字後綴忽略。"""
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
    """回傳 {"latest", "url", "isNewer"}；失敗靜默回 None（呼叫端顯示「檢查失敗」即可）。"""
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
            # 更新內容（Release body）：關於面板捲動顯示（幻訊 ReleaseNotesPreviewBox 同款）
            "notes": str(best.get("body") or "")[:4000],
        }
    except Exception:
        log.debug("update check failed", exc_info=True)
        return None
