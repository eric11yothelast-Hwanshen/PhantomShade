# PhantomShade

> Cross-platform AI-agent-aware desktop companion × offline voice-wake hub (Windows Desktop + Android Phone/Tablet)
>
> 繁體中文說明書：[README.zh-TW.md](README.zh-TW.md)

PhantomShade is a local-first "phantom spirit" connecting your Windows desktop and Android companion:

- **Full-Screen SPA Control Hub (v0.8.0)**: Launches directly into a frameless, customizable desktop SPA window (`ui/app.html`) with an 8-tab collapsible sidebar (`Home`, `Pet & Skins`, `Voice & Macros`, `Link & Devices`, `Notifications & Audit`, `Tools & Hooks`, `Diagnostics`, `Settings`), Bento Grid live overview, SQLite notification center, and a `Ctrl+K` Command Palette.
- **Independent Resident Floating Pet**: Toggle the transparent, topmost desktop pet anytime via the titlebar chip or tray (`pet.residentEnabled`). Supports up to **3 simultaneous pet slots**, radial quick menu, click-through modifier unlock, taskbar patrol, window sitting, Pomodoro timer, and multi-monitor hot-unplug protection (`DisplayGuard`).
- **6-Category Visual & Behavior Settings Center**: 4 background gradient presets (`Midnight`, `Aurora`, `Obsidian`, `Deep Ocean`) + managed custom wallpaper, frosted-glass opacity/scrim/blur sliders, 6 accent swatches + custom HEX, Dark/Light/System + WCAG AAA High Contrast, 3 spacing densities, font & bubble scaling (`50%–250%` pet scale), motion & 5 SPA page transitions, window close behavior (`Minimize to Tray` vs `Quit`), and global hotkey customization.
- **Live Bilingual UI (`繁中 / EN`)**: Auto-detects Windows UI language on first launch (`zh-TW` default) and hot-switches across the SPA window, floating pet, Command Palette, and system tray menu without restarting.
- **Character Pack Ecosystem**: Import `.zip` or folder skin packs (`docs/SKIN_PACK_GUIDE.md`) with 11 states, PNG/WebP/GIF/APNG/Sprite Sheet frames, sound packs, Live2D placeholders, plus v0.8.0 `persona.quotes`, `voice.ttsProfile`, and `reactions` mappings.
- **Offline Voice Closed Loop & Macros**: sherpa-onnx Keyword Spotting (`keywords.txt` custom wake words) + Silero VAD + SenseVoice offline ASR + offline TTS voice feedback + custom Voice & Shortcut Macros synced with Android.
- **AI BYOK Companion & Cross-Device Productivity (Protocol v2)**: Built-in local Ollama / OpenAI / Anthropic / Gemini BYOK chat (with floating chat window), plus bidirectional **Notes**, **Todos**, and **OTP-guarded Clipboard History** sync over TLS WebSocket (`wss://`).
- **Android Companion App**: Kotlin + Jetpack Compose Bento Home, Search Overlay, Notes/Todo Room sync, 5 home widgets, Shizuku / PermissionHub onboarding, keep-alive heartbeat, and global `TYPE_APPLICATION_OVERLAY` floating pet with mDNS + QR pairing.

---

## 1. Project Structure

```text
PhantomShade/
├── desktop-win/                  # Windows Desktop (Python 3.12 + pywebview WebView2 + Win32)
│   ├── main.py                   # Entry point (SPA window, Resident Pet slots, Aux windows, Tray)
│   ├── phantomshade/             # Core modules (api + api_fragments/, config_schema, ws_server, tls_cert,
│   │                             #   link_store, audit_log, skin_engine, voice_wake, asr_engine, tts_engine,
│   │                             #   macro_engine, i18n, display_guard, hotkey_manager, updater, hooks_wizard)
│   ├── ui/                       # Frameless SPA (app.* / shared/bridge.js / pages/*.js / locales/*.json /
│   │                             #   pet.* / palette.* / mini_dock.html / titlebar.css)
│   ├── packaging/                # Bilingual EN/zh-TW Inno Setup installer (PhantomShade.iss + Languages/)
│   ├── hooks/                    # AI coding agent hook script (phantom_hook.py)
│   ├── build.spec                # PyInstaller single-file build spec
│   └── tests/                    # Pure-logic automated test suites (zero side effects)
├── android-app/                  # Android Companion (Kotlin + Jetpack Compose + Room + Shizuku + Widgets)
├── shared-protocol/              # Cross-device JSON protocol (PROTOCOL.md, message-v1.json, message-v2.json, types/)
├── docs/                         # SKIN_PACK_GUIDE.md, E2E_TEST_PLAN.md, WEBVIEW_THROTTLE_SPEC.md, DIAGNOSTICS_SPEC.md, RELEASE_CHECKLIST_v0.8.0.md
├── scripts/                      # check_versions.py, check_i18n_parity.py, py_compile_all.py, measure_idle_cpu.py, smoke_android.sh
└── .github/workflows/            # CI/CD pipelines (build.yml, release.yml, security.yml)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for process architecture, ports, and protocol flows.

---

## 2. Quick Start

### 2.1 Windows Desktop

**Option A — Official Installer / Portable Build (Recommended)**
Download from GitHub Releases:
- `PhantomShade-Setup-vX.Y.Z.exe`: Bilingual EN/zh-TW Windows installer (`PrivilegesRequired=lowest`, graceful running-app close on upgrade, optional desktop & autostart tasks, data-preserving uninstall prompt).
- `PhantomShade-Portable-vX.Y.Z.exe`: Single-file portable executable.

**Option B — Run from Source**
```powershell
cd desktop-win
pip install -r requirements.txt
python main.py
```

### 2.2 Voice Wake & ASR Setup

On first launch, if the offline voice model is missing, PhantomShade prompts to download the `zh-en` bilingual wake model (~38 MB). Or use the CLI:

```powershell
python desktop-win/scripts/download_models.py              # zh-en bilingual (recommended)
python desktop-win/scripts/download_models.py --model zh   # Chinese only
python desktop-win/scripts/download_models.py --model en   # English only
python desktop-win/scripts/download_models.py --list       # Inspect installed models & SHA-256
```

Custom wake words (`models/keywords.txt`, no retraining required):
```text
x iǎo yǐng @小影
āi jìng lín @幻影精灵
```

### 2.3 AI Agent Hooks Setup

1. Open SPA → **Tools & Hooks** (`Ctrl+6`).
2. Click **Detect Agents** (auto-scans OpenCode, Claude Code, Antigravity, Codex, Gemini CLI configs).
3. Click **Preview** to inspect the JSON hook patch, then **Confirm & Write** (automatically creates a `.bak` backup).
4. Click **Send Simulated Coding/Error** to test loopback HTTP `127.0.0.1:47825/state`.

Manual HTTP test (with `X-Phantom-Token` from `config.json`):
```bash
curl -X POST http://127.0.0.1:47825/state \
  -H "Content-Type: application/json" \
  -H "X-Phantom-Token: <your-token>" \
  -d '{"state":"coding","message":"Editing app.js","title":"PhantomShade"}'
```

### 2.4 Android Companion Build

```bash
cd android-app
./gradlew :app:testDebugUnitTest assembleDebug assembleRelease
```

Highlights: 3-step onboarding & PermissionHub (Overlay, Notifications, Battery Optimization, Shizuku), Bento Home, Search Overlay, Room-backed Notes & Todos, 5 home-screen widgets, Keep-Alive Heartbeat, Encrypted pairing store (`allowBackup=false`), and `TYPE_APPLICATION_OVERLAY` edge-snap floating pet.

---

## 3. Keyboard Shortcuts (Desktop)

| Shortcut | Scope | Action |
|---|---|---|
| `Ctrl+K` (customizable) | Global | Open Command Palette |
| `Ctrl+B` | SPA Window | Collapse / expand left sidebar (`64px` rail ↔ `120–320px`) |
| `Ctrl+1` … `Ctrl+8` | SPA Window | Switch directly between the 8 SPA tabs |
| `Ctrl+,` | SPA Window | Jump to Settings Center |
| `Ctrl+R` | SPA Window | Refresh current workspace state |

---

## 4. Cross-Device Pairing & Firewall Troubleshooting

1. Ensure Windows and Android are on the same Wi-Fi/LAN (`wss://0.0.0.0:47826`, mDNS `_phantomshade._tcp.`).
2. Open **Link & Devices** (`Ctrl+4`) in the SPA window and scan the **QR Code** from Android, or copy `IP:47826` + pairing token manually.
3. **Strict TLS & Permissions**: First connection pins the desktop SHA-256 certificate (TOFU). Manage per-device permissions (`allowUrlOpen`, `allowClipboardSync`, `allowVoiceCommand`, `allowApproval`) and view the 500-entry audit log directly on the Link page.
4. **If discovery fails on campus/corporate Wi-Fi**:
   - **Windows Firewall**: Allow `PhantomShade.exe` / TCP `47826` + UDP `5353` via the one-click Firewall helper on the Link page.
   - **Multicast Blocked**: Campus routers often drop mDNS UDP `5353`; enter `LAN_IP:47826` manually (`FallbackConnector` automatically probes recent paired hosts).
   - **AP Client Isolation**: Switch to a mobile hotspot or standard home router if direct LAN IP probes also time out.

---

## 5. Updates, Release Channels & Diagnostics

- **Channels**: Switch between `stable` (official releases only) and `beta` (includes prereleases) in Settings or Diagnostics. Checks are anonymous (no token) and fail silently when offline or rate-limited.
- **Prerelease-First Release Policy**: New versions ship first on `prerelease/vX.Y.Z` for real-device Windows + Android (Poco F7) smoke validation (`docs/RELEASE_CHECKLIST_v0.8.0.md`) before promotion via `release/vX.Y.Z`.
- **Standardized Local Diagnostics (`docs/DIAGNOSTICS_SPEC.md`)**: One-click **Copy Diagnostics Text** or **Export Redacted ZIP** exports version, OS, WebView2 runtime, ports, model SHA-256, and recent 5 error logs with tokens, API keys, and LAN IPv4 tails automatically masked. Never uploads anywhere.

---

## 6. CI/CD & Quality Governance

- **`.github/workflows/build.yml`**: `quality-gates` (`check_versions.py`, `check_i18n_parity.py`, `py_compile_all.py`, protocol v1/v2 & i18n tests) + pip-cached `build-windows` (all `test_*.py` suites + PyInstaller `.exe`) + Gradle-cached `build-android` (unit tests + Debug/Release APKs).
- **`.github/workflows/release.yml`**: Two-stage `prerelease/*` / `release/*` pipeline producing Portable `.exe`, Inno Setup `.exe`, Android APKs, `.sha256` sidecars, and `SHA256SUMS.txt`.
- **`.github/workflows/security.yml`**: Weekly & PR `gitleaks`, `pip-audit`, and Gradle dependency graph scanning.

---

## 7. Technical References & License

- [Wlaeg/antigravity-pet](https://github.com/Wlaeg/antigravity-pet) — Agent hook lifecycle bridging (`/state`, `/approval`, `/health`)
- [laijliang/desktop-pet-agent](https://github.com/laijliang/desktop-pet-agent) — WebView2 transparent window (`WS_EX_NOREDIRECTIONBITMAP` + DWM glassing) & PyInstaller packaging
- [princekin-f/EasyFloat](https://github.com/princekin-f/EasyFloat) — Android `TYPE_APPLICATION_OVERLAY` drag & edge-snap patterns
- [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) — Open-vocabulary KWS, Silero VAD, and offline ASR

MIT © 2026 eric11yothelast-Hwanshen

