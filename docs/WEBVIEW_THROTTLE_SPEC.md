# WebView2 Background Memory & CPU Throttling Spec (#78)

> **繁體中文摘要**：本規格定義 PhantomShade 桌面端（SPA 主視窗與懸浮桌寵視窗）於背景最小化、螢幕鎖定或頁籤隱藏時的 CPU / 記憶體節流標準。目標為待機常駐 **平均 CPU < 1%** 與 **RAM < 250 MB**。

---

## 1. Resource Governance Budgets / 資源治理上限

| Metric / 指標 | Budget / 上限 | Scope / 涵蓋範圍 | Reference / 依據 |
|---|---|---|---|
| Idle Mean CPU (`mean_cpu_pct`) | `< 1.0%` | `PhantomShade.exe` + WebView2 renderers | `#78`, `scripts/measure_idle_cpu.py` |
| Resident Memory (`max_ram_mb`) | `< 250 MB` | Main SPA window + resident pet + HTTP/WS | `AGENTS.md` Performance Governance |
| Cold Start to Splash/Pet | `< 8.0 s` | PyInstaller single-file unpack + Win32 splash | `AGENTS.md` (`#39`) |

---

## 2. Visibility-Aware Timer Contract (`document.hidden` / `visibilitychange`)

All polling timers in `desktop-win/ui/**` MUST follow one of three patterns:

1. **Zero Polling (`app.js`)**: The SPA shell orchestrator (`ui/app.js`) uses push/event callbacks (`refreshShellState()` on user action and `i18n.changed` events) with **zero** `setInterval` background loops.
2. **Visibility-Aware Wrapper**: Background UI refresh timers check `if (document.hidden) return;` on each tick, pause polling while hidden, and trigger an immediate refresh upon `visibilitychange` when `!document.hidden` (implemented in `ui/console.js:154,683-696`).
3. **Scoped Page-Unmount Cleanup**: SPA page modules (`ui/pages/*.js`) register timers inside `mount(stage, ctx)` ONLY when the user actively views that tab, and **must** return an `unmount()` function calling `clearInterval(...)` so switching tabs destroys timers immediately (`test_shell1_v080.py` 100x mount stress test verifies 0 leaked timers).

### 2.1 Audited Timer Inventory (`desktop-win/ui/**`)

| File | Timer Purpose | Interval | Visibility / Lifecycle Policy |
|---|---|---|---|
| `ui/app.js` | SPA Shell | None | Event-driven only (0 intervals) |
| `ui/console.js` | Legacy console sync | `2000 ms` | Guards with `if (!a \|\| document.hidden) return;` + `visibilitychange` resume |
| `ui/pages/voice-macros.js` | Live Mic VU meter (`100 ms`) + transient hot-reload status poll | `100 ms` / `1000 ms` | VU meter active ONLY on `voice-macros` tab; both timers cleared in `unmount()`; reload poll self-clears when `restarting` ends. **S1/S3 follow-up**: wrap VU tick with `if (document.hidden) return;` (`@visibility-exempt: legacy-active-tab-only`). |
| `ui/pages/pairing.js` | Paired devices & audit refresh | `6000 ms` | Active ONLY on `link` tab; cleared in `unmount()`. **Follow-up**: gate on `document.hidden`. |
| `ui/pages/skin-studio.js` | Pomodoro countdown | `5000 ms` | Active ONLY on `pet-skins` tab; cleared in `unmount()`. **Follow-up**: gate on `document.hidden`. |
| `ui/pet.js` | Update download progress poll | `1000 ms` | Transient: starts ONLY during active `download_update()`, clears itself on `ready`/`error`/`idle`. |
| `ui/mini_dock.html` | Mini dock state sync | `2500 ms` | Active ONLY while Mini Dock popup is open. **Follow-up**: add `if (document.hidden) return;`. |
| `ui/floating_chat.html` | AI streaming reply poll | `250 ms` | Transient: starts ONLY while `chatState.streaming` is true, self-clears when streaming ends/errors and on `beforeunload` (`@visibility-exempt: transient-streaming-only`). |
| `ui/pages/assistant.js` | AI assistant streaming reply poll | `1000 ms` | Transient: starts ONLY while `chatState.streaming` is true, `stopPoll()` on stream end / error / `unmount()` (`@visibility-exempt: transient-streaming-only`). |
| `ui/toast.html` | Toast auto-dismiss countdown | `100 ms` | Transient: starts ONLY while a toast is showing; `clearCountdown()` on expire/dismiss/hover-pause (`@visibility-exempt: transient-toast-only`). |
| `ui/widget_card.html` | Widget card state + clock refresh | `5000 ms` / `15000 ms` | Dedicated always-visible widget popup window (no SPA tab switching, no `unmount()` hook). **S2 follow-up**: gate both ticks on `document.hidden`. |

> Any **new** `setInterval` introduced in `desktop-win/ui/**/*.js` without `document.hidden` / `visibilityState` guarding (or an explicit `// @visibility-exempt: <reason>` comment) fails `Test78WebViewThrottleGuardAndIdleSampler` in CI.

---

## 3. Floating Pet Idle Frame-Rate & Animation Downscaling

When `ui.animMode` is `"power_saver"` OR `document.hidden` is true OR the pet enters `"sleeping"` after `idleSleepMin`:

- CSS keyframe animations (`float`, `pulse`, halo glow) switch to reduced-frequency or static states (`[data-anim-mode="power_saver"]` in `app.css` / `pet.css`).
- Sprite-sheet `requestAnimationFrame` loops pause when `document.hidden === true` and throttle to target frame rate (`fps` capped when idle/sleeping) rather than spinning at 60 Hz continuously.
- Closing or minimizing the Main SPA window with `ui.closeBehavior = "minimize_to_tray"` hides the WebView2 window (`win.hide()`), letting Edge WebView2 automatically engage Chromium background occlusion throttling (`visibilityState === "hidden"`).

---

## 4. Measuring Idle CPU & RAM (`scripts/measure_idle_cpu.py`)

Run after launching the packaged `PhantomShade.exe` (or `python desktop-win/main.py`) and letting it settle in idle state (Main SPA minimized to tray or resting, voice wake idle, no active update download) for 30 seconds:

```powershell
# Windows (includes WebView2 child renderers)
python scripts/measure_idle_cpu.py --name PhantomShade --include-children --duration 30 --interval 1.0 --budget-cpu 1.0 --budget-ram-mb 250
```

```bash
# Offline test / synthetic budget verification
python scripts/measure_idle_cpu.py --mock-samples '[{"cpu":0.3,"ram_mb":145},{"cpu":0.5,"ram_mb":148}]'
```

### Pass Criteria / 通過標準

- `mean_cpu_pct <= 1.0%` across the 30s idle window
- `max_ram_mb <= 250.0 MB` total working set
- Exit code `0` from `scripts/measure_idle_cpu.py`
