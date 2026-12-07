# Agent Hook 接入指南

`phantom_hook.py` 是一個零依賴（純 Python stdlib）的橋接器：
**stdin 讀 hook payload JSON → 映射桌寵狀態 → POST `http://127.0.0.1:47825/state`**。

## 狀態映射

| Hook 事件 | 桌寵狀態 | 氣泡 |
|---|---|---|
| `SessionStart` / `Stop` | `idle` | （無） |
| `PreInvocation` | `thinking` | 正在思考 |
| `PreToolUse`（編輯類） | `coding` | 正在編輯檔案 |
| `PreToolUse`（build/test 類） | `building` | 正在建置/跑測試 |
| `PostToolUse` | `coding` | （無） |
| `PostInvocation` | `done` | 整理回覆中 |
| 任何事件帶 `error` | `error` | 工具出錯 |

高風險命令（`rm -rf`、`git push`、`shutdown` 等）在 `PreToolUse` 時會改打
`/approval` 端點：桌寵氣泡彈出「允許 / 拒絕」按鈕，hook 最長阻塞 42 秒等決定，
並把 `{"decision": "allow"|"deny"}` 寫回 stdout 給 Agent。

## 接入方式

### 1. 任何支援「事件 → 執行指令」的 Agent（Claude Code / Antigravity hooks.json 格式）

```json
{
  "phantom-shade-sync": {
    "PreToolUse":  [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python <此檔路徑>/phantom_hook.py", "timeout": 48 }] }],
    "PostToolUse": [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python <此檔路徑>/phantom_hook.py", "timeout": 3 }] }],
    "Stop":        [{ "type": "command", "command": "python <此檔路徑>/phantom_hook.py", "timeout": 3 }]
  }
}
```

### 2. 直接 curl（MCP 工具或手動）

```bash
curl -X POST http://127.0.0.1:47825/state \
  -H "Content-Type: application/json" \
  -d '{"state":"coding","message":"正在編輯 FloatingPetService.kt"}'
```

### 3. 安全性

若 `config.json` 設有 `token`，請求需帶 header `X-Phantom-Token: <token>`。
