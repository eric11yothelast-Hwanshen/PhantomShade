# Agent Hook Integration Guide

`phantom_hook.py` is a zero-dependency (pure Python stdlib) bridge:
**read the hook payload JSON from stdin -> map to a pet state -> POST `http://127.0.0.1:47825/state`**.

## State mapping

| Hook event | Pet state | Bubble |
|---|---|---|
| `SessionStart` / `Stop` | `idle` | (none) |
| `PreInvocation` | `thinking` | Thinking |
| `PreToolUse` (edit-like) | `coding` | Editing files |
| `PreToolUse` (build/test-like) | `building` | Building / running tests |
| `PostToolUse` | `coding` | (none) |
| `PostInvocation` | `done` | Composing the reply |
| any event with `error` | `error` | Tool error |

High-risk commands (`rm -rf`, `git push`, `shutdown`, ...) are routed to the
`/approval` endpoint on `PreToolUse`: the pet bubble shows Allow / Deny buttons,
the hook blocks up to 42 seconds waiting for the decision, and writes
`{"decision": "allow"|"deny"}` back to stdout for the Agent.

## Integration

### 1. Any Agent that supports "event -> run command" hooks (Claude Code / Antigravity hooks.json format)

```json
{
  "phantom-shade-sync": {
    "PreToolUse":  [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python <path-to>/phantom_hook.py", "timeout": 48 }] }],
    "PostToolUse": [{ "matcher": "*", "hooks": [{ "type": "command", "command": "python <path-to>/phantom_hook.py", "timeout": 3 }] }],
    "Stop":        [{ "type": "command", "command": "python <path-to>/phantom_hook.py", "timeout": 3 }]
  }
}
```

### 2. Direct curl (MCP tool or manual)

```bash
curl -X POST http://127.0.0.1:47825/state \
  -H "Content-Type: application/json" \
  -d '{"state":"coding","message":"Editing FloatingPetService.kt"}'
```

### 3. Security

If `config.json` has a `token`, requests must carry the header `X-Phantom-Token: <token>`.
