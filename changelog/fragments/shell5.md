# Shell 5 — Android 工程成熟度與基礎設施整合 / Android Engineering Maturity & Infrastructure

## 繁體中文（台灣）

### 新增（Added）
- **#51 集中式權限中心（`PermissionHubActivity`）**：一站式檢測懸浮視窗、麥克風、通知、忽略電池最佳化、安裝未知來源與單 App 語言，提供一鍵跳轉系統設定（皆附 `package:` URI）與小米 MIUI/HyperOS 背景彈出及自啟動文字引導。
- **#52 主頁系統健康橫幅（`SystemHealthBanner`）**：於主頁頂部自動檢測懸浮權限、離線語音模型狀態（經 prefs/檔案檢查）、電池最佳化與通知權限，全部健康時自動隱藏，異常時可一鍵前往權限中心或於本次 session 暫時收合。
- **#53 多層背景保活與看門狗（`service/`）**：新增 15 分鐘 `HeartbeatWorker`（WorkManager）、10 分鐘 `WatchdogReceiver`（`MY_PACKAGE_REPLACED` + `AlarmManager`）與螢幕喚醒 `ScreenStateReceiver`，嚴格尊重使用者開關並保持 `BootReceiver` 不回歸。
- **#54 Room 本地資料庫（`data/`）**：導入 `AppDatabase`（`exportSchema=true`）與 `LinkCommand`、`VoiceHistory`、`PushedItem`、`PendingCommand` 四張表、DAO、`ShadeRepository` 介面契約與 `DbMaintenance`（90 天清理、JSON 匯出、WAL checkpoint + VACUUM）。
- **#55 Android Keystore 加密儲存層（`security/SecureStore.kt`）**：以 `EncryptedSharedPreferences`（`AES256_GCM` MasterKey）加密保存配對 Bearer Token、TLS 憑證指紋與 `deviceId`，內建明文自動遷移清除與 Keystore 損毀自癒（`resetCorruptedStore`）。
- **#56 自適應應用程式圖示與通知列小圖示**：補齊向量前景 `ic_launcher_foreground.xml`、品牌底色 `#121722`、`mipmap-anydpi-v26/ic_launcher(_round).xml` 與白色單色通知圖示 `ic_stat_shade.xml`。
- **#57 深淺色資源與 Android 12+ 動態取色**：補齊 `values/colors.xml`、`values-night/colors.xml`、`values-v31/dimens.xml`；支援三態主題（跟隨系統／淺色／深色）與 Android 12+ Material You 動態取色開關。
- **#58 Android 13+ 單一 App 語言設定**：新增 `res/xml/locales_config.xml`、`AppLocaleHelper` 與設定頁語言切換（跟隨系統／English／繁體中文），雙語字串完整對齊。
- **#59 頁面轉場動畫與骨架屏載入狀態**：集中動畫常數於 `ShadeMotion`，`AppRoot` 分頁切換改用 spring 曲線，並新增 draw-phase shimmer 骨架屏 `Skeleton.kt`（mDNS 掃描與語音模型初始化載入態）。
- **#60 設定頁結構化目錄與即時搜尋**：新增 `SettingsCatalog` 並重構 `SettingsScreen`，整合 6 大分類（外觀／連線／語音／保活／更新／關於）與頂部即時搜尋列。
- **#61 主畫面桌面小工具（`widget/`）**：新增三款桌面小工具（懸浮桌寵切換、語音指令觸發、桌面連線狀態＋最近 2 個巨集快捷按鈕）與 `WidgetUpdater` 統一防抖／定時刷新。
- **#62 標準 Gradle Wrapper 與依賴管理優化**：補齊 Gradle 8.11.1 Wrapper（相容 AGP 8.7.3）並優化 `gradle.properties`；於 `app/build.gradle` 接線 `deps_shell1/2/3.gradle` 依賴收集迴圈。
- **#63 ProGuard / R8 規則與正式簽章配置**：開啟 release `minifyEnabled` + `shrinkResources`，補齊 sherpa-onnx JNI / Room / Security Crypto / OkHttp / WorkManager 混淆規則，並支援環境變數驅動正式簽章（未設定時 fallback debug key 並記錄提示）。
- **#65 Android Compose UI / E2E Smoke Tests**：新增 `androidTest/.../e2e/` 測試套件（`TestSupport`、`AppNavigationSmokeTest`、`PermissionHubSmokeTest`、`SettingsPersistenceSmokeTest`、`LinkScreenSmokeTest`）。
- **#70 隱私權與安全政策文件**：新增中英雙語 `PRIVACY.md`、`SECURITY.md`、`DISCLAIMER.md`。

### 修復（Fixed）
- **#87 更新下載網域白名單**：`UpdateChecker` 與 `UpdateInstaller` 對 `apkUrl` / `sha256Url` 強制檢查 GitHub 官方 HTTPS 網域白名單（`github.com`、`githubusercontent.com`、`githubassets.com`、`github-releases.com`），不符即拒絕下載。
- **#88 通知權限請求分流**：`MainActivity` 對 `POST_NOTIFICATIONS` 導入 `shouldShowRequestPermissionRationale` 分流，永久拒絕後不再重複彈窗，改由健康橫幅與權限中心引導。

---

## English

### Added
- **#51 Centralized Permission Hub (`PermissionHubActivity`)**: One-stop status inspection and package-URI system settings deep-links for Overlay, Microphone, Notifications, Battery Optimization, Unknown App Sources, and Per-App Language, plus MIUI/HyperOS Autostart & Background Pop-up guidance.
- **#52 Home System Health Banner (`SystemHealthBanner`)**: Automatically surfaces revoked overlay permission, missing offline voice models (via prefs/files check), battery restrictions, and denied notifications below TopAppBar; auto-hides when healthy and supports session dismiss.
- **#53 Multi-Layer Keep-Alive & Watchdog (`service/`)**: Added 15-min `HeartbeatWorker` (WorkManager), 10-min `WatchdogReceiver` (`MY_PACKAGE_REPLACED` + `AlarmManager`), and debounced `ScreenStateReceiver`, strictly honoring user opt-in while preserving `BootReceiver` behavior.
- **#54 Room Local Database (`data/`)**: Added `AppDatabase` (`exportSchema=true`) with `LinkCommand`, `VoiceHistory`, `PushedItem`, and `PendingCommand` tables, DAOs, `ShadeRepository` contract, and `DbMaintenance` (90-day pruning, JSON export, safe WAL checkpoint + VACUUM).
- **#55 Android Keystore Encrypted Store (`security/SecureStore.kt`)**: Encrypted storage for pairing Bearer token, TLS certificate fingerprint, and `deviceId` via `EncryptedSharedPreferences` (`AES256_GCM`), with automatic plaintext migration/wiping and Keystore corruption recovery (`resetCorruptedStore`).
- **#56 Adaptive App Icons & Status Icon**: Added vector ghost foreground, `#121722` brand background, `mipmap-anydpi-v26/ic_launcher(_round).xml`, and monochrome white `ic_stat_shade.xml`.
- **#57 Night Resources & Android 12+ Dynamic Color**: Added `values/colors.xml`, `values-night/colors.xml`, `values-v31/dimens.xml`, tri-state theme mode (`system`/`light`/`dark`), and Android 12+ Material You dynamic color toggle.
- **#58 Android 13+ Per-App Language**: Added `res/xml/locales_config.xml`, `AppLocaleHelper`, and in-app language picker (`System`/`English`/`繁體中文`) with full bilingual string coverage.
- **#59 Motion Specs & Shimmer Skeletons**: Centralized spring/decay curves in `ShadeMotion`, switched `AppRoot` tab transitions to spring physics, and added draw-phase shimmer skeletons (`Skeleton.kt`) for mDNS scanning and voice model initialization.
- **#60 Structured Settings Catalog & Search**: Added `SettingsCatalog` and refactored `SettingsScreen` into 6 categories (Appearance / Link / Voice / Keep-alive / Updates / About) with real-time search.
- **#61 Home Screen App Widgets (`widget/`)**: Added 3 home-screen widgets (Floating Pet toggle, Voice Command trigger, Desktop Link status + 2 recent macro shortcuts) coordinated by `WidgetUpdater`.
- **#62 Standard Gradle Wrapper & Build Optimization**: Added Gradle 8.11.1 wrapper (AGP 8.7.3 compatible), optimized `gradle.properties`, and wired the `deps_shell1/2/3.gradle` collector loop in `app/build.gradle`.
- **#63 ProGuard / R8 Hardening & Release Signing**: Enabled release `minifyEnabled` + `shrinkResources`, expanded R8 rules for sherpa-onnx JNI / Room / Security Crypto / OkHttp / WorkManager, and added env-var-driven release signing with debug-key fallback.
- **#65 Android Compose UI / E2E Smoke Tests**: Added `androidTest/.../e2e/` smoke test suite (`TestSupport`, `AppNavigationSmokeTest`, `PermissionHubSmokeTest`, `SettingsPersistenceSmokeTest`, `LinkScreenSmokeTest`).
- **#70 Privacy & Security Policies**: Added bilingual `PRIVACY.md`, `SECURITY.md`, and `DISCLAIMER.md`.

### Fixed
- **#87 Update Download Domain Allowlist**: Enforced GitHub HTTPS host allowlist (`github.com`, `githubusercontent.com`, `githubassets.com`, `github-releases.com`) in `UpdateChecker` and `UpdateInstaller` for both `apkUrl` and `sha256Url`.
- **#88 Notification Permission Rationale Branching**: Added `shouldShowRequestPermissionRationale` handling in `MainActivity` so permanently denied `POST_NOTIFICATIONS` stops auto-prompting and defers to PermissionHub.
