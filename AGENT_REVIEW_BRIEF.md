# AGENT_REVIEW_BRIEF — PhantomShade review hand-off

You (OpenCode / Antigravity / another review agent) are asked to audit and improve this repository. This brief gives you the context, the known weak spots, the review checklist, and the project policies you must respect. The owner's reference products are **PhantomCheck** (update/notification/update-channel system) and **PhantomControl**; when in doubt, copy their proven UX patterns.

## What this project is

PhantomShade is a two-part companion app:

- **`desktop-win/`** — a Windows desktop pet (pywebview transparent topmost window + Win32 via ctypes). An HTTP state server on `127.0.0.1:47825` lets AI coding agents (OpenCode / hooks) drive the pet's state; a WebSocket server on `0.0.0.0:47826` links to the phone; offline voice wake via sherpa-onnx KWS; GitHub-release update channel; a full-screen control console (second pywebview window).
- **`android-app/`** — a Kotlin/Compose app: floating pet overlay (TYPE_APPLICATION_OVERLAY, foreground service), the same offline voice wake, and a remote-control link to the desktop (find phone / notes / clipboard / URL / battery).
- **`shared-protocol/`** — the v1 message envelope shared by both ends (docs + Python/Kotlin types + JSON schema).

Read `ARCHITECTURE.md` first, then `CHANGELOG.md` (every version's changes are numbered there).

## How to build / test

- Desktop: pure stdlib Python (pywebview + pystray at runtime). Logic tests: `python desktop-win/tests/test_logic.py` (no Windows, no network, no GUI needed — 59 checks). `py_compile` every touched file.
- Android: `cd android-app && gradle assembleDebug` (JDK 17, minSdk 26, targetSdk 35, Compose BOM 2024.10.00).
- CI (`.github/workflows/build.yml`) runs the tests on a Windows runner, then builds the exe (PyInstaller) and the APK, and publishes a GitHub Release with `.sha256` sidecars when a `prerelease/v*` or `release/v*` branch is pushed.

## Policies you must respect (do not break these)

1. **prerelease-first releases**: never publish a version directly as stable. Push `prerelease/v<ver>` → CI creates the pre-release Release → the owner tests on real devices → only then promote (push `release/v<ver>` to patch the same Release to non-prerelease).
2. **Bilingual commands**: UI text is English-only, but command matching must keep both Chinese and English phrases (e.g. "找手機" and "find my phone" both work). Never delete a language pattern, only add.
3. **Update checks are token-less and silent on failure** (offline / 403 / 429 → return None, never crash, never nag).
4. **Tests must not trigger real side effects**: stub `webbrowser.open`, `os.startfile` and network calls in `desktop-win/tests/test_logic.py` (the CI runner is a real Windows machine).
5. **Privacy**: no telemetry, no accounts, no cloud. Local data stays local (`allowBackup=false` on Android; config under `%LOCALAPPDATA%/PhantomShade`).
6. **DND semantics**: bubbles are suppressed but still recorded to history; only critical update notices may bypass DND.
7. **Version bumps**: `desktop-win/phantomshade/version.py`, `__init__.py`, `android-app/.../Version.kt`, `app/build.gradle` (versionCode must increase) and the CHANGELOG must move together.
8. **YAML in CI**: a single-line `run:` value containing a colon+space breaks GitHub Actions parsing — use block scalars (`run: |`).

## Known weak spots (review these first)

The owner reports that "features, layout and UX all have problems". v0.4.0 already shipped a 60-point overhaul (see CHANGELOG v0.4.0). Still known or suspected:

- **Console polling model**: the console polls every 2 s over the pywebview bridge; no push channel. Fine at this scale, but audit for races (e.g. settings changed from the pet window while the console is open).
- **Self-update edge cases** (`desktop-win/phantomshade/self_update.py`): the rename-swap can fail if the exe is locked (antivirus); the fallback just reports an error. Review the `.old.exe` cleanup, the cancel path, and what happens if the app is quit mid-download.
- **Android installer flow**: `update/UpdateInstaller.kt` uses DownloadManager + FileProvider + ACTION_VIEW; review the permission-denied path and the receiver (un)registration on config changes.
- **pet.js / console.js are plain DOM code** with string-concatenated HTML — look for XSS-ish injection via bubble text (it mostly uses textContent, verify), stale closures over `aboutInfo`, and duplicate-polling leaks.
- **Layout**: the pet window is only 260×340 px; panels overflow easily at 125 %/150 % DPI scaling. Check every panel at high DPI.
- **ws_server.py / state_server.py**: single-client assumptions, token handling, and the approval timeout path.
- **The `commands.py` regex cascade**: intents are ordered; a new pattern can shadow an old one (e.g. "update now" vs "check update"). Add tests when touching it.
- **Android voice wake**: `VoiceWakeManager` is only functional when the sherpa-onnx AAR is bundled; the UI must degrade gracefully.

## Review checklist

- [ ] Every user-visible string is English; every command regex still accepts the historical Chinese phrases
- [ ] No blocking work on the UI thread (desktop: pywebview evaluate_js calls; Android: main thread)
- [ ] Every background download can be cancelled and fails gracefully offline
- [ ] No secret/token is required for update checks; failures are silent
- [ ] Tests still pass (`python desktop-win/tests/test_logic.py`) and new logic you add is covered
- [ ] versionCode/versionName/version.py/CHANGELOG move together
- [ ] Anything you add follows the numbered-CHANGELOG style (one bullet per change, grouped A/B/C...)
- [ ] UX additions should reference PhantomCheck / PhantomControl patterns where one exists

## Output expected from you

1. A numbered list of problems found (severity: critical / major / minor), each with file + line and why it matters to the user.
2. Concrete fixes applied (or patches), keeping the policies above intact.
3. Anything you add to the feature set that improves convenience/layout/performance, listed for the CHANGELOG.
