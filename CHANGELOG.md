# Changelog

## v0.4.0 (2026-12-07)

Convenience + UX overhaul round (60 numbered changes). The headline: **in-app self-update on both platforms** - checking for an update no longer means opening a browser; the desktop downloads, verifies and swaps its own exe, and the Android app downloads the APK and overwrite-installs it. Plus a large desktop UX/layout pack, new hardware command intents, and Android reliability improvements.

### A. Windows desktop: in-app self-update (headline)
1. **check_update now returns asset info**: `exeUrl`, `sha256Url`, `assetSize` are parsed from the GitHub release assets (updater.py).
2. **New `self_update.py` module**: staged background download to `%LOCALAPPDATA%/PhantomShade/update/` with a progress callback.
3. **sha256 verification**: the published `.sha256` sidecar is downloaded and compared before anything is installed; a mismatch aborts the update.
4. **Pollable update state**: `phase` (idle/downloading/ready/applying/error), progress %, downloaded/total bytes, version, error text.
5. **Cancel support**: an in-flight self-update download can be aborted at any time (partial file removed).
6. **One-click apply**: `apply_update()` renames the running exe to `PhantomShade.old.exe`, moves the staged build into place, launches it and exits - the app updates itself in place.
7. **Startup housekeeping**: leftover `*.old.exe` and staged files are cleaned on every launch.
8. **New JS API methods**: `download_update`, `get_update_state`, `cancel_update`, `apply_update`.
9. **About panel "Download & Install" button** with a live progress bar and MB readout.
10. **About panel "Restart to Update" button** appears once the download is verified.
11. **Console update card**: progress bar, MB readout, **Cancel download** button and a **Restart to Update** row.
12. **Console header badge**: "🔔 Updating... / Update ready!" chip while an update is in flight.
13. **"update now" command intent**: type it in the command box to run the whole flow hands-free.
14. **`update.autoDownload` setting (default on)**: after the startup check finds a newer version, the download starts in the background automatically.
15. **Approval bubble on completion**: once the download is verified, an Allow/Deny bubble offers "Restart to update" (the install itself always asks).
16. **Update notifications bypass DND**: update-available / update-ready bubbles always show (critical notices).

### B. Android: in-app APK update + overwrite install
17. **UpdateChecker returns `apkUrl`**: the release APK asset URL is parsed alongside the version info.
18. **New `update/UpdateInstaller.kt`**: system DownloadManager download (survives app death, visible notification) + FileProvider + `ACTION_VIEW` install intent.
19. **`REQUEST_INSTALL_PACKAGES` permission** + `canInstall()` check and a one-tap jump to the "Install unknown apps" settings page.
20. **New `res/xml/file_paths.xml`** + FileProvider declaration in the manifest.
21. **About card "Download & Install" button** with a live LinearProgressIndicator.
22. **Auto-launch installer on completion**: when the DownloadManager finishes, the system installer opens automatically.
23. **Overwrite install guaranteed**: identical `applicationId` + monotonically increasing `versionCode` (5) means the new APK replaces the old app in place - settings and data survive.
24. **versionName 0.4.0 / versionCode 5.**

### C. Windows desktop: UX / layout pack
25. **Pet menu re-laid-out as a 3×3 grid** (was a cramped 2-column list).
26. **Esc closes every popup** (menu, panel, command box) from anywhere.
27. **Command history**: the last 20 commands are persisted in config; ↑/↓ arrows recall them in the pet command box.
28. **Command echo bubble**: submitting a command shows "⌨️ <text>" so voice-style feedback confirms what was sent.
29. **Real toggle switches** in Settings (boolean rows are switches now, not On/Off chips).
30. **New "Auto-download new versions" toggle** in Settings and the console.
31. **Bubble max-height + scrolling**: long release notes scroll inside the bubble instead of overflowing the window.
32. **Update dot on the About menu button**: the menu lights up green when a newer version is known.
33. **Console manual Refresh button** in the header.
34. **Console polling pauses while the window is hidden** (document.hidden) and refreshes immediately on return - less idle CPU.
35. **Console history shows full timestamps** (YYYY-MM-DD HH:MM:SS, was HH:MM only).
36. **Console history level filter chips**: All / Success / Warn / Error.
37. **Console command box ↑/↓ history** (same persisted list as the pet).
38. **Console "Send a test bubble" button** for verifying notifications end-to-end.
39. **Tray tooltip shows the version** ("PhantomShade v0.4.0").
40. **Tray "Start with Windows" toggle item** with a live checkmark.

### D. Windows desktop: new command intents & robustness
41. **Volume intents**: "volume up / volume down / mute" (keybd_event VK_VOLUME_*).
42. **Media intents**: "play pause", "next track", "previous track" (VK_MEDIA_*).
43. **Lock screen intent**: "lock screen" (LockWorkStation).
44. **Time & date intents**: "what time is it", "what is the date".
45. **Battery intent**: "battery" (GetSystemPowerStatus, shows % and charging state).
46. **win32_utils additions**: `send_vk_key`, `volume_step`, `media_key`, `lock_workstation`, `system_battery`, `is_position_visible`.
47. **Single-instance failure now shows a MessageBox** (a windowed exe has no console, `print` was invisible).
48. **File logging**: logs mirror to `%LOCALAPPDATA%/PhantomShade/PhantomShade.log`, truncated to the last 200 KB at startup - the only way to diagnose field issues in a windowed exe.
49. **Off-screen position guard**: a saved pet position that lands outside the current monitor layout (unplugged dock, resolution change) is auto-reset to the screen center at startup.
50. **Unknown commands now suggest help** ("Type \"help\" to see everything I can do") instead of a dead-end echo.
51. **Wake-model download is cancellable** (`cancel_model_download` API + DownloadCancelled handling).
52. **"test bubble" intent** backs the console test button.

### E. Android: reliability pack
53. **Periodic device.status**: the phone re-reports battery/charging every 5 minutes while connected (the desktop bubble stays fresh).
54. **Host/port persistence + auto-reconnect**: the last desktop address is remembered; with autoConnect (default on) the app reconnects on launch.
55. **POST_NOTIFICATIONS runtime request** on Android 13+ (notifications silently failed before).
56. **Overlay permission re-checked on every resume** (returning from system Settings updates the UI immediately).
57. **Floating pet position persistence**: the pet reappears where it was last left.
58. **Floating pet size setting** (S/M/L, persisted, applied on next start).
59. **Update flow saves the discovered desktop**: mDNS-resolved addresses are persisted too.

### F. Infrastructure & docs
60. **Test suite grown from 36 to 59 checks** (new intents, updater asset parsing, self-update state machine, command history, position guard).
61. **New `AGENT_REVIEW_BRIEF.md`**: a hand-off brief for review agents (known issues, review checklist, project policies).
62. README and ARCHITECTURE updated with the self-update flow.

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
