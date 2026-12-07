## Shell 3 — 離線語音閉環與巨集工坊 / Offline Voice Closed Loop & Macro Studio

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
