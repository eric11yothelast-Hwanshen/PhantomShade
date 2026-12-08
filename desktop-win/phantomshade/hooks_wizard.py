"""Extensible AI Agent Hooks setup & health center (#48 -> #50).

Registry-driven agent configuration supporting:
- OpenCode (`~/.config/opencode/settings.json` or `%APPDATA%/opencode/settings.json`)
- Claude Code (`~/.claude/settings.json`)
- Cursor (`~/.cursor/hooks.json`)
- Windsurf (`~/.codeium/windsurf/hooks.json`)
- Pi (`~/.pi/agent/hooks.json` or `~/.config/pi/hooks.json`)
- Antigravity (`~/.antigravity/hooks.json`)

Adding a new agent requires only registering one `AgentSpec` entry in `AGENT_REGISTRY`
(or calling `register_agent(spec)`).

Provides:
- `detect_agents(home=None, appdata=None)` -> probes config paths & hook installation
- `preview_hook_config(agent_id, ...)` -> returns before/after JSON + unified diff
- `install_hook_config(agent_id, ...)` -> creates `.bak` backup & writes merged config
- `uninstall_hook_config(agent_id, ...)` -> creates `.bak` backup & strips PhantomShade hooks
- `check_local_health(host="127.0.0.1", port=47825, timeout=1.0)` -> live `/health` probe
- `send_simulated_test(token="", host="127.0.0.1", port=47825)` -> simulated Coding/Error test
"""
from __future__ import annotations

import copy
import dataclasses
import difflib
import json
import logging
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)

ANTIGRAVITY_EVENTS = (
    "SessionStart",
    "PreInvocation",
    "PreToolUse",
    "PostToolUse",
    "PostInvocation",
    "Stop",
)

SETTINGS_HOOK_EVENTS = ("PreToolUse", "PostToolUse", "Stop")
CURSOR_EVENTS = ("beforeShellExecution", "afterFileEdit", "stop")
WINDSURF_EVENTS = ("pre_run_command", "post_write_code", "pre_write_code")
PI_EVENTS = ("PreToolUse", "PostToolUse", "Stop")


@dataclasses.dataclass(frozen=True)
class AgentSpec:
    """Declarative specification for one AI coding agent's hook config."""

    id: str
    name: str
    format: str
    resolve_paths: Callable[[Path, str], tuple[Path, Path]]
    description: str = ""
    docs_hint: str = ""


def _resolve_opencode(home: Path, appdata: str) -> tuple[Path, Path]:
    d = home / ".config" / "opencode"
    if not d.exists() and appdata:
        alt = Path(appdata) / "opencode"
        if alt.exists():
            d = alt
    return d, d / "settings.json"


def _resolve_claude(home: Path, _appdata: str) -> tuple[Path, Path]:
    d = home / ".claude"
    return d, d / "settings.json"


def _resolve_cursor(home: Path, _appdata: str) -> tuple[Path, Path]:
    d = home / ".cursor"
    return d, d / "hooks.json"


def _resolve_windsurf(home: Path, _appdata: str) -> tuple[Path, Path]:
    d = home / ".codeium" / "windsurf"
    return d, d / "hooks.json"


def _resolve_pi(home: Path, _appdata: str) -> tuple[Path, Path]:
    d = home / ".pi" / "agent"
    if not d.exists():
        alt = home / ".config" / "pi"
        if alt.exists():
            d = alt
    return d, d / "hooks.json"


def _resolve_antigravity(home: Path, _appdata: str) -> tuple[Path, Path]:
    d = home / ".antigravity"
    return d, d / "hooks.json"


AGENT_REGISTRY: dict[str, AgentSpec] = {}


def register_agent(spec: AgentSpec) -> None:
    """Register (or replace) an `AgentSpec` entry in the extensible hooks registry."""
    aid = str(spec.id or "").strip().lower()
    if not aid:
        raise ValueError("AgentSpec.id must not be empty")
    AGENT_REGISTRY[aid] = spec


def get_agent_registry() -> list[AgentSpec]:
    return list(AGENT_REGISTRY.values())


for _builtin in (
    AgentSpec(
        id="opencode",
        name="OpenCode",
        format="settings_hooks",
        resolve_paths=_resolve_opencode,
        description="OpenCode CLI / Desktop hook settings",
        docs_hint="~/.config/opencode/settings.json",
    ),
    AgentSpec(
        id="claude",
        name="Claude Code",
        format="settings_hooks",
        resolve_paths=_resolve_claude,
        description="Anthropic Claude Code CLI hooks",
        docs_hint="~/.claude/settings.json",
    ),
    AgentSpec(
        id="cursor",
        name="Cursor",
        format="cursor_hooks",
        resolve_paths=_resolve_cursor,
        description="Cursor IDE agent lifecycle hooks",
        docs_hint="~/.cursor/hooks.json",
    ),
    AgentSpec(
        id="windsurf",
        name="Windsurf",
        format="windsurf_hooks",
        resolve_paths=_resolve_windsurf,
        description="Codeium Windsurf Cascade hooks",
        docs_hint="~/.codeium/windsurf/hooks.json",
    ),
    AgentSpec(
        id="pi",
        name="Pi",
        format="pi_hooks",
        resolve_paths=_resolve_pi,
        description="Pi coding agent hooks",
        docs_hint="~/.pi/agent/hooks.json",
    ),
    AgentSpec(
        id="antigravity",
        name="Antigravity",
        format="antigravity_hooks",
        resolve_paths=_resolve_antigravity,
        description="Antigravity 6-event hook bridge",
        docs_hint="~/.antigravity/hooks.json",
    ),
):
    register_agent(_builtin)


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

    out: dict[str, dict[str, Any]] = {}
    for spec in get_agent_registry():
        cfg_dir, cfg_file = spec.resolve_paths(h, ad)
        out[spec.id] = {
            "id": spec.id,
            "name": spec.name,
            "dir": cfg_dir,
            "file": cfg_file,
            "format": spec.format,
            "description": spec.description,
            "docsHint": spec.docs_hint,
        }
    return out


def detect_agents(home: Path | None = None, appdata: str | None = None) -> list[dict[str, Any]]:
    """Probe registered AI agent config paths and return detection metadata."""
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
                "format": info["format"],
                "description": info["description"],
                "docsHint": info["docsHint"],
                "detected": d.exists() or f.is_file(),
                "configDir": str(d),
                "configFile": str(f),
                "hookInstalled": installed,
            }
        )
    return results


def _build_merged_payload(fmt: str, existing: dict[str, Any], command: str) -> dict[str, Any]:
    data = copy.deepcopy(existing) if isinstance(existing, dict) else {}

    if fmt == "antigravity_hooks":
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

    if fmt == "cursor_hooks":
        data.setdefault("version", 1)
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            hooks = {}
            data["hooks"] = hooks
        for evt in CURSOR_EVENTS:
            entries = hooks.get(evt)
            if not isinstance(entries, list):
                entries = []
            already = any("phantom_hook.py" in json.dumps(e) for e in entries)
            if not already:
                entries.append({"command": command})
            hooks[evt] = entries
        return data

    if fmt == "windsurf_hooks":
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            hooks = {}
            data["hooks"] = hooks
        for evt in WINDSURF_EVENTS:
            entries = hooks.get(evt)
            if not isinstance(entries, list):
                entries = []
            already = any("phantom_hook.py" in json.dumps(e) for e in entries)
            if not already:
                entries.append({"command": command, "show_output": False})
            hooks[evt] = entries
        return data

    if fmt == "pi_hooks":
        hooks = data.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            hooks = {}
            data["hooks"] = hooks
        for evt in PI_EVENTS:
            entries = hooks.get(evt)
            if not isinstance(entries, list):
                entries = []
            already = any("phantom_hook.py" in json.dumps(e) for e in entries)
            if not already:
                entries.append({"type": "command", "command": command})
            hooks[evt] = entries
        return data

    # OpenCode / Claude Code settings.json hooks format
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    for evt in SETTINGS_HOOK_EVENTS:
        entries = hooks.get(evt)
        if not isinstance(entries, list):
            entries = []
        already = any("phantom_hook.py" in json.dumps(e) for e in entries)
        if not already:
            entries.append({"hooks": [{"type": "command", "command": command}]})
        hooks[evt] = entries
    return data


def _build_uninstalled_payload(existing: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return data
    for evt in list(hooks.keys()):
        entries = hooks.get(evt)
        if not isinstance(entries, list):
            continue
        filtered = [e for e in entries if "phantom_hook.py" not in json.dumps(e)]
        if filtered:
            hooks[evt] = filtered
        else:
            hooks.pop(evt, None)
    return data


def _compute_unified_diff(before_txt: str, after_txt: str, target_name: str) -> str:
    diff_lines = list(
        difflib.unified_diff(
            before_txt.splitlines(keepends=True),
            after_txt.splitlines(keepends=True),
            fromfile=f"a/{target_name}",
            tofile=f"b/{target_name}",
            n=3,
        )
    )
    return "".join(diff_lines)


def preview_hook_config(
    agent_id: str,
    hook_script: str | None = None,
    home: Path | None = None,
    appdata: str | None = None,
) -> dict[str, Any]:
    """Return target path, before/after JSON content, and unified diff."""
    candidates = _candidate_paths(home=home, appdata=appdata)
    info = candidates.get(str(agent_id or "").lower())
    if not info:
        return {"ok": False, "error": f"Unknown agent: {agent_id}"}

    target_file: Path = info["file"]
    existing: dict[str, Any] = {}
    before_text = ""
    if target_file.is_file():
        try:
            raw_text = target_file.read_text(encoding="utf-8")
            loaded = json.loads(raw_text)
            if isinstance(loaded, dict):
                existing = loaded
                before_text = json.dumps(existing, ensure_ascii=False, indent=2) + "\n"
            else:
                before_text = raw_text
        except Exception:
            existing = {}
            before_text = ""

    merged = _build_merged_payload(info["format"], existing, _hook_command(hook_script))
    content = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
    diff_text = _compute_unified_diff(before_text, content, target_file.name)
    return {
        "ok": True,
        "id": info["id"],
        "name": info["name"],
        "format": info["format"],
        "description": info["description"],
        "configFile": str(target_file),
        "exists": target_file.is_file(),
        "before": before_text,
        "content": content,
        "diff": diff_text,
        "hasChanges": before_text != content,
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


def uninstall_hook_config(
    agent_id: str,
    home: Path | None = None,
    appdata: str | None = None,
) -> dict[str, Any]:
    """Back up `<file>.bak` and remove PhantomShade hook entries for `agent_id`."""
    candidates = _candidate_paths(home=home, appdata=appdata)
    info = candidates.get(str(agent_id or "").lower())
    if not info:
        return {"ok": False, "error": f"Unknown agent: {agent_id}"}

    target_file: Path = info["file"]
    if not target_file.is_file():
        return {"ok": True, "id": info["id"], "removed": False, "configFile": str(target_file)}

    backup_path = ""
    try:
        loaded = json.loads(target_file.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return {"ok": False, "error": "Existing config is not a JSON object"}
        bak = target_file.with_name(target_file.name + ".bak")
        shutil.copy2(target_file, bak)
        backup_path = str(bak)
        cleaned = _build_uninstalled_payload(loaded)
        target_file.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {
            "ok": True,
            "id": info["id"],
            "removed": True,
            "configFile": str(target_file),
            "backupFile": backup_path,
        }
    except Exception as exc:
        log.exception("uninstall_hook_config failed for %s", agent_id)
        return {"ok": False, "error": str(exc)}


def check_local_health(
    host: str = "127.0.0.1",
    port: int = 47825,
    timeout: float = 1.0,
    *,
    urlopen_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Poll `http://<host>:<port>/health` and return live heartbeat status."""
    opener = urlopen_fn or urllib.request.urlopen
    url = f"http://{host}:{int(port)}/health"
    t0 = time.monotonic()
    try:
        with opener(url, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            body_raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(body_raw) if body_raw.strip().startswith("{") else {}
            latency_ms = int((time.monotonic() - t0) * 1000)
            return {
                "ok": status == 200 and bool(data.get("ok", True)),
                "status": status,
                "version": str(data.get("version") or ""),
                "latencyMs": latency_ms,
                "host": host,
                "port": int(port),
                "ts": int(time.time() * 1000),
            }
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "version": "",
            "latencyMs": int((time.monotonic() - t0) * 1000),
            "host": host,
            "port": int(port),
            "error": str(exc),
            "ts": int(time.time() * 1000),
        }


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
