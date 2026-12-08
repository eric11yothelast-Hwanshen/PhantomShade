# PhantomShade — Cross-device Communication Protocol (v1 & v2)

JSON message protocol shared by both platforms (Windows desktop `desktop-win`, Android `android-app`) and external integrations (agent hooks, MCP).

- **Transport**:
  - Windows desktop, local integrations: HTTP loopback `127.0.0.1:47825` (`/state`, `/say`, `/approval`, `/health`), see `desktop-win/hooks/README.md`.
  - Windows ↔ Android cross-device: WebSocket (Windows side is the server, Android side is the client; the Android app discovers the Windows address automatically via the mDNS service `_phantomshade._tcp.`).
- **Encoding**: UTF-8 JSON, one message per text frame.
- **Security**: the cross-device WebSocket runs over TLS (`wss://`, self-signed certificate with SHA-256 TOFU fingerprint pinning) with per-device token authentication during `hello` (`ws.authMode`: `"strict"` enforces token + closes with `4001`; `"compatible"` allows legacy clients until paired).
- **Schemas**:
  - v1 baseline: `shared-protocol/schema/message-v1.json` (20 core message types).
  - v2 backwards-compatible superset: `shared-protocol/schema/message-v2.json` (+6 v0.8.0 extension types, open forward-compatible `type` matching).

## 1. Message envelope

All messages share the same envelope:

```json
{
  "v": 2,
  "id": "msg-uuid",
  "type": "state.sync",
  "ts": 1765080000123,
  "src": "desktop-win",
  "dst": "android-app"
}
```

| Field | Type | Description |
|---|---|---|
| `v` | int | protocol version (`1` for v1 baseline, `1` or `2` accepted by v2 peers) |
| `id` | string | unique message id (uuid); replies point back via `replyTo` |
| `replyTo` | string | (optional) `id` of the request message this message replies to |
| `type` | string | message type identifier; unknown types are ignored safely for forward compatibility |
| `ts` | int | unix epoch millisecond timestamp |
| `src` | string | sender: `desktop-win` / `android-app` / `agent-hook` / `mcp` |
| `dst` | string | (optional) target: `desktop-win` / `android-app` / `broadcast` (omitted means broadcast) |

## 2. Message types

### 2.1 `hello` / `hello.ack` — handshake

```json
{ "v": 1, "type": "hello", "ts": 0, "src": "android-app",
  "data": { "deviceId": "uuid", "device": "Pixel Tablet", "platform": "android", "token": "<per-device-or-pairing-token>" } }
```

`hello.ack` replies with desktop info (and granted permissions): `{ "data": { "device": "Dev-PC", "platform": "windows", "ok": true, "authMode": "strict", "permissions": { "allowUrlOpen": true, "allowClipboardSync": true, "allowVoiceCommand": true, "allowApproval": true } } }`.
If authentication fails in `strict` mode, the server replies `{ "data": { "device": "Dev-PC", "platform": "windows", "ok": false, "error": "unauthorized" } }` and closes the socket with code `4001`.

### 2.2 `state.sync` — agent state sync (core)

After the desktop HTTP `/state` endpoint receives an agent push, it forwards the state to all connected Android devices so the phone's floating pet mirrors the desktop agent state.

```json
{ "v": 1, "type": "state.sync", "ts": 0, "src": "desktop-win",
  "data": {
    "sessionId": "opencode-session-1",
    "state": "coding",
    "toolPhase": "start",
    "message": "Editing FloatingPetService.kt",
    "title": "PhantomShade skeleton",
    "isBackground": false
  } }
```

Valid `state`: `idle` / `thinking` / `coding` / `building` / `error` / `done`
Valid `toolPhase`: `thinking` / `start` / `end` / `finishing` / `error`

### 2.3 `bubble.notify` — bubble forwarding

```json
{ "v": 1, "type": "bubble.notify", "ts": 0, "src": "desktop-win",
  "data": { "text": "All tests passed ✅", "level": "info", "ttlMs": 8000 } }
```

`level`: `info` / `success` / `warn` / `error`; `ttlMs` of 0 means sticky until dismissed.

### 2.4 `voice.command` — cross-device voice/text command forwarding

A command produced by voice wake + ASR or a text input on either side can be forwarded to the other side for execution.

```json
{ "v": 1, "type": "voice.command", "ts": 0, "src": "android-app", "dst": "desktop-win",
  "data": { "text": "open browser", "source": "asr", "confidence": 0.87 } }
```

`source`: `kws` (wake-word hit only) / `asr` (full speech-to-text) / `manual` (text input)

### 2.5 `pet.state` — cross-screen pet state switch

```json
{ "v": 1, "type": "pet.state", "ts": 0, "src": "desktop-win",
  "data": { "state": "sleep", "reason": "user-request", "origin": "desktop" } }
```

The receiving side may switch its local pet to the state (e.g. "good night" → sleep everywhere).

### 2.6 `approval.request` / `approval.response` — cross-device command approval

When the desktop receives a high-risk command approval request, it can forward it to the phone bubble with Allow/Deny buttons:

```json
{ "v": 1, "type": "approval.request", "ts": 0, "src": "desktop-win",
  "data": { "requestId": "ap-001", "toolName": "run_command", "summary": "rm -rf build/" } }
```

```json
{ "v": 1, "type": "approval.response", "ts": 0, "src": "android-app",
  "replyTo": "msg-uuid",
  "data": { "requestId": "ap-001", "decision": "deny" } }
```

`decision`: `allow` / `deny` / `ask` (let the agent decide)

### 2.7 `ping` / `pong` — heartbeat

One round every 20 seconds (configurable via `link.pingIntervalSec`); no response within 60 seconds (`link.pingTimeoutSec`) counts as disconnected, and the Android side auto-reconnects (exponential backoff capped at `link.maxBackoffSec`).

### 2.8 Cross-device feature pack (v0.2.0, same as PhantomCheck v5.0.0)

#### `findmyphone.ring` — find my phone (desktop → android)

Broadcast after the desktop receives a "find my phone" command; the Android side responds with the default ringtone + waveform vibration + notification, auto-stopping after 30 seconds.

```json
{ "v": 1, "type": "findmyphone.ring", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "durationSec": 30 } }
```

#### `note.push` — quick note (desktop → android)

```json
{ "v": 1, "type": "note.push", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "text": "Buy coffee beans" } }
```

Shown as a notification on Android (falls back to Toast without notification permission).

#### `clipboard.sync` — clipboard sync (desktop → android)

**Off by default**: silently skipped while the Android side's `clipboardSyncEnabled` is false; the user must enable it explicitly (same privacy default as PhantomCheck).

```json
{ "v": 1, "type": "clipboard.sync", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "text": "pasted content" } }
```

#### `url.open` — open URL cross-device (desktop → android)

```json
{ "v": 1, "type": "url.open", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "url": "https://example.com" } }
```

The Android side only accepts URLs starting with `http(s)` (anti-abuse).

#### `device.status` / `device.status.request` — device status (android → desktop)

Reported automatically once after the Android side connects; the desktop may also request it (`device.status.request`, empty data object).

```json
{ "v": 1, "type": "device.status", "ts": 0, "src": "android-app", "dst": "desktop-win",
  "data": { "device": "Pixel 8", "battery": 85, "charging": true } }
```

`battery`: 0-100, -1 when unreadable. The desktop shows it as a bubble ("📱 Pixel 8 battery 85% (charging ⚡)").

### 2.9 Diagnostics, Ack, Errors & Macro Sync (v0.7.0, #102)

Four additional v1 message types added during v0.7.0 security/macro hardening and declared in `message-v1.json` & `message-v2.json`:

#### `link.rtt` — live round-trip latency probe (bidirectional)

Sent every 5 seconds while connected so Android `LinkScreen` and the desktop SPA Home card can display color-coded RTT (`<50 ms` green / `<150 ms` amber / `>=150 ms` red).

| Field | Type | Required | Description |
|---|---|---|---|
| `seq` | int | No | monotonic probe sequence counter |
| `clientTs` | int | Yes | sender epoch ms when probe was emitted |
| `serverTs` | int | No | desktop epoch ms echoed on reply |

```json
{ "v": 1, "id": "rtt-42", "type": "link.rtt", "ts": 1765080005000, "src": "android-app",
  "data": { "seq": 42, "clientTs": 1765080005000 } }
```

#### `command.ack` — remote command execution acknowledgement (desktop ↔ android)

Confirms receipt and dispatch status for `voice.command`, `url.open`, or remote macro triggers, referencing the original message `id` via `replyTo`.

| Field | Type | Required | Description |
|---|---|---|---|
| `ok` | bool | Yes | `true` if command was accepted/dispatched |
| `error` | string | No | diagnostic reason when `ok` is `false` |

```json
{ "v": 1, "id": "ack-1", "replyTo": "cmd-99", "type": "command.ack", "ts": 1765080005100, "src": "desktop-win",
  "data": { "ok": true, "error": "" } }
```

#### `error` — protocol / authorization / permission rejection (desktop ↔ android)

Returned when an unauthenticated socket attempts a protected command, when a per-device permission bit (`allowUrlOpen`, `allowClipboardSync`, `allowVoiceCommand`, `allowApproval`) denies the action, or when payload validation fails.

| Field | Type | Required | Description |
|---|---|---|---|
| `code` | string | Yes | machine-readable error code (e.g. `unauthenticated`, `permission_denied`, `invalid_payload`) |
| `message` | string | No | human-readable summary |
| `forType` | string | No | offending incoming `type` string |

```json
{ "v": 1, "id": "err-7", "replyTo": "msg-5", "type": "error", "ts": 1765080005200, "src": "desktop-win",
  "data": { "code": "permission_denied", "message": "allowClipboardSync is disabled for this device", "forType": "clipboard.sync" } }
```

#### `macros.sync` — voice/shortcut macro catalog sync (v1 legacy wire name, desktop → android)

Broadcasts enabled custom macros from `MacroStore` to Android Quick Actions (superseded by v2 `macro.list` for bidirectional metadata sync, retained in v1 & v2 for full backwards compatibility).

| Field | Type | Required | Description |
|---|---|---|---|
| `macros` | array\<object\> | Yes | list of `{ "id": string, "label": string, "trigger": string }` |

```json
{ "v": 1, "type": "macros.sync", "ts": 1765080006000, "src": "desktop-win", "dst": "android-app",
  "data": { "macros": [{ "id": "m-build", "label": "Run Tests", "trigger": "run tests" }] } }
```

### 2.10 Protocol v2 Extensions (`message-v2.json`, v0.8.0 C6 / #85)

All v2 extension types travel inside the standard envelope (`v: 1` or `v: 2`) and are **100% backwards-compatible** with v1 peers and **forward-compatible** with future types:

1. **Backwards compatibility (`v1` → `v2`)**: Every valid `message-v1.json` envelope & payload validates identically against `message-v2.json`. Desktop `WsServer` accepts both `v: 1` and `v: 2` envelopes.
2. **Forward compatibility (`v2` → `v1` & unknown types)**: Legacy v1 receivers ignore unknown `type` values safely without dropping the WebSocket connection; `WsServer._handle()` dispatches registered handlers and silently ignores unregistered future `type` names after auth checks.

#### 2.10.1 `notes.sync` — bidirectional cross-device notes sync

| Field | Type | Required | Description |
|---|---|---|---|
| `notes` | array\<object\> | Yes | items `{ id: string, content: string, pinned?: bool, updatedAt?: int, deleted?: bool }` |
| `revision` | int | No | monotonic sync revision counter |
| `full` | bool | No | `true` for full snapshot reconciliation, `false` for incremental delta |

```json
{ "v": 2, "id": "n-1", "type": "notes.sync", "ts": 1765080100000, "src": "desktop-win", "dst": "android-app",
  "data": {
    "notes": [{ "id": "note-1", "content": "Review PR #11", "pinned": true, "updatedAt": 1765080099000 }],
    "revision": 4,
    "full": false
  } }
```

#### 2.10.2 `todo.sync` — bidirectional cross-device to-do sync

| Field | Type | Required | Description |
|---|---|---|---|
| `todos` | array\<object\> | Yes | items `{ id: string, title: string, done?: bool, dueAt?: int|null, priority?: int|string, updatedAt?: int, deleted?: bool }` |
| `revision` | int | No | monotonic sync revision counter |
| `full` | bool | No | `true` for full snapshot, `false` for incremental delta |

```json
{ "v": 2, "id": "t-1", "type": "todo.sync", "ts": 1765080101000, "src": "android-app", "dst": "desktop-win",
  "data": {
    "todos": [{ "id": "td-1", "title": "Verify Poco F7 smoke test", "done": false, "dueAt": 1765166400000, "priority": "high", "updatedAt": 1765080100500 }],
    "revision": 7,
    "full": false
  } }
```

#### 2.10.3 `macro.list` — bidirectional macro list sync

| Field | Type | Required | Description |
|---|---|---|---|
| `macros` | array\<object\> | Yes | items `{ id: string, label?: string, trigger: string }` |
| `updatedAt` | int | No | millisecond timestamp of last macro store edit |

```json
{ "v": 2, "id": "ml-1", "type": "macro.list", "ts": 1765080102000, "src": "desktop-win", "dst": "android-app",
  "data": { "macros": [{ "id": "m-1", "label": "Lock PC", "trigger": "lock screen" }], "updatedAt": 1765080102000 } }
```

#### 2.10.4 `skin.thumb.sync` — active skin thumbnail sync (desktop → android)

| Field | Type | Required | Description |
|---|---|---|---|
| `skinId` | string | Yes | active skin pack directory ID (`default`, `neko`, etc.) |
| `name` | string | Yes | display name of the skin pack |
| `mimeType` | string | No | `"image/png"`, `"image/webp"`, or `"image/jpeg"` |
| `thumbBase64` | string | No | base64-encoded thumbnail preview bytes |

```json
{ "v": 2, "id": "sk-1", "type": "skin.thumb.sync", "ts": 1765080103000, "src": "desktop-win", "dst": "android-app",
  "data": { "skinId": "neko", "name": "Neko Pack", "mimeType": "image/png", "thumbBase64": "iVBORw0KGgo=" } }
```

#### 2.10.5 `approval.push` — high-risk agent approval push with TTL (desktop → android)

Pushes an actionable approval request to Android heads-up notification / Wear action channel; Android responds with `approval.response` referencing the same `requestId`.

| Field | Type | Required | Description |
|---|---|---|---|
| `requestId` | string | Yes | unique approval correlation ID |
| `toolName` | string | Yes | agent tool identifier (`run_command`, `write_to_file`, etc.) |
| `summary` | string | Yes | redacted human-readable command/action preview |
| `expiresInSec` | int | No | remaining TTL before auto-expire (1–300, default `45`) |
| `source` | string | No | originating agent/hook (`agent-hook`, `mcp`, etc.) |

```json
{ "v": 2, "id": "ap-1", "type": "approval.push", "ts": 1765080104000, "src": "desktop-win", "dst": "android-app",
  "data": { "requestId": "ap-001", "toolName": "run_command", "summary": "rm -rf build/", "expiresInSec": 45, "source": "agent-hook" } }
```

#### 2.10.6 `clipboard.history` — OTP-guarded clipboard history sync (bidirectional)

| Field | Type | Required | Description |
|---|---|---|---|
| `items` | array\<object\> | Yes | items `{ id: string, text: string, ts: int, src?: string }` (OTP strings stripped before emit) |
| `maxItems` | int | No | history cap (`1`–`500`, default `50`) |

```json
{ "v": 2, "id": "cb-1", "type": "clipboard.history", "ts": 1765080105000, "src": "desktop-win", "dst": "android-app",
  "data": { "items": [{ "id": "c-1", "text": "pytest -q", "ts": 1765080104900, "src": "desktop-win" }], "maxItems": 50 } }
```

#### 2.10.7 Protocol v2 Sequence Flows

```text
Desktop (Windows)                                      Android Companion
─────────────────                                      ─────────────────
  │                                                            │
  │◀─── hello (deviceId, token) ───────────────────────────────│
  │──── hello.ack (ok=true, permissions) ─────────────────────▶│
  │                                                            │
  │──── skin.thumb.sync (skinId, name, thumbBase64) ──────────▶│  Mirror active skin preview
  │──── macro.list (macros[], updatedAt) ─────────────────────▶│  Populate phone quick macros
  │                                                            │
  │◀─── notes.sync / todo.sync (revision=N, full=false) ──────▶│  LWW conflict resolution (updatedAt)
  │                                                            │
  │  [Agent POST /approval]                                    │
  │──── approval.push (requestId, expiresInSec=45) ───────────▶│  Show Allow / Deny notification
  │◀─── approval.response (requestId, decision) ───────────────│  Unblock hook stdout
  │                                                            │
  │──── clipboard.history (OTP-guarded items[]) ──────────────▶│  Only if clipboardSync enabled
  │◀─── link.rtt (seq, clientTs) / pong ──────────────────────▶│  5s latency probe + 20s heartbeat
```

## 3. Reserved interfaces for related projects

- **PhantomCheck**: `bubble.notify` may carry `data.intent = "phantomcheck://notify"`; the Android side opens it as an Intent deep link.
- **PhantomControl**: `voice.command`'s `data.exec` may specify `target: "phantomcontrol"`, forwarded by the desktop to PhantomControl's WebSocket/MCP channel for system-level control.
- These fields are reserved extensions; protocol v1 does not define their internal formats.

## 4. Protocol v2 Extension Summary (Frozen in v0.8.0 C6, Schema in `message-v2.json`)

See **§2.10** for full schemas, JSON examples, and sequence flows.

| Type | Direction | Payload (`data`) |
|---|---|---|
| `notes.sync` | bidirectional | `{ "notes": [{ "id", "content", "pinned", "updatedAt" }], "revision": 0, "full": false }` |
| `todo.sync` | bidirectional | `{ "todos": [{ "id", "title", "done", "dueAt", "priority", "updatedAt" }], "revision": 0, "full": false }` |
| `macro.list` | desktop ↔ android | `{ "macros": [{ "id", "label", "trigger" }], "updatedAt": 0 }` |
| `skin.thumb.sync` | desktop → android | `{ "skinId": "neko", "name": "Neko Pack", "mimeType": "image/png", "thumbBase64": "..." }` |
| `approval.push` | desktop → android | `{ "requestId": "ap-001", "toolName": "run_command", "summary": "...", "expiresInSec": 45, "source": "agent-hook" }` |
| `clipboard.history` | bidirectional | `{ "items": [{ "id", "text", "ts", "src" }], "maxItems": 50 }` |
