#!/usr/bin/env python3
"""幻影 Hook 橋接器 — 把 Agent Lifecycle Hook 事件推送給桌寵。

用法（任何可執行指令的 Agent hook 機制皆可用）：
    echo '{"hookEventName":"PreToolUse","toolName":"run_command"}' | python phantom_hook.py

設計參考 Wlaeg/antigravity-pet 的 scripts/hook-bridge.mjs：
- 從 stdin 讀取 hook payload（JSON）
- 依事件名稱映射桌寵狀態（idle/thinking/coding/building/error/done）
- POST 到 127.0.0.1:47825/state
- 桌寵未啟動時（/health 不通）靜默退出，絕不阻塞 Agent
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

HOST = "127.0.0.1"
PORT = 47825
TIMEOUT_S = 0.4

# 高風險命令 → 可要求氣泡審批（桌寵會顯示允許/拒絕按鈕）
HIGH_RISK = (
    "rm -rf", "remove-item", "del /", "format ", "git push",
    "git reset --hard", "shutdown", "reg delete",
)
BUILD_RE = (
    "build", "msbuild", "webpack", "vite", "tsc", "cargo build",
    "go build", "dotnet build", "npm run build",
)
TEST_RE = ("test", "pytest", "vitest", "jest", "ctest")


def post(path: str, payload: dict) -> dict | None:
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"http://{HOST}:{PORT}{path}",
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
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
    """回傳 (state, toolPhase, message)"""
    tool = str(payload.get("toolName") or payload.get("toolCall", {}).get("name") or "")
    cmd = str(payload.get("toolCall", {}).get("args", {}).get("CommandLine")
               or payload.get("toolCall", {}).get("args", {}).get("command") or "")
    low = (cmd + " " + tool).lower()

    if evt in ("SessionStart", "Stop", "PostInvocation"):
        if payload.get("error"):
            return "error", "error", "任務出錯"
        if evt == "PostInvocation":
            return "done", "finishing", "整理回覆中"
        return "idle", "", ""
    if evt == "PreInvocation":
        return "thinking", "thinking", "正在思考"
    if evt == "PreToolUse":
        if any(t in low for t in TEST_RE):
            return "building", "start", "正在跑測試"
        if any(t in low for t in BUILD_RE):
            return "building", "start", "正在建置專案"
        if "edit" in tool.lower() or "write" in tool.lower():
            return "coding", "start", "正在編輯檔案"
        return "coding", "start", f"正在執行 {tool}".strip()
    if evt == "PostToolUse":
        if payload.get("error"):
            return "error", "error", "工具出錯"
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

    # 高風險命令 → 氣泡審批（阻塞等待使用者按允許/拒絕，最長 42s）
    cmd = str(payload.get("toolCall", {}).get("args", {}).get("CommandLine") or "")
    if evt == "PreToolUse" and any(h in cmd.lower() for h in HIGH_RISK):
        result = post("/approval", {"toolName": str(payload.get("toolName") or "run_command"),
                                    "summary": cmd[:200]})
        if result and result.get("decision"):
            print(json.dumps({"decision": result["decision"]}))
            return

    print("{}")


if __name__ == "__main__":
    main()
