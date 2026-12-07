# Changelog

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
