# 隱私權聲明 / Privacy Policy

> 生效版本 / Effective: PhantomShade v0.7.0+

## 繁體中文（台灣）

### 1. 零遙測、無帳號、純本機架構
PhantomShade 是完全離線優先、以本機為中心的桌面寵物與跨端遙控工具：
- **無帳號系統**：不要求註冊、登入或綁定任何第三方雲端服務。
- **零遙測與零追蹤**：不收集使用分析、不回傳當機報告、不含廣告或追蹤 SDK。
- **不啟用雲端備份**：Android 端明確設定 `android:allowBackup="false"` 並搭配 `data_extraction_rules.xml`，確保本機設定、連線紀錄與憑證不會自動同步至 Google 雲端備份或裝置轉移。

### 2. 麥克風持續監聽與離線語音處理邊界
- **純離線辨識**：語音喚醒（Keyword Spotting / VAD）完全於裝置端透過本機 `sherpa-onnx` 引擎處理。
- **音訊不上雲**：麥克風音訊流僅在記憶體中即時偵測喚醒詞，**絕不錄製存檔、絕不上傳至任何遠端伺服器**。
- **使用者完全掌控**：未授權 `RECORD_AUDIO` 或關閉語音喚醒開關時，麥克風完全不啟動。

### 3. Android 特殊權限用途說明
| 權限 | 用途 |
| --- | --- |
| 懸浮視窗 (`SYSTEM_ALERT_WINDOW`) | 在其他應用程式上層顯示可拖曳的懸浮桌面寵物 |
| 麥克風 (`RECORD_AUDIO`) | 本機離線語音喚醒詞偵測（選用） |
| 通知 (`POST_NOTIFICATIONS`) | 顯示前景服務常駐通知與桌面端推送的氣泡提醒 |
| 相機 (`CAMERA`) | 掃描桌面端顯示的配對 QR Code（僅於開啟掃碼頁時啟用，不拍照存檔） |
| 忽略電池最佳化 | 降低系統於休眠時中止懸浮桌寵與背景保活看門狗的機率（選用） |
| 安裝未知應用程式 (`REQUEST_INSTALL_PACKAGES`) | 僅於使用者主動確認後，安裝從官方 GitHub Releases 下載並通過 SHA-256 驗證的更新 APK |

### 4. 資料落地清單（本機儲存內容）
#### Windows 桌面端（`%LOCALAPPDATA%\PhantomShade\`）
- `config.json`：視窗座標、寵物縮放比例、語音設定、WebSocket/mDNS 設定、更新頻道、勿擾模式（DND）、選用的本機認證 Token。
- `models/`：由使用者手動下載的離線語音模型檔案與 `keywords.txt`。
- `update/`：暫存的更新安裝檔與 `.sha256` 校驗檔（安裝完成或下次啟動時自動清理）。
- 本機診斷紀錄（僅存於本機，絕不自動上傳）。

#### Android 端（應用程式私有目錄）
- **SharedPreferences (`phantomshade`)**：引導完成狀態、深淺色主題/動態取色、語言偏好、桌面端 IP/Port、自動重連、開機自啟、保活開關、剪貼簿同步開關、更新頻道、寵物尺寸與位置。
- **Android Keystore 加密儲存 (`phantomshade_secure_prefs`)**：透過 AndroidX Security Crypto（`AES256_GCM` MasterKey）加密保存跨端配對 Bearer Token、TLS 憑證指紋與本機 `deviceId`。
- **Room 本地資料庫 (`phantomshade.db`)**：跨端指令紀錄、語音辨識歷史、電腦端推送的筆記/剪貼簿項目、離線待發送指令佇列（預設自動清理超過 90 天之舊紀錄）。
- **外部應用私有目錄 (`filesDir` / `externalFilesDir/updates/`)**：暫存的更新 APK 與本機語音模型檔案。

### 5. 網路連線範圍
- **區域網路（LAN）**：手機與 Windows 桌面端僅透過同一個區域網路（mDNS `_phantomshade._tcp.` 與 WebSocket `47826`）通訊；桌面端狀態伺服器僅監聽本機迴圈 `127.0.0.1:47825`。
- **更新檢查**：匿名向 GitHub Releases API 查詢最新版本，並僅允許從 GitHub 官方網域白名單（`github.com`、`githubusercontent.com`、`githubassets.com`、`github-releases.com`）下載更新資產。

### 6. 如何刪除您的資料
- **Android 端**：前往「系統設定 → 應用程式 → PhantomShade → 儲存空間 → 清除資料」，或直接解除安裝應用程式，即可徹底移除所有 SharedPreferences、Keystore 加密資料、Room 資料庫與暫存檔。
- **Windows 桌面端**：關閉 PhantomShade 後，直接刪除 `%LOCALAPPDATA%\PhantomShade\` 資料夾即可完整移除所有設定與下載的模型。

---

## English

### 1. Zero Telemetry, No Accounts, Local-First Architecture
PhantomShade is an offline-first, local-only desktop pet and cross-device companion:
- **No accounts**: No registration, login, or third-party cloud service is required.
- **Zero telemetry**: No analytics, crash reporting, advertising, or tracking SDKs are bundled.
- **No cloud backups**: Android explicitly sets `android:allowBackup="false"` with `data_extraction_rules.xml` so local preferences, history, and credentials are excluded from cloud backup and device transfer.

### 2. Microphone & Offline Voice Processing Boundary
- **On-device only**: Wake-word detection (Keyword Spotting / VAD) runs strictly on-device via the local `sherpa-onnx` engine.
- **Audio never leaves the device**: Microphone audio is processed in memory in real time and is **never recorded to disk or uploaded to any remote server**.
- **User-controlled**: The microphone is never accessed unless `RECORD_AUDIO` is granted and offline voice wake is explicitly enabled.

### 3. Android Permission Usage
- **Display over other apps (`SYSTEM_ALERT_WINDOW`)**: Renders the draggable floating pet overlay.
- **Microphone (`RECORD_AUDIO`)**: On-device offline wake-word detection (optional).
- **Notifications (`POST_NOTIFICATIONS`)**: Foreground service status notification and desktop-pushed bubble alerts.
- **Camera (`CAMERA`)**: Scans the pairing QR code displayed by the desktop console (active only while the scanner screen is open; no photos saved).
- **Ignore battery optimizations**: Reduces OS termination of the floating pet and keep-alive watchdog (optional).
- **Install unknown apps (`REQUEST_INSTALL_PACKAGES`)**: Installs user-confirmed updates downloaded from official GitHub Releases after SHA-256 verification.

### 4. Local Data Inventory
- **Windows (`%LOCALAPPDATA%\PhantomShade\`)**: `config.json` (window position, pet scale, voice/WS/update/DND settings, optional local auth token), `models/` (offline voice models & `keywords.txt`), `update/` (temporary update staging files, cleaned automatically).
- **Android (App-Private Storage)**:
  - `SharedPreferences (phantomshade)`: UI preferences, theme/locale, last desktop IP/port, autostart/keep-alive/clipboard/update channel toggles.
  - `Android Keystore Encrypted Store (phantomshade_secure_prefs)`: AES256_GCM encrypted pairing Bearer token, TLS certificate fingerprint, and `deviceId`.
  - `Room Database (phantomshade.db)`: Cross-device command history, voice recognition history, desktop-pushed notes/clipboard items, and offline pending command queue (auto-pruned after 90 days).
  - `filesDir / externalFilesDir/updates/`: Temporary downloaded APK updates and local voice models.

### 5. Network Scope
- **LAN only**: Phone-to-desktop communication uses local Wi-Fi mDNS (`_phantomshade._tcp.`) and WebSocket (`47826`). The desktop HTTP state server binds strictly to loopback (`127.0.0.1:47825`).
- **Update checks**: Anonymous requests to GitHub Releases API; downloads are restricted to an explicit GitHub domain allowlist (`github.com`, `githubusercontent.com`, `githubassets.com`, `github-releases.com`).

### 6. How to Delete Your Data
- **Android**: Open *System Settings → Apps → PhantomShade → Storage → Clear data*, or uninstall the app to wipe all preferences, encrypted keystore entries, Room databases, and cached files.
- **Windows**: Exit PhantomShade and delete `%LOCALAPPDATA%\PhantomShade\`.
