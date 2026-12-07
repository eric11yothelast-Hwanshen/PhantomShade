# PhantomShade Architecture

System design of PhantomShade: an AI-agent-aware desktop pet (Windows) with an offline voice-wake hub and an Android companion app, linked over a shared WebSocket protocol.

```
┌─────────────────────────────── Windows desktop ───────────────────────────────┐
│                                                                              │
│  AI Agent (OpenCode / MCP / hook script)                                      │
│        │ stdin JSON (phantom_hook.py) or HTTP POST                            │
│        ▼                                                                     │
│  StateServer (HTTP 127.0.0.1:47825)  /state /say /approval /health            │
│        │ push_state / push_bubble / approvals                                │
│        ▼                                                                     │
│  Pet window (pywebview, transparent frameless topmost, WebView2)             │
│   + Console window (pywebview, normal resizable maximized)   ← v0.3.0        │
│        │ evaluate_js (window.Phantom.*)                                     │
│        ▼                                                                     │
│  PetApi (js_api bridge) ── CommandHandler (idle→listening→processing)        │
│        │                        │ regex intents / ws forwarding              │
│        │                        ▼                                            │
│  VoiceController (sherpa-onnx KWS + sounddevice mic)   WsServer (WS 47826)   │
│                                                        │ broadcast          │
│  MdnsBroadcaster (_phantomshade._tcp. via zeroconf) ────┘                    │
│  Tray icon (pystray) · Single-instance mutex · HKCU Run autostart            │
└──────────────────────────────────────────────────────────────────────────────┘
                          ▲ LAN Wi-Fi (ws://192.168.x.x:47826)
                          ▼
┌─────────────────────────────── Android app ──────────────────────────────────┐
│  MainActivity (Compose console: link, settings, updates, onboarding)          │
│  LinkClient (OkHttp WebSocket, exponential-backoff reconnect)                 │
│  MdnsDiscovery (NsdManager, _phantomshade._tcp.)                              │
│  FloatingPetService (TYPE_APPLICATION_OVERLAY foreground service,             │
│                      drag / edge-snap / double-tap command input)             │
│  VoiceWakeManager + onnx/KeywordSpotter, onnx/Vad (sherpa-onnx JNI)           │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 1. Processes and windows (Windows)

| Component | Kind | Notes |
|---|---|---|
| Pet window | pywebview, transparent + frameless + topmost, 260×340 | WebView2; `focus=True` so the command input can receive keyboard focus (v0.1.0 lesson: `focus=False` implies `WS_EX_NOACTIVATE`) |
| Console window | pywebview, normal, resizable, maximized, min 760×540 | v0.3.0; shares the same `PetApi` js_api instance; closing it only closes the console |
| StateServer | `http.server` thread, 127.0.0.1:47825 | loopback only; `/state` `/say` `/approval` `/health`; optional `X-Phantom-Token` |
| WsServer | `websockets` on an asyncio background thread, 0.0.0.0:47826 | cross-device link; `broadcast()` is thread-safe from any thread |
| VoiceController | background thread | sherpa-onnx KeywordSpotter + sounddevice InputStream at 16 kHz |
| Tray | pystray daemon thread | optional; auto-degrades, hide disabled without it |
| Single instance | named mutex (`CreateMutexW`) | second launch exits immediately |

Transparency uses `WS_EX_NOREDIRECTIONBITMAP` + DWM glassing. `apply_pet_transparency` actively clears `WS_EX_LAYERED`, `WS_EX_NOACTIVATE` and `WS_EX_TRANSPARENT` (idempotent) - these three bits are the historical causes of click-through and un-typable windows.

## 2. Ports and endpoints

| Port | Protocol | Scope | Purpose |
|---|---|---|---|
| 47825 | HTTP | loopback only | agent state push (`/state`), speech bubbles (`/say`), approval requests (`/approval`), liveness (`/health`) |
| 47826 | WebSocket | LAN (0.0.0.0) | cross-device link with the Android app; advertised via mDNS `_phantomshade._tcp.` |

## 3. Message flow

- **Agent → pet**: hook script or agent POSTs to `/state`; StateServer pushes to the pet window via `evaluate_js` (`window.Phantom.onState`) and forwards to connected phones (`state.sync`).
- **User → pet**: single-click opens the quick menu, double-click opens the command input; both call `PetApi` methods. Commands run through `CommandHandler` (regex intents; ASR is a later milestone).
- **Voice**: wake-word hit (`keywords.txt`, no retraining) → `notify_listening()` → 15 s listening window → `handle()` → processing → idle.
- **Cross-device**: phone connects over WS, sends `hello`, receives `hello.ack`, then `device.status` is auto-reported. Desktop broadcasts `state.sync` / `bubble.notify`; phone sends `voice.command`; both directions support find-my-phone, notes, URLs and clipboard (see `shared-protocol/PROTOCOL.md`).
- **Approvals**: high-risk agent commands POST `/approval`; the pet shows Allow/Deny buttons; the phone can also answer (`approval.response`); the blocked hook gets the decision on stdout.

## 4. Offline voice wake

- Engine: sherpa-onnx open-vocabulary Keyword Spotting (zipformer transducer, int8).
- Models: downloaded at runtime (`model_downloader.py`) - resumable (`.part` + HTTP Range), sha256-verified tarball, extraction-checked, manifest-based integrity re-verification.
- Custom wake words: `models/keywords.txt`, pinyin initials/finals + `@phrase`, no retraining.
- Android: same engine via JNI (`onnx/KeywordSpotter.kt`), models in `assets/`, enabled once the official AAR/jniLibs are integrated.

## 5. Configuration and persistence

- `%LOCALAPPDATA%/PhantomShade/config.json` (fallback `~/.phantomshade`): position, pet scale, voice settings, WS/mDNS, update channel + auto-check, DND, bubble TTL, autostart, tray, clipboard sync, console show-on-start, token.
- Deep-merged over `DEFAULTS` so new keys appear for existing users automatically.
- Autostart: HKCU Run key `PhantomShade` (no admin rights).
- Android: SharedPreferences `phantomshade` (onboarded, darkTheme, autostartEnabled, clipboardSync, updateChannel); `allowBackup=false` + `dataExtractionRules` keep local data out of cloud backups.

## 6. Update and release system (PhantomCheck policy)

- Channels: **stable** → `releases/latest` (official only); **beta** → highest semver including prereleases. Anonymous, silent on 403/429/offline.
- Desktop auto-checks on start (toggleable); About panel and Console show scrollable release notes (`body` of the release).
- **In-app self-update (v0.4.0)**:
  - Desktop: `updater.check_update` also returns the release's `exeUrl` / `sha256Url` / `assetSize`. `self_update.py` streams the exe to `%LOCALAPPDATA%/PhantomShade/update/`, verifies it against the published `.sha256`, and on confirmation swaps it in (running exe → `PhantomShade.old.exe`, staged file moved into place, new exe launched, old process exits; leftovers cleaned on next start). With `update.autoDownload` the download starts automatically after the startup check; the install itself always asks via an approval bubble.
  - Android: `UpdateChecker` returns the APK asset URL; `update/UpdateInstaller.kt` downloads it with the system DownloadManager and launches the installer through FileProvider + `ACTION_VIEW` (needs the one-time "Install unknown apps" allowance). Same `applicationId` + increasing `versionCode` → the install overwrites the existing app in place.
- **prerelease-first**: push `prerelease/v*` → CI tags and publishes a Pre-release; after field testing, promote by unchecking Pre-release (or push `release/v*` to patch it). Tag stays; stable users see it immediately.

## 7. CI/CD (`.github/workflows/build.yml`)

| Job | Runner | Output |
|---|---|---|
| build-windows | windows-latest, Python 3.12 | runs `tests/test_logic.py` (59 pure-logic tests) → PyInstaller single-file `PhantomShade.exe` |
| build-android | ubuntu-latest, JDK 17, Gradle | `app-debug.apk`, `app-release.apk` (debug-signed for easy install) |
| release | on `v*` tag, `release/<tag>` or `prerelease/<tag>` | GitHub Release with exe/apk + `.sha256` per asset; body extracted from the matching `CHANGELOG.md` section; prerelease flag per branch type |

## 8. Security notes

- The HTTP state server binds loopback only; an optional token (`X-Phantom-Token`) gates `/state`, `/say`, `/approval`.
- The WS server binds the LAN and is intended for home Wi-Fi; the v1 protocol token is logged but not yet enforced (see PROTOCOL.md roadmap).
- Android allows cleartext traffic only to support LAN `ws://` (the desktop has no TLS); do not expose port 47826 to the internet.
- Release assets ship with `.sha256` files for integrity verification.
