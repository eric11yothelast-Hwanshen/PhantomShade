# 幻影 PhantomShade

> 跨平台 AI Agent 狀態感知桌寵 × 離線語音喚醒指令中樞（Windows 桌面端 + Android 手機／平板端）

幻影是一隻住在你桌面與手機上的「靈體精靈」：

- **Windows 桌面端**：以 Python + pywebview (WebView2) + Win32 API 打造的無邊框透明懸浮桌寵，內建本地 HTTP Server（`127.0.0.1:47825`）接收 AI Coding Agent（OpenCode / MCP / Hook 腳本）推送的工作狀態（`idle / thinking / coding / building / error / done`），並以氣泡即時顯示、支援高風險指令的氣泡審批按鈕。
- **Android 端**：Kotlin + Jetpack Compose 實作的全局懸浮精靈（自由拖拽、貼邊半透明化、雙擊喚出指令輸入框），整合 sherpa-onnx 的低功耗自訂語音喚醒，並可透過 mDNS 自動發現 + WebSocket 連回 Windows 桌面端。
- **雙端共用協議**：`shared-protocol/` 定義 JSON WebSocket 訊息（狀態同步、氣泡通知轉發、跨端語音指令轉發、寵物跨螢幕狀態切換）。

## 專案結構

```
PhantomShade/
├── desktop-win/            # Windows 桌面端（Python + pywebview + Win32）
│   ├── main.py             # 進入點
│   ├── phantomshade/       # 核心套件（狀態伺服器 / Win32 工具 / 語音喚醒 / JS 橋接）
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

打包單檔 `.exe`（或交給 GitHub Actions）：

```powershell
pip install pyinstaller
pyinstaller build.spec
```

### Agent 狀態接入（OpenCode / MCP / Hook）

任何能執行指令或發 HTTP 請求的 Agent 都能推送狀態：

```bash
curl -X POST http://127.0.0.1:47825/state -H "Content-Type: application/json" \
  -d '{"state":"coding","message":"正在編輯 pet_window.py","title":"幻影骨架"}'
```

Hook 腳本用法（stdin JSON → 自動映射狀態）見 [`desktop-win/hooks/README.md`](desktop-win/hooks/README.md)。

### Android 端

```bash
cd android-app
gradle assembleDebug      # Debug APK
gradle assembleRelease    # Release APK（以 debug key 簽署，便於安裝測試）
```

安裝後：主畫面申請「懸浮在其他應用上層」權限 → 啟動懸浮精靈 → 拖拽、貼邊自動半透明、雙擊喚出指令輸入框。

## CI/CD

`.github/workflows/build.yml`：

- **build-windows**：`windows-latest` + Python 3.12 + PyInstaller → 單檔 `PhantomShade.exe`
- **build-android**：`ubuntu-latest` + JDK 17 + Gradle → `app-debug.apk` / `app-release.apk`
- 推送 `v*` tag 時自動建立 GitHub Release 並附上雙端成品

## 技術參考

本專案骨架參考並萃取了以下開源專案的實作經驗：

- [Wlaeg/antigravity-pet](https://github.com/Wlaeg/antigravity-pet) — Lifecycle Hooks 事件橋接（stdin JSON → 本地 HTTP Loopback `/state`、`/approval`、`/health`）、狀態氣泡、審批決定回寫 stdout
- [laijliang/desktop-pet-agent](https://github.com/laijliang/desktop-pet-agent) — pywebview 視窗透明化（`WS_EX_NOREDIRECTIONBITMAP` + `DwmExtendFrameIntoClientArea`）、Win32 拖拽、PyInstaller + GitHub Actions 打包
- [princekin-f/EasyFloat](https://github.com/princekin-f/EasyFloat) — Android `TYPE_APPLICATION_OVERLAY` 懸浮窗、拖拽手勢判定（`dx²+dy²<81`）、貼邊吸附動畫
- [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) — 開放詞彙 Keyword Spotting（`keywords.txt` 免重訓自訂喚醒詞）、Silero VAD、Windows Python 與 Android Kotlin 標準呼叫寫法

## License

MIT © 2026 eric11yothelast-Hwanshen
