# 幻影 PhantomShade — 跨端通訊協議 v1

雙端（Windows 桌面端 `desktop-win`、Android 端 `android-app`）與外部整合（Agent Hook、MCP）共用的 JSON 訊息協議。

- **傳輸層**：
  - Windows 桌面端對本機整合：HTTP Loopback `127.0.0.1:47825`（`/state`、`/say`、`/approval`、`/health`），見 `desktop-win/hooks/README.md`。
  - Windows ↔ Android 跨端：WebSocket（Windows 端為 Server，Android 端為 Client；Android 端以 mDNS 服務 `_phantomshade._tcp.` 自動發現 Windows 端位址）。
- **編碼**：UTF-8 JSON，每則訊息一個 Text Frame。
- **安全**：跨端 WebSocket 建議僅在區域網路使用；握手 `hello` 可攜帶 `token`（桌面端 config 中設定），未來版本強制校驗。

## 1. 訊息信封（Envelope）

所有訊息共用同一信封結構：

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

| 欄位 | 型別 | 說明 |
|---|---|---|
| `v` | int | 協議版本，目前 `1` |
| `id` | string | 訊息唯一 ID（uuid），回應類訊息以 `replyTo` 指回 |
| `type` | string | 訊息類型，見下表 |
| `ts` | int | 毫秒級時間戳 |
| `src` | string | 發送端：`desktop-win` / `android-app` / `agent-hook` / `mcp` |
| `dst` | string | （可選）目標端；省略代表廣播給所有已連線裝置 |

## 2. 訊息類型

### 2.1 `hello` / `hello.ack` — 握手

```json
{ "v": 1, "type": "hello", "ts": 0, "src": "android-app",
  "data": { "device": "Pixel Tablet", "platform": "android", "token": "" } }
```

`hello.ack` 回附桌面端資訊：`{ "data": { "device": "主開發機", "platform": "windows", "ok": true } }`

### 2.2 `state.sync` — Agent 狀態同步（核心）

由桌面端 HTTP `/state` 收到 Agent 推送後，轉發給所有已連線的 Android 裝置，讓手機上的懸浮精靈同步顯示桌面 Agent 狀態。

```json
{ "v": 1, "type": "state.sync", "ts": 0, "src": "desktop-win",
  "data": {
    "sessionId": "opencode-session-1",
    "state": "coding",
    "toolPhase": "start",
    "message": "正在編輯 FloatingPetService.kt",
    "title": "幻影骨架",
    "isBackground": false
  } }
```

`state` 合法值：`idle` / `thinking` / `coding` / `building` / `error` / `done`
`toolPhase` 合法值：`thinking` / `start` / `end` / `finishing` / `error`

### 2.3 `bubble.notify` — 氣泡通知轉發

```json
{ "v": 1, "type": "bubble.notify", "ts": 0, "src": "desktop-win",
  "data": { "text": "測試全數通過 ✅", "level": "info", "ttlMs": 8000 } }
```

`level`：`info` / `success` / `warn` / `error`；`ttlMs` 為 0 表示常駐直到使用者關閉。

### 2.4 `voice.command` — 跨端語音／文字指令轉發

任一端透過語音喚醒＋ASR 或輸入框產生的指令，可轉發到另一端執行。

```json
{ "v": 1, "type": "voice.command", "ts": 0, "src": "android-app", "dst": "desktop-win",
  "data": { "text": "打開瀏覽器", "source": "asr", "confidence": 0.87 } }
```

`source`：`kws`（僅喚醒詞命中）／`asr`（完整語音轉文字）／`manual`（輸入框）

### 2.5 `pet.state` — 寵物跨螢幕狀態切換

```json
{ "v": 1, "type": "pet.state", "ts": 0, "src": "desktop-win",
  "data": { "state": "sleep", "reason": "user-request", "origin": "desktop" } }
```

收到端可將本機寵物切換為對應狀態（如使用者說「晚安」→ 全端休眠）。

### 2.6 `approval.request` / `approval.response` — 跨端指令審批

桌面端收到高風險指令審批請求時，可轉發到手機氣泡上按「允許／拒絕」：

```json
{ "v": 1, "type": "approval.request", "ts": 0, "src": "desktop-win",
  "data": { "requestId": "ap-001", "toolName": "run_command", "summary": "rm -rf build/" } }
```

```json
{ "v": 1, "type": "approval.response", "ts": 0, "src": "android-app",
  "replyTo": "msg-uuid",
  "data": { "requestId": "ap-001", "decision": "deny" } }
```

`decision`：`allow` / `deny` / `ask`（轉交 Agent 自行判斷）

### 2.7 `ping` / `pong` — 心跳

每 20 秒一輪；逾 60 秒未回應視為斷線，Android 端自動重連（指數退避）。

### 2.8 跨端功能包（v0.2.0，幻訊 v5.0.0 同款）

#### `findmyphone.ring` — 找手機（desktop → android）

桌面端收到「找手機」指令後廣播；Android 端以預設鈴聲 + Waveform 震動 + 通知回應，30 秒自動停止。

```json
{ "v": 1, "type": "findmyphone.ring", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "durationSec": 30 } }
```

#### `note.push` — 快速筆記（desktop → android）

```json
{ "v": 1, "type": "note.push", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "text": "記得買咖啡豆" } }
```

Android 端以通知（Android 13+ 未授權時退回 Toast）顯示。

#### `clipboard.sync` — 剪貼簿同步（desktop → android）

**預設關閉**：Android 端 `clipboardSyncEnabled` 為 false 時靜默略過，需使用者明確開啟（幻訊同款隱私預設）。

```json
{ "v": 1, "type": "clipboard.sync", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "text": "貼上的內容" } }
```

#### `url.open` — 跨端開網址（desktop → android）

```json
{ "v": 1, "type": "url.open", "ts": 0, "src": "desktop-win", "dst": "android-app",
  "data": { "url": "https://example.com" } }
```

Android 端只接受 `http(s)` 開頭的網址（防濫用）。

#### `device.status` / `device.status.request` — 裝置狀態（android → desktop）

Android 連線成功後自動回報一次；桌面端也可主動請求（`device.status.request`，data 為空物件）。

```json
{ "v": 1, "type": "device.status", "ts": 0, "src": "android-app", "dst": "desktop-win",
  "data": { "device": "Pixel 8", "battery": 85, "charging": true } }
```

`battery`：0-100，無法讀取時 -1。桌面端以氣泡顯示「手機電量 85%（充電中）」。

## 3. 與既有專案的預留接口

- **幻訊 PhantomCheck**：`bubble.notify` 可攜帶 `data.intent = "phantomcheck://notify"`，Android 端收到後以 Intent 跳轉。
- **幻控 PhantomControl**：`voice.command` 的 `data.exec` 可指定 `target: "phantomcontrol"`，由桌面端轉發至幻控的 WebSocket/MCP 通道執行系統級控制。
- 上述欄位為預留擴充，本協議 v1 不定義其內部格式。
