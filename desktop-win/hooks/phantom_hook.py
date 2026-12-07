#!/usr/bin/env python3
"""PhantomShade hook bridge - pushes Agent lifecycle hook events to the desktop pet.

Usage (works with any Agent hook mechanism that can run a command):
    echo '{"hookEventName":"PreToolUse","toolName":"run_command"}' | python phantom_hook.py

Design based on Wlaeg/antigravity-pet's scripts/hook-bridge.mjs:
- Reads the hook payload (JSON) from stdin
- Maps the event name to a pet state (idle/thinking/coding/building/error/done)
- POSTs to 127.0.0.1:47825/state
- Exits silently when the pet is not running (/health fails), never blocks the Agent
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HOST = "127.0.0.1"
PORT = 47825
TIMEOUT_S = 0.4            # /state and /health must never block the agent
APPROVAL_TIMEOUT_S = 45.0  # /approval blocks waiting for a human Allow/Deny


def _config_token() -> str:
    """Read the auth token from the pet's config.json.

    config.py generates a random token on first launch and the state server
    rejects every POST without a matching X-Phantom-Token header (401), so the
    hook must send it. Path logic mirrors phantomshade.config.data_dir:
    %LOCALAPPDATA%/PhantomShade on Windows, ~/.phantomshade elsewhere.
    """
    try:
        base = os.environ.get("LOCALAPPDATA")
        if base:
            cfg_path = Path(base) / "PhantomShade" / "config.json"
        else:
            cfg_path = Path.home() / ".phantomshade" / "config.json"
        with open(cfg_path, "r", encoding="utf-8") as f:
            return str(json.load(f).get("token") or "")
    except Exception:
        return ""

# High-risk commands -> can request bubble approval (the pet shows Allow/Deny buttons)
HIGH_RISK = (
    "rm -rf", "remove-item", "del /", "format ", "git push",
    "git reset --hard", "shutdown", "reg delete",
)
BUILD_RE = (
    "build", "msbuild", "webpack", "vite", "tsc", "cargo build",
    "go build", "dotnet build", "npm run build",
)
TEST_RE = ("test", "pytest", "vitest", "jest", "ctest")


def post(path: str, payload: dict, timeout: float = TIMEOUT_S) -> dict | None:
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        token = _config_token()
        if token:
            headers["X-Phantom-Token"] = token
        req = urllib.request.Request(
            f"http://{HOST}:{PORT}{path}",
            data=body,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def health() -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{PORT}/health", timeout=TIMEOUT_S) as r:
            return r.status == 200
    except Exception:
        return False


def map_event(evt: str, payload: dict) -> tuple[str, str, str]:
    """Returns (state, toolPhase, message)."""
    tool = str(payload.get("toolName") or payload.get("toolCall", {}).get("name") or "")
    cmd = str(payload.get("toolCall", {}).get("args", {}).get("CommandLine")
               or payload.get("toolCall", {}).get("args", {}).get("command") or "")
    low = (cmd + " " + tool).lower()

    if evt in ("SessionStart", "Stop", "PostInvocation"):
        if payload.get("error"):
            return "error", "error", "Task error"
        if evt == "PostInvocation":
            return "done", "finishing", "Composing the reply"
        return "idle", "", ""
    if evt == "PreInvocation":
        return "thinking", "thinking", "Thinking"
    if evt == "PreToolUse":
        if any(t in low for t in TEST_RE):
            return "building", "start", "Running tests"
        if any(t in low for t in BUILD_RE):
            return "building", "start", "Building the project"
        if "edit" in tool.lower() or "write" in tool.lower():
            return "coding", "start", "Editing files"
        return "coding", "start", f"Running {tool}".strip()
    if evt == "PostToolUse":
        if payload.get("error"):
            return "error", "error", "Tool error"
        return "coding", "end", ""
    return "thinking", "", ""


def main() -> None:
    raw = ""
    try:
        raw = sys.stdin.read()
    except Exception:
        pass

    payload: dict = {}
    if raw and raw.strip():
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {}

    evt = str(payload.get("hookEventName") or payload.get("event") or "")
    state, phase, message = map_event(evt, payload)

    if not health():
        print("{}")
        return

    post(
        "/state",
        {
            "state": state,
            "toolPhase": phase,
            "message": message,
            "title": str(payload.get("title") or "")[:120],
            "sessionId": str(payload.get("conversationId") or "")[:120],
        },
    )

    # High-risk command -> bubble approval (blocks waiting for Allow/Deny;
    # the server waits up to 42 s, so the hook must wait longer than that)
    cmd = str(payload.get("toolCall", {}).get("args", {}).get("CommandLine") or "")
    if evt == "PreToolUse" and any(h in cmd.lower() for h in HIGH_RISK):
        result = post("/approval", {"toolName": str(payload.get("toolName") or "run_command"),
                                    "summary": cmd[:200]},
                      timeout=APPROVAL_TIMEOUT_S)
        if result and result.get("decision"):
            print(json.dumps({"decision": result["decision"]}))
            return

    print("{}")


if __name__ == "__main__":
    main()

