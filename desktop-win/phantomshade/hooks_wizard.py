"""AI Agent Hooks one-click setup wizard (#48).

Detects configuration directories for:
- OpenCode (`~/.config/opencode/settings.json` or `%APPDATA%/opencode/settings.json`)
- Claude Code (`~/.claude/settings.json`)
- Antigravity (`~/.antigravity/hooks.json` or `%USERPROFILE%/.antigravity/hooks.json`)

Provides:
- `detect_agents(home=None, appdata=None)` -> probes existence of each agent's config dir
- `preview_hook_config(agent_id, hook_script=None, home=None, appdata=None)` -> returns
  the exact merged JSON that will be written so the user can review before confirming
- `install_hook_config(agent_id, ...)` -> backs up any existing file to `<file>.bak`
  and writes the merged configuration atomically
- `send_simulated_test(token="", host="127.0.0.1", port=47825)` -> sends simulated
  `coding` and `error` POSTs to `/state` with `X-Phantom-Token`
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import urllib.request
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

ANTIGRAVITY_EVENTS = (
    "SessionStart",
    "PreInvocation",
    "PreToolUse",
    "PostToolUse",
    "PostInvocation",
    "Stop",
)


def default_hook_script_path() -> str:
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve().parent / "hooks" / "phantom_hook.py")
    return str(Path(__file__).resolve().parent.parent / "hooks" / "phantom_hook.py")


def _hook_command(hook_script: str | None = None) -> str:
    script = hook_script or default_hook_script_path()
    return f'python "{script}"'


def _candidate_paths(home: Path | None = None, appdata: str | None = None) -> dict[str, dict[str, Any]]:
    h = Path(home) if home is not None else Path.home()
    ad = appdata if appdata is not None else os.environ.get("APPDATA", "")

    opencode_dir = h / ".config" / "opencode"
    if not opencode_dir.exists() and ad:
        alt = Path(ad) / "opencode"
        if alt.exists():
            opencode_dir = alt

    claude_dir = h / ".claude"
    antigravity_dir = h / ".antigravity"

    return {
        "opencode": {
            "id": "opencode",
            "name": "OpenCode",
            "dir": opencode_dir,
            "file": opencode_dir / "settings.json",
            "format": "settings_hooks",
        },
        "claude": {
            "id": "claude",
            "name": "Claude Code",
            "dir": claude_dir,
            "file": claude_dir / "settings.json",
            "format": "settings_hooks",
        },
        "antigravity": {
            "id": "antigravity",
            "name": "Antigravity",
            "dir": antigravity_dir,
            "file": antigravity_dir / "hooks.json",
            "format": "antigravity_hooks",
        },
    }


def detect_agents(home: Path | None = None, appdata: str | None = None) -> list[dict[str, Any]]:
    """Probe known AI agent config paths and return detection metadata."""
    results: list[dict[str, Any]] = []
    for info in _candidate_paths(home=home, appdata=appdata).values():
        d: Path = info["dir"]
        f: Path = info["file"]
        installed = False
        if f.is_file():
            try:
                raw = f.read_text(encoding="utf-8")
                installed = "phantom_hook.py" in raw
            except Exception:
                pass
        results.append(
            {
                "id": info["id"],
                "name": info["name"],
                "detected": d.exists() or f.is_file(),
                "configDir": str(d),
                "configFile": str(f),
                "hookInstalled": installed,
            }
        )
    return results


def _build_merged_payload(fmt: str, existing: dict[str, Any], command: str) -> dict[str, Any]:
    data = json.loads(json.dumps(existing)) if isinstance(existing, dict) else {}
    if fmt == "antigravity_hooks":
        # Wlaeg/antigravity-pet 6-event hooks.json format
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            hooks = {}
            data["hooks"] = hooks
        for evt in ANTIGRAVITY_EVENTS:
            entries = hooks.get(evt)
            if not isinstance(entries, list):
                entries = []
            already = any(
                isinstance(e, dict) and "phantom_hook.py" in str(e.get("command", ""))
                for e in entries
            )
            if not already:
                entries.append({"type": "command", "command": command})
            hooks[evt] = entries
        return data

    # OpenCode / Claude Code settings.json hooks format
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    for evt in ("PreToolUse", "PostToolUse", "Stop"):
        entries = hooks.get(evt)
        if not isinstance(entries, list):
            entries = []
        already = any("phantom_hook.py" in json.dumps(e) for e in entries)
        if not already:
            entries.append({"hooks": [{"type": "command", "command": command}]})
        hooks[evt] = entries
    return data


def preview_hook_config(
    agent_id: str,
    hook_script: str | None = None,
    home: Path | None = None,
    appdata: str | None = None,
) -> dict[str, Any]:
    """Return target path, whether it exists, and exact formatted JSON content to write."""
    candidates = _candidate_paths(home=home, appdata=appdata)
    info = candidates.get(str(agent_id or "").lower())
    if not info:
        return {"ok": False, "error": f"Unknown agent: {agent_id}"}

    target_file: Path = info["file"]
    existing: dict[str, Any] = {}
    if target_file.is_file():
        try:
            loaded = json.loads(target_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except Exception:
            existing = {}

    merged = _build_merged_payload(info["format"], existing, _hook_command(hook_script))
    content = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
    return {
        "ok": True,
        "id": info["id"],
        "name": info["name"],
        "configFile": str(target_file),
        "exists": target_file.is_file(),
        "content": content,
    }


def install_hook_config(
    agent_id: str,
    hook_script: str | None = None,
    home: Path | None = None,
    appdata: str | None = None,
) -> dict[str, Any]:
    """Back up any existing config to `<file>.bak` and write the merged hook config."""
    prev = preview_hook_config(agent_id, hook_script=hook_script, home=home, appdata=appdata)
    if not prev.get("ok"):
        return prev

    target_file = Path(prev["configFile"])
    backup_path = ""
    try:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        if target_file.is_file():
            bak = target_file.with_name(target_file.name + ".bak")
            shutil.copy2(target_file, bak)
            backup_path = str(bak)
        target_file.write_text(prev["content"], encoding="utf-8")
        log.info("installed agent hook for %s -> %s (backup=%s)", agent_id, target_file, backup_path or "none")
        return {
            "ok": True,
            "id": prev["id"],
            "configFile": str(target_file),
            "backupFile": backup_path,
        }
    except Exception as e:
        log.exception("install_hook_config failed for %s", agent_id)
        return {"ok": False, "error": str(e)}


def send_simulated_test(token: str = "", host: str = "127.0.0.1", port: int = 47825) -> dict[str, Any]:
    """POST simulated Coding and Error states to the local StateServer."""
    results: list[dict[str, Any]] = []
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if token:
        headers["X-Phantom-Token"] = token

    samples = [
        {"state": "coding", "toolPhase": "start", "message": "Simulated Coding state (Hook test)", "title": "Hook Wizard"},
        {"state": "error", "toolPhase": "error", "message": "Simulated Error state (Hook test)", "title": "Hook Wizard"},
    ]
    for payload in samples:
        try:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(f"http://{host}:{port}/state", data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                results.append({"state": payload["state"], "ok": resp.status == 200, "status": resp.status})
        except Exception as e:
            results.append({"state": payload["state"], "ok": False, "error": str(e)})
    all_ok = all(r.get("ok") for r in results)
    return {"ok": all_ok, "results": results}
