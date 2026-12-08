# PhantomShade Android E2E Smoke Test Plan (#65, #83)

> **繁體中文說明**：本文件定義 PhantomShade Android 端的自動化 UI Smoke Test 規格（涵蓋既有的 v0.7.0 四份基礎測試與 v0.8.0 新增的五份測試規格）以及通用 ADB Smoke 執行腳本 [`scripts/smoke_android.sh`](../scripts/smoke_android.sh) 使用規範。`.kt` 實機 Instrumentation 測試實作由 **Shell 5** 在 `android-app/app/src/androidTest/` 落地，本檔為跨殼驗收與錄製的唯一準據。

---

## 1. Existing Baseline Smoke Suites (Shell 5, v0.7.0)

Already committed under `android-app/app/src/androidTest/java/com/hwanshen/phantomshade/e2e/`:

| Test Class | Scope | Status |
|---|---|---|
| `TestSupport.kt` | Deterministic SharedPreferences seeding (`seedBaselinePrefs`), `waitForText` helper | Delivered (v0.7.0) |
| `AppNavigationSmokeTest.kt` | 3-tab / navigation transitions (`Pet -> Link -> Settings -> Pet`) | Delivered (v0.7.0) |
| `LinkScreenSmokeTest.kt` | Pairing host/port fields, QR button presence, audit section | Delivered (v0.7.0) |
| `PermissionHubSmokeTest.kt` | Permission hub checklist items and action intents | Delivered (v0.7.0) |
| `SettingsPersistenceSmokeTest.kt` | Settings toggle persistence across `ActivityScenario.recreate()` | Delivered (v0.7.0) |

---

## 2. v0.8.0 New E2E Smoke Specifications (5 Suites — S5 Implementation Contract)

Target directory: `android-app/app/src/androidTest/java/com/hwanshen/phantomshade/e2e/`

### Suite 1: `BentoHomeSmokeTest.kt` (BentoHome)

- **Preconditions**:
  - `TestSupport.seedBaselinePrefs(onboarded = true)`
  - Seed mock/empty Room state (0 paired hosts or disconnected state) so tests run offline with zero network I/O.
- **Steps**:
  1. Launch `MainActivity`.
  2. Wait for Home Bento overview header / connection status pill (`Offline` / `Waiting`).
  3. Verify all primary Bento cards render without overlap or clipping (Connection Hero card, Resident Pet toggle card, Voice Wake card, Today Activity / Notes & Todo summary card).
  4. Toggle the Floating Pet Resident switch (or click quick state preview chip) and assert visual state feedback updates without crashing.
  5. Scroll vertically (`performScrollTo`) to verify bottom Bento cards remain reachable on 1080×2400 (Poco F7) and narrow viewports.
- **Expected Result**: All Bento cards displayed, zero unhandled exceptions, scroll & toggle responsive within 5 s.

### Suite 2: `SearchOverlaySmokeTest.kt` (SearchOverlay)

- **Preconditions**:
  - `TestSupport.seedBaselinePrefs(onboarded = true)`
  - Seed sample macros / commands in local state so filter hits are deterministic.
- **Steps**:
  1. Launch `MainActivity` and tap the global top search / command pill (`⚡` / Search icon) to open the Search Overlay modal/sheet.
  2. Assert search input receives focus and initial command/navigation suggestions are shown.
  3. Type query `"settings"` (or localized equivalent via `TestSupport.str(...)`) into the search field.
  4. Verify filtered list narrows to matching destination / commands; clear query and enter an unknown string `"zzzz_no_match"` and assert empty-state placeholder displays cleanly (never blank/crash).
  5. Press system Back or Close button to dismiss overlay; verify underlying screen remains intact.
- **Expected Result**: Search Overlay opens, filters deterministically, renders empty state on 0 hits, and dismisses cleanly.

### Suite 3: `NotesTodoSmokeTest.kt` (NotesTodo)

- **Preconditions**:
  - `TestSupport.seedBaselinePrefs(onboarded = true)`
  - Isolate or clear Room database tables (`notes`, `todos`) in `@Before` / `@After` so test entries never pollute production state.
- **Steps**:
  1. Navigate to the Notes & Todos screen/tab (or open via Bento quick action).
  2. Create a new Note (`"Smoke note v0.8.0"`) and verify it appears in the list; toggle Pin state and verify pinned state persists across `ActivityScenario.recreate()`.
  3. Switch to Todos section/filter, add a Todo (`"Verify Poco F7"`), verify unchecked state, then tap checkbox to mark Done (`done = true`).
  4. Recreate `MainActivity` (`scenario.recreate()`) and assert both the Note and completed Todo remain persisted in Room.
  5. Delete the created test items in cleanup.
- **Expected Result**: Full Create / Toggle / Pin / Room-persistence cycle succeeds cleanly offline.

### Suite 4: `ThemeAndLocaleSmokeTest.kt` (ThemeAndLocale)

- **Preconditions**:
  - `TestSupport.seedBaselinePrefs(onboarded = true)`
  - Start in known default theme (`dark`) and locale (`en` or `zh-TW`).
- **Steps**:
  1. Launch `MainActivity` and navigate to Settings.
  2. Switch color mode (`Dark -> Light -> System`) and background preset; assert theme state updates and survives `scenario.recreate()`.
  3. Switch app locale (`English <-> 繁體中文`) via the in-app language selector (`AppLocaleHelper`).
  4. Verify navigation tab labels and section titles immediately reflect the newly selected locale (compare against localized `Context` resources, no hardcoded text).
  5. Verify zero raw i18n keys or blank labels remain after switching back.
- **Expected Result**: Theme and locale updates apply cleanly across Compose recomposition and recreate cycles.

### Suite 5: `HighContrastSmokeTest.kt` (HighContrast)

- **Preconditions**:
  - `TestSupport.seedBaselinePrefs(onboarded = true)`
- **Steps**:
  1. Launch `MainActivity`, open Settings -> Appearance, and enable **High Contrast (WCAG AAA)** toggle in both **Dark** and **Light** modes.
  2. Capture semantic tree / verify primary headings, muted hints, status badges, and switches remain visible (`assertIsDisplayed()`) across Home, Link, and Settings screens.
  3. Recreate `MainActivity` (`scenario.recreate()`) and verify High Contrast toggle remains enabled and theme tokens stay active.
  4. Verify accessibility / content descriptions exist on icon-only controls (`AccessibilityChecks` / semantics assertion).
- **Expected Result**: High-contrast mode persists across recreation and maintains readable contrast on all screens in both Light and Dark modes.

---

## 3. Recording & Artifact Guidelines (Local Device / Emulator)

When running E2E smoke tests on a real device (e.g., **Xiaomi Poco F7**) or Android Emulator:

1. **Pre-run clean state**: Ensure target device screen is unlocked, animations optional (`window_animation_scale 0.5` for deterministic Espresso timing), and Wi-Fi / airplane-mode expectations match the suite (all 5 suites above run 100% offline).
2. **Video recording** (optional for PR evidence):
   ```bash
   adb shell screenrecord --time-limit 120 /sdcard/phantomshade_e2e_v080.mp4 &
   REC_PID=$!
   cd android-app && ./gradlew :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.package=com.hwanshen.phantomshade.e2e
   kill -INT $REC_PID || true
   sleep 2
   adb pull /sdcard/phantomshade_e2e_v080.mp4 /tmp/phantomshade-android-smoke/
   ```
3. **Required Failure Evidence**: Preserve `logcat.txt` (filtered for `AndroidRuntime`, `FATAL EXCEPTION`, `ANR in com.hwanshen.phantomshade`) and test report HTML (`android-app/app/build/reports/androidTests/connected/index.html`).

---

## 4. Generic ADB Smoke Script (`scripts/smoke_android.sh`)

> **CI Policy**: `scripts/smoke_android.sh` is for **local / real-device validation only** and is NOT executed inside `.github/workflows/build.yml` (which runs unit tests `:app:testDebugUnitTest` + `assembleDebug` / `assembleRelease` without an emulator).

Usage:

```bash
# 1. Inspect planned commands without device attached
./scripts/smoke_android.sh --dry-run

# 2. Install Debug APK and run 60-event smoke + crash scan on connected Poco F7
./scripts/smoke_android.sh --apk android-app/app/build/outputs/apk/debug/app-debug.apk

# 3. Target a specific ADB serial without Monkey stress events
./scripts/smoke_android.sh --serial <DEVICE_SERIAL> --no-monkey
```

Pass condition: exits `0`, app launches `MainActivity`, and `logcat.txt` contains zero `FATAL EXCEPTION`, `AndroidRuntime`, or `ANR in com.hwanshen.phantomshade` entries.

---

## 5. Shell 5 / Shell 6 Acceptance Handoff Matrix

| Suite ID | Required Spec (Shell 6) | Target `.kt` File (Shell 5) | Covered Scenarios |
|---|---|---|---|
| `BentoHome` | §2 Suite 1 | `e2e/BentoHomeSmokeTest.kt` | Bento card render, resident toggle, scroll |
| `SearchOverlay` | §2 Suite 2 | `e2e/SearchOverlaySmokeTest.kt` | Open palette/overlay, filter hits, empty state, dismiss |
| `NotesTodo` | §2 Suite 3 | `e2e/NotesTodoSmokeTest.kt` | Note pin + Todo complete + Room recreate persistence |
| `ThemeAndLocale` | §2 Suite 4 | `e2e/ThemeAndLocaleSmokeTest.kt` | Dark/Light/System + EN/zh-TW live & recreate switch |
| `HighContrast` | §2 Suite 5 | `e2e/HighContrastSmokeTest.kt` | WCAG AAA High Contrast in Dark & Light modes |
