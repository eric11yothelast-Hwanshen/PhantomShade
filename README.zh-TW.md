# PhantomShade（繁體中文說明書）

> 跨平台 AI Agent 狀態連動桌寵 × 離線語音喚醒控制中心（Windows 桌面端 + Android 手機／平板）
>
> English documentation: [README.md](README.md)

PhantomShade 是一隻以本機為優先、絕無遙測的「幻影精靈」，串聯你的 Windows 桌面與 Android 裝置：

- **全螢幕 SPA 主介面控制中心（v0.8.0）**：啟動直接進入可自訂無邊框桌面 SPA 主視窗（`ui/app.html`），提供可收合／拖曳調寬的左側 8 分頁導覽（`總覽 Home`、`桌寵與外觀`、`語音與巨集`、`跨端連線`、`通知與審計`、`工具與 Hooks`、`系統診斷`、`設定中心`）、Bento Grid 總覽、SQLite 通知中心與 `Ctrl+K` 快速指令面板。
- **獨立駐守懸浮桌寵模式**：透過標題列開關或系統匣隨時啟閉透明置頂桌寵（`pet.residentEnabled`），支援最多 **3 隻多寵同時駐守**、半圓快速選單、穿透模式與修飾鍵臨時互動、工作列巡邏／視窗頂部停靠、番茄鐘計時器與多螢幕熱插拔保護（`DisplayGuard`）。
- **6 大分類視覺與行為設定中心**：4 款背景漸層主題（`Midnight`、`Aurora`、`Obsidian`、`Deep Ocean`）＋自訂桌布、毛玻璃不透明度／遮罩暗度／模糊滑桿、6 色系強調色＋自訂 HEX、深／淺／跟隨系統＋WCAG AAA 高對比模式、3 檔版面密度、全域與氣泡字體縮放（桌寵縮放 `50%–250%`）、動畫省電模式與 5 種分頁轉場、關閉視窗行為（縮小至系統匣／完全退出）及全域熱鍵自訂。
- **繁體中文／英文即時雙語切換**：首次啟動依系統語系自動偵測（出廠預設 `zh-TW`），點擊切換即時套用至主視窗、桌寵、Command Palette 與系統匣選單，無須重啟。
- **角色包生態系**：匯入 `.zip` 或資料夾角色包（詳見 [皮膚包製作指南](docs/SKIN_PACK_GUIDE.md)），支援 11 種狀態、PNG／WebP／GIF／APNG／Sprite Sheet、音效包、Live2D 佔位與 v0.8.0 新增的 `persona.quotes` 人設台詞、`voice.ttsProfile` 語音風格及 `reactions` 事件反應映射。
- **離線語音閉環與巨集引擎**：sherpa-onnx 開放詞彙關鍵字喚醒（`keywords.txt` 免重訓練）＋Silero VAD＋SenseVoice 離線 ASR 辨識＋離線 TTS 語音回饋＋自訂語音與快捷巨集雙端同步。
- **AI BYOK 伴侶對話與跨端生產力（協議 v2）**：內建本機 Ollama／OpenAI／Anthropic／Gemini BYOK 對話（含懸浮對話窗），並透過 TLS WebSocket（`wss://`）雙向同步 **筆記（Notes）**、**待辦（Todos）** 與 **OTP 過濾剪貼簿歷史**。
- **Android 伴侶 App**：Kotlin＋Jetpack Compose 打造的 Bento 首頁、全域搜尋浮層、Room 筆記／待辦同步、5 款桌面小工具、Shizuku／PermissionHub 權限中心、背景心跳保活與貼邊半透明懸浮桌寵，支援 mDNS 與 QR 配對。

---

## 1. 專案結構

```text
PhantomShade/
├── desktop-win/                  # Windows 桌面端（Python 3.12 + pywebview WebView2 + Win32）
│   ├── main.py                   # 主程式進入點（SPA 主視窗、駐守桌寵多槽位、輔助視窗、系統匣）
│   ├── phantomshade/             # 核心模組（api + api_fragments/, config_schema, ws_server, tls_cert,
│   │                             #   link_store, audit_log, skin_engine, voice_wake, asr_engine, tts_engine,
│   │                             #   macro_engine, i18n, display_guard, hotkey_manager, updater, hooks_wizard）
│   ├── ui/                       # 無邊框 SPA 前端（app.* / shared/bridge.js / pages/*.js / locales/*.json /
│   │                             #   pet.* / palette.* / mini_dock.html / titlebar.css）
│   ├── packaging/                # 雙語 EN/zh-TW Inno Setup 安裝包（PhantomShade.iss + Languages/）
│   ├── hooks/                    # AI Agent Hook 橋接腳本（phantom_hook.py）
│   ├── build.spec                # PyInstaller 單檔打包規格
│   └── tests/                    # 純邏輯自動化測試套件（零副作用）
├── android-app/                  # Android 伴侶 App（Kotlin + Jetpack Compose + Room + Shizuku + 小工具）
├── shared-protocol/              # 跨裝置 JSON 協議（PROTOCOL.md, message-v1.json, message-v2.json, types/）
├── docs/                         # SKIN_PACK_GUIDE.md, E2E_TEST_PLAN.md, WEBVIEW_THROTTLE_SPEC.md, DIAGNOSTICS_SPEC.md, RELEASE_CHECKLIST_v0.8.0.md
├── scripts/                      # check_versions.py, check_i18n_parity.py, py_compile_all.py, measure_idle_cpu.py, smoke_android.sh
└── .github/workflows/            # CI/CD 自動化管線（build.yml, release.yml, security.yml）
```

完整系統架構、連接埠與訊息流程請參閱 [ARCHITECTURE.md](ARCHITECTURE.md)。

---

## 2. 快速開始

### 2.1 Windows 桌面端

**方式 A：下載官方安裝包／綠色版（推薦）**
前往 GitHub Releases 下載：
- `PhantomShade-Setup-vX.Y.Z.exe`：雙語 EN/zh-TW Windows 安裝程式（`PrivilegesRequired=lowest`、升級時優雅關閉舊執行個體、可選桌面捷徑與開機自啟、解除安裝預設保留使用者資料）。
- `PhantomShade-Portable-vX.Y.Z.exe`：免安裝單檔綠色版。

**方式 B：從原始碼執行**
```powershell
cd desktop-win
pip install -r requirements.txt
python main.py
```

### 2.2 語音喚醒與離線 ASR 設定

首次啟動若尚未下載離線語音模型，PhantomShade 會提示是否自動下載中英雙語 `zh-en` 模型（約 38 MB）。也可使用命令列手動下載：

```powershell
python desktop-win/scripts/download_models.py              # 預設 zh-en（中英雙語，推薦）
python desktop-win/scripts/download_models.py --model zh   # 僅中文
python desktop-win/scripts/download_models.py --model en   # 僅英文
python desktop-win/scripts/download_models.py --list       # 查看安裝狀態與 SHA-256 校驗
```

自訂喚醒詞（`models/keywords.txt`，免重新訓練）：
```text
x iǎo yǐng @小影
āi jìng lín @幻影精灵
```

### 2.3 AI Agent Hooks 連動設定

1. 開啟主視窗 → **工具與 Hooks（Tools & Hooks）** 分頁（`Ctrl+6`）。
2. 點擊 **偵測 Agent**（自動掃描 OpenCode、Claude Code、Antigravity、Codex、Gemini CLI 設定）。
3. 點擊 **預覽** 檢視即將寫入的 Hook JSON，確認後點擊 **確認寫入**（自動建立 `.bak` 備份）。
4. 點擊 **發送模擬 Coding / Error** 驗證本機 `127.0.0.1:47825/state` 回應正常。

手動 HTTP 測試（帶入 `config.json` 的 `X-Phantom-Token`）：
```bash
curl -X POST http://127.0.0.1:47825/state \
  -H "Content-Type: application/json" \
  -H "X-Phantom-Token: <你的 token>" \
  -d '{"state":"coding","message":"Editing app.js","title":"PhantomShade"}'
```

### 2.4 Android 伴侶 App 建置

```bash
cd android-app
./gradlew :app:testDebugUnitTest assembleDebug assembleRelease
```

核心亮點：3 步驟首次引導與 PermissionHub（懸浮視窗、通知、電池最佳化、Shizuku）、Bento 首頁、搜尋浮層、Room 筆記與待辦、5 款桌面小工具、心跳保活機制、加密配對儲存（`allowBackup=false`）及貼邊半透明 `TYPE_APPLICATION_OVERLAY` 懸浮桌寵。

---

## 3. 桌面端快捷鍵一覽表

| 快捷鍵 | 作用範圍 | 功能說明 |
|---|---|---|
| `Ctrl+K`（可自訂） | 全域 | 喚出快速指令面板（Command Palette） |
| `Ctrl+B` | 主視窗 | 收合／展開左側側欄（`64px` 窄軌 ↔ `120–320px`） |
| `Ctrl+1` … `Ctrl+8` | 主視窗 | 快速切換 8 大功能分頁 |
| `Ctrl+,` | 主視窗 | 直接跳至設定中心 |
| `Ctrl+R` | 主視窗 | 重新整理目前分頁與狀態快照 |

---

## 4. 跨裝置配對與防火牆排除指南

1. 確保 Windows 與 Android 在同一 Wi-Fi／區域網路（桌面監聽 `wss://0.0.0.0:47826`，mDNS 廣播 `_phantomshade._tcp.`）。
2. 在桌面主視窗開啟 **跨端連線（Link & Devices）**（`Ctrl+4`），使用 Android App 掃描 **配對 QR Code**，或手動複製 `IP:47826` 與配對 Token 連線。
3. **嚴格 TLS 與裝置權限矩陣**：首次連線會鎖定桌面憑證 SHA-256 指紋（TOFU），可於配對頁分別開關 `allowUrlOpen`、`allowClipboardSync`、`allowVoiceCommand`、`allowApproval` 與檢視 500 筆稽核日誌。
4. **校園網／企業 Wi-Fi 無法自動探索時**：
   - **Windows 防火牆**：於「跨端連線」頁面點擊一鍵防火牆輔助放行 `PhantomShade.exe` / TCP `47826` + UDP `5353`。
   - **封鎖 mDNS Multicast**：許多校園 Wi-Fi 會擋 UDP `5353` 群播，請改用手動輸入 `LAN_IP:47826`（Android `FallbackConnector` 會優先探測歷史配對主機）。
   - **AP 用戶端隔離**：若手動輸入 IP 亦無法連線，請改用手機熱點或家用路由器。

---

## 5. 更新通道、發佈政策與標準診斷

- **更新通道**：可於設定中心／診斷頁切換 `stable`（僅正式版）或 `beta`（含 Pre-release）。免 GitHub Token 匿名檢查，離線或速率限制時靜默略過。
- **Prerelease-First 雙階段發佈**：新版本一律先推 `prerelease/vX.Y.Z` 產出 Pre-release → 依 [`docs/RELEASE_CHECKLIST_v0.8.0.md`](docs/RELEASE_CHECKLIST_v0.8.0.md) 完成 Windows 與實機 Poco F7 冒煙驗收 → 確認無誤後才推 `release/vX.Y.Z` 升格同 tag 為正式版。
- **標準化本機診斷（[`docs/DIAGNOSTICS_SPEC.md`](docs/DIAGNOSTICS_SPEC.md)）**：支援一鍵 **複製精簡診斷摘要** 與 **匯出脫敏 ZIP**（涵蓋版號、OS、WebView2 版號、連接埠、模型 SHA-256 與最近 5 筆錯誤 log，自動遮罩 Token 末碼、API Key 與區域網路 IP 末碼），完全本機產生、絕不上傳。

---

## 6. CI/CD 與品質治理

- **`.github/workflows/build.yml`**：`quality-gates`（版本同步檢查 `check_versions.py`、雙語 key 對齊 `check_i18n_parity.py`、`py_compile_all.py`、協議 v1/v2 與 i18n 測試）＋啟用 pip 快取的 `build-windows`（全套 `test_*.py`＋PyInstaller `.exe`）＋啟用 Gradle 快取的 `build-android`（單元測試＋Debug／Release APK）。
- **`.github/workflows/release.yml`**：雙階段 `prerelease/*`／`release/*` 發佈流水線，產出 Portable `.exe`、Inno Setup `.exe`、Android APK、各別 `.sha256` 與 `SHA256SUMS.txt`。
- **`.github/workflows/security.yml`**：每週排程與 PR 安全掃描（`gitleaks`、`pip-audit`、Gradle 依賴提交掃描）。

---

## 7. 技術參考與授權條款

- [Wlaeg/antigravity-pet](https://github.com/Wlaeg/antigravity-pet) — Agent 生命週期 Hook 橋接（`/state`、`/approval`、`/health`）
- [laijliang/desktop-pet-agent](https://github.com/laijliang/desktop-pet-agent) — WebView2 透明視窗（`WS_EX_NOREDIRECTIONBITMAP`＋DWM 玻璃透化）與 PyInstaller 打包
- [princekin-f/EasyFloat](https://github.com/princekin-f/EasyFloat) — Android `TYPE_APPLICATION_OVERLAY` 懸浮拖曳與貼邊吸附設計
- [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) — 開放詞彙 KWS、Silero VAD 與離線 ASR 辨識

MIT © 2026 eric11yothelast-Hwanshen

