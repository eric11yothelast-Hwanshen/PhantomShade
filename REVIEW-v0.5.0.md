# Review & remediation — v0.4.0 → v0.5.0

Audit trail for the review round requested in `AGENT_REVIEW_BRIEF.md`.
Every item below was reproduced by reading the shipped v0.4.0 code, then fixed in
this branch. Line numbers refer to **v0.4.0 (before the fix)** so the findings stay
verifiable against the previous commit.

Policy check (nothing relaxed):
prerelease-first release flow · bilingual commands (Chinese patterns only added) ·
token-less, silent-on-failure update checks · tests without real side effects ·
version bumped in all five places + CHANGELOG · CI `run:` blocks unchanged.

---

## 1. Critical

### C1. In-app self-update makes the app disappear
`main.py:185` (`acquire_single_instance` at startup) + `self_update.py:217` (`subprocess.Popen(target)`).
The updater renames the running exe, moves the new one in and launches it **while the old
process is still alive and holding the `PhantomShade_SingleInstance` mutex**. The new
process hits the guard, shows "already running", and exits. The old process then exits too
→ no PhantomShade at all. This is the worst possible failure for a self-updater and it
happens on every successful update on a normal machine.
**Fix:** the relaunch passes `--updated`; `main.py` retries the mutex for ~20 s;
`apply_update()` releases the mutex (`win32_utils.release_single_instance`) right before
spawning.

### C2. A failed swap leaves the installation with no exe
`self_update.py:208-215`.
`target.rename(old)` succeeds, `shutil.move(staged, target)` throws (different volume,
locked file) → the original is now `PhantomShade.old.exe` and the expected path is empty.
Nothing rolls back; the next launch fails and the user must reinstall.
**Fix:** roll back (`old.rename(target)`) and report; if the rollback also fails, the error
text points at `PhantomShade.old.exe`.

### C3. The whole console self-update UI was invisible
`console.js:80,90,92,97` vs `console.css:170` (`.hidden { display: none !important }`).
The progress bar, the Cancel button, the "Restart to Update" row and the header badge are
marked with `class="hidden"` in the HTML, and the JS tried to reveal them with
`el.style.display = ""`. Inline styles cannot override `!important`, so v0.4.0's headline
console feature never rendered anything.
**Fix:** all visibility now goes through `classList.toggle("hidden", …)`.

### C4. Android update crashes on Android 14+
`update/UpdateInstaller.kt:130-133`.
`context.registerReceiver(receiver, filter)` without `RECEIVER_EXPORTED`/`RECEIVER_NOT_EXPORTED`
throws `SecurityException` on targetSdk 34+, which is what this project targets (35).
Tapping "Download & Install" on a current phone kills the activity.
**Fix:** `ContextCompat.registerReceiver(..., ContextCompat.RECEIVER_EXPORTED)` (the
broadcast comes from the system) + a quiet unregister helper.

### C5. Android self-update installs the debug build
`UpdateChecker.kt:31-42`.
CI uploads `app-debug.apk` *and* `app-release.apk`; the picker kept the **first** `.apk`
unless a later name contained "phantomshade". GitHub returns assets alphabetically, so
`app-debug.apk` won. Users silently replaced their app with a debuggable build.
**Fix:** scoring picker — `release` > `phantomshade` > generic, `debug` strongly penalised.

### C6. Concurrent config saves can corrupt `config.json`
`config.py:107-113`.
Five threads (JS bridge, HTTP server, WS loop, tray, updater) call
`CONFIG_PATH.write_text(...)`, which truncates before writing. An interleaved write yields
invalid JSON; the next launch silently falls back to `DEFAULTS` — position, token, channel
and history are lost with no error shown.
**Fix:** `RLock` + temp file in the same directory + `os.replace` (atomic on NTFS).

### C7. The Android download can show "Downloading… -1%" forever
`MainActivity.kt:262-268`.
The poll loop `break`s as soon as `downloadProgress()` returns `-1`, but nothing reset
`apkDownloading`, so the button stayed disabled and the progress bar stayed at 0. A failed
or never-started download was indistinguishable from a hanging one.
**Fix:** `UpdateInstaller.progress()` returns a real status enum (running/paused/successful/
failed/unknown incl. the failure reason); the UI reports the failure, re-enables the button
and offers **Cancel**.

---

## 2. Major

### M1. Download & Install freezes the window
`api.py:200-208`. `download_update()` performs the GitHub API call inline on the pywebview
bridge thread (up to 10 s timeout). Clicking the button on a slow/blocked network freezes
the pet and the console.
**Fix:** the check runs on a worker thread; the API returns `started` immediately and the
UI polls `get_update_state()`.

### M2. Concurrent `evaluate_js` pushes
`state_server.py:192-198`. HTTP, WS, tray and update threads all call
`window.evaluate_js` with no lock; two threads can interleave partial scripts inside
WebView2 (dropped bubbles, half-evaluated JSON).
**Fix:** a per-server mutex around every push.

### M3. Dragging lags behind the cursor
`pet.js:432-443`. Every `pointermove` awaits a pywebview round-trip, and the next event is
only handled after it resolves. On a busy UI thread the pet "swims" behind the pointer.
**Fix:** deltas accumulate and are flushed once per `requestAnimationFrame`.

### M4. An agent state push wipes the approval buttons
`pet.js:32-43,69-80`. `onApproval` shows Allow/Deny, but any later `onState`/`onSay`
(which agents send constantly) calls `showBubble`, replacing the text and hiding
`#bubble-actions`. The user then cannot answer and the hook waits out its 42 s timeout.
**Fix:** approvals are pinned; ordinary bubbles are deferred until the decision (or a 45 s
expiry), then flushed.

### M5. Settings panel shows stale values
`pet.js:260-269`. Handlers call `api.set_setting(...)` **without awaiting**, then
immediately `renderSettings()` (which re-reads `get_about`). The re-render can win the race
and repaint the old value; a quick second click then flips the wrong setting.
**Fix:** `await api.set_setting(...)` before re-rendering, and keep the panel scroll
position.

### M6. Console habits broken by the 2 s poll
`console.js:23-33,64-65,120-147`. Every poll re-rendered the history (`scrollTop` jumped to
0, so you cannot read past notifications) and re-applied `about.bubbleTtl` to the range
input (`value` reset while dragging, so the slider snapped back).
**Fix:** history re-renders only when the data changed and restores `scrollTop`; the slider
is left alone while focused/dragging.

### M7. Multi-monitor users lose their pet position every launch
`win32_utils.py:396-408` (and `clamp_peek`/`center_position`).
`is_position_visible` used `SM_CXSCREEN/SM_CYSCREEN` (primary monitor only). A pet saved on
a second monitor to the left (negative x) is "off-screen" → reset to the primary centre on
every start; dragging against a secondary monitor is clamped to the primary.
**Fix:** virtual-desktop metrics (`SM_X/Y/CXV/CYVIRTUALSCREEN`) everywhere.

### M8. Panels overflow at 125 %/150 % display scaling
`main.py:73-74` + `pet.css:137-152`. The window is created at a fixed 260×340; depending on
how WinForms/WebView2 resolve DPI, the CSS viewport can shrink to 208/173 px, and a fixed
3-column menu plus `flex` rows without wrapping overflow.
**Fix:** after `shown`, measure `window.innerWidth/Height` and resize the window by the same
ratio (self-correcting at any DPI), plus a fluid layout: `auto-fit` menu grid, wrapping
settings rows, `min-width: 0` labels, a `max-width: 230px` media query.

### M9. "unmute" mutes
`commands.py:125`. The branch is `…|mute(?! ?point)|…|unmute`; on "unmute" the `mute`
alternative matches first (and `volume_step("mute")` toggles), so asking to unmute silences
the PC.
**Fix:** an explicit `unmute` intent (with Chinese phrases) placed **above** `mute`.

### M10. Intent shadowing in the regex cascade
`commands.py:201`. `updates?` is a bare substring pattern sitting above every later intent;
any future command containing "update" would be swallowed, and `download page` / `download
model` are only separated by luck of ordering.
**Fix:** the pattern is anchored (`releases?\b` for the page), the ordering is documented,
and the pairs are pinned by tests (`update now` vs `check update`, `download page` vs
`download model`, `unmute` vs `mute`).

### M11. DND only silences the PC
`state_server.py:216-225`. `bubble.notify` is forwarded to the phone **before** the DND
check, so "Do Not Disturb" still rings/vibrates the phone.
**Fix:** forward after the DND gate; critical update notices use `bypass_dnd=True`.

### M12. An agent error loop flushes the notification history
`state_server.py:208-215`. Every identical message appended a new entry; a retry loop
("connection failed") wiped all 20 slots in seconds.
**Fix:** identical consecutive text within 5 s updates the existing timestamp instead.

### M13. Update notices were suppressed by DND
`commands.py:343,352` and `main.py:392`. The startup/manual "new version available" bubbles
never passed `bypass_dnd`, so a DND user never learned about an update — contrary to the
policy that critical update notices may bypass DND.
**Fix:** all update-available/update-ready bubbles use `bypass_dnd=True`.

### M14. The console reopened (maximised) on every boot
`config.py:86` (`console.showOnStart: True`) + `main.py:460`. Combined with autostart this
drops a full-screen window over the desktop at every login.
**Fix:** default `false`; the console still opens automatically on the **first** launch
(`console.introShown`) for discoverability, and there is now a real toggle (console +
pet Settings). A one-time migration (`console.migrated`) resets configs that inherited the
old default, while preserving a deliberate "on".

### M15. Startup nags on every launch
`main.py:368-376` (firewall hint) and `pet.js:526` (welcome bubble) ran on every start.
**Fix:** one-time flags in `config.hints`, exposed through `get_about().welcome` and
`mark_hint_shown()`.

### M16. `set_config` wipes nested settings
`api.py:419-426`. A flat `dict.update` with `{"update": {"channel": "beta"}}` drops
`autoCheck`/`autoDownload`.
**Fix:** `_deep_merge`.

### M17. A locked exe fails the update silently
`main.py:421-423`. `api.apply_update()` returning `False` produced no feedback at all.
**Fix:** the failure reason from the update state is pushed as an error bubble.

### M18. The update check had no cache and an "unlimited" budget
`updater.py` (no cache). The startup check, "check update", "update now" and the console all
hit GitHub independently; three clicks could burn the anonymous rate limit.
**Fix:** 60 s TTL cache (`clear_cache()`, `use_cache=False` for tests) and an 8 s timeout.

---

## 3. Minor

| # | Location (v0.4.0) | Problem | Fix |
|---|---|---|---|
| m1 | `pet.css:61` | badge glow used `currentColor` (inherited black) | explicit colour |
| m2 | `pet.css:107`, `console.css:137,152` | `word-break: break-all` split English words mid-character | `overflow-wrap: anywhere` |
| m3 | `console.css:174` | progress fill had no visible track | `.progress-track` |
| m4 | `pet.css:137-152` | 9 menu buttons of unequal height | `min-height` + flex centring |
| m5 | `pet.js:524` | `fetchAbout()` result used before the bridge is ready | guarded `bridge()` helper |
| m6 | `console.js:206,218` | modal `alert()` for voice errors (blocks the webview) | inline status text |
| m7 | `state_server.py:186-189` | `stop()` never closed the socket / joined the thread | `server_close()` + `join()` |
| m8 | `win32_utils.py:209` | `CreateMutexW` restype defaulted to `c_int` (handle truncation on x64) | explicit `HANDLE` prototypes |
| m9 | `config.py:30,76` | `petScale` defined twice | single definition |
| m10 | `config.py:25` | module-level `CONFIG_PATH` frozen at import (untestable) | `config_path()` resolved per call |
| m11 | `api.py:145-160` | `get_about()` re-probed the LAN IP every 2 s poll | `netinfo` cache (30 s) |
| m12 | `FloatingPetService.kt:154-163` | the Android pet could be dragged fully off-screen and was restored there | clamp to `WindowMetrics`, clamp the saved position |
| m13 | `FloatingPetService.kt:190` | edge-snap used `displayMetrics` only | same `screenBounds()` helper |
| m14 | `UpdateInstaller.kt:59` | `setDestinationUri(file://…)` fails on some Android 10+ builds / needs storage permission on older ones | `setDestinationInExternalFilesDir` |
| m15 | `UpdateInstaller.kt:55` | `getExternalFilesDir(null)` can be null | null-safe `updatesDir()` |
| m16 | `UpdateInstaller.kt:100` | `FileProvider.getUriForFile` could throw uncaught | try/catch |
| m17 | `MainActivity.kt:542-551` | Compose state mutated from a `Thread {}` | post to the main handler |
| m18 | `MainActivity.kt:567` | `downloadApk()` exceptions crashed the click | try/catch + message |
| m19 | `MainActivity.kt:249-259` | receiver unregistered without a guard | `unregisterQuietly` |
| m20 | `LinkClient.kt:330` | `hello` sends no token, the desktop logs a warning on every connect | left as-is (v1 policy is log-only); documented |
| m21 | `ws_server.py:171` | the v1 token is logged but not enforced | left as-is by protocol policy (roadmap item) |

Deliberately not changed (out of scope / would break a policy):

- **WS token enforcement** — `PROTOCOL.md` states v1 only logs; enforcing it now would drop
  every existing phone (the Android client cannot send a token yet).
- **Android voice wake** — still degrades gracefully until the sherpa-onnx AAR is bundled.
- **Release workflow** — unchanged; prerelease-first policy untouched.

---

## 4. New features (convenience / layout / performance)

1. **"my ip" / 我的 IP / 配對** command → replies with `LAN IP: … · Port: 47826`, so pairing a
   phone no longer requires `ipconfig`.
2. **Pairing card in the console** with a one-tap **Copy** of `ip:port` (and the same copy
   button in the pet's Settings).
3. **Copy diagnostics** (console + pet About) — local-only support bundle for bug reports.
4. **Console keyboard shortcuts**: `Ctrl+R` refresh, `Ctrl+K` focus the command box.
5. **Command suggestions** (`<datalist>`) in the console command box.
6. **Console-on-start toggle** in both UIs, first-launch-only default.
7. **"open console" / "hide pet" / "show pet" / "cancel update"** voice/manual intents.
8. **Approval pinning + auto-expiry** (robustness for agent approvals).
9. **Cancellable Android APK download** with real status/reason reporting.
10. **Android release notes** panel (parity with the desktop About panel).
11. **DPI auto-fit** and fluid panels (fixes the "panels overflow at 150 %" complaint).
12. **Multi-monitor aware** dragging/position restore.
13. **Reduced-motion support** for the pet animation.
14. **Update-check caching** (fewer anonymous GitHub requests, instant repeats).

---

## 5. Verification

```
python desktop-win/tests/test_logic.py
→ 116 passed / 0 failed     (was 59)
```

New coverage: five-place version sync, atomic/concurrent config saves + legacy migration,
multi-monitor clamping, duplicate-bubble merging, DND/phone forwarding, updater asset
picking, update cache, self-update guards (non-frozen refusal, tag sanitising), pairing
text, hook event mapping, bilingual patterns and intent-shadowing pairs.

`py_compile` is clean for every desktop Python file; `node --check` is clean for
`pet.js`/`console.js`; every element id referenced by the console JS exists in
`console.html`.

---

## 6. Second review round (cross-agent findings, merged into this branch)

A second, independent review agent audited the same v0.4.0 codebase. Its findings that the
first round had **not** covered were verified against this branch and fixed here; the
overlapping items (console `.hidden` conflict, `RECEIVER_EXPORTED`, debug-APK picking,
rollback on failed swap, atomic config saves, multi-monitor guard, approval pinning,
DPI auto-fit, `unmute`, duplicate-bubble merge) were already addressed above.

### S1 (Critical). Every agent hook POST failed with 401
`phantom_hook.py:22-48` vs `config.py:101-103` / `state_server.py:118-130`.
`config.py` generates a random `token` on first launch and the state server rejects every
POST without a matching `X-Phantom-Token` header — but `phantom_hook.py` never read or sent
the token, so **every** agent state push was silently dropped.
**Fix:** the hook resolves the same `config.json` path as `phantomshade.config.data_dir`
(`%LOCALAPPDATA%/PhantomShade`, else `~/.phantomshade`), reads the token and sends
`X-Phantom-Token` on every POST.

### S2 (Critical). The approval hook timed out in 0.4 s
`phantom_hook.py:22` (`TIMEOUT_S = 0.4` shared by `/state`, `/health` **and** `/approval`).
The server blocks up to 42 s waiting for an Allow/Deny decision; the hook gave up after
0.4 s, so no high-risk command could ever be approved.
**Fix:** `/state` and `/health` keep the fast 0.4 s timeout (never block the agent); the
`/approval` call uses a dedicated `APPROVAL_TIMEOUT_S = 45.0` (> the server's 42 s window).

### S3 (Critical). Command reply bubbles vanished within one frame
`commands.py:87-97` + `pet.js:33`.
`handle()` pushed the reply bubble and *then* `set_state("idle")`; the frontend hides the
bubble on an idle state push, so every command reply flashed and disappeared.
**Fix:** `handle()` returns to idle **before** pushing the reply (pinned by a test that
asserts the call order).

### S4 (Major). The bubble-duration setting had no effect
`state_server.py:218` + `commands.py:98`.
`push_bubble` hardcoded `ttl_ms=8000` and the command replies hardcoded `7000`; the
Settings slider (`bubble.ttlSec`, 3-20 s) changed nothing.
**Fix:** `ttl_ms=None` (the new default) resolves from `bubble.ttlSec`; command replies use
the same setting. Explicit values (0 = persistent progress bubbles, fixed notice
durations) are preserved verbatim (pinned by tests).

### S5 (Major). Command replies reached the phone twice
`commands.py:89-94`.
`push_bubble` already forwards `bubble.notify` to the phone via
`StateServer.on_message → ws.broadcast_message`; `handle()` broadcast the same message
again explicitly, so the phone notified/rang on every command.
**Fix:** the explicit `ws.broadcast` removed (pinned by a test).

### S6 (Major). A blocking voice command stalled the whole WS server
`ws_server.py:184-186`.
`on_command` ran inline in the asyncio event loop; `webbrowser.open` / clipboard /
subprocess intents froze heartbeats and every other message for all connected phones.
**Fix:** dispatched via `loop.run_in_executor(None, ...)`; the ack reflects success/failure.

### S7 (Major). Android APK installed without checksum verification
`UpdateInstaller.kt` (no sha256 code) + `UpdateChecker.kt:31-42`.
CI publishes a `.sha256` sidecar for every asset, but the Android installer never fetched
or compared it (the desktop updater does).
**Fix:** `UpdateChecker` exposes `sha256Url` (sidecar matching the chosen APK) and caches
the last check; `UpdateInstaller` streams the staged APK through `MessageDigest`, compares
against the sidecar, and deletes the download on mismatch before the installer opens.

### S8 (Major). Android download progress overflowed past 21 MB
`UpdateInstaller.kt` progress query.
`bytesSoFar * 100 / total` used `getInt`; once the APK passed `Int.MAX_VALUE / 100`
(21.47 MB) the percent went negative.
**Fix:** `getLong` columns and Long arithmetic.

### S9 (Minor). Self-update downloaded from any host in the release JSON
`self_update.py` (no host check).
The exe/sha256 URLs come from the GitHub API today, but nothing validated the host before
streaming a binary over it and swapping it for the running exe (PhantomCheck enforces an
allowlist for the same flow).
**Fix:** `_assert_allowed_url` restricts downloads to GitHub-owned hosts
(`github.com`, `githubusercontent.com`, `githubassets.com`, `github-releases.com`)
(pinned by tests).

### Verification (second round)

```
python desktop-win/tests/test_logic.py
→ 126 passed / 0 failed     (was 116)
```

New coverage: hook token discovery + approval timeout window, idle-before-bubble ordering,
reply TTL from settings, no duplicate phone broadcast, `ttl_ms=0` persistence, download
host allowlist.
