# PhantomShade Architecture (v0.8.0)

System design of PhantomShade: an AI-agent-aware desktop companion (Windows) with a full-screen SPA control hub, resident floating pet slots, offline voice wake/ASR/TTS, and an Android companion app linked over TLS-pinned WebSocket (`shared-protocol/` v1 & v2).

```
┌───────────────────────────────── Windows Desktop ──────────────────────────────────┐
│                                                                                    │
│  AI Agents (OpenCode / Claude Code / Antigravity / Codex / Gemini / MCP)           │
│        │ stdin JSON (phantom_hook.py) or HTTP POST (X-Phantom-Token)               │
│        ▼                                                                           │
│  StateServer (HTTP 127.0.0.1:47825)  /state /say /approval /health + SQLite        │
│        │ push_state / push_bubble / approvals                                      │
│        ▼                                                                           │
│  Primary SPA Main Window (ui/app.html, frameless maximized, window_state.json)     │
│   ├─ 8 Tabs: Home | Pet & Skins | Voice & Macros | Link | Notifs | Tools | Diag | Settings
│   ├─ Shared Bridge (ui/shared/bridge.js: safeBridgeCall, retries, onerror log)   │
│   ├─ Resident Floating Pet (PetWindowManager slots 1..3, pet.html, transparent)    │
│   └─ Aux Windows: palette.html (Ctrl+K) | mini_dock | widget_card | toast | chat   │
│        │                                                                           │
│        ▼                                                                           │
│  PetApi Facade (api.py + api_fragments/*.py) ── config_schema.py + config.py       │
│        │                                                                           │
│        ├─ VoiceController (KWS + Silero VAD + SenseVoice ASR + TTS + MacroStore)   │
│        ├─ WsServer (wss:// 0.0.0.0:47826, RSA-2048 TOFU TLS, LinkStore + Audit)  │
│        ├─ MdnsBroadcaster (_phantomshade._tcp. via zeroconf, configurable name)    │
│        └─ Multi-state Tray (pystray: normal/listening/dnd/disconnected + update dot) │
└────────────────────────────────────────────────────────────────────────────────────┘
                               ▲ LAN Wi-Fi (wss://192.168.x.x:47826, Protocol v1 & v2)
                               ▼
┌───────────────────────────────── Android Companion ────────────────────────────────┐
│  MainActivity (Compose Material 3: Bento Home, SearchOverlay, Notes/Todo, Settings)│
│  Room AppDatabase (notes, todos, history, link audit) + SecureStore (Encrypted)    │
│  LinkClient (OkHttp WSS + SHA-256 TOFU pinning, LinkProtocol v1/v2, FallbackConn)  │
│  MdnsDiscovery (NsdManager + MdnsResolveQueue, API 34+ callback & legacy serialize)  │
│  FloatingPetService (TYPE_APPLICATION_OVERLAY, edge-snap, radial/command, keep-alive)│
│  PermissionHubActivity + Shizuku bridge + 5 Home Widgets + UpdateInstaller (APK)   │
│  VoiceWakeManager (sherpa-onnx JNI KWS + VAD + OfflineRecognizer + TtsSpeaker)     │
└────────────────────────────────────────────────────────────────────────────────────┘
```

## 1. Processes and Windows (Windows)

| Component | Kind | Notes |
|---|---|---|
| **SPA Main Window** | pywebview, frameless, custom titlebar, min `880×560` | **Primary launch window in v0.8.0** (`ui/app.html`). Remembers geometry/maximized state in `window_state.json` (first launch maximized). Closing respects `ui.closeBehavior` (`minimize_to_tray` keeps pet & WS alive; `exit_app` quits cleanly). |
| **Floating Pet Slots (1–3)** | pywebview, transparent + topmost, `260×340` | Managed by `PetWindowManager` (`pet_windows.py`), independently toggled via `pet.residentEnabled`. Uses `WS_EX_NOREDIRECTIONBITMAP` + DWM glassing; clears `WS_EX_LAYERED` / `WS_EX_NOACTIVATE` / `WS_EX_TRANSPARENT` unless click-through mode is enabled. |
| **Auxiliary Windows** | pywebview on-demand | Pre-registered in `main.AUX_WINDOW_SPECS`: `palette` (`Ctrl+K`), `mini_dock`, `widget_card`, `toast`, and `floating_chat`. |
| **Splash Screen** | Native Win32 (`splash_window.py`) | Shown before heavy init / WebView2 startup so PyInstaller single-file unpack (`3–6 s`) gives instant feedback. |
| **StateServer** | `http.server` thread (`127.0.0.1:47825`) | Loopback only; `/state`, `/say`, `/approval`, `/health`; gated by `X-Phantom-Token`; persists up to 1000 notifications in SQLite (`history.db`, 90-day prune). |
| **WsServer** | `websockets` asyncio thread (`wss://0.0.0.0:47826`) | Self-signed RSA-2048 TLS with TOFU SHA-256 pinning; pluggable handler registry (`register_handler`); strict/compatible token auth (`4001` close on invalid token); per-device permissions + 500-entry `audit_log.jsonl`. |
| **VoiceController** | Background audio thread | sherpa-onnx KWS + Silero VAD + SenseVoice offline ASR + `sounddevice` 16 kHz input + offline TTS (`winrt`/`pyttsx3`). |
| **System Tray** | `pystray` daemon thread | 4 state icon colors (`normal` purple, `listening` cyan, `disconnected` slate, `dnd` red) + green update dot; dynamically rebuilds localized menu (`tr("tray.*")`) on live language switches. |
| **Single Instance** | Win32 `CreateMutexW` | Prevents duplicate instances; `--updated` relaunch waits ~20 s for lock handoff. |

## 2. Ports and Endpoints

| Port | Protocol | Scope | Purpose |
|---|---|---|---|
| `47825` | HTTP | Loopback (`127.0.0.1`) | Agent state push (`/state`), bubbles (`/say`), approval prompts (`/approval`), liveness (`/health`) |
| `47826` | WebSocket over TLS (`wss://`) | LAN (`0.0.0.0`) | Cross-device link with Android companion; advertised via mDNS `_phantomshade._tcp.` |

## 3. SPA Architecture, Bridge Contract & Schema System (Contracts C1–C8)

- **Configuration Schema (`config_schema.py` + `config.py`)**: Single source of truth for all typed settings, ranges, enums, and legacy aliases (`petScale` → `appearance.scale`, `dnd.schedule*` → `dndSchedule.*`, `ws.port` ↔ `link.port`). `load_config()` deep-merges, auto-migrates v0.5.0–v0.7.0 configs, and saves atomically (`tempfile` + `os.replace` under `RLock`).
- **JS Bridge Safety (`ui/shared/bridge.js`)**: `safeBridgeCall` / `safeBridgeJson` guard against WebView2 cold-init races via 100 ms polling (10 s timeout) + `pywebviewready` listener, 8 s call timeout, up to 3 retries, skeleton placeholders, error retry cards, and global `window.onerror` / `unhandledrejection` logging into `PhantomShade.log` via `api.log_front_error`.
- **Modular Facade (`api.py` + `api_fragments/`)**: `PetApi` dynamically loads isolated `api_fragments/*.py` via `register_method()` so feature shells avoid merge conflicts.
- **SPA Router & Theme Engine (`ui/app.js`)**: Hash routing (`#/home`, `#/pet-skins`, `#/voice-macros`, `#/link`, `#/notifications`, `#/tools-hooks`, `#/diagnostics`, `#/settings`), WCAG 2.1 contrast token solver (288 combinations verified `>= 4.5:1` / AAA `>= 7.0:1`), and zero-reload `i18n.changed` broadcast across all live windows.

## 4. Offline Voice Closed Loop & Macros

- **Pipeline**: KWS wake word (`models/keywords.txt`, no retraining) → Silero VAD speech segmentation → SenseVoice int8 offline ASR → `AliasNormalizer` → `CommandHandler` (bilingual regex intents + custom macros) → optional offline TTS reply.
- **Model Downloads**: `model_downloader.py` supports HTTP Range resume (`.part`), SHA-256 verification, manifest re-checks, and silent failure/cancellation.
- **Macro Studio**: Custom triggers synced across Desktop ↔ Android via `macros.sync` (v1) / `macro.list` (v2).

## 5. Cross-Device Link & Protocol v2 (`shared-protocol/`)

- **Security**: Self-signed RSA-2048 cert under `%LOCALAPPDATA%/PhantomShade/tls/`, per-device pairing tokens in `link_store.json` (strictly isolated from `config.json`'s HTTP hook token), QR v1 pairing, Windows Firewall helper (`netsh advfirewall`), and 4 per-device permission toggles (`allowUrlOpen`, `allowClipboardSync`, `allowVoiceCommand`, `allowApproval`).
- **Protocol v2 (`shared-protocol/schema/message-v2.json`, `PROTOCOL.md` §2.9–§2.10)**: Extends the 20 v1 message types with 6 backwards-compatible sync payloads (`notes.sync`, `todo.sync`, `macro.list`, `skin.thumb.sync`, `approval.push`, `clipboard.history`). Unknown future `type` identifiers are ignored cleanly without dropping connections.

## 6. Storage, Privacy & Diagnostics

- **Windows**: `%LOCALAPPDATA%/PhantomShade/` (`config.json`, `window_state.json`, `link_store.json`, `history.db`, `audit_log.jsonl`, `PhantomShade.log`, `skins/`, `backgrounds/`, `exports/`).
- **Android**: Room database (`AppDatabase`) + `EncryptedSharedPreferences` (`SecureStore`) + `allowBackup=false`.
- **Redacted Diagnostics (`docs/DIAGNOSTICS_SPEC.md`, `desktop-win/tests/redact_rules.py`)**: One-click compact summary copy & ZIP export scrub tokens, API keys (`sk-*`, `AIza*`, `ghp_*`, `Bearer`), and non-loopback LAN IPv4 last octets (`192.168.x.***`). Zero telemetry, zero cloud sync.

## 7. Update & Release System (PhantomCheck Policy)

- **Channels**: `stable` queries `releases/latest`; `beta` picks highest semver including prereleases. Token-less anonymous GitHub Releases checks fail silently offline / on HTTP 403/429.
- **Windows In-App Update + Inno Setup**: Downloads Portable/Setup exe, verifies `.sha256`, swaps atomically with `--updated` mutex handoff & rollback. `PhantomShade.iss` builds a bilingual EN/zh-TW per-user installer (`PrivilegesRequired=lowest`) with graceful `WM_CLOSE` shutdown before upgrade and optional user-data retention prompt on uninstall.
- **Android In-App Update**: Downloads APK via `DownloadManager`, installs via `FileProvider` + `ACTION_VIEW` with `versionCode` monotonic upgrade.
- **Prerelease-First Two-Stage Release**: Push `prerelease/vX.Y.Z` → CI builds & publishes GitHub Pre-release → verify on Windows + Poco F7 (`docs/RELEASE_CHECKLIST_v0.8.0.md`) → push `release/vX.Y.Z` to promote the same tag.

## 8. CI/CD Workflows (`.github/workflows/`)

| Workflow | Jobs | Details |
|---|---|---|
| `build.yml` | `quality-gates`, `build-windows`, `build-android` | `quality-gates` (Ubuntu) runs `check_versions.py`, `check_i18n_parity.py --report-unused`, `py_compile_all.py`, protocol v1/v2 & i18n tests; `build-windows` (pip cached) runs all `desktop-win/tests/test_*.py` + PyInstaller exe; `build-android` (Gradle cached) runs `:app:testDebugUnitTest`, `assembleDebug`, `assembleRelease`. |
| `release.yml` | `resolve-release`, `build-windows`, `build-android`, `publish-release` | Supports `prerelease/*`, `release/*`, `v*` tags, and `vars.RELEASE_DEFAULT_PRERELEASE`; builds Portable exe + Inno Setup installer + Debug/Release APKs + per-asset `.sha256` + `SHA256SUMS.txt`. |
| `security.yml` | `gitleaks`, `python-audit`, `gradle-audit` | Weekly + PR/push secret scan, `pip-audit` (pip cached), and Gradle dependency submission. |

## 9. WebView2 Background Throttling & Performance Budget (#78)

Full specification in [`docs/WEBVIEW_THROTTLE_SPEC.md`](docs/WEBVIEW_THROTTLE_SPEC.md):

- **Budgets**: Idle mean CPU **< 1.0%** (`PhantomShade.exe` + WebView2 child renderers), resident RAM **< 250 MB**, cold start **< 8 s**.
- **Visibility-Aware Throttling**:
  - `ui/app.js` uses zero `setInterval` loops (event-driven refresh only).
  - Active tab timers (`pages/*.js`) are scoped strictly to `mount()` and cleaned up in `unmount()`; background polling checks `document.hidden` / `visibilitychange`.
  - When `ui.animMode = "power_saver"`, hidden/minimized to tray, or pet enters `sleeping`, CSS animations & sprite-sheet loops downscale / pause.
- **Sampling Command**:
  ```bash
  python scripts/measure_idle_cpu.py --name PhantomShade --include-children --duration 30 --budget-cpu 1.0 --budget-ram-mb 250
  ```

