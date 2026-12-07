# 幻影 PhantomShade

> 跨平台 AI Agent 狀態感知桌寵 × 離線語音喚醒指令中樞（Windows 桌面端 + Android 手機／平板端）

幻影是一隻住在你桌面與手機上的「靈體精靈」：

- **Windows 桌面端**：以 Python + pywebview (WebView2) + Win32 API 打造的無邊框透明懸浮桌寵，內建本地 HTTP Server（`127.0.0.1:47825`）接收 AI Coding Agent（OpenCode / MCP / Hook 腳本）推送的工作狀態（`idle / thinking / coding / building / error / done`），並以氣泡即時顯示、支援高風險指令的氣泡審批按鈕。
- **零門檻操作模型**：**單擊**寵物彈出快捷選單（設定 / 關於 / 歷史 / 勿擾 / 找手機 / 筆記 / 網址 / 隱藏），**雙擊**才是指令輸入；所有設定都有圖形介面開關（更新通道、勿擾、氣泡時長、寵物大小、剪貼簿同步、開機自啟），完全不用背指令、不用改設定檔。另有系統托盤選單、通知歷史（20 則）、單實例防雙開。
- **離線語音喚醒**：sherpa-onnx 開放詞彙 Keyword Spotting；`keywords.txt` 免重訓自訂喚醒詞。喚醒詞命中後桌寵切換「待機 → 聆聽中 → 處理中」狀態，指令可來自語音、雙擊輸入框或 Android 端跨端轉發。
- **Android 端**：Kotlin + Jetpack Compose 實作的全局懸浮精靈（自由拖拽、貼邊半透明化、雙擊喚出指令輸入框），並可透過 mDNS 自動發現 + WebSocket 連回 Windows 桌面端。
- **雙端共用協議**：`shared-protocol/` 定義 JSON WebSocket 訊息（狀態同步、氣泡通知轉發、跨端語音指令轉發、寵物跨螢幕狀態切換）。

## 專案結構

```
PhantomShade/
├── desktop-win/            # Windows 桌面端（Python + pywebview + Win32）
│   ├── main.py             # 進入點
│   ├── phantomshade/       # 核心套件
│   │   ├── state_server.py       # HTTP 狀態伺服器 127.0.0.1:47825
│   │   ├── ws_server.py          # WebSocket 跨端服務端 0.0.0.0:47826
│   │   ├── mdns.py               # mDNS 廣播 _phantomshade._tcp.
│   │   ├── voice_wake.py          # sherpa-onnx KWS 麥克風喚醒
│   │   ├── model_downloader.py   # 模型下載（斷點續傳 + sha256 完整性檢查）
│   │   ├── commands.py           # 指令管線（idle→listening→processing）
│   │   ├── api.py / config.py / win32_utils.py
│   ├── scripts/download_models.py  # 模型下載 CLI
│   ├── ui/                 # 原生 HTML/CSS/JS 桌寵前端（無框架）
│   ├── hooks/              # Agent Hook 橋接腳本（stdin JSON → POST /state）
│   ├── build.spec          # PyInstaller 打包設定
│   └── requirements.txt
├── android-app/            # Android 端（Kotlin + Jetpack Compose）
│   └── app/src/main/java/com/hwanshen/phantomshade/
│       ├── MainActivity.kt          # Compose 設定與控制台
│       ├── overlay/FloatingPetService.kt  # 全局懸浮精靈（拖拽/貼邊/雙擊）
│       ├── onnx/                    # sherpa-onnx KWS / VAD JNI 介面
│       ├── voice/VoiceWakeManager.kt# 離線語音喚醒管理器
│       └── link/                    # WebSocket 客戶端 + mDNS 發現
├── shared-protocol/        # 雙端通用 JSON WebSocket 協議
│   ├── PROTOCOL.md
│   ├── schema/message-v1.json
│   └── types/              # Python / Kotlin 型別參考
└── .github/workflows/
    └── build.yml           # CI/CD：Windows .exe + Android .apk 雲端自動打包
```

## 快速開始

### Windows 桌面端

```powershell
cd desktop-win
pip install -r requirements.txt
python main.py
```

首次啟動若偵測到喚醒模型尚未下載，桌寵會以氣泡詢問是否自動下載（zh-en 中英雙語模型約 38 MB）；也可手動執行：

```powershell
python scripts/download_models.py              # 預設 zh-en（中英雙語，推薦）
python scripts/download_models.py --model zh   # 僅中文
python scripts/download_models.py --model en  # 僅英文
python scripts/download_models.py --list       # 檢視安裝狀態
```

模型放置於 `desktop-win/models/`（已列於 `.gitignore`，不會誤推入倉庫；打包後的 exe 則放在 exe 同目錄 `models/`）。支援斷點續傳與 sha256 完整性檢查。

**自訂喚醒詞**（免重訓）：編輯 `models/keywords.txt`，每行一個詞組，拼音聲母韻母以空格分隔：

```
x iǎo yǐng @小影
āi jìng lín @幻影精靈
```

**語音喚醒管線**：喚醒詞命中 → 桌寵切換「聆聽中」（15 秒內可下指令）→「處理中」→ 回到待機。骨架階段支援正則意圖（開記事本／小算盤／瀏覽器、晚安全端休眠、下載模型），ASR 離線轉文字為後續里程碑。

打包單檔 `.exe`（或交給 GitHub Actions）：

```powershell
pip install pyinstaller
pyinstaller build.spec
```

模型大檔不打包進 `.exe`，維持輕量；exe 首次啟動同樣會氣泡提示一鍵下載模型。

### Agent 狀態接入（OpenCode / MCP / Hook）

任何能執行指令或發 HTTP 請求的 Agent 都能推送狀態：

```bash
curl -X POST http://127.0.0.1:47825/state -H "Content-Type: application/json" \
  -d '{"state":"coding","message":"正在編輯 pet_window.py","title":"幻影骨架"}'
```

Hook 腳本用法（stdin JSON → 自動映射狀態）見 [`desktop-win/hooks/README.md`](desktop-win/hooks/README.md)。

### 跨端連線（Windows ↔ Android）

- Windows 端自動啟動 **WebSocket 服務端**（`0.0.0.0:47826`，訊息格式見 `shared-protocol/PROTOCOL.md`）與 **mDNS 廣播**（`_phantomshade._tcp.`）。
- Android 端主控台點「掃描」即可 mDNS 自動發現電腦並自動連線，或手動輸入 IP + Port `47826`。
- 連線後：桌面 Agent 狀態與氣泡通知即時同步到手機懸浮精靈；手機上的指令輸入框可跨端下指令到桌面端執行。
- **跨端功能包**（幻訊 v5.0.0 同款，預設關閉剪貼簿同步其餘全開）：
  - 找手機：對桌寵說「找手機」→ 手機響鈴 + 震動 + 通知（30 秒自動停）。
  - 快速筆記：「筆記 …」→ 文字推到手機通知。
  - 開網址：「打開網址 …」→ 手機瀏覽器開啟。
  - 剪貼簿同步：「複製到手機 …」→ 寫入手機剪貼簿（需在設定面板或手機端開啟）。
  - 裝置狀態：手機連上自動回報電量與充電狀態（桌寵氣泡顯示）。
- **連不上時檢查**：
  1. 電腦端已啟動且彈出 Windows 防火牆時有點「允許存取」（首次啟動會氣泡提醒）；
  2. 手機與電腦在同一 Wi-Fi／區域網路；
  3. 手機端輸入的 IP 是電腦的區網 IP（`ipconfig` 查看IPv4 位址），Port `47826`。
- 手機端已開放明文流量（`usesCleartextTraffic`）以允許區網 `ws://` 連線；僅限區域網路使用，不建議對外網開放埠。

### 更新與版本制度

沿用幻訊 PhantomCheck 的更新制度：

- 雙端內建「檢查更新」：stable 通道只看正式 Release（`releases/latest`），beta 通道含測試版取 semver 最高者；無 token、離線或限流時靜默失敗。
- Windows 端每次啟動自動背景檢查（設定面板可關閉），有新版本才氣泡通知一次；**單擊桌寵 → 「關於」**可看版本與通道、該版更新內容捲動閱讀、一鍵「檢查更新」與「打開下載頁」；更新通道（穩定版/測試版）在設定面板切換。
- **prerelease-first 發佈**：新版本先推 `prerelease/v*` 分支發測試版（Release 標記 Pre-release），實測通過後到該 Release 頁面取消 Pre-release 勾選即升格正式版（tag 不變，stable 通道使用者隨即看得到）。

### Android 端

```bash
cd android-app
gradle assembleDebug      # Debug APK
gradle assembleRelease    # Release APK（以 debug key 簽署，便於安裝測試）
```

安裝後：首次啟動有 3 步新手教學（可略過）→ 主畫面申請「懸浮在其他應用上層」權限 → 啟動懸浮精靈 → 拖拽、貼邊自動半透明、雙擊喚出指令輸入框。其他：右上角切換深淺主題、設定卡可開「開機自動啟動懸浮精靈」與「接收電腦剪貼簿」、一鍵「回報電量」。本機資料不進雲端備份（`allowBackup=false`）。

## CI/CD

`.github/workflows/build.yml`：

- **build-windows**：`windows-latest` + Python 3.12 + PyInstaller → 單檔 `PhantomShade.exe`（建置前先跑 34 項純邏輯測試 `desktop-win/tests/test_logic.py`）
- **build-android**：`ubuntu-latest` + JDK 17 + Gradle → `app-debug.apk` / `app-release.apk`
- 推送 `v*` tag、`release/<tag>` 分支（正式版）或 `prerelease/<tag>` 分支（測試版）時自動建立 GitHub Release 並附上雙端成品；每個成品附 `.sha256` 完整性檔，Release 說明取自 `CHANGELOG.md` 對應版本段落。

## 技術參考

本專案骨架參考並萃取了以下開源專案的實作經驗：

- [Wlaeg/antigravity-pet](https://github.com/Wlaeg/antigravity-pet) — Lifecycle Hooks 事件橋接（stdin JSON → 本地 HTTP Loopback `/state`、`/approval`、`/health`）、狀態氣泡、審批決定回寫 stdout
- [laijliang/desktop-pet-agent](https://github.com/laijliang/desktop-pet-agent) — pywebview 視窗透明化（`WS_EX_NOREDIRECTIONBITMAP` + `DwmExtendFrameIntoClientArea`）、Win32 拖拽、PyInstaller + GitHub Actions 打包
- [princekin-f/EasyFloat](https://github.com/princekin-f/EasyFloat) — Android `TYPE_APPLICATION_OVERLAY` 懸浮窗、拖拽手勢判定（`dx²+dy²<81`）、貼邊吸附動畫
- [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) — 開放詞彙 Keyword Spotting（`keywords.txt` 免重訓自訂喚醒詞）、Silero VAD、Windows Python 與 Android Kotlin 標準呼叫寫法

## License

MIT © 2026 eric11yothelast-Hwanshen
