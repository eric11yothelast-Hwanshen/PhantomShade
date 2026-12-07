# Shell 4 Changelog Fragment (v0.7.0)

## 新增功能 / Added

- **#39 原生啟動畫面（Splash Screen）**：新增 `desktop-win/phantomshade/splash_window.py`（純 ctypes Win32 GDI 品牌幽靈啟動卡），於 `webview.start()` 之前即刻顯示並於桌寵視窗 `shown` 事件淡出銷毀，消除 PyInstaller 冷啟動空白期；可在控制台開關。
- **#40 應用程式與多狀態系統匣圖示**：新增 `desktop-win/scripts/make_icons.py` 與多尺寸 `desktop-win/assets/icon.ico`（16–256 px），更新 `desktop-win/build.spec` 打包圖示與資源；系統匣圖示支援依狀態換色（正常＝紫、聆聽＝青、斷線＝灰、勿擾＝紅、有更新＝綠點角標）。
- **#41 正式 Windows 安裝程式（Inno Setup）**：新增 `desktop-win/packaging/PhantomShade.iss`（per-user `PrivilegesRequired=lowest`、開始功能表捷徑、HKCU Run 開機自啟選項、固定 GUID 無感覆蓋升級、解除安裝可選清理使用者資料）。
- **#42 持久化桌面通知中心**：`state_server.py` 通知歷史由記憶體清單升級為 SQLite WAL（`%LOCALAPPDATA%\PhantomShade\history.db`，保留 1000 筆、啟動自動清理 90 天前），支援關鍵字搜尋、來源過濾（`agent-hook` / `voice` / `phone` / `system`）與一鍵 JSON 匯出。
- **#43 全域快捷鍵與獨立快速指令面板（Command Palette）**：新增 `phantomshade/hotkey_manager.py`（ctypes `RegisterHotKey`，預設 `Alt+Space`，衝突記 log 並氣泡提示）與獨立視窗 `ui/palette.html` / `ui/palette.js`，模糊搜尋內建指令、巨集（可選 `macro_engine`）與擴充工具視窗。
- **#44 迷你控制列與擴充系統匣選單**：新增懸浮控制列 `ui/mini_dock.html`，並擴充系統匣選單（靜音麥克風、可選滑鼠穿透、勿擾、顯示／隱藏、中斷手機連線、指令面板、迷你控制列與動態 Tools 子選單）。
- **#45 桌面端多語系架構（i18n）**：新增 `phantomshade/i18n.py` 與 `ui/locales/console.{en,zh-TW}.json`，支援英文／繁體中文即時切換與英文 fallback（不外洩裸 key）。
- **#46 控制台主題與強調色系統**：`ui/console.css` 全面 CSS 變數化，支援深色／淺色／跟隨系統三模式、自訂強調色與毛玻璃卡片，淺色模式文字對比度全數 ≥ 4.5:1（WCAG AA）。
- **#47 系統診斷面板與脫敏診斷 ZIP 匯出**：擴充 `api.get_diagnostics()` / `get_diagnostics_json()`（Python、WebView2、47825/47826 埠號佔用、防火牆、麥克風數、模型 SHA-256、TLS 指紋），新增 `export_diagnostics_zip()` 自動遮罩 Token 與敏感指紋。
- **#48 AI Agent Hooks 一鍵安裝精靈**：新增 `phantomshade/hooks_wizard.py` 與控制台設定區塊，自動偵測 OpenCode / Claude Code / Antigravity 設定路徑，寫入前完整預覽並備份 `.bak`，附「模擬 Coding / Error 狀態測試」按鈕。
- **#49 多螢幕熱插拔動態重定位保護**：新增 `phantomshade/display_guard.py`（`WM_DISPLAYCHANGE` + 2 秒 `virtual_screen` 輪詢兜底），螢幕拔除或解析度變更時自動將超出可視區的桌寵拉回主螢幕安全邊界。
- **#50 自我更新對話框增強**：`updater.py` 放寬更新日誌截斷至 12000 字元，`self_update.py` 暴露 `sha256Verified` 狀態，控制台以防 XSS 的最小 Markdown 渲染顯示更新日誌、安裝檔大小與 SHA-256 校驗徽章。
- **桌面擴充載入器（Ext Loader）**：新增 `phantomshade/ext/__init__.py`（`pkgutil` 掃描 `*_ext.py`、隔離匯入失敗），`api.py` 提供 `list_ext_windows()` / `open_ext_window(ext_id)`，系統匣與控制台 Tools 區動態列出所有擴充視窗。

## 修復 / Fixed

- **#81 `main.py` 全螢幕偵測與執行緒關閉硬化**：`fullscreen_watcher` 加入 `threading.Event` 退出旗標（`quit_all` 與 `finally` 時 set），改用 `display_guard.is_fullscreen_on_monitor(hwnd)` 以 `MonitorFromWindow` 比對前景視窗所屬監視器尺寸。

## 工程治理與 CI/CD / Governance & CI

- **#66 測試套件重構與對比度測試**：重構 `desktop-win/tests/test_logic.py` 為 `unittest` 可發現套件（完整保留所有既有斷言與輸出格式，共 127 checks），並新增 `desktop-win/tests/test_shell4_console.py`（涵蓋 SQLite、診斷脫敏、Palette 搜尋、i18n、多螢幕重定位、Markdown XSS、Hooks 精靈、Ext Loader 與 `console.css` WCAG 對比度斷言）。
- **#67 模組化 GitHub Actions 工作流**：拆分原單一 `build.yml` 為 `build.yml`（glob 執行 `test_*.py` + Android `:app:testDebugUnitTest`）、`release.yml`（保留 `prerelease/v*` 與 `release/v*` 雙階段發佈、`context.sha` 打 tag、`check_versions.py` 驗證、選配 keystore 簽章、`SHA256SUMS.txt`）與 `security.yml`（每週排程 + PR：gitleaks、`pip-audit`、Gradle dependency submission）。
- **#68 CI 整合 Windows Inno Setup 安裝包**：`release.yml` 以檔案存在守衛編譯 `desktop-win/packaging/PhantomShade.iss`，同版產出 `PhantomShade-Setup-vX.Y.Z.exe` 與 `PhantomShade-Portable-vX.Y.Z.exe` 並雙雙寫入 `SHA256SUMS.txt`。
- **#69 / #71 / #72 治理文件與開發環境**：新增 `AGENTS.md`、`README.zh-TW.md`、`CONTRIBUTING.md`、`scripts/check_versions.py` 與 `.devcontainer/devcontainer.json`。
