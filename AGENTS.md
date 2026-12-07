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
   - **Windows 桌面端**：預設介面字串為英文，支援 i18n（`desktop-win/phantomshade/i18n.py` 與 `desktop-win/ui/locales/console.{en,zh-TW}.json`）；不得殘留裸 key。
   - **Android 端**：UI 字串一律抽離至 `res/values/strings.xml` / `res/values-zh-rTW/strings.xml`，不得在 `.kt` 硬寫自然語言字面。
4. **雙語指令只增不減政策**：`commands.py` 的指令匹配必須同時保留既有中文與英文片語（例如「找手機」與 `"find my phone"`），只准新增、嚴禁刪除既有語言規則（見 `AGENT_REVIEW_BRIEF.md`）。
5. **測試零副作用**：所有單元測試不得開啟真實瀏覽器、不得連外網、不得修改真實 `%LOCALAPPDATA%\PhantomShade`（所有 I/O 限於臨時目錄或記憶體 SQLite）。
6. **更新檢查靜默失敗、零遙測**：匿名請求 GitHub Releases，離線 / 403 / 429 靜默回傳 `None`；嚴禁加入任何遙測或雲端回傳。
7. **YAML 規範**：GitHub Actions `run:` 含冒號+空格時一律使用 block scalar（`run: |`）。

## 多殼檔案所有權制度（v0.7.0 並行架構）

為避免多 agent 同時修改核心檔案造成衝突，本倉庫採嚴格五殼所有權矩陣：

| 殼別 | 負責主題 | 專屬檔案範圍 |
|---|---|---|
| **Shell 1** | 跨裝置連線安全、TLS、配對與防火牆 | `ws_server.py`、`mdns.py`、`netinfo.py`、`shared-protocol/**`、Android 連線模組與其測試 |
| **Shell 2** | 桌面寵外觀、動畫、皮膚包與互動體驗 | `win32_utils.py`、`ui/pet.*`、`docs/SKIN_PACK_GUIDE.md`、`phantomshade/ext/pet_engine_ext.py` |
| **Shell 3** | 語音喚醒、指令巨集與自動化引擎 | `commands.py`、`voice_wake.py`、`model_downloader.py`、`macro_engine.py` |
| **Shell 4** | 桌面整合、打包、通知中心、i18n、主題、診斷、Hooks 精靈與工程治理 | `desktop-win/main.py`、`phantomshade/api.py`、`config.py`、`state_server.py`、`updater.py`、`self_update.py`、`phantomshade/ext/__init__.py`、`ui/console.*`、`ui/palette.*`、`ui/mini_dock.html`、`hooks/`、`packaging/`、`.github/workflows/**`、`desktop-win/tests/test_logic.py`、根目錄治理文件（`AGENTS.md`、`CONTRIBUTING.md`、`README.zh-TW.md`）、`scripts/check_versions.py`、`.devcontainer/` |
| **Shell 5** | Android App 體驗、簽章設定與發佈品質 | `android-app/**`（不含其他殼專屬測試與 `deps_shellN.gradle` 之外的共用腳本） |

### 跨殼擴充契約

1. **桌面 `ext` 模組契約 (`phantomshade/ext/*_ext.py`)**：
   - Shell 4 實作 `phantomshade/ext/__init__.py` 掃描載入器。
   - 其他殼新增桌面工具視窗或擴充時，於 `desktop-win/phantomshade/ext/` 新增 `<name>_ext.py`，定義：
     - `EXT_ID: str`（唯一識別碼）
     - `EXT_TITLE: str`（系統匣與控制台 Tools 顯示名稱）
     - `EXT_WINDOW_URL: str | None`（可選；相對於 `ui/` 的 HTML 路徑或完整 URI）
     - `install(api)`（啟動時由載入器傳入共用 `PetApi` 實例）
   - 任何 `*_ext.py` 匯入或 `install()` 失敗僅記錄 log，絕不影響主程式啟動。
2. **Android Gradle 依賴隔離契約 (`deps_shellN.gradle`)**：
   - 各殼需新增 Android 依賴時，各自維護 `android-app/app/deps_shell<N>.gradle`（由主 `build.gradle` 套用），避免多殼同時編輯 `app/build.gradle` 產生合併衝突。
3. **變更日誌片段契約 (`changelog/fragments/shell<N>.md`)**：
   - 各殼開發階段嚴禁直接編輯 `CHANGELOG.md` 與五處版號；統一寫入 `changelog/fragments/shell<N>.md`，由發佈整合階段一次彙整。

## 效能與資源治理目標

為維持輕量常駐桌寵體驗，所有桌面端變更須遵守以下治理上限：

- **常駐記憶體（RAM）上限**：`< 250 MB`（含 WebView2 桌寵視窗、HTTP/WS 伺服器與待機狀態）。
- **冷啟動至桌寵顯示時間**：`< 8 s`（PyInstaller 單檔啟動；前 3–6 s 由原生 Win32 Splash Screen `#39` 承接視覺回饋）。

## 發佈檢查清單（未完成前不得建立正式發佈）

1. **五處版號同步**：`desktop-win/phantomshade/version.py`、`desktop-win/phantomshade/__init__.py`、`android-app/.../Version.kt`、`android-app/app/build.gradle`（`versionName` + 遞增 `versionCode`）與 `CHANGELOG.md` 最新段落完全一致；執行 `python scripts/check_versions.py` 必須為 0。
2. **prerelease-first 雙階段發佈**：先推 `prerelease/vX.Y.Z` 產出 Pre-release → 實機驗證（Windows 安裝版 / Portable 版 + Android APK）→ 確認無誤後才推 `release/vX.Y.Z` 升格同 tag 為正式版。
3. **完整性校驗**：確認 GitHub Release 資產包含各檔案 `.sha256` 與彙整 `SHA256SUMS.txt`（含 Portable exe、Setup exe、APK）。
4. **R8 Release 冒煙**：若變動 `android-app/` 或 `proguard-rules.pro`，須確保 `assembleRelease` 零錯誤且實機啟動不閃退。
5. **CI 全綠**：`build.yml`（含所有 `test_*.py` 與 `:app:testDebugUnitTest`）與 `security.yml`（gitleaks + pip-audit）全數通過。
