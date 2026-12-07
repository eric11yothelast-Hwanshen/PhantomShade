# Changelog

## v0.1.1（2026-12-07）

v0.1.0 實測回饋大修：桌寵點擊穿透、無法打字、手機連不上與介面問題。

### Windows 桌面端
- **修復點擊完全穿透**：`apply_pet_transparency` 只設 `WS_EX_LAYERED` 而未呼叫 `SetLayeredWindowAttributes`，DWM 將整個視窗視為 alpha=0，所有點擊落到下方視窗（連模型下載詢問按鈕都按不到）。改為完全不用 LAYERED，透明交給 `WS_EX_NOREDIRECTIONBITMAP` + DWM 玻璃化，並主動清除殘留樣式位元（冪等）。
- **修復無法打字**：建窗改 `focus=True`（`focus=False` 會自動加 `WS_EX_NOACTIVATE`，指令輸入框永遠拿不到鍵盤焦點），並移除 NOACTIVATE 樣式。
- **修復啟動時序**：語音喚醒啟動、模型下載詢問、防火牆提示、更新檢查全部移到視窗 `shown` 事件後的背景執行緒，避免前端未就緒時 `evaluate_js` 靜默失敗。
- 新增「關於」指令（版本 / 倉庫 / 更新通道 / WS 埠）、「檢查更新」（stable / beta 通道，沿用幻訊制度：無 token、失敗靜默）、「打開下載頁」。
- 啟動自動檢查更新（背景、僅新版本時氣泡通知）；跨端連線啟用時顯示防火牆允許提示。
- 前端載入即顯示操作提示氣泡（拖我移動 · 雙擊下指令）。

### Android 端
- **修復連不上 Windows**：`usesCleartextTraffic="true"`（targetSdk 28+ 預設封鎖明文 `ws://` 連線）；新增 `ACCESS_NETWORK_STATE` / `ACCESS_WIFI_STATE` / `CHANGE_WIFI_MULTICAST_STATE` 權限供 mDNS 掃描。
- **修復瀏海遮擋**：`enableEdgeToEdge()` + 根布局 `windowInsetsPadding(WindowInsets.safeDrawing)`（targetSdk 35 強制 edge-to-edge）。
- 主控台全面重整：分區卡片（懸浮精靈 / 語音喚醒 / 跨端連結 / 關於與更新）、連線狀態指示燈（已連線 / 連線中 / 未連線）、mDNS 一鍵掃描自動填入 IP/Port 並自動連線、連線疑難排解提示。
- WebSocket 客戶端指數退避自動重連（1s → 30s 上限，連上歸零；`close()` 主動斷線不重連）。
- 新增「關於與更新」卡片：版本資訊、stable / beta 通道切換、檢查更新、打開下載頁。

### CI/CD
- 新增 `prerelease/<tag>` 分支觸發：發佈為 GitHub Pre-release（幻訊 prerelease-first 制度：先測試版、實測通過後到 Release 頁取消 Pre-release 勾選升格正式版）。

## v0.1.0（2026-12-07）

首個自動打包版本。

### Windows 桌面端（PhantomShade.exe）
- pywebview + Win32 透明無邊框置頂桌寵（拖拽、貼邊、雙擊下指令）
- 本地 HTTP 狀態伺服器 127.0.0.1:47825（/state /say /approval /health）
- 離線語音喚醒（sherpa-onnx KWS）：喚醒詞命中 → 待機 → 聆聽中 → 處理中
- 喚醒模型一鍵下載（scripts/download_models.py，斷點續傳 + sha256 完整性檢查）
- 跨端 WebSocket 服務端 0.0.0.0:47826 + mDNS 廣播 _phantomshade._tcp.

### Android 端（app-debug.apk / app-release.apk）
- Compose 主控台 + 全局懸浮精靈（拖拽、貼邊半透明、雙擊指令框）
- WebSocket 客戶端 + mDNS 自動發現 Windows 端
- sherpa-onnx KWS JNI 介面（待導入 AAR 後啟用喚醒）
