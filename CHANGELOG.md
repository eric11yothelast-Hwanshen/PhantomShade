# Changelog

## v0.7.0 (2026-12-08)

Five-shell parallel feature round (planned by Vibe, implemented by Antigravity): cross-device security (TLS/WSS + pairing + QR), a full pet customization engine, an offline voice closed loop (KWS + VAD + ASR + TTS) with Macro Studio, desktop experience & packaging with modular CI/CD governance, and Android engineering maturity (permissions hub, keep-alive, Room, widgets, E2E smoke tests). All 94 tracked items plus 22 newly-audited defects (#73–#94) landed; file-ownership discipline kept the five PRs conflict-free except three architect-resolved integrations (LinkClient three-way merge, SettingsScreen [S3] wiring, ext loader `__init__`).

本輪為五殼平行功能輪（Vibe 規劃、Antigravity 實作）：跨端安全（TLS/WSS＋裝置配對＋QR）、桌寶完整自訂引擎、離線語音閉環（KWS＋VAD＋ASR＋TTS）與巨集工坊、桌面完整體驗與打包暨模組化 CI/CD 治理、Android 工程成熟度（權限中心、保活、Room、小工具、E2E 冒煙）。72 項功能缺口與 22 項實碼審計追加缺陷（#73–#94）全數落地。

### Shell 1 — 跨端連線安全 / Cross-Device Security (#01–#13, #64, #66, #74–#77, #83, #84, #91, #94)

### Security & Transport
- **#01 Enforced WebSocket Token Auth**: `WsServer` now enforces per-device / pairing token validation during `hello` (`ws.authMode`: `"compatible"` grace migration → auto-switches to `"strict"` after pairing); invalid or missing tokens in `strict` mode receive `hello.ack {"ok": false, "error": "unauthorized"}` and are closed with code `4001`.
- **#02 Unauthenticated Command Gate**: `WsServer` maintains `authenticated_clients` and rejects any command (`voice.command`, `url.open`, `clipboard.sync`, `approval.response`, `device.status`, `pet.state`, `findmyphone.ring`, `note.push`) received prior to a successful `hello`, returning an `error` envelope and recording a `rejected` audit entry.
- **#03 Cross-Device TLS / WSS + TOFU Fingerprint Pinning**: Added `phantomshade/tls_cert.py` (RSA 2048 self-signed PEM under `%LOCALAPPDATA%/PhantomShade/tls/`, SHA-256 64-hex fingerprint logged at startup); `WsServer` serves `wss://`; Android `LinkClient` pins the server certificate SHA-256 via custom OkHttp `SSLSocketFactory` / `X509TrustManager` and surfaces explicit `FingerprintMismatchException` errors on mismatch.
- **#04 / #94 Trusted Device Store & Token Separation**: Added `phantomshade/link_store.py` (`link_store.json`, atomic temp+`os.replace`) storing per-device tokens, TLS fingerprints, `lastSeen`, and permission bitmasks, completely separated from `config.json`'s HTTP hook token; supports one-click device revocation (force disconnect + reject reconnect) and pairing key rotation.

### Pairing, Discovery & Diagnostics
- **#05 Desktop QR Pairing & Ext Module**: Added `phantomshade/qr_gen.py`, `phantomshade/ext/link_ext.py` (`EXT_ID="pairing"`, `EXT_TITLE="PhantomShade Pairing"`, `EXT_WINDOW_URL="ui/pairing.html"`), and `ui/pairing.html` / `pairing.css` / `pairing.js` displaying the v1 pairing QR payload, one-click copy, firewall status, per-device permissions, and audit log viewer.
- **#06 Android QR Scanner & Defensive Parser**: Added `link/QrPairingParser.kt` (sealed result, zero crash on malformed/invalid inputs), `link/QrScanActivity.kt` (Camera2 + ZXing bridge, dependencies declared in `android-app/app/deps_shell1.gradle`), and `Scan QR` / `Paste pairing code` actions in `LinkScreen.kt`.
- **#07 / #77 mDNS Serial Resolution Queue**: Added `link/MdnsResolveQueue.kt` and upgraded `MdnsDiscovery.kt` to serialize legacy `resolveService()` calls (preventing `FAILURE_ALREADY_ACTIVE(3)`), use `registerServiceInfoCallback` on Android 14+ (API 34+), clean up on `onServiceLost`, and translate error codes into user-readable diagnostics.
- **#08 Historical Host Fallback**: Added `link/FallbackConnector.kt` + `LinkSecurityStore.kt` to prioritize the most recently successful paired desktop host and probe candidates sequentially (2s timeout), showing clear multicast-blocked guidance when all fail.
- **#09 Windows Firewall Helper**: Added `phantomshade/firewall_helper.py` checking `netsh advfirewall` rule `"PhantomShade Link"` for TCP 47826 & UDP 5353 with UAC one-click allow and manual command fallback.
- **#10 Cross-Device Audit Log**: Added `phantomshade/audit_log.py` (500-entry ring-buffered `audit_log.jsonl`) recording all remote trigger paths with desktop filtering in `pairing.html` and recent-20 sent command history in Android `LinkScreen.kt`.
- **#11 Live RTT & Disconnect Diagnostics**: Added `link.rtt` 5-second probes, color-coded RTT indicator (<50ms green / <150ms yellow / red), reconnect countdown seconds, and explicit disconnect reason labels in `LinkScreen.kt`.
- **#12 Protocol Consistency Automation & #74 Drift Fix**: Added `command.ack`, `link.rtt`, and `error` across `shared-protocol/schema/message-v1.json`, `types/protocol.py`, `types/Protocol.kt`, and `LinkProtocol.kt`, plus `desktop-win/tests/test_protocol_consistency.py` scanning `ws_server.py` and `LinkClient.kt`.
- **#13 Per-Device Permission Matrix**: Added 4 per-device switches (`allowUrlOpen`, `allowClipboardSync`, `allowVoiceCommand`, `allowApproval`) enforced in `WsServer`, editable in `pairing.html`, and displayed in Android `LinkScreen.kt`.

### Audit Bug Fixes & Tests
- **#64 Android JUnit Suite**: Added `ProtocolTest.kt`, `LinkQrParserTest.kt`, `LinkReconnectTest.kt`, `LinkMdnsQueueTest.kt`, and `LinkFallbackTest.kt`.
- **#66 Desktop Security Tests**: Added `desktop-win/tests/test_shell1_link.py` and `desktop-win/tests/test_shell1_security.py` (zero side effects).
- **#74–#77, #83, #84, #91, #94**: Fixed `command.ack` protocol drift & Android handling; added stable `deviceId` + token to `sendHello`; throttled `device.status` bubbles to >=5% battery delta or charging flip; fixed `ringAndVibrate` `AudioAttributes` + strong `Ringtone` reference; tightened `url.open` scheme check to `http://` / `https://`; separated URL format errors from exponential backoff reconnect; separated HTTP hook token from per-device WS tokens.


### Shell 2 — 桌寵自訂引擎 / Pet Customization Engine (#14–#28, #66, #71, #79, #80, #82, #92)

- **皮膚包引擎與外觀工坊 (#14, #15, #16, #17, #25)**：新增 `phantomshade/skin_engine.py`、`phantomshade/appearance.py`、`phantomshade/ext/pet_engine_ext.py` 與 `ui/skin_studio.html`，支援標準 `skin.json` 驗證與熱切換、`.zip`/資料夾一鍵匯入（驗證失敗不落地）、多格式圖像（PNG/WebP/SVG/GIF/APNG）與 `<canvas>` Sprite Sheet 分幀動畫、Live2D 介面佔位、11 狀態素材映射與 `idle` 回退，以及自訂音效包（獨立音量/靜音、缺檔靜默跳過）。
  Added `skin_engine.py`, `appearance.py`, `ext/pet_engine_ext.py`, and `ui/skin_studio.html` for validated hot-swappable skin packs, safe `.zip`/folder import, multi-format image & `<canvas>` sprite sheet animation, Live2D hook placeholder, 11-state mapping with `idle` fallback, and custom sound packs.
- **無段縮放、視覺微調與邊界避讓 (#18, #19, #20, #82)**：支援 50%–250% 無段縮放滑桿（並於 `pet_engine_ext` 夾限 `petScale` 至 `0.5–2.5`）、水平翻轉、待機/懸停透明度、外發光色、滑鼠穿透模式（`WS_EX_TRANSPARENT` 冪等切換 + `Alt`/`Ctrl`/`Shift` 暫時解鎖與徽章）、氣泡/選單貼邊智慧方向展開，以及動態 `Tools` 子選單（`api.list_ext_windows()`）。
  Added continuous 50%–250% scale slider with `[0.5, 2.5]` clamping (#82), flipH, idle/hover opacity, glow color, click-through mode with modifier-key temporary unlock, smart screen-edge popup avoidance, and dynamic `Tools` submenu.
- **自主行為、物理互動與專注陪伴 (#21, #22, #23, #24)**：新增 `phantomshade/pet_behavior.py` 實作工作列自主漫步（全螢幕/隱藏/滑鼠靠近 <80px 自動暫停）、前景視窗頂部停靠（最小化/全螢幕回落工作列）、拖曳釋放物理模式（停留/貼邊/重力落回與彈跳）、滑鼠撫摸彩蛋、久置打瞌睡（`GetLastInputInfo`）與尊重 DND 的番茄鐘提醒。
  Added `pet_behavior.py` for autonomous taskbar patrol, foreground window sitting, stay/edge/gravity drop physics, petting easter-egg reactions, idle sleep monitoring, and DND-respecting Pomodoro reminders.
- **Android 懸浮精靈升級與缺陷修復 (#26, #27, #28, #79, #80, #92)**：重構 `FloatingPetService.kt` 與 `PetScreen.kt`，支援相簿 PNG/GIF 頭像匯入至 `filesDir` 與圓形/圓角/原比例透明裁切（無圖回退 👽）、50%–200% 無段大小與貼邊半透明/露出比例即時套用（#92）、單擊展開環形快捷選單取代 Toast 轟炸（#79）、`START_STICKY` 服務自動恢復（#80），以及透過既有 `state.sync` 同步桌面狀態徽章與皮膚名稱（#28）。
  Upgraded `FloatingPetService.kt` and `PetScreen.kt` with custom PNG/GIF avatars + shape clipping, live-applied scale/opacity/edge-peek settings (#92), single-tap radial quick menu replacing Toast spam (#79), `START_STICKY` recovery (#80), and synced desktop state badge / skin name (#28).
- **測試與文件 (#66, #71)**：新增 `desktop-win/tests/test_shell2_skins.py`（涵蓋皮膚包驗證、匯入完整性、物理/行為純邏輯、`pet.js` Node 單元測試與 `pet.css` WCAG AA ≥ 4.5:1 對比度斷言）與 `docs/SKIN_PACK_GUIDE.md`。
  Added `test_shell2_skins.py` (including skin integrity, Node-executed JS checks, and `pet.css` WCAG AA >= 4.5:1 contrast assertions) and `docs/SKIN_PACK_GUIDE.md`.


### Shell 3 — 離線語音閉環與巨集工坊 / Voice Loop & Macro Studio (#29–#38, #64, #73, #85, #86, #89, #90, #93)

### 新增功能 / Added
- **#29 桌面端離線 VAD + ASR 語音閉環**：新增 `phantomshade/asr_engine.py`，喚醒詞命中後在同一 `sounddevice.InputStream` 自動啟動 Silero VAD（threshold=0.5、min_silence=0.5s、min_speech=0.25s、max_speech=12s）與離線 SenseVoice-small int8（或 Zipformer）辨識，辨識結果自動送入 `CommandHandler.handle(text, "asr")`；未安裝 ASR 模型時優雅降級並彈出一鍵下載審批氣泡。
  **#29 Desktop Offline VAD + ASR Closed Loop**: Added `phantomshade/asr_engine.py` reusing the active `sounddevice.InputStream` after wake-word detection for Silero VAD segmentation and offline SenseVoice-small int8 / Zipformer transcription routed into `CommandHandler.handle(text, "asr")`, with graceful degradation and one-click download approval when ASR models are absent.
- **#30 麥克風裝置選擇器與即時音量條（VU Meter）**：`voice_wake.py` 支援 `deviceIndex` 選取、`list_input_devices()` 與 100ms RMS/dB 即時音量回報；`ui/voice_studio.html` 提供裝置下拉選單、即時分貝條與 `keywordsThreshold`（0.1–0.6）即時熱重載滑桿。
  **#30 Microphone Selector & Live VU Meter**: Added `deviceIndex` selection, `list_input_devices()`, and 100ms RMS/dB metering in `voice_wake.py`, exposed in `ui/voice_studio.html` alongside a live `keywordsThreshold` (0.1–0.6) hot-reload slider.
- **#31 桌面視覺化喚醒詞編輯器**：新增 `phantomshade/keywords_editor.py` 與 `ui/voice_studio.html` 喚醒詞表格介面，支援觸發詞自動轉拼音聲母韻母（不認識字元顯示手工範例提示）、權重分數、停用/刪除、無損 round-trip 寫回 `keywords.txt` 與儲存後熱重載。
  **#31 Visual Wake-Word Editor**: Added `phantomshade/keywords_editor.py` and table UI in `ui/voice_studio.html` with auto pinyin initial/final conversion, boost weights, lossless `keywords.txt` round-trip, and hot-reload on save.
- **#32 Android 端 sherpa-onnx AAR / JNI 整合**：新增 `android-app/app/deps_shell3.gradle` 鎖定官方 `sherpa-onnx-2.0.3.aar`（GitHub Releases + SHA-256 校驗），使 `VoiceWakeManager.nativeAvailable` 可正式啟用並保留無庫優雅降級。
  **#32 Android sherpa-onnx AAR / JNI Integration**: Added `android-app/app/deps_shell3.gradle` pinning official `sherpa-onnx-2.0.3.aar` (GitHub Releases with SHA-256 verification) so `VoiceWakeManager.nativeAvailable` enables cleanly while keeping graceful degradation.
- **#33 Android 模型下載器與離線 KWS + ASR**：新增 `voice/ModelDownloader.kt`（HTTP Range 斷點續傳、SHA-256 校驗、進度/取消、安裝至 `filesDir/models/`）、`onnx/OfflineRecognizer.kt` 與 `ui/screens/VoiceModelsSheet.kt`（經 `SettingsScreen.kt` 單行 `VoiceModelsEntry(state) // [S3]` 接入），`VoiceWakeManager` 改由 `filesDir` 載入模型並支援「轉發給電腦執行」或「手機本機執行」。
  **#33 Android Model Downloader & Offline KWS + ASR**: Added `voice/ModelDownloader.kt` (HTTP Range resume, SHA-256 verify, progress/cancel, `filesDir/models/`), `onnx/OfflineRecognizer.kt`, and `ui/screens/VoiceModelsSheet.kt` (integrated via `VoiceModelsEntry(state) // [S3]`), updating `VoiceWakeManager` to load from `filesDir` with Local vs Forward-to-PC ASR modes.
- **#34 雙端離線語音回饋（TTS）**：桌面端新增 `phantomshade/tts_engine.py`（WinRT SpeechSynthesizer → pyttsx3 → 靜默三層降級，`voice.json` 獨立管理開關/音量/觸發時機）；Android 端新增 `tts/TtsSpeaker.kt`（系統 `TextToSpeech`）；雙端均遵守勿擾（DND）模式。
  **#34 Cross-Platform Offline TTS**: Added desktop `phantomshade/tts_engine.py` (WinRT → pyttsx3 → silent fallback, configured in `voice.json`) and Android `tts/TtsSpeaker.kt` (system `TextToSpeech`), both honoring DND.
- **#35 視覺化自訂指令與巨集工坊（Macro Studio）**：新增 `phantomshade/macro_engine.py` 與 `%LOCALAPPDATA%\PhantomShade\macros.json`，支援 `launch_exe`（限絕對路徑）、`open_url`、`send_hotkey`、`webhook` 與須經審批氣泡核准的 `run_powershell` / `run_python`，於內建意圖之後、未知指令之前匹配。
  **#35 Visual Macro Studio**: Added `phantomshade/macro_engine.py` and `macros.json` supporting `launch_exe` (absolute path guard), `open_url`, `send_hotkey`, `webhook`, and approval-gated `run_powershell` / `run_python`, matched after built-in intents and before unknown fallback.
- **#36 巨集跨端同步與手機一鍵觸發**：桌面端變更巨集時廣播 `macros.sync`（`{"macros":[{"id","label","trigger"}]}`）；Android 端 `LinkClient` 解析並提供 `MacroQuickBar` 一鍵發送 `voice.command`。
  **#36 Cross-Device Macro Sync & One-Tap Trigger**: Desktop broadcasts `macros.sync`; Android `LinkClient` parses it and exposes `MacroQuickBar` to trigger macros via `voice.command`.
- **#37 語音指令歷史與辨識糾錯別名表**：新增 `%LOCALAPPDATA%\PhantomShade\voice_history.jsonl`（500 筆環形緩衝）與雙端別名正規化（多對一、大小寫與繁簡容錯），`voice_studio.html` 提供歷史列表與「一鍵加入別名」按鈕。
  **#37 Voice Command History & Alias Correction**: Added 500-entry ring buffer `voice_history.jsonl` and cross-platform alias normalization (multi-to-one, case-insensitive, Trad/Simp tolerant) with one-click "Add Alias" in `voice_studio.html`.
- **#64 Android JUnit 單元測試**：新增 `MacroSyncAndAliasTest.kt` 與 `VoiceModelDownloaderAndStateTest.kt`，涵蓋 `macros.sync` 解析、別名正規化、`ModelDownloader` 斷點續傳/SHA-256 驗證與狀態邏輯。
  **#64 Android JUnit Tests**: Added `MacroSyncAndAliasTest.kt` and `VoiceModelDownloaderAndStateTest.kt` covering `macros.sync` parsing, alias normalization, `ModelDownloader` resume/SHA-256 verification, and state invariants.

### 修復 / Fixed
- **#38 / #78 Android 前景服務狀態同步**：`AppStateHolder.startFloatingPet` 改用 `ContextCompat.startForegroundService` 並透過 `ActivityManager` 查詢同步 `serviceRunning`。
  **#38 / #78 Android Foreground Service State Sync**: `AppStateHolder.startFloatingPet` now uses `ContextCompat.startForegroundService` and synchronizes `serviceRunning` from running services.
- **#73 修正更新通知重複廣播**：移除 `commands.py::_check_update_async` 重複的 `ws.broadcast("bubble.notify")`。
  **#73 Fix Duplicate Update Broadcast**: Removed duplicate explicit `ws.broadcast("bubble.notify")` in `commands.py::_check_update_async`.
- **#85 修正 VoiceController.stop() 競態**：`stop()` 等待背景執行緒結束（`join(timeout=2.0)`）避免立即重啟雙開 PortAudio InputStream。
  **#85 Fix VoiceController.stop() Race**: `stop()` now joins the worker thread (`timeout=2.0s`) to prevent PortAudio double-open on immediate restart.
- **#86 修正 CommandHandler.handle() 例外卡住 processing**：為 `_dispatch` 加上 `try/except/finally`，確保異常時回覆錯誤氣泡並回到 `idle`。
  **#86 Fix CommandHandler.handle() Stuck Processing**: Wrapped `_dispatch` in `try/except/finally` so exceptions always push an error bubble and return to `idle`.
- **#89 / #90 / #93 Android 生命週期與事件上限**：`linkEvents` 上限 200 筆；`LinkClient` 與 `CommandBus.handler` 移至 app-scope `AppSessionRuntime`，旋轉不重建連線、退背景不清空 `CommandBus.handler`。
  **#89 / #90 / #93 Android Lifecycle & Event Cap**: Capped `linkEvents` at 200; moved `LinkClient` and `CommandBus.handler` into app-scoped `AppSessionRuntime` so rotation does not recreate the socket and `dispose()` does not null `CommandBus.handler`.


### Shell 4 — 桌面體驗、打包與工程治理 / Desktop Experience, Packaging & Governance (#39–#50, #66–#69, #71, #72, #81)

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


### Shell 5 — Android 工程成熟度 / Android Engineering Maturity (#51–#63, #65, #70, #87, #88)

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

## v0.6.0 (2026-12-07)

Android UI/UX overhaul round. The Android console was rebuilt from a single 712-line `MainActivity.kt` into a tabbed, token-based design system with full English / Traditional Chinese localization. Zero business logic changed: every WebSocket / mDNS / overlay / update / clipboard / battery flow, lifecycle hook and SharedPreferences key survives exactly as in v0.5.0. The Windows desktop app is unchanged in this round (a matching console reskin is planned separately).

### A. Information architecture

1. **Three-tab navigation** (Pet / Link / Settings) replaces the single scrolling debug-panel page: TopAppBar + NavigationBar with a live green connection dot on the Link tab, AnimatedContent tab transitions (fade + 8 dp slide, <= 200 ms).
2. **`MainActivity.kt` is 53 lines** (was 712): entry, theme bootstrap and permission request only. UI code moved to `ui/AppRoot.kt`, `ui/AppStateHolder.kt` (shared state container), `ui/theme/`, `ui/components/`, `ui/screens/`.
3. **Voice wake moved off the home screen** into Settings -> Experimental (coming soon): the raw "libsherpa-onnx-jni.so not bundled yet" developer string is gone, replaced with user-facing copy; the nativeAvailable gate and start/stop logic are preserved for the future AAR.
4. **Update channel is a settings row + ModalBottomSheet** (Stable / Beta) instead of a long pill button; release notes collapse behind an animated chevron.

### B. Design system

5. **Brand color tokens** (`ui/theme/Color.kt`): deep abyss dark surfaces (#0B0E14 / #121722 / #1B2231), spectral indigo-violet accent (#8B7CF6 dark / #6D5BD0 light), fully populated darkColorScheme / lightColorScheme with no bare Material defaults; WCAG AA text contrast in both themes.
6. **GlassCard component**: 20 dp corners, 1 dp inner-glow border drawn in the draw phase (`drawWithCache`, zero per-frame recomposition, API 26-35 safe, no blur dependency).
7. **StatusPill semantic badges** replace every emoji status string: connected / connecting / offline, permission granted / missing, and update result banners with OK / pending / error tones and a pulse animation.
8. **Custom components**: ShadeSwitch (spring + Role.Switch semantics), SettingsListRow (heightIn(min = 64 dp), fontScale-safe), SegmentedSelector for pet size S / M / L, SectionHeader with SpaceBetween alignment.

### C. Layout bug fixes (the round's trigger)

9. **The top bar no longer squeezes the theme toggle into vertical text**: standard TopAppBar, the long subtitle moved to Settings -> About, and the theme switch is an icon button.
10. **All buttons are single-line and equal height** (maxLines = 1, softWrap = false, ellipsis, weight-based rows): "Check for Updates" / "Open downloads page" no longer wrap at different heights, and the "Recent events" header lines up with its Clear action.
11. **Long text is clamped** (maxLines = 2 + ellipsis) everywhere; every row is heightIn-based (no fixed heights), verified at fontScale 1.3.

### D. Internationalization

12. **Full i18n**: every hardcoded UI string extracted to `res/values/strings.xml` (English) + `res/values-zh-rTW/strings.xml` (Traditional Chinese), 118 keys each in perfect parity, defaulting to the system locale with product-grade copy.
13. **Zero emoji in status strings** and zero developer TODO strings on any screen (verified by script scan).

### E. Preserved behavior (verified file-by-file)

14. All nine SharedPreferences keys and defaults unchanged (`phantomshade`: onboarded / darkTheme / host / port / autoConnect / updateChannel / autostartEnabled / clipboardSync / petScale); mDNS 8 s timeout, exponential-backoff reconnect, CommandBus forwarding, the download-complete receiver + 1 s progress poller, APK sha256 verification and every DisposableEffect cleanup are identical to v0.5.0. LinkClient callbacks now marshal to the main thread (a latent threading fix); rotation behavior is unchanged.
## v0.5.0 (2026-12-07)

Review-and-harden round. The brief's "known weak spots" were audited end to end: the in-app updater could make the app vanish, the console's whole self-update card was invisible, the Android updater crashed on Android 14 and installed the *debug* build, and the settings file could be corrupted by concurrent writes. Everything below is a concrete fix plus a small set of convenience features. No policy was relaxed: prerelease-first releases, bilingual commands, token-less silent update checks, side-effect-free tests and the five-place version bump all still hold.

### A. Critical correctness & stability

1. **Self-update no longer kills the app**: the relaunched exe is started with `--updated` and `main.py` retries the single-instance mutex for ~20 s. Before, the fresh build hit the mutex still held by the dying process and exited immediately (symptom: "PhantomShade disappears after updating").
2. **The single-instance mutex is released before relaunch** (`win32_utils.release_single_instance`), and a failed acquire no longer leaks a handle (which had made every later retry return "already running").
3. **`CreateMutexW`/`CloseHandle` now declare `HANDLE` restype/argtypes**: the previous ctypes defaults truncated 64-bit handles, so the mutex could never be closed reliably.
4. **Update swap rolls back**: if the staged file cannot be moved into place after the running exe was renamed, the original is renamed back instead of leaving the installation with no exe at all.
5. **`apply_update` refuses to run in a source checkout** (it would have renamed `main.py`) and refuses a zero-byte staged file.
6. **Staged file cannot escape the update directory**: version tags are sanitised (`sanitize_tag`) before being used in a filename.
7. **Cancel during checksum verification is handled**: a cancelled verify no longer reports "checksum verification failed" and no longer leaves a half-staged build.
8. **Config writes are atomic and serialised** (`config.save_config`: temp file + `os.replace` under an `RLock`). Concurrent saves from the JS bridge, HTTP server, WS thread, tray and updater used to truncate `config.json`, silently resetting position/token/settings on the next launch.
9. **`evaluate_js` calls are serialised** (per-server lock): concurrent pushes from the HTTP, WS, tray and update threads can no longer interleave two partial scripts inside WebView2.
10. **Multi-monitor position guard**: `is_position_visible`, `clamp_peek` and `center_position` now use the whole virtual desktop (`SM_*VIRTUALSCREEN`) instead of the primary monitor, so a pet on a second monitor (negative x) is no longer teleported to the primary centre at every launch.
11. **Console self-update card is visible again**: `.hidden` is `display:none !important`, so `el.style.display = ""` never restored the progress bar, Cancel button or Restart row. Everything now toggles the class (the entire v0.4.0 console update UI was invisible).
12. **Download button can no longer freeze the window**: `api.download_update` performs the GitHub check on a worker thread and returns `started`/`checking` immediately.
13. **Android 14/15 crash fixed**: the DownloadManager completion receiver is registered through `ContextCompat.registerReceiver(..., RECEIVER_EXPORTED)`; the bare `registerReceiver` throws `SecurityException` on targetSdk 34+.
14. **Android in-app update installs the release APK**: CI publishes `app-debug.apk` *and* `app-release.apk`, and the old picker kept the first (debug) one. A non-debug APK now always wins.
15. **Android download cannot get stuck**: the real DownloadManager status is polled; a failed download shows the reason and re-enables the button instead of displaying "Downloading... -1%" forever.

### B. Windows desktop: layout, DPI and performance

16. **High-DPI auto-fit**: after the window is shown the real WebView viewport is measured (`window.innerWidth/Height`) and the window is grown by the same ratio, so the CSS box is always 260×340. At 125 %/150 % scaling the viewport used to shrink to 208/173 px, which is why panels overflowed.
17. **Fluid panel layout**: settings rows wrap instead of pushing the control out of the panel, labels can shrink, and the range slider is width-capped.
18. **Menu grid is `auto-fit`** (min 62 px cells) with equal-height buttons: 9 buttons no longer squeeze into 3 columns at high DPI or wrap into ragged rows.
19. **Narrow-viewport media query** (`max-width: 230px`) scales type, padding and the menu for small/high-DPI viewports.
20. **Bubble text no longer breaks words mid-character**: `word-break: break-all` → `overflow-wrap: anywhere`; the bubble height is also clamped to the viewport (`min(200px, 58vh)`).
21. **State badge glow fixed** (`currentColor` was inherited black).
22. **Dragging is throttled to one animation frame**: pointer deltas are accumulated and flushed via `requestAnimationFrame` instead of one awaited pywebview round-trip per `pointermove` (dragging no longer lags behind the cursor).
23. **Approval bubbles are pinned**: an agent `state` push or another bubble can no longer wipe the Allow/Deny buttons while the hook is still waiting. Ordinary bubbles are deferred and shown after the decision; the approval auto-expires after 45 s.
24. **Console history keeps its scroll position**: the list re-renders only when the data actually changed (previously the 2 s poll scrolled back to the top while you were reading).
25. **The bubble-duration slider is no longer reset mid-drag** by the 2 s status poll.
26. **Console update progress has a visible track** (the fill used to float on the card background).
27. **Console gains `Ctrl+R` (refresh) and `Ctrl+K` (focus the command box)**.
28. **Console layout collapses to one column under 760 px** and tightens padding, for small windows/high DPI.
29. **`prefers-reduced-motion` support** for the pet animations.

### C. Windows desktop: behaviour & settings

30. **The console no longer opens on every boot**: `console.showOnStart` now defaults to `false` and the console opens automatically only on the first launch (`console.introShown`). There is a new "Open this console on start" toggle in the console and a matching toggle in the pet's Settings.
31. **The firewall hint shows once** (`hints.firewallShown`) instead of on every launch; the pet's welcome hint likewise shows once per install (`hints.welcomeShown`).
32. **"My IP" pairing helper**: `get_about` returns the LAN address and a ready-to-type pairing line; the pet Settings and the console show it with a one-tap **Copy**.
33. **Copy diagnostics**: `get_diagnostics`/`copy_diagnostics` produce a local-only support bundle (version, frozen flag, Python/runtime, config+log paths, ports, LAN IP, DND, tray, autostart, update phase, history count) for bug reports. No telemetry, clipboard only.
34. **DND now also silences the phone**: `bubble.notify` used to be forwarded even when the PC was muted; it is suppressed now (critical update notices still bypass).
35. **Update-available bubbles bypass DND** everywhere (startup check, manual "check update", "update now"), per the policy that only critical notices may.
36. **Duplicate consecutive bubbles are merged** (same text within 5 s updates the existing history entry instead of flushing the 20-slot history during an agent error loop).
37. **`set_config` deep-merges** so a partial JSON patch cannot wipe nested defaults.
38. **`state_server.stop()` closes the socket and joins the thread** (clean restart/shutdown).

### D. Commands (additive; every historical phrase kept)

39. **"unmute" is its own intent**: it used to match the `mute` pattern and toggle mute *on*.
40. **New window intents**: "open console", "hide pet", "show pet" — voice can now do everything the quick menu can (`CommandHandler` callbacks wired in `main.py`).
41. **New "my ip" / "pairing" intent** (also 我的 IP / 配對): replies with the LAN address + WS port so the phone can be linked without `ipconfig`.
42. **New "cancel update" intent** (取消更新 / 停止更新).
43. **"update now" and "check update" are pinned against shadowing** by tests: the generic `updates?` pattern can no longer swallow the self-update intent, and `download page` never triggers a model download.
44. **Help text refreshed** to list the new commands and mention cross-monitor dragging.

### E. Android

45. **Release notes on the phone**: the About card shows the same scrollable release notes as the desktop when a newer version exists.
46. **Cancel button for the APK download** (policy: every background download can be cancelled).
47. **Compose state is written on the main thread** after the update check (was mutated from a `Thread {}`).
48. **Floating pet cannot be lost off-screen**: drag and the saved position are clamped to the current screen (WindowMetrics on API 30+), including after a rotation or resolution change.
49. **`getExternalFilesDir(null)` null-safe** and downloads use `setDestinationInExternalFilesDir` (a `file://` destination is rejected on some Android 10+ builds and needed a storage permission on older ones).
50. **Quiet receiver unregistration** so a configuration change or shutdown cannot crash the activity.

### F. Tests, CI and docs

51. **Test suite grown from 59 to 116 checks**: multi-monitor guards, duplicate-bubble merge, DND/phone forwarding, updater cache, asset picking, self-update guards (non-frozen refusal, tag sanitising), atomic/concurrent config saves, legacy config migration, pairing text, hook event mapping, bilingual and shadowing intent tests.
52. **Version-sync test**: `version.py`, `__init__.py`, `Version.kt`, `app/build.gradle` (versionName + numeric versionCode) and the matching CHANGELOG section must agree, enforced by the test suite instead of review discipline.
53. **`netinfo.py`** extracts the LAN-IP helper from `mdns.py` so commands/API can use it without importing zeroconf.
54. **ARCHITECTURE.md / README.md updated** for the new update flow, the console-on-start policy, the pairing helper and the diagnostics bundle.
55. **versionCode 6 / versionName 0.5.0.**

### G. Second review round (cross-agent findings)

56. **Agent hooks authenticate**: `phantom_hook.py` reads the generated token from `config.json` and sends `X-Phantom-Token` on every POST. `config.py` auto-generates a token and the state server answers unauthenticated POSTs with 401, so *every* agent state push silently failed before.
57. **Hook approval timeout 0.4 s → 45 s**: the server waits up to 42 s for an Allow/Deny decision; the hook used to give up before a human could even read the bubble.
58. **Command replies stay visible**: `handle()` returns to idle *before* pushing the reply bubble. The frontend hides the bubble on an idle state push, so every reply used to flash for a single frame and vanish.
59. **The bubble-duration setting finally applies**: `push_bubble(ttl_ms=None)` (the new default) resolves from `bubble.ttlSec` (3-20 s) instead of a hardcoded 8000 ms; command replies follow the setting too. Explicit values (0 = persistent progress bubbles, fixed notice durations) keep their exact behaviour.
60. **No duplicate phone notifications**: `CommandHandler` no longer broadcasts `bubble.notify` itself — `push_bubble` already forwards via `StateServer.on_message`, so every command reply reached the phone twice.
61. **`voice.command` runs off the event loop** (default executor): a blocking intent (`webbrowser.open`, clipboard, subprocesses) no longer stalls heartbeats and every other message for all connected phones.
62. **Self-update downloads are restricted to GitHub-owned hosts** (`_assert_allowed_url`, same allowlist policy as PhantomCheck's `isAllowedGitHubDownloadUrl`).
63. **Android APK is verified against the published `.apk.sha256` sidecar** before the installer opens; a mismatch deletes the staged download and aborts. DownloadManager progress also switched to 64-bit arithmetic (the old `Int` percent overflowed once the APK passed 21 MB).
64. **Test suite grown from 116 to 126 checks**: hook token/timeout, idle-before-bubble ordering, bubble TTL from settings, no duplicate broadcast, persistent-bubble TTL, download host allowlist.

## v0.4.0 (2026-12-07)

Convenience + UX overhaul round (60 numbered changes). The headline: **in-app self-update on both platforms** - checking for an update no longer means opening a browser; the desktop downloads, verifies and swaps its own exe, and the Android app downloads the APK and overwrite-installs it. Plus a large desktop UX/layout pack, new hardware command intents, and Android reliability improvements.

### A. Windows desktop: in-app self-update (headline)
1. **check_update now returns asset info**: `exeUrl`, `sha256Url`, `assetSize` are parsed from the GitHub release assets (updater.py).
2. **New `self_update.py` module**: staged background download to `%LOCALAPPDATA%/PhantomShade/update/` with a progress callback.
3. **sha256 verification**: the published `.sha256` sidecar is downloaded and compared before anything is installed; a mismatch aborts the update.
4. **Pollable update state**: `phase` (idle/downloading/ready/applying/error), progress %, downloaded/total bytes, version, error text.
5. **Cancel support**: an in-flight self-update download can be aborted at any time (partial file removed).
6. **One-click apply**: `apply_update()` renames the running exe to `PhantomShade.old.exe`, moves the staged build into place, launches it and exits - the app updates itself in place.
7. **Startup housekeeping**: leftover `*.old.exe` and staged files are cleaned on every launch.
8. **New JS API methods**: `download_update`, `get_update_state`, `cancel_update`, `apply_update`.
9. **About panel "Download & Install" button** with a live progress bar and MB readout.
10. **About panel "Restart to Update" button** appears once the download is verified.
11. **Console update card**: progress bar, MB readout, **Cancel download** button and a **Restart to Update** row.
12. **Console header badge**: "🔔 Updating... / Update ready!" chip while an update is in flight.
13. **"update now" command intent**: type it in the command box to run the whole flow hands-free.
14. **`update.autoDownload` setting (default on)**: after the startup check finds a newer version, the download starts in the background automatically.
15. **Approval bubble on completion**: once the download is verified, an Allow/Deny bubble offers "Restart to update" (the install itself always asks).
16. **Update notifications bypass DND**: update-available / update-ready bubbles always show (critical notices).

### B. Android: in-app APK update + overwrite install
17. **UpdateChecker returns `apkUrl`**: the release APK asset URL is parsed alongside the version info.
18. **New `update/UpdateInstaller.kt`**: system DownloadManager download (survives app death, visible notification) + FileProvider + `ACTION_VIEW` install intent.
19. **`REQUEST_INSTALL_PACKAGES` permission** + `canInstall()` check and a one-tap jump to the "Install unknown apps" settings page.
20. **New `res/xml/file_paths.xml`** + FileProvider declaration in the manifest.
21. **About card "Download & Install" button** with a live LinearProgressIndicator.
22. **Auto-launch installer on completion**: when the DownloadManager finishes, the system installer opens automatically.
23. **Overwrite install guaranteed**: identical `applicationId` + monotonically increasing `versionCode` (5) means the new APK replaces the old app in place - settings and data survive.
24. **versionName 0.4.0 / versionCode 5.**

### C. Windows desktop: UX / layout pack
25. **Pet menu re-laid-out as a 3×3 grid** (was a cramped 2-column list).
26. **Esc closes every popup** (menu, panel, command box) from anywhere.
27. **Command history**: the last 20 commands are persisted in config; ↑/↓ arrows recall them in the pet command box.
28. **Command echo bubble**: submitting a command shows "⌨️ <text>" so voice-style feedback confirms what was sent.
29. **Real toggle switches** in Settings (boolean rows are switches now, not On/Off chips).
30. **New "Auto-download new versions" toggle** in Settings and the console.
31. **Bubble max-height + scrolling**: long release notes scroll inside the bubble instead of overflowing the window.
32. **Update dot on the About menu button**: the menu lights up green when a newer version is known.
33. **Console manual Refresh button** in the header.
34. **Console polling pauses while the window is hidden** (document.hidden) and refreshes immediately on return - less idle CPU.
35. **Console history shows full timestamps** (YYYY-MM-DD HH:MM:SS, was HH:MM only).
36. **Console history level filter chips**: All / Success / Warn / Error.
37. **Console command box ↑/↓ history** (same persisted list as the pet).
38. **Console "Send a test bubble" button** for verifying notifications end-to-end.
39. **Tray tooltip shows the version** ("PhantomShade v0.4.0").
40. **Tray "Start with Windows" toggle item** with a live checkmark.

### D. Windows desktop: new command intents & robustness
41. **Volume intents**: "volume up / volume down / mute" (keybd_event VK_VOLUME_*).
42. **Media intents**: "play pause", "next track", "previous track" (VK_MEDIA_*).
43. **Lock screen intent**: "lock screen" (LockWorkStation).
44. **Time & date intents**: "what time is it", "what is the date".
45. **Battery intent**: "battery" (GetSystemPowerStatus, shows % and charging state).
46. **win32_utils additions**: `send_vk_key`, `volume_step`, `media_key`, `lock_workstation`, `system_battery`, `is_position_visible`.
47. **Single-instance failure now shows a MessageBox** (a windowed exe has no console, `print` was invisible).
48. **File logging**: logs mirror to `%LOCALAPPDATA%/PhantomShade/PhantomShade.log`, truncated to the last 200 KB at startup - the only way to diagnose field issues in a windowed exe.
49. **Off-screen position guard**: a saved pet position that lands outside the current monitor layout (unplugged dock, resolution change) is auto-reset to the screen center at startup.
50. **Unknown commands now suggest help** ("Type \"help\" to see everything I can do") instead of a dead-end echo.
51. **Wake-model download is cancellable** (`cancel_model_download` API + DownloadCancelled handling).
52. **"test bubble" intent** backs the console test button.

### E. Android: reliability pack
53. **Periodic device.status**: the phone re-reports battery/charging every 5 minutes while connected (the desktop bubble stays fresh).
54. **Host/port persistence + auto-reconnect**: the last desktop address is remembered; with autoConnect (default on) the app reconnects on launch.
55. **POST_NOTIFICATIONS runtime request** on Android 13+ (notifications silently failed before).
56. **Overlay permission re-checked on every resume** (returning from system Settings updates the UI immediately).
57. **Floating pet position persistence**: the pet reappears where it was last left.
58. **Floating pet size setting** (S/M/L, persisted, applied on next start).
59. **Update flow saves the discovered desktop**: mDNS-resolved addresses are persisted too.

### F. Infrastructure & docs
60. **Test suite grown from 36 to 59 checks** (new intents, updater asset parsing, self-update state machine, command history, position guard).
61. **New `AGENT_REVIEW_BRIEF.md`**: a hand-off brief for review agents (known issues, review checklist, project policies).
62. README and ARCHITECTURE updated with the self-update flow.

## v0.3.0 (2026-12-07)

English localization + full-screen console round. The entire UI, code comments, docs and release notes are now English, and the desktop app gains a full-screen control console so it can always be controlled and exited.

### Windows desktop: full-screen control console
- **Console window (v0.3.0 headline)**: a normal, resizable, maximized window ("PhantomShade Console") with a title bar, opened from the pet menu (🖥 Console), the tray ("Open Console"), or automatically on start. Closing it only closes the console; the pet and tray keep running.
- **Guaranteed exit**: a prominent red "Quit PhantomShade" button in the console header closes every window (console + pet) and stops the tray. The pet menu and tray Quit items do the same. No more "cannot quit" situations.
- **Console cards**: Pet (show/hide, size S/M/L, reset position), Notifications (DND, bubble duration, history with clear), Updates (channel, auto-check, synchronous check with release notes), Cross-device (clipboard sync, link port, find my phone), Autostart, Voice (start/stop/download model), Command input, About. The console polls status every 2 s.

### Windows desktop: English UI + fixes
- **Full English UI**: pet menu, settings/about/history panels, bubbles, tray menu, approval prompts and all command replies are English (Chinese command phrases still work, e.g. "找手機" still finds the phone).
- **English command patterns added**: "find my phone", "note ...", "open url ...", "copy to phone", "check update", "download page", "good night", "notepad", "calculator", "browser", "help", "about".
- **show_pet API**: the console and tray can bring the pet back after hiding.
- **clear_history API**: one-tap history clearing from the console.
- **check_update_sync API**: the console shows update results (including release notes) without needing push callbacks.
- **quit_app hardening**: closes all windows via a single quit callback, with a fallback that destroys each window individually.

### Android: English UI
- **Full English UI**: onboarding guide, console cards, floating pet toasts/notifications, link client messages, update checker texts.
- **App name**: now "PhantomShade" (was localized).
- versionCode 4 / versionName 0.3.0.

### Documentation & infrastructure
- **README.md rewritten in English** (project intro, quick start, cross-device guide, release policy).
- **ARCHITECTURE.md added**: full system design (processes, HTTP 47825 / WS 47826, mDNS, sherpa-onnx KWS, protocol, CI/CD).
- **CHANGELOG.md translated to English** (v0.1.0 - v0.3.0).
- **shared-protocol docs and schema**: English; schema now includes the v0.2.0 message types (findmyphone.ring, note.push, clipboard.sync, url.open, device.status, device.status.request).
- **Code comments/docstrings**: all Python and Kotlin sources now English.
- **CI workflow comments**: English; test count now 36.

## v0.2.0 (2026-12-07)

PhantomCheck port round: ported every proven PhantomCheck technique and rebuilt the operation model around "not intuitive, not beginner-friendly" (single-click menu + settings panels instead of double-click typing only). 36 features and fixes.

### Windows desktop: operation model rebuilt
- **Single-click quick menu**: single-click the pet opens an 8-button menu (Settings / About / History / DND / Find phone / Note / URL / Hide); double-click is the command input. Beginners can do everything without memorizing commands.
- **Settings panel (GUI)**: update channel (stable/beta), auto-check on start, DND, bubble duration (3-20 s), pet size (0.8x/1.0x/1.2x), clipboard sync, autostart - all GUI toggles, applied immediately.
- **About panel**: version, repo link, WS port, with "Check for Updates" and "Open downloads page" buttons.
- **Scrollable release notes**: when a new version is found, its release notes are scrollable right inside the About panel.
- **One-tap quick actions**: menu shortcuts to common features (find phone, quick note, open URL, DND) without typing.
- **Notification history (20 entries)**: review missed bubbles anytime; in DND mode bubbles only go to history.
- **Position reset**: one tap brings the pet back on screen if it was dragged away.
- **Hide pet**: via tray or menu (only offered when the tray is available, so it can always be restored).

### Windows desktop: system integration (PhantomCheck policies)
- **System tray**: pystray menu (Show / Hide / DND / Check for Updates / About / Quit); auto-degrades when unavailable.
- **Autostart**: HKCU Run key (settings toggle, no admin rights needed).
- **Single-instance guard**: named mutex; a second launch exits immediately.
- **Auto-check on start**: background, silent on failure, one bubble only when a newer version exists.
- **Triple click-through defense**: actively clears `WS_EX_LAYERED` / `WS_EX_NOACTIVATE` / `WS_EX_TRANSPARENT` (the three style bits that cause "cannot click / cannot type"; idempotent, restores any residue).

### Windows desktop: cross-device feature pack (PhantomCheck v5.0.0)
- **Find my phone**: say "find my phone" → the phone rings + vibrates + notifies, auto-stops after 30 s.
- **Quick note**: "note ..." → the text is pushed to the phone notification immediately.
- **Open URL**: "open url ..." → the phone's browser opens it.
- **Clipboard sync**: "copy to phone ..." → written to the phone clipboard (**off by default**, must be enabled explicitly).
- **Device status**: the phone reports battery level and charging state on connect ("Phone battery 85% (charging)").

### Android
- **3-step onboarding guide**: first launch walks through "what PhantomShade is → install the desktop app → scan and connect"; skippable, shown once.
- **Dark/light theme toggle**: one tap top-right, preference remembered (default dark).
- **Autostart pet on boot**: BootReceiver starts the floating pet after reboot (needs overlay permission + the setting on; silently skipped otherwise); the floating pet service became a foreground service (specialUse type + LOW notification), otherwise Android 8+ rejects background starts.
- **Settings card**: autostart toggle, clipboard sync toggle (default off), one-tap "Report battery".
- **Find-my-phone ringing**: default ringtone + waveform vibration + notification.
- **Note & clipboard notifications**: quick notes appear as notifications (falls back to Toast when notification permission is missing on Android 13+).
- **Event history**: shows the last 8 events with one-tap clear.
- **Privacy hardening**: `allowBackup="false"` + `dataExtractionRules` (local IP / connection history never enter cloud backups).
- **Notification channel**: "PhantomShade cross-device notifications" on Android 8+, individually mutable.

### CI/CD
- **Logic tests in CI**: 34 pure-logic tests (`desktop-win/tests/test_logic.py`) run on every build.
- **.sha256 assets**: every exe/apk ships with a separate sha256 file for integrity verification.
- **CHANGELOG-based release notes**: Release bodies are taken from the matching CHANGELOG section (auto-generation disabled).

## v0.1.1 (2026-12-07)

Big fix round from v0.1.0 field testing: click-through, cannot type, phone cannot connect, UI issues.

### Windows desktop
- **Fixed complete click-through**: `apply_pet_transparency` set `WS_EX_LAYERED` without calling `SetLayeredWindowAttributes`, so DWM treated the whole window as alpha=0 and every click fell through (even the model-download prompt buttons were unclickable). Now LAYERED is not used at all; transparency comes from `WS_EX_NOREDIRECTIONBITMAP` + DWM glassing, with residual style bits actively cleared (idempotent).
- **Fixed cannot type**: window creation switched to `focus=True` (`focus=False` auto-adds `WS_EX_NOACTIVATE`, so the command input never got keyboard focus), and the NOACTIVATE style is removed.
- **Fixed startup ordering**: voice wake start, model download prompt, firewall hint and update check all moved to background threads after the window `shown` event, avoiding silent `evaluate_js` failures before the frontend was ready.
- Added "about" command (version / repo / update channel / WS port), "check update" (stable / beta channels, PhantomCheck policy: no token, silent on failure), "open downloads page".
- Auto-check on start (background, bubble only on newer versions); firewall allow hint when the cross-device link is enabled.
- Operation hint bubble on frontend load (drag to move · double-click to command).

### Android
- **Fixed cannot connect to Windows**: `usesCleartextTraffic="true"` (targetSdk 28+ blocks cleartext `ws://` by default); added `ACCESS_NETWORK_STATE` / `ACCESS_WIFI_STATE` / `CHANGE_WIFI_MULTICAST_STATE` permissions for mDNS scanning.
- **Fixed notch occlusion**: `enableEdgeToEdge()` + root layout `windowInsetsPadding(WindowInsets.safeDrawing)` (targetSdk 35 forces edge-to-edge).
- Console rebuilt with section cards (floating pet / voice wake / cross-device link / about & updates), a connection status light (connected / connecting / disconnected), one-tap mDNS scan that fills IP/port and auto-connects, and troubleshooting hints.
- WebSocket client exponential-backoff auto-reconnect (1s → capped 30s, reset on connect; explicit `close()` does not reconnect).
- Added the "About & Updates" card: version info, stable / beta channel toggle, check for updates, open downloads page.

### CI/CD
- Added `prerelease/<tag>` branch trigger: publishes as a GitHub pre-release (PhantomCheck prerelease-first policy: pre-release first, then uncheck Pre-release on the Release page to promote).

## v0.1.0 (2026-12-07)

First automatically packaged release.

### Windows desktop (PhantomShade.exe)
- pywebview + Win32 transparent frameless topmost pet (dragging, edge-snap, double-click commands)
- Local HTTP state server 127.0.0.1:47825 (/state /say /approval /health)
- Offline voice wake (sherpa-onnx KWS): wake-word hit → idle → listening → processing
- One-tap wake model download (scripts/download_models.py, resumable + sha256 integrity check)
- Cross-device WebSocket server 0.0.0.0:47826 + mDNS advertisement _phantomshade._tcp.

### Android (app-debug.apk / app-release.apk)
- Compose console + global floating pet (dragging, edge-snap dimming, double-tap command input)
- WebSocket client + mDNS auto-discovery of the Windows side
- sherpa-onnx KWS JNI interface (wake activates once the AAR is integrated)
