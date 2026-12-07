successfully downloaded text file (SHA: 039177dcb950a369a019d7a7060963bdc305aa56)# Changelog

## v0.6.0 (2026-12-07)

Android UI/UX overhaul round. The Android console was rebuilt from a single 712-line `MainActivity.kt` into a tabbed, token-based design system with full English / Traditional Chinese localization. Zero business logic changed: every WebSocket / mDNS / overlay / update / clipboard / battery flow, lifecycle hook and SharedPreferences key survives exactly as in v0.5.0. The Windows desktop app is unchanged in this round (a matching console reskin is planned separately).

### A. Information architecture

1. **Three-tab navigation** (Pet / Link / Settings) replaces the single scrolling debug-panel page: TopAppBar + NavigationBar with a live green connection dot on the Link tab, AnimatedContent tab transitions (fade + 8 dp slide, <= 200 ms).
2. **`MainActivity.kt` is 53 lines** (was 712): entry, theme bootstrap and permission request only. UI code moved to `ui/AppRoot.kt`, `ui/AppStateHolder.kt` (shared state container), `ui/theme/`, `ui/components/`, `ui/screens/`.
3. **Voice wake moved off the home screen** into Settings -> Experimental (coming soon): the raw "libsherpa-onnx-jni.so not bundled yet" developer string is gone, replaced with user-facing copy; the nativeAvailable gate and start/stop logic are preserved for the future AAR.
4. **Update channel is a settings row + ModalBottomSheet** (Stable / Beta) instead of a long pill button; release notes collapse behind an animated chevron.

### B. Design system

5. **Brand color tokens** (`ui/theme/Color.kt`): deep abyss dark surfaces (#0B0E14 / #121722 / #1B2231), spectral indigo-violet accent (#8B7CF6 dark / #6D5BD0 light), fully populated darkColorScheme / lightColorScheme with no bare Material defaults; WCAG AA text contrast in both themes.
6. **GlassCard component**: 20 dp corners, 1 dp inner-glow border drawn in the draw phase (`drawWithCache`, zero per-frame recomposition, API 26-35 safe, no blur dependency).
7. **StatusPill semantic badges** replace every emoji status string: connected / connecting / offline, permission granted / missing, and update result banners with OK / pending / error tones and a pulse animation.
8. **Custom components**: ShadeSwitch (spring + Role.Switch semantics), SettingsListRow (heightIn(min = 64 dp), fontScale-safe), SegmentedSelector for pet size S / M / L, SectionHeader with SpaceBetween alignment.

### C. Layout bug fixes (the round's trigger)

9. **The top bar no longer squeezes the theme toggle into vertical text**: standard TopAppBar, the long subtitle moved to Settings -> About, and the theme switch is an icon button.
10. **All buttons are single-line and equal height** (maxLines = 1, softWrap = false, ellipsis, weight-based rows): "Check for Updates" / "Open downloads page" no longer wrap at different heights, and the "Recent events" header lines up with its Clear action.
11. **Long text is clamped** (maxLines = 2 + ellipsis) everywhere; every row is heightIn-based (no fixed heights), verified at fontScale 1.3.

### D. Internationalization

12. **Full i18n**: every hardcoded UI string extracted to `res/values/strings.xml` (English) + `res/values-zh-rTW/strings.xml` (Traditional Chinese), 118 keys each in perfect parity, defaulting to the system locale with product-grade copy.
13. **Zero emoji in status strings** and zero developer TODO strings on any screen (verified by script scan).

### E. Preserved behavior (verified file-by-file)

14. All nine SharedPreferences keys and defaults unchanged (`phantomshade`: onboarded / darkTheme / host / port / autoConnect / updateChannel / autostartEnabled / clipboardSync / petScale); mDNS 8 s timeout, exponential-backoff reconnect, CommandBus forwarding, the download-complete receiver + 1 s progress poller, APK sha256 verification and every DisposableEffect cleanup are identical to v0.5.0. LinkClient callbacks now marshal to the main thread (a latent threading fix); rotation behavior is unchanged.
## v0.5.0 (2026-12-07)

Review-and-harden round. The brief's "known weak spots" were audited end to end: the in-app updater could make the app vanish, the console's whole self-update card was invisible, the Android updater crashed on Android 14 and installed the *debug* build, and the settings file could be corrupted by concurrent writes. Everything below is a concrete fix plus a small set of convenience features. No policy was relaxed: prerelease-first releases, bilingual commands, token-less silent update checks, side-effect-free tests and the five-place version bump all still hold.

### A. Critical correctness & stability

1. **Self-update no longer kills the app**: the relaunched exe is started with `--updated` and `main.py` retries the single-instance mutex for ~20 s. Before, the fresh build hit the mutex still held by the dying process and exited immediately (symptom: "PhantomShade disappears after updating").
2. **The single-instance mutex is released before relaunch** (`win32_utils.release_single_instance`), and a failed acquire no longer leaks a handle (which had made every later retry return "already running").
3. **`CreateMutexW`/`CloseHandle` now declare `HANDLE` restype/argtypes**: the previous ctypes defaults truncated 64-bit handles, so the mutex could never be closed reliably.
4. **Update swap rolls back**: if the staged file cannot be moved into place after the running exe was renamed, the original is renamed back instead of leaving the installation with no exe at all.
5. **`apply_update` refuses to run in a source checkout** (it would have renamed `main.py`) and refuses a zero-byte staged file.
6. **Staged file cannot escape the update directory**: version tags are sanitised (`sanitize_tag`) before being used in a filename.
7. **Cancel during checksum verification is handled**: a cancelled verify no longer reports "checksum verification failed" and no longer leaves a half-staged build.
8. **Config writes are atomic and serialised** (`config.save_config`: temp file + `os.replace` under an `RLock`). Concurrent saves from the JS bridge, HTTP server, WS thread, tray and updater used to truncate `config.json`, silently resetting position/token/settings on the next launch.
9. **`evaluate_js` calls are serialised** (per-server lock): concurrent pushes from the HTTP, WS, tray and update threads can no longer interleave two partial scripts inside WebView2.
10. **Multi-monitor position guard**: `is_position_visible`, `clamp_peek` and `center_position` now use the whole virtual desktop (`SM_*VIRTUALSCREEN`) instead of the primary monitor, so a pet on a second monitor (negative x) is no longer teleported to the primary centre at every launch.
11. **Console self-update card is visible again**: `.hidden` is `display:none !important`, so `el.style.display = ""` never restored the progress bar, Cancel button or Restart row. Everything now toggles the class (the entire v0.4.0 console update UI was invisible).
12. **Download button can no longer freeze the window**: `api.download_update` performs the GitHub check on a worker thread and returns `started`/`checking` immediately.
13. **Android 14/15 crash fixed**: the DownloadManager completion receiver is registered through `ContextCompat.registerReceiver(..., RECEIVER_EXPORTED)`; the bare `registerReceiver` throws `SecurityException` on targetSdk 34+.
14. **Android in-app update installs the release APK**: CI publishes `app-debug.apk` *and* `app-release.apk`, and the old picker kept the first (debug) one. A non-debug APK now always wins.
15. **Android download cannot get stuck**: the real DownloadManager status is polled; a failed download shows the reason and re-enables the button instead of displaying "Downloading... -1%" forever.

### B. Windows desktop: layout, DPI and performance

16. **High-DPI auto-fit**: after the window is shown the real WebView viewport is measured (`window.innerWidth/Height`) and the window is grown by the same ratio, so the CSS box is always 260×340. At 125 %/150 % scaling the viewport used to shrink to 208/173 px, which is why panels overflowed.
17. **Fluid panel layout**: settings rows wrap instead of pushing the control out of the panel, labels can shrink, and the range slider is width-capped.
18. **Menu grid is `auto-fit`** (min 62 px cells) with equal-height buttons: 9 buttons no longer squeeze into 3 columns at high DPI or wrap into ragged rows.
19. **Narrow-viewport media query** (`max-width: 230px`) scales type, padding and the menu for small/high-DPI viewports.
20. **Bubble text no longer breaks words mid-character**: `word-break: break-all` → `overflow-wrap: anywhere`; the bubble height is also clamped to the viewport (`min(200px, 58vh)`).
21. **State badge glow fixed** (`currentColor` was inherited black).
22. **Dragging is throttled to one animation frame**: pointer deltas are accumulated and flushed via `requestAnimationFrame` instead of one awaited pywebview round-trip per `pointermove` (dragging no longer lags behind the cursor).
23. **Approval bubbles are pinned**: an agent `state` push or another bubble can no longer wipe the Allow/Deny buttons while the hook is still waiting. Ordinary bubbles are deferred and shown after the decision; the approval auto-expires after 45 s.
24. **Console history keeps its scroll position**: the list re-renders only when the data actually changed (previously the 2 s poll scrolled back to the top while you were reading).
25. **The bubble-duration slider is no longer reset mid-drag** by the 2 s status poll.
26. **Console update progress has a visible track** (the fill used to float on the card background).
27. **Console gains `Ctrl+R` (refresh) and `Ctrl+K` (focus the command box)**.
28. **Console layout collapses to one column under 760 px** and tightens padding, for small windows/high DPI.
29. **`prefers-reduced-motion` support** for the pet animations.

### C. Windows desktop: behaviour & settings

30. **The console no longer opens on every boot**: `console.showOnStart` now defaults to `false` and the console opens automatically only on the first launch (`console.introShown`). There is a new "Open this console on start" toggle in the console and a matching toggle in the pet's Settings.
31. **The firewall hint shows once** (`hints.firewallShown`) instead of on every launch; the pet's welcome hint likewise shows once per install (`hints.welcomeShown`).
32. **"My IP" pairing helper**: `get_about` returns the LAN address and a ready-to-type pairing line; the pet Settings and the console show it with a one-tap **Copy**.
33. **Copy diagnostics**: `get_diagnostics`/`copy_diagnostics` produce a local-only support bundle (version, frozen flag, Python/runtime, config+log paths, ports, LAN IP, DND, tray, autostart, update phase, history count) for bug reports. No telemetry, clipboard only.
34. **DND now also silences the phone**: `bubble.notify` used to be forwarded even when the PC was muted; it is suppressed now (critical update notices still bypass).
35. **Update-available bubbles bypass DND** everywhere (startup check, manual "check update", "update now"), per the policy that only critical notices may.
36. **Duplicate consecutive bubbles are merged** (same text within 5 s updates the existing history entry instead of flushing the 20-slot history during an agent error loop).
37. **`set_config` deep-merges** so a partial JSON patch cannot wipe nested defaults.
38. **`state_server.stop()` closes the socket and joins the thread** (clean restart/shutdown).

### D. Commands (additive; every historical phrase kept)

39. **"unmute" is its own intent**: it used to match the `mute` pattern and toggle mute *on*.
40. **New window intents**: "open console", "hide pet", "show pet" — voice can now do everything the quick menu can (`CommandHandler` callbacks wired in `main.py`).
41. **New "my ip" / "pairing" intent** (also 我的 IP / 配對): replies with the LAN address + WS port so the phone can be linked without `ipconfig`.
42. **New "cancel update" intent** (取消更新 / 停止更新).
43. **"update now" and "check update" are pinned against shadowing** by tests: the generic `updates?` pattern can no longer swallow the self-update intent, and `download page` never triggers a model download.
44. **Help text refreshed** to list the new commands and mention cross-monitor dragging.

### E. Android

45. **Release notes on the phone**: the About card shows the same scrollable release notes as the desktop when a newer version exists.
46. **Cancel button for the APK download** (policy: every background download can be cancelled).
47. **Compose state is written on the main thread** after the update check (was mutated from a `Thread {}`).
48. **Floating pet cannot be lost off-screen**: drag and the saved position are clamped to the current screen (WindowMetrics on API 30+), including after a rotation or resolution change.
49. **`getExternalFilesDir(null)` null-safe** and downloads use `setDestinationInExternalFilesDir` (a `file://` destination is rejected on some Android 10+ builds and needed a storage permission on older ones).
50. **Quiet receiver unregistration** so a configuration change or shutdown cannot crash the activity.

### F. Tests, CI and docs

51. **Test suite grown from 59 to 116 checks**: multi-monitor guards, duplicate-bubble merge, DND/phone forwarding, updater cache, asset picking, self-update guards (non-frozen refusal, tag sanitising), atomic/concurrent config saves, legacy config migration, pairing text, hook event mapping, bilingual and shadowing intent tests.
52. **Version-sync test**: `version.py`, `__init__.py`, `Version.kt`, `app/build.gradle` (versionName + numeric versionCode) and the matching CHANGELOG section must agree, enforced by the test suite instead of review discipline.
53. **`netinfo.py`** extracts the LAN-IP helper from `mdns.py` so commands/API can use it without importing zeroconf.
54. **ARCHITECTURE.md / README.md updated** for the new update flow, the console-on-start policy, the pairing helper and the diagnostics bundle.
55. **versionCode 6 / versionName 0.5.0.**

### G. Second review round (cross-agent findings)

56. **Agent hooks authenticate**: `phantom_hook.py` reads the generated token from `config.json` and sends `X-Phantom-Token` on every POST. `config.py` auto-generates a token and the state server answers unauthenticated POSTs with 401, so *every* agent state push silently failed before.
57. **Hook approval timeout 0.4 s → 45 s**: the server waits up to 42 s for an Allow/Deny decision; the hook used to give up before a human could even read the bubble.
58. **Command replies stay visible**: `handle()` returns to idle *before* pushing the reply bubble. The frontend hides the bubble on an idle state push, so every reply used to flash for a single frame and vanish.
59. **The bubble-duration setting finally applies**: `push_bubble(ttl_ms=None)` (the new default) resolves from `bubble.ttlSec` (3-20 s) instead of a hardcoded 8000 ms; command replies follow the setting too. Explicit values (0 = persistent progress bubbles, fixed notice durations) keep their exact behaviour.
60. **No duplicate phone notifications**: `CommandHandler` no longer broadcasts `bubble.notify` itself — `push_bubble` already forwards via `StateServer.on_message`, so every command reply reached the phone twice.
61. **`voice.command` runs off the event loop** (default executor): a blocking intent (`webbrowser.open`, clipboard, subprocesses) no longer stalls heartbeats and every other message for all connected phones.
62. **Self-update downloads are restricted to GitHub-owned hosts** (`_assert_allowed_url`, same allowlist policy as PhantomCheck's `isAllowedGitHubDownloadUrl`).
63. **Android APK is verified against the published `.apk.sha256` sidecar** before the installer opens; a mismatch deletes the staged download and aborts. DownloadManager progress also switched to 64-bit arithmetic (the old `Int` percent overflowed once the APK passed 21 MB).
64. **Test suite grown from 116 to 126 checks**: hook token/timeout, idle-before-bubble ordering, bubble TTL from settings, no duplicate broadcast, persistent-bubble TTL, download host allowlist.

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
