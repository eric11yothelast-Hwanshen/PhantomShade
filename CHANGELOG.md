# Changelog

## v0.3.0 (2026-12-07)

English localization + full-screen console round. The entire UI, code comments, docs and release notes are now English, and the desktop app gains a full-screen control console so it can always be controlled and exited.

### Windows desktop: full-screen control console
- **Console window (v0.3.0 headline)**: a normal, resizable, maximized window ("PhantomShade Console") with a title bar, opened from the pet menu (🖥 Console), the tray ("Open Console"), or automatically on start. Closing it only closes the console; the pet and tray keep running.
- **Guaranteed exit**: a prominent red "Quit PhantomShade" button in the console header closes every window (console + pet) and stops the tray. The pet menu and tray Quit items do the same. No more "cannot quit" situations.
- **Console cards**: Pet (show/hide, size S/M/L, reset position), Notifications (DND, bubble duration, history with clear), Updates (channel, auto-check, synchronous check with release notes), Cross-device (clipboard sync, link port, find my phone), Autostart, Voice (start/stop/download model), Command input, About. The console polls status every 2 s.

### Windows desktop: English UI + fixes
- **Full English UI**: pet menu, settings/about/history panels, bubbles, tray menu, approval prompts and all command replies are English (Chinese command phrases still work, e.g. "找手機" still finds the phone).
- **English command patterns added**: "find my phone", "note ...", "open url ...", "copy to phone", "check update", "download page", "good night", "notepad", "calculator", "browser", "help", "about".
- **show_pet API**: the console and tray can bring the pet back after hiding.
- **clear_history API**: one-tap history clearing from the console.
- **check_update_sync API**: the console shows update results (including release notes) without needing push callbacks.
- **quit_app hardening**: closes all windows via a single quit callback, with a fallback that destroys each window individually.

### Android: English UI
- **Full English UI**: onboarding guide, console cards, floating pet toasts/notifications, link client messages, update checker texts.
- **App name**: now "PhantomShade" (was localized).
- versionCode 4 / versionName 0.3.0.

### Documentation & infrastructure
- **README.md rewritten in English** (project intro, quick start, cross-device guide, release policy).
- **ARCHITECTURE.md added**: full system design (processes, HTTP 47825 / WS 47826, mDNS, sherpa-onnx KWS, protocol, CI/CD).
- **CHANGELOG.md translated to English** (v0.1.0 - v0.3.0).
- **shared-protocol docs and schema**: English; schema now includes the v0.2.0 message types (findmyphone.ring, note.push, clipboard.sync, url.open, device.status, device.status.request).
- **Code comments/docstrings**: all Python and Kotlin sources now English.
- **CI workflow comments**: English; test count now 36.

## v0.2.0 (2026-12-07)

PhantomCheck port round: ported every proven PhantomCheck technique and rebuilt the operation model around "not intuitive, not beginner-friendly" (single-click menu + settings panels instead of double-click typing only). 36 features and fixes.

### Windows desktop: operation model rebuilt
- **Single-click quick menu**: single-click the pet opens an 8-button menu (Settings / About / History / DND / Find phone / Note / URL / Hide); double-click is the command input. Beginners can do everything without memorizing commands.
- **Settings panel (GUI)**: update channel (stable/beta), auto-check on start, DND, bubble duration (3-20 s), pet size (0.8x/1.0x/1.2x), clipboard sync, autostart - all GUI toggles, applied immediately.
- **About panel**: version, repo link, WS port, with "Check for Updates" and "Open downloads page" buttons.
- **Scrollable release notes**: when a new version is found, its release notes are scrollable right inside the About panel.
- **One-tap quick actions**: menu shortcuts to common features (find phone, quick note, open URL, DND) without typing.
- **Notification history (20 entries)**: review missed bubbles anytime; in DND mode bubbles only go to history.
- **Position reset**: one tap brings the pet back on screen if it was dragged away.
- **Hide pet**: via tray or menu (only offered when the tray is available, so it can always be restored).

### Windows desktop: system integration (PhantomCheck policies)
- **System tray**: pystray menu (Show / Hide / DND / Check for Updates / About / Quit); auto-degrades when unavailable.
- **Autostart**: HKCU Run key (settings toggle, no admin rights needed).
- **Single-instance guard**: named mutex; a second launch exits immediately.
- **Auto-check on start**: background, silent on failure, one bubble only when a newer version exists.
- **Triple click-through defense**: actively clears `WS_EX_LAYERED` / `WS_EX_NOACTIVATE` / `WS_EX_TRANSPARENT` (the three style bits that cause "cannot click / cannot type"; idempotent, restores any residue).

### Windows desktop: cross-device feature pack (PhantomCheck v5.0.0)
- **Find my phone**: say "find my phone" → the phone rings + vibrates + notifies, auto-stops after 30 s.
- **Quick note**: "note ..." → the text is pushed to the phone notification immediately.
- **Open URL**: "open url ..." → the phone's browser opens it.
- **Clipboard sync**: "copy to phone ..." → written to the phone clipboard (**off by default**, must be enabled explicitly).
- **Device status**: the phone reports battery level and charging state on connect ("Phone battery 85% (charging)").

### Android
- **3-step onboarding guide**: first launch walks through "what PhantomShade is → install the desktop app → scan and connect"; skippable, shown once.
- **Dark/light theme toggle**: one tap top-right, preference remembered (default dark).
- **Autostart pet on boot**: BootReceiver starts the floating pet after reboot (needs overlay permission + the setting on; silently skipped otherwise); the floating pet service became a foreground service (specialUse type + LOW notification), otherwise Android 8+ rejects background starts.
- **Settings card**: autostart toggle, clipboard sync toggle (default off), one-tap "Report battery".
- **Find-my-phone ringing**: default ringtone + waveform vibration + notification.
- **Note & clipboard notifications**: quick notes appear as notifications (falls back to Toast when notification permission is missing on Android 13+).
- **Event history**: shows the last 8 events with one-tap clear.
- **Privacy hardening**: `allowBackup="false"` + `dataExtractionRules` (local IP / connection history never enter cloud backups).
- **Notification channel**: "PhantomShade cross-device notifications" on Android 8+, individually mutable.

### CI/CD
- **Logic tests in CI**: 34 pure-logic tests (`desktop-win/tests/test_logic.py`) run on every build.
- **.sha256 assets**: every exe/apk ships with a separate sha256 file for integrity verification.
- **CHANGELOG-based release notes**: Release bodies are taken from the matching CHANGELOG section (auto-generation disabled).

## v0.1.1 (2026-12-07)

Big fix round from v0.1.0 field testing: click-through, cannot type, phone cannot connect, UI issues.

### Windows desktop
- **Fixed complete click-through**: `apply_pet_transparency` set `WS_EX_LAYERED` without calling `SetLayeredWindowAttributes`, so DWM treated the whole window as alpha=0 and every click fell through (even the model-download prompt buttons were unclickable). Now LAYERED is not used at all; transparency comes from `WS_EX_NOREDIRECTIONBITMAP` + DWM glassing, with residual style bits actively cleared (idempotent).
- **Fixed cannot type**: window creation switched to `focus=True` (`focus=False` auto-adds `WS_EX_NOACTIVATE`, so the command input never got keyboard focus), and the NOACTIVATE style is removed.
- **Fixed startup ordering**: voice wake start, model download prompt, firewall hint and update check all moved to background threads after the window `shown` event, avoiding silent `evaluate_js` failures before the frontend was ready.
- Added "about" command (version / repo / update channel / WS port), "check update" (stable / beta channels, PhantomCheck policy: no token, silent on failure), "open downloads page".
- Auto-check on start (background, bubble only on newer versions); firewall allow hint when the cross-device link is enabled.
- Operation hint bubble on frontend load (drag to move · double-click to command).

### Android
- **Fixed cannot connect to Windows**: `usesCleartextTraffic="true"` (targetSdk 28+ blocks cleartext `ws://` by default); added `ACCESS_NETWORK_STATE` / `ACCESS_WIFI_STATE` / `CHANGE_WIFI_MULTICAST_STATE` permissions for mDNS scanning.
- **Fixed notch occlusion**: `enableEdgeToEdge()` + root layout `windowInsetsPadding(WindowInsets.safeDrawing)` (targetSdk 35 forces edge-to-edge).
- Console rebuilt with section cards (floating pet / voice wake / cross-device link / about & updates), a connection status light (connected / connecting / disconnected), one-tap mDNS scan that fills IP/port and auto-connects, and troubleshooting hints.
- WebSocket client exponential-backoff auto-reconnect (1s → capped 30s, reset on connect; explicit `close()` does not reconnect).
- Added the "About & Updates" card: version info, stable / beta channel toggle, check for updates, open downloads page.

### CI/CD
- Added `prerelease/<tag>` branch trigger: publishes as a GitHub pre-release (PhantomCheck prerelease-first policy: pre-release first, then uncheck Pre-release on the Release page to promote).

## v0.1.0 (2026-12-07)

First automatically packaged release.

### Windows desktop (PhantomShade.exe)
- pywebview + Win32 transparent frameless topmost pet (dragging, edge-snap, double-click commands)
- Local HTTP state server 127.0.0.1:47825 (/state /say /approval /health)
- Offline voice wake (sherpa-onnx KWS): wake-word hit → idle → listening → processing
- One-tap wake model download (scripts/download_models.py, resumable + sha256 integrity check)
- Cross-device WebSocket server 0.0.0.0:47826 + mDNS advertisement _phantomshade._tcp.

### Android (app-debug.apk / app-release.apk)
- Compose console + global floating pet (dragging, edge-snap dimming, double-tap command input)
- WebSocket client + mDNS auto-discovery of the Windows side
- sherpa-onnx KWS JNI interface (wake activates once the AAR is integrated)
