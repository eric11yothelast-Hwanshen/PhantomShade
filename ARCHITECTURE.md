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
| Pet window | pywebview, transparent + frameless + topmost, 260×340 | WebView2; `focus=True` so the command input can receive keyboard focus (v0.1.0 lesson: `focus=False` implies `WS_EX_NOACTIVATE`). v0.5.0: after `shown` the real CSS viewport is measured and the window is grown by the same ratio, so the layout box is 260×340 at any display scaling. |
| Console window | pywebview, normal, resizable, maximized, min 760×540 | v0.3.0; shares the same `PetApi` js_api instance; closing it only closes the console. Opens automatically on the first launch only (`console.showOnStart`, `console.introShown`). |
| StateServer | `http.server` thread, 127.0.0.1:47825 | loopback only; `/state` `/say` `/approval` `/health`; optional `X-Phantom-Token`; `evaluate_js` pushes are serialised with a lock. |
| WsServer | `websockets` on an asyncio background thread, 0.0.0.0:47826 | cross-device link; `broadcast()` is thread-safe from any thread |
| VoiceController | background thread | sherpa-onnx KeywordSpotter + sounddevice InputStream at 16 kHz |
| Tray | pystray daemon thread | optional; auto-degrades, hide disabled without it |
| Single instance | named mutex (`CreateMutexW`) | second launch exits immediately; a `--updated` relaunch retries for ~20 s |

Transparency uses `WS_EX_NOREDIRECTIONBITMAP` + DWM glassing. `apply_pet_transparency` actively clears `WS_EX_LAYERED`, `WS_EX_NOACTIVATE` and `WS_EX_TRANSPARENT` (idempotent) - these three bits are the historical causes of click-through and un-typable windows.

## 2. Ports and endpoints

| Port | Protocol | Scope | Purpose |
|---|---|---|---|
| 47825 | HTTP | loopback only | agent state push (`/state`), speech bubbles (`/say`), approval requests (`/approval`), liveness (`/health`) |
| 47826 | WebSocket | LAN (0.0.0.0) | cross-device link with the Android app; advertised via mDNS `_phantomshade._tcp.` |

## 3. Message flow

- **Agent → pet**: hook script or agent POSTs to `/state`; StateServer pushes to the pet window via `evaluate_js` (`window.Phantom.onState`) and forwards to connected phones (`state.sync`).
- **User → pet**: single-click opens the quick menu, double-click opens the command input; both call `PetApi` methods. Commands run through `CommandHandler` (regex intents; ASR is a later milestone). v0.5.0 adds window intents ("open console" / "hide pet" / "show pet") and "my ip" (pairing address).
- **Voice**: wake-word hit (`keywords.txt`, no retraining) → `notify_listening()` → 15 s listening window → `handle()` → processing → idle.
- **Cross-device**: phone connects over WS, sends `hello`, receives `hello.ack`, then `device.status` is auto-reported. Desktop broadcasts `state.sync` / `bubble.notify`; phone sends `voice.command`; both directions support find-my-phone, notes, URLs and clipboard (see `shared-protocol/PROTOCOL.md`). DND suppresses `bubble.notify` to the phone as well (critical update notices bypass).
- **Approvals**: high-risk agent commands POST `/approval`; the pet shows Allow/Deny buttons; the phone can also answer (`approval.response`); the blocked hook gets the decision on stdout. The approval bubble is pinned in the UI (v0.5.0): agent state pushes are deferred instead of replacing the buttons, and the prompt auto-expires after 45 s.

## 4. Offline voice wake

- Engine: sherpa-onnx open-vocabulary Keyword Spotting (zipformer transducer, int8).
- Models: downloaded at runtime (`model_downloader.py`) - resumable (`.part` + HTTP Range), sha256-verified tarball, extraction-checked, manifest-based integrity re-verification.
- Custom wake words: `models/keywords.txt`, pinyin initials/finals + `@phrase`, no retraining.
- Android: same engine via JNI (`onnx/KeywordSpotter.kt`), models in `assets/`, enabled once the official AAR/jniLibs are integrated.

## 5. Configuration and persistence

- `%LOCALAPPDATA%/PhantomShade/config.json` (fallback `~/.phantomshade`): position, pet scale, voice settings, WS/mDNS, update channel + auto-check + auto-download, DND, bubble TTL, autostart, tray, clipboard sync, console auto-open, one-time hint flags, token.
- Deep-merged over `DEFAULTS` so new keys appear for existing users automatically.
- **Atomic, thread-safe writes (v0.5.0)**: `save_config` writes a temp file in the same directory and `os.replace()`s it under an `RLock`. The JS bridge, HTTP server, WS thread, tray and updater all persist the same dict; the previous `write_text()` could be interleaved and truncate the JSON, which silently reset position/token/settings on the next launch.
- Autostart: HKCU Run key `PhantomShade` (no admin rights).
- Android: SharedPreferences `phantomshade` (onboarded, darkTheme, autostartEnabled, clipboardSync, updateChannel, host/port, autoConnect, petScale, petX/petY); `allowBackup=false` + `dataExtractionRules` keep local data out of cloud backups.
- **Diagnostics (v0.5.0)**: `PetApi.get_diagnostics()` renders a local-only support bundle (version, frozen flag, runtime, config + log paths, ports, LAN IP, DND, tray, autostart, update phase, history count) and `copy_diagnostics()` puts it on the clipboard. No telemetry, no upload.

## 6. Update and release system (PhantomCheck policy)

- Channels: **stable** → `releases/latest` (official only); **beta** → highest semver including prereleases. Anonymous, silent on 403/429/offline.
- Desktop auto-checks on start (toggleable); About panel and Console show scrollable release notes (`body` of the release).
- **In-app self-update (v0.4.0, hardened in v0.5.0)**:
  - Desktop: `updater.check_update` also returns the release's `exeUrl` / `sha256Url` / `assetSize`. `self_update.py` streams the exe to `%LOCALAPPDATA%/PhantomShade/update/`, verifies it against the published `.sha256`, and on confirmation swaps it in (running exe → `PhantomShade.old.exe`, staged file moved into place, new exe launched with `--updated`, old process exits; leftovers cleaned on next start). With `update.autoDownload` the download starts automatically after the startup check; the install itself always asks via an approval bubble.
  - **v0.5.0 relaunch handshake**: the old process releases the single-instance mutex before spawning, and the new process retries acquiring it for ~20 s when it is started with `--updated`. Without this the fresh build saw the mutex still held and exited instantly, which looked like "the app disappeared after updating".
  - **v0.5.0 rollback**: if the staged file cannot be moved into place after the running exe was renamed, the original is renamed back. The swap also refuses to run in a source checkout (which would rename `main.py`) and refuses empty staged files.
  - Android: `UpdateChecker` returns the APK asset URL (a non-debug APK always wins over `app-debug.apk`); `update/UpdateInstaller.kt` downloads it with the system DownloadManager (destination = app-specific external files dir, cancellable, status-polled) and launches the installer through FileProvider + `ACTION_VIEW` (needs the one-time "Install unknown apps" allowance). Same `applicationId` + increasing `versionCode` → the install overwrites the existing app in place.
- **prerelease-first**: push `prerelease/v*` → CI tags and publishes a Pre-release; after field testing, promote by unchecking Pre-release (or push `release/v*` to patch it). Tag stays; stable users see it immediately.

## 7. CI/CD (`.github/workflows/build.yml`)

| Job | Runner | Output |
|---|---|---|
| build-windows | windows-latest, Python 3.12 | runs `tests/test_logic.py` (116 pure-logic checks, including the five-place version sync) → PyInstaller single-file `PhantomShade.exe` |
| build-android | ubuntu-latest, JDK 17, Gradle | `app-debug.apk`, `app-release.apk` (debug-signed for easy install) |
| release | on `v*` tag, `release/<tag>` or `prerelease/<tag>` | GitHub Release with exe/apk + `.sha256` per asset; body extracted from the matching `CHANGELOG.md` section; prerelease flag per branch type |

## 8. Security notes

- The HTTP state server binds loopback only; an optional token (`X-Phantom-Token`) gates `/state`, `/say`, `/approval`.
- The WS server binds the LAN and is intended for home Wi-Fi; the v1 protocol token is logged but not yet enforced (see PROTOCOL.md roadmap).
- Android allows cleartext traffic only to support LAN `ws://` (the desktop has no TLS); do not expose port 47826 to the internet.
- Release assets ship with `.sha256` files for integrity verification.
