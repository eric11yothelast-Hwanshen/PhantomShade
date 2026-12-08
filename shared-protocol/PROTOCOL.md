# PhantomShade — Cross-device Communication Protocol v1

JSON message protocol shared by both platforms (Windows desktop `desktop-win`, Android `android-app`) and external integrations (agent hooks, MCP).

- **Transport**:
  - Windows desktop, local integrations: HTTP loopback `127.0.0.1:47825` (`/state`, `/say`, `/approval`, `/health`), see `desktop-win/hooks/README.md`.
  - Windows ↔ Android cross-device: WebSocket (Windows side is the server, Android side is the client; the Android app discovers the Windows address automatically via the mDNS service `_phantomshade._tcp.`).
- **Encoding**: UTF-8 JSON, one message per text frame.
- **Security**: the cross-device WebSocket runs over TLS (`wss://`, self-signed certificate with SHA-256 TOFU fingerprint pinning) with per-device token authentication during `hello` (`ws.authMode`: `"strict"` enforces token + closes with `4001`; `"compatible"` allows legacy clients until paired).

## 1. Message envelope

All messages share the same envelope:

```json
{
  "v": 1,
  "id": "msg-uuid",
  "type": "state.sync",
  "ts": 1765080000123,
  "src": "desktop-win",
  "dst": "android-app"
}
```

| Field | Type | Description |
|---|---|---|
| `v` | int | protocol version, currently `1` |
| `id` | string | unique message id (uuid); replies point back via `replyTo` |
| `type` | string | message type, see below |
| `ts` | int | millisecond timestamp |
| `src` | string | sender: `desktop-win` / `android-app` / `agent-hook` / `mcp` |
| `dst` | string | (optional) target; omitted means broadcast to all connected devices |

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

One round every 20 seconds; no response within 60 seconds counts as disconnected, and the Android side auto-reconnects (exponential backoff).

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

## 3. Reserved interfaces for related projects

- **PhantomCheck**: `bubble.notify` may carry `data.intent = "phantomcheck://notify"`; the Android side opens it as an Intent deep link.
- **PhantomControl**: `voice.command`'s `data.exec` may specify `target: "phantomcontrol"`, forwarded by the desktop to PhantomControl's WebSocket/MCP channel for system-level control.
- These fields are reserved extensions; protocol v1 does not define their internal formats.

## 4. Protocol v2 Extension Contract (Frozen in v0.8.0 C6)

All v2 extension types use the standard message envelope (`v: 1` or `v: 2`) and remain **100% backwards-compatible** with v1 peers (unknown types are safely ignored by v1 receivers; formal JSON Schema validation ships in Wave 2 Shell 6).

| Type | Direction | Payload (`data`) |
|---|---|---|
| `notes.sync` | bidirectional | `{ "notes": [{ "id", "content", "pinned", "updatedAt" }], "revision": 0, "full": false }` |
| `todo.sync` | bidirectional | `{ "todos": [{ "id", "title", "done", "dueAt", "priority", "updatedAt" }], "revision": 0, "full": false }` |
| `macro.list` | desktop ↔ android | `{ "macros": [{ "id", "label", "trigger" }], "updatedAt": 0 }` |
| `skin.thumb.sync` | desktop → android | `{ "skinId": "neko", "name": "Neko Pack", "mimeType": "image/png", "thumbBase64": "..." }` |
| `approval.push` | desktop → android | `{ "requestId": "ap-001", "toolName": "run_command", "summary": "...", "expiresInSec": 45, "source": "agent-hook" }` |
| `clipboard.history` | bidirectional | `{ "items": [{ "id", "text", "ts", "src" }], "maxItems": 50 }` |

