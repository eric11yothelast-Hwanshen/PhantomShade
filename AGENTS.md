# AGENTS.md — PhantomShade AI 協作開發規範

本倉庫由多位 AI agent 與人類協作者共同開發。所有協作者必須遵守本文件規範，並與 [`AGENT_REVIEW_BRIEF.md`](AGENT_REVIEW_BRIEF.md) 互為參照（無矛盾，兩者皆須遵守）。

## 角色分工

| Agent | 負責範圍 | Branch 前綴 |
|---|---|---|
| Google Antigravity | 主要功能開發、大型重構、新模組、桌面整合與工程治理 | `feature/` |
| OpenCode | 小型修改、bug 修正、文件與樣式微調 | `fix/`、`docs/` |
| Vibe（管理對話） | 任務規劃、分派、code review、PR 合併與倉庫管理 | —（不直接寫程式） |

## 鐵則（違反 = PR 直接退回）

1. **絕不提交機密**：API key、密碼、token、簽章 keystore（`.jks`）一律不得寫入任何檔案。CI 透過 `security.yml`（gitleaks）自動阻擋。
2. **一任務一 branch，嚴禁直推 `main`**：不同 agent 不得推到彼此 branch；所有變更一律透過 PR 合併。
3. **UI 字串紀律**：
   - **Windows 桌面端**：支援多命名空間 `en`／`zh-TW` 雙語 i18n（出廠預設 `zh-TW` 並於首次啟動自動偵測系統語系，`desktop-win/phantomshade/i18n.py` 與 `desktop-win/ui/locales/<ns>.{en,zh-TW}.json`）；必須通過 `scripts/check_i18n_parity.py` 100% key 對齊與無裸 key 檢查。
   - **Android 端**：UI 字串一律抽離至 `res/values/strings.xml` / `res/values-zh-rTW/strings.xml`，不得在 `.kt` 硬寫自然語言字面。
4. **雙語指令只增不減政策**：`commands.py` 的指令匹配必須同時保留既有中文與英文片語（例如「找手機」與 `"find my phone"`），只准新增、嚴禁刪除既有語言規則（見 `AGENT_REVIEW_BRIEF.md`）。
5. **測試零副作用**：所有單元測試不得開啟真實瀏覽器、不得連外網、不得修改真實 `%LOCALAPPDATA%\PhantomShade`（所有 I/O 限於臨時目錄或記憶體 SQLite）。
6. **更新檢查靜默失敗、零遙測**：匿名請求 GitHub Releases，離線 / 403 / 429 靜默回傳 `None`；嚴禁加入任何遙測或雲端回傳。
7. **YAML 規範**：GitHub Actions `run:` 一律使用 block scalar（`run: |`），禁止單行含冒號+空格。
8. **既有測試只增不減**：`desktop-win/tests/test_logic.py` 只可擴充、嚴禁刪除既有斷言；所有 `test_*.py` 須保持獨立可通過。

## 多殼檔案所有權制度（v0.8.0 六殼並行架構）

為避免多 agent 同時修改核心檔案造成衝突，本倉庫自 v0.8.0 起採嚴格 **六殼所有權矩陣**，並由 Shell 1 基底預先凍結共用契約 `C1–C8`：

| 殼別 | 負責主題 | 專屬檔案範圍 |
|---|---|---|
| **Shell 1** | SPA 主殼基底、設定 Schema、Bridge 安全契約、TLS/WSS 連線、視覺與主題系統 | `desktop-win/main.py`、`build.spec`、`phantomshade/{api.py, config.py, config_schema.py, pet_windows.py, window_state.py, i18n.py, hotkey_manager.py, ws_server.py, mdns.py, netinfo.py, tls_cert.py, link_store.py, audit_log.py}`、`api_fragments/__init__.py`、`api_fragments/app_shell_api.py`、`ui/shared/bridge.js`、`ui/app.*`、`ui/titlebar.css`、`ui/pages/{home,settings}.js`、`ui/locales/{app,common,settings}.{en,zh-TW}.json`、`ui/palette.*`、`shared-protocol/types/**`、`tests/test_shell1_*.py` |
| **Shell 2** | 桌寵外觀、皮膚角色包生態、多寵行為、通知/Toast 與擴充頁面 | `win32_utils.py`、`skin_engine.py`、`pet_behavior.py`、`appearance.py`、`phantomshade/ext/pet_engine_ext.py`、`phantomshade/api_fragments/*_pet*.py`、`ui/pet.*`、`ui/pages/skin-studio.js`、`ui/widget_card.html`、`ui/toast.html`、`ui/locales/{pet,studio,notif}.{en,zh-TW}.json`、`tests/test_shell2_*.py` |
| **Shell 3** | 離線語音閉環（KWS/VAD/ASR/TTS）、指令巨集與 AI 對話管線 | `commands.py`、`voice_wake.py`、`asr_engine.py`、`tts_engine.py`、`voice_config.py`、`keywords_editor.py`、`model_downloader.py`、`macro_engine.py`、`phantomshade/ext/voice_macro_ext.py`、`ui/pages/voice-macros.js`、`tests/test_shell3_*.py` |
| **Shell 4** | 桌面系統整合、通知中心、工具/Hooks、系統匣同步、更新管線與診斷頁 | `state_server.py`、`updater.py`、`self_update.py`、`splash_window.py`、`display_guard.py`、`hooks_wizard.py`、`firewall_helper.py`、`qr_gen.py`、`phantomshade/ext/__init__.py`、`ui/console.*`、`ui/mini_dock.html`、`ui/pages/pairing.js`、`ui/locales/{console,link}.{en,zh-TW}.json`、`hooks/`、`tests/test_shell4_*.py` |
| **Shell 5** | Android App 全面架構（Bento 首頁、搜尋浮層、Room 筆記/待辦、Shizuku、Widgets 與 E2E `.kt`） | `android-app/**`（含 `src/androidTest/**/e2e/*.kt` 與 `deps_shellN.gradle` 整合） |
| **Shell 6** | 底層契約測試矩陣、協議 v2 Schema、雙語安裝包、CI 品質門檻與工程文件治理 | `scripts/{check_versions.py, check_i18n_parity.py, py_compile_all.py, measure_idle_cpu.py, smoke_android.sh}`、`.github/workflows/**`、`desktop-win/packaging/**`、`shared-protocol/schema/message-v2.json`、`shared-protocol/PROTOCOL.md`、`desktop-win/tests/{test_logic.py（僅擴充）, test_i18n_parity.py, test_protocol_v2_compat.py, test_shell6_v080.py, redact_rules.py}`、`docs/**`、`README*.md`、`ARCHITECTURE.md`、`AGENTS.md`、`AGENT_REVIEW_BRIEF.md`、`CONTRIBUTING.md` |

### 跨殼擴充與共用契約 (`C1–C8`)

1. **設定與遷移契約 (`C1` — `config_schema.py`)**：所有桌面設定鍵必須在 `SCHEMA_FIELDS` 註冊並經 `set_setting` / `set_settings_batch` 驗證與夾限；UI 讀寫鍵不可出現未宣告字面量。
2. **安全 Bridge 契約 (`C2` — `ui/shared/bridge.js`)**：所有 SPA 頁面呼叫 Python 一律使用 `safeBridgeCall` / `safeBridgeJson`（含 100ms 雙重就緒保護、8s 超時、3 次重試與 `log_front_error` 回寫）。
3. **API Facade 隔離契約 (`C3` — `api_fragments/`)**：各殼新增 JS Bridge 方法時於 `desktop-win/phantomshade/api_fragments/<name>.py` 實作 `install(api, register)`，嚴禁直接編輯 `api.py`。
4. **SPA 路由與搜尋提供者契約 (`C4` — `app.js`, `palette.js`)**：頁面透過 `PhantomApp.registerPage` 註冊並於 `unmount()` 清理計時器；搜尋項目透過 `PhantomPalette.registerProvider` 擴充。
5. **輔助視窗與多寵契約 (`C5` — `main.py`, `pet_windows.py`, `window_state.py`)**：Slot `1–3` 統一由 `PetWindowManager` 控管，輔助視窗經 `create_aux_window(id)` 開啟。
6. **協議 v2 與可插拔處理器契約 (`C6` — `ws_server.py`, `shared-protocol/`)**：新增跨端訊息型別經 `WsServer.register_handler` 掛載，並符合 `shared-protocol/schema/message-v2.json`（向後相容 v1、未知 type 安全忽略）。
7. **雙語資源契約 (`C7` — `i18n.py`, `ui/locales/`, `ext/__init__.py`)**：擴充選單名稱使用 `EXT_TITLE_I18N_KEY`，切換語系廣播 `"i18n.changed"` 並重建系統匣；所有命名空間須通過 `scripts/check_i18n_parity.py`。
8. **Android Gradle 依賴隔離契約 (`deps_shellN.gradle`)**：Android 新增依賴優先獨立於 `android-app/app/deps_shell<N>.gradle`。
9. **變更日誌片段契約 (`changelog/v0.8.0-shell<N>.md` / `changelog/fragments/`)**：各殼嚴禁在開發階段修改 `CHANGELOG.md` 與五處版號，統一由發佈整合輪彙整。

## 效能與資源治理目標

為維持輕量常駐體驗，所有桌面端變更須遵守以下治理上限（見 `docs/WEBVIEW_THROTTLE_SPEC.md`）：

- **背景待機 CPU 使用率上限**：`< 1.0%`（含 WebView2 子程序，使用 `scripts/measure_idle_cpu.py` 量測）。
- **常駐記憶體（RAM）上限**：`< 250 MB`（含 SPA 主視窗、WebView2 桌寵視窗、HTTP/WS 伺服器與待機狀態）。
- **冷啟動至首屏顯示時間**：`< 8 s`（PyInstaller 單檔啟動；前 3–6 s 由原生 Win32 Splash Screen `#39` 承接視覺回饋）。

## 發佈檢查清單（未完成前不得建立正式發佈）

1. **跨端版本全同步**：`desktop-win/phantomshade/version.py`、`desktop-win/phantomshade/__init__.py`、`android-app/.../Version.kt`、`android-app/app/build.gradle`（`versionName` + 遞增 `versionCode`）、`CHANGELOG.md` 最新段落、`desktop-win/packaging/PhantomShade.iss`（`MyAppVersion`）及前端 `get_about` / `get_shell_state` 回傳完全一致；執行 `python scripts/check_versions.py` 必須為 0。
2. **prerelease-first 雙階段發佈**：先推 `prerelease/vX.Y.Z` 產出 Pre-release → 依 `docs/RELEASE_CHECKLIST_v0.8.0.md` 完成實機驗證（本機 Windows 安裝版／Portable 版 + Poco F7 Android APK）→ 確認無誤後才推 `release/vX.Y.Z` 升格同 tag 為正式版。
3. **完整性校驗**：確認 GitHub Release 資產包含各檔案 `.sha256` 與彙整 `SHA256SUMS.txt`（含 Portable exe、Setup exe、APK）。
4. **R8 Release 冒煙**：若變動 `android-app/` 或 `proguard-rules.pro`，須確保 `assembleRelease` 零錯誤且實機啟動不閃退。
5. **CI 全綠**：`build.yml`（`quality-gates` 含 `check_i18n_parity.py`、`py_compile_all.py` 與協議 v1/v2 測試、`build-windows` 含所有 `test_*.py`、`build-android` 含 `:app:testDebugUnitTest`）與 `security.yml`（`gitleaks`、`pip-audit`、`gradle-audit`）全數通過。
