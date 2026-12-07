# PhantomShade

> Cross-platform AI-agent-aware desktop pet × offline voice-wake command hub (Windows desktop + Android phone/tablet)

PhantomShade is a "phantom spirit" that lives on your desktop and phone:

- **Windows desktop app**: a frameless, transparent floating pet built with Python + pywebview (WebView2) + Win32 APIs. A built-in local HTTP server (`127.0.0.1:47825`) receives work states pushed by AI coding agents (OpenCode / MCP / hook scripts: `idle / thinking / coding / building / error / done`), shows them live as bubbles, and supports bubble approval buttons for high-risk commands.
- **Zero-friction operation model**: **single-click** the pet to open a quick menu (Settings / About & Updates / History / DND / Console / Hide / Help / Quit), **double-click** for the command input. Every setting has a GUI toggle (update channel, DND, bubble duration, pet size, clipboard sync, autostart, console-on-start) - nothing to memorize, no config files to edit. A system tray menu, notification history (20 entries), and a single-instance guard are included. The layout adapts to 125 %/150 % display scaling and to multi-monitor setups.
- **Full-screen control console (v0.3.0)**: a normal, resizable, maximized window with every setting, the notification history, a command box with suggestions, update checks with release notes, and a prominent **Quit** button - so the app can always be controlled and exited, even without the tray. It opens automatically on the first launch only, then stays out of the way.
- **Offline voice wake**: sherpa-onnx open-vocabulary Keyword Spotting; `keywords.txt` supports custom wake words with no retraining. After a wake-word hit the pet cycles "idle → listening → processing"; commands can come from voice, the double-click input, or the Android app over the cross-device link.
- **Android app**: a global floating pet (free dragging, edge-snap dimming, double-tap command input) built with Kotlin + Jetpack Compose, plus mDNS auto-discovery and a WebSocket link back to the Windows desktop.
- **Shared protocol**: `shared-protocol/` defines the JSON WebSocket messages (state sync, bubble forwarding, cross-device voice commands, cross-screen pet state).

## Project structure

```
PhantomShade/
├── desktop-win/            # Windows desktop app (Python + pywebview + Win32)
│   ├── main.py             # entry point
│   ├── phantomshade/       # core package
│   │   ├── state_server.py       # HTTP state server 127.0.0.1:47825
│   │   ├── ws_server.py          # WebSocket cross-device server 0.0.0.0:47826
│   │   ├── mdns.py               # mDNS advertisement _phantomshade._tcp.
│   │   ├── voice_wake.py         # sherpa-onnx KWS microphone wake
│   │   ├── model_downloader.py   # model download (resumable + sha256 integrity)
│   │   ├── commands.py           # command pipeline (idle→listening→processing)
│   │   ├── api.py / config.py / win32_utils.py
│   ├── scripts/download_models.py  # model download CLI
│   ├── ui/                 # native HTML/CSS/JS frontends (pet + console, no framework)
│   ├── hooks/              # Agent hook bridge (stdin JSON → POST /state)
│   ├── build.spec          # PyInstaller build spec
│   └── requirements.txt
├── android-app/            # Android app (Kotlin + Jetpack Compose)
│   └── app/src/main/java/com/hwanshen/phantomshade/
│       ├── MainActivity.kt          # Compose console
│       ├── overlay/FloatingPetService.kt  # global floating pet (drag/edge-snap/double-tap)
│       ├── onnx/                    # sherpa-onnx KWS / VAD JNI interfaces
│       ├── voice/VoiceWakeManager.kt# offline voice wake manager
│       └── link/                    # WebSocket client + mDNS discovery
├── shared-protocol/        # shared JSON WebSocket protocol (both platforms)
│   ├── PROTOCOL.md
│   ├── schema/message-v1.json
│   └── types/              # Python / Kotlin type references
└── .github/workflows/
    └── build.yml           # CI/CD: cloud-built Windows .exe + Android .apk
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system design (processes, ports, message flow, CI/CD).

## Quick start

### Windows desktop app

```powershell
cd desktop-win
pip install -r requirements.txt
python main.py
```

On first launch, if the wake model is missing, the pet asks via a bubble whether to download it automatically (the zh-en bilingual model is ~38 MB). You can also download manually:

```powershell
python scripts/download_models.py              # default zh-en (Chinese & English, recommended)
python scripts/download_models.py --model zh   # Chinese only
python scripts/download_models.py --model en   # English only
python scripts/download_models.py --list      # show install status
```

Models live in `desktop-win/models/` (git-ignored; the packaged exe uses `models/` next to the exe). Downloads are resumable with sha256 integrity checks.

**Custom wake words** (no retraining): edit `models/keywords.txt`, one phrase per line, pinyin initials/finals separated by spaces:

```
x iǎo yǐng @小影
āi jìng lín @幻影精灵
```

**Voice wake pipeline**: wake-word hit → pet switches to "listening" (commands accepted for 15 s) → "processing" → back to idle. The skeleton stage supports regex intents (notepad / calculator / browser, good-night sleep, model download); offline ASR-to-text is a later milestone.

Build a single-file `.exe` (or let GitHub Actions do it):

```powershell
pip install pyinstaller
pyinstaller build.spec
```

Large model files are not bundled into the exe; on first start the exe offers the same one-tap model download.

### Agent state integration (OpenCode / MCP / hooks)

Any agent that can run a command or send an HTTP request can push state:

```bash
curl -X POST http://127.0.0.1:47825/state -H "Content-Type: application/json" \
  -d '{"state":"coding","message":"Editing pet_window.py","title":"PhantomShade skeleton"}'
```

Hook script usage (stdin JSON → automatic state mapping) is in [`desktop-win/hooks/README.md`](desktop-win/hooks/README.md).

### Cross-device link (Windows ↔ Android)

- The Windows app starts a **WebSocket server** (`0.0.0.0:47826`, message format in `shared-protocol/PROTOCOL.md`) and advertises it via **mDNS** (`_phantomshade._tcp.`).
- On the Android console, tap **Scan** to discover the desktop over mDNS and connect automatically, or enter the IP + port `47826` manually.
- Once connected: desktop agent states and bubbles sync to the phone in real time, and the phone's command input forwards commands to the desktop.
- **Cross-device feature pack** (same as PhantomCheck v5.0.0; clipboard sync off by default, everything else on):
  - **Find my phone**: say "find my phone" to the pet → the phone rings + vibrates + notifies (auto-stops after 30 s).
  - **Quick note**: "note ..." → the text is pushed to the phone as a notification.
  - **Open URL**: "open url ..." → the phone's browser opens it.
  - **Clipboard sync**: "copy to phone ..." → written to the phone clipboard (must be enabled in Settings or on the phone).
  - **Device status**: the phone reports battery level and charging state on connect (shown as a pet bubble).
- **If the connection fails, check**:
  1. the desktop app is running and you clicked "Allow access" on the Windows firewall prompt (a bubble reminds you on first start);
  2. the phone and the PC are on the same Wi-Fi / LAN;
  3. the IP is the PC's LAN IP (check `ipconfig` for the IPv4 address), port `47826`.
- The Android app allows cleartext traffic (`usesCleartextTraffic`) for LAN `ws://` links; intended for LAN use only, do not expose the port to the internet.
- **Do not want to look up your IP?** Say or type **"my ip"** (or 我的 IP / 配對). The pet replies with the LAN address and port, and the console's Cross-device card has a one-tap **Copy** of `192.168.x.x:47826`.
- **Something is broken?** Console → About → **Copy diagnostics** copies a local-only bundle (version, ports, paths, update state, LAN IP) that you can paste into a bug report. Nothing is uploaded anywhere.

### Updates and release policy

Follows the PhantomCheck update policy:

- Both apps have a built-in **Check for Updates**: the stable channel only looks at official releases (`releases/latest`); the beta channel includes prereleases and picks the highest semver. No token; offline or rate-limited checks fail silently.
- **In-app self-update (v0.4.0, hardened in v0.5.0)**: checking for an update no longer means opening a browser.
  - **Windows**: the About panel and the Console have a "Download & Install" button. The new build is downloaded in the background (progress bar, cancellable), verified against the published `.sha256`, and then swapped in: "Restart to Update" relaunches the app on the new version. With `update.autoDownload` (default on) the download starts by itself after the startup check. The relaunch waits for the old process to release the single-instance lock and rolls the swap back if the file cannot be replaced, so an update can no longer leave you with no app.
  - **Android**: the About card downloads the release APK through the system DownloadManager (progress bar, **Cancellable**) and opens the installer automatically. The new APK **overwrites** the installed app in place (same applicationId, increasing versionCode), so settings survive. Android 8+ requires the one-time "Install unknown apps" allowance for this app.
  - **Release notes on both platforms**: the About panel (Windows) and the About card (Android) show the new version's notes, scrollable.
- The Windows app auto-checks in the background on every start (toggleable in Settings) and notifies once via bubble only when a newer version exists. **Single-click the pet → About** shows the version, channel, the release notes of the new version (scrollable), plus one-tap "Check for Updates", "Download & Install" and "Open downloads page". The channel (stable/beta) is switchable in Settings.
- **prerelease-first releases**: a new version first goes out on a `prerelease/v*` branch as a pre-release (Release marked Pre-release); after real-device testing, uncheck Pre-release on the Release page to promote it (the tag is unchanged, and stable-channel users see it immediately).

### Android app

```bash
cd android-app
gradle assembleDebug      # Debug APK
gradle assembleRelease    # Release APK (signed with the debug key for easy testing)
```

After installing: a 3-step onboarding guide on first launch (skippable) → grant the "Display over other apps" permission → start the floating pet → drag it, edge-snap dimming, double-tap for the command input. Also: dark/light theme toggle (top-right), settings card with "Autostart floating pet on boot" and "Receive desktop clipboard" switches, one-tap "Report battery". Local data never enters cloud backups (`allowBackup=false`).

## CI/CD

`.github/workflows/build.yml`:

- **build-windows**: `windows-latest` + Python 3.12 + PyInstaller → single-file `PhantomShade.exe` (runs the pure-logic test suite `desktop-win/tests/test_logic.py` - 116 checks including the five-place version sync - before building)
- **build-android**: `ubuntu-latest` + JDK 17 + Gradle → `app-debug.apk` / `app-release.apk`
- Pushing a `v*` tag, a `release/<tag>` branch (official) or a `prerelease/<tag>` branch (pre-release) automatically creates a GitHub Release with both builds; every asset ships with a `.sha256` integrity file, and the Release notes are taken from the matching `CHANGELOG.md` section.

## Technical references

This project's skeleton draws on the implementation experience of these open-source projects:

- [Wlaeg/antigravity-pet](https://github.com/Wlaeg/antigravity-pet) - lifecycle hook event bridging (stdin JSON → local HTTP loopback `/state`, `/approval`, `/health`), state bubbles, approval decisions written back to stdout
- [laijliang/desktop-pet-agent](https://github.com/laijliang/desktop-pet-agent) - pywebview window transparency (`WS_EX_NOREDIRECTIONBITMAP` + `DwmExtendFrameIntoClientArea`), Win32 dragging, PyInstaller + GitHub Actions packaging
- [princekin-f/EasyFloat](https://github.com/princekin-f/EasyFloat) - Android `TYPE_APPLICATION_OVERLAY` floating windows, drag gesture detection (`dx²+dy²<81`), edge-snap animation
- [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) - open-vocabulary Keyword Spotting (`keywords.txt` custom wake words without retraining), Silero VAD, standard call patterns for Windows Python and Android Kotlin

## License

MIT © 2026 eric11yothelast-Hwanshen
