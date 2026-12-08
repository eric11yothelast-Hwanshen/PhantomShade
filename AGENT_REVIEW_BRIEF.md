# AGENT_REVIEW_BRIEF — PhantomShade review hand-off

You (OpenCode / Antigravity / another review agent) are asked to audit and improve this repository. This brief gives you the context, the known weak spots, the review checklist, and the project policies you must respect. The owner's reference products are **PhantomCheck** (update/notification/update-channel system) and **PhantomControl**; when in doubt, copy their proven UX patterns.

## What this project is

PhantomShade is a two-part local-first companion app (v0.8.0 six-shell architecture; see `AGENTS.md` for the six-shell file ownership matrix and shared contracts `C1–C8`):

- **`desktop-win/`** — a frameless maximized WebView2 SPA control hub (`ui/app.html`, 8 tabs + `Ctrl+K` Command Palette) paired with up to 3 transparent topmost floating pet slots (`PetWindowManager`, `ui/pet.html`). An HTTP state server (`127.0.0.1:47825`, SQLite history) receives AI agent hook events; a TLS WebSocket server (`wss://0.0.0.0:47826`, RSA-2048 TOFU pinning + per-device tokens) links to Android; offline KWS + VAD + SenseVoice ASR + TTS handles voice wake; anonymous GitHub Releases self-update + bilingual Inno Setup installer (`PhantomShade.iss`).
- **`android-app/`** — Kotlin/Compose Material 3 companion with Bento Home, Search Overlay, Room Notes/Todos sync, 5 home widgets, PermissionHub + Shizuku bridge, keep-alive service, global floating pet (`TYPE_APPLICATION_OVERLAY`), offline voice wake, and mDNS/QR cross-device link.
- **`shared-protocol/`** — cross-platform v1 & backwards-compatible v2 message schemas (`PROTOCOL.md`, `schema/message-v1.json`, `schema/message-v2.json`, Python/Kotlin types).

Read `ARCHITECTURE.md` and `AGENTS.md` first, then `CHANGELOG.md`.

## How to build / test

- **Quality gates (pure stdlib)**: `python scripts/check_versions.py`, `python scripts/check_i18n_parity.py --report-unused`, `python scripts/py_compile_all.py`.
- **Desktop tests (no Windows, no network, no GUI needed)**: run all `desktop-win/tests/test_*.py` suites (`test_logic.py`, `test_protocol_consistency.py`, `test_protocol_v2_compat.py`, `test_i18n_parity.py`, `test_shell1_*.py`, `test_shell2_skins.py`, `test_shell3_voice_macros.py`, `test_shell4_console.py`, `test_shell6_v080.py`).
- **Android**: `cd android-app && ./gradlew :app:testDebugUnitTest assembleDebug assembleRelease` (JDK 17, minSdk 26, targetSdk 35, Compose BOM 2024.10.00). Local real-device smoke: `scripts/smoke_android.sh` + `docs/E2E_TEST_PLAN.md`.
- **CI (`.github/workflows/build.yml` & `release.yml`)**: runs `quality-gates` (`ubuntu-latest`) + pip-cached `build-windows` (all `test_*.py` + PyInstaller `.exe`) + Gradle-cached `build-android` (unit tests + APKs), and publishes `prerelease/*` / `release/*` assets with `.sha256` sidecars.

## Policies you must respect (do not break these)

1. **prerelease-first releases**: never publish a version directly as stable. Push `prerelease/v<ver>` → CI creates the pre-release Release → verify on Windows + Poco F7 (`docs/RELEASE_CHECKLIST_v0.8.0.md`) → only then push `release/v<ver>` to promote the same tag to official Release.
2. **Bilingual commands & i18n parity**: desktop UI supports live `zh-TW` (factory default) and `en` switching across 8 locale namespaces (`scripts/check_i18n_parity.py` enforces 100% key/placeholder parity and zero raw keys); `commands.py` must keep BOTH historical Chinese and English command phrases (never delete a language pattern, only add).
3. **Update checks are token-less and silent on failure** (offline / 403 / 429 → return None, never crash, never nag).
4. **Tests must not trigger real side effects**: stub `webbrowser.open`, `os.startfile` and network calls, and isolate `LOCALAPPDATA` to temporary directories in all `desktop-win/tests/test_*.py` suites (CI runs on a real Windows machine).
5. **Privacy**: no telemetry, no accounts, no cloud. Local data stays local (`allowBackup=false` on Android; config under `%LOCALAPPDATA%/PhantomShade`; diagnostics scrubbed via `redact_rules.py` / `docs/DIAGNOSTICS_SPEC.md`).
6. **DND semantics**: bubbles are suppressed (scheduled or manual DND) but still recorded to SQLite history; only critical update notices may bypass DND.
7. **Version bumps**: `desktop-win/phantomshade/version.py`, `__init__.py`, `android-app/.../Version.kt`, `app/build.gradle` (`versionName` + increasing `versionCode`), `CHANGELOG.md`, `desktop-win/packaging/PhantomShade.iss`, and frontend `get_about` / `get_shell_state` must move together (`python scripts/check_versions.py`).
8. **YAML in CI**: every `run:` in `.github/workflows/*.yml` must use a block scalar (`run: |`) — single-line `run:` containing `: ` breaks GitHub Actions parsing.

## Known weak spots (review these first)

- **SPA / WebView2 timer throttling (`docs/WEBVIEW_THROTTLE_SPEC.md`)**: `ui/app.js` is event-driven (0 intervals) and `pages/*.js` must pair every `setInterval` with `clearInterval` in `unmount()`; legacy page pollers (`voice-macros.js`, `pairing.js`, `skin-studio.js`, `mini_dock.html`) still need `document.hidden` wrappers to guarantee `< 1%` idle CPU.
- **`config_schema.py` legacy `dnd` migration ordering**: `config.load_config()` pre-populates `DEFAULTS["dndSchedule"]` before calling `migrate_and_fill()`, which can shadow legacy `dnd: {...}` dict / `dnd.*` flat aliases unless checked against `raw_stored`.
- **Self-update edge cases** (`desktop-win/phantomshade/self_update.py`): verify `.old.exe` cleanup, antivirus lock rollback, and `--updated` mutex handoff.
- **Android installer & permission flows**: `UpdateInstaller.kt` (DownloadManager + FileProvider + `ACTION_VIEW`) and `PermissionHubActivity` / Shizuku fallback paths.
- **Diagnostics redaction parity (`docs/DIAGNOSTICS_SPEC.md`)**: keep `api.py` and Android `DiagnosticsFormatter` aligned with `desktop-win/tests/redact_rules.py` (tokens, API keys, LAN IPv4 last octet, recent 5 log lines).
- **The `commands.py` regex cascade**: intents are ordered; a new pattern can shadow an old one (e.g. `"update now"` vs `"check update"`). Add tests when touching it.
- **Android voice wake**: `VoiceWakeManager` must degrade gracefully when the sherpa-onnx AAR is absent.

## Review checklist

- [ ] Six-shell file boundaries (`AGENTS.md`) and shared contracts (`C1–C8`) respected
- [ ] Zero raw i18n keys (`python scripts/check_i18n_parity.py`); every command regex keeps historical Chinese + English phrases
- [ ] No blocking work on UI thread (desktop: `safeBridgeCall` / `evaluate_js` lock; Android: main thread)
- [ ] Every background download is cancellable, SHA-256 verified, and fails silently offline
- [ ] All `desktop-win/tests/test_*.py` suites, `py_compile_all.py`, `check_versions.py`, and `:app:testDebugUnitTest` pass with zero side effects
- [ ] All workflow `run:` steps use block scalars (`run: |`) and pip/Gradle caches remain intact
- [ ] UX additions follow PhantomCheck / PhantomControl patterns and update `docs/RELEASE_CHECKLIST_v0.8.0.md` if user-facing

