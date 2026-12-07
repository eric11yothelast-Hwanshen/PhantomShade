# PhantomShade（繁體中文說明書）

> 跨平台 AI Agent 狀態連動桌寵 × 離線語音喚醒指令中心（Windows 桌面端 + Android 手機／平板）
>
> English documentation: [README.md](README.md)

PhantomShade 是一隻常駐於桌面與手機的「幻影精靈」：

- **Windows 桌面端**：以 Python + pywebview（WebView2）+ 純 ctypes Win32 API 打造的無邊框透明置頂桌寵。內建本機 HTTP 伺服器（`127.0.0.1:47825`），接收 AI Coding Agent（OpenCode / Claude Code / Antigravity / MCP / Hook 腳本）推送的工作狀態（`idle / thinking / coding / building / error / done`），即時以氣泡顯示，並針對高風險指令提供「允許／拒絕」審批按鈕。
- **零摩擦操作與完整控制台**：
  - **單擊桌寵**開啟快捷選單，**雙擊**輸入指令，或按下全域快捷鍵 **`Alt+Space`** 喚出獨立快速指令面板（Command Palette）。
  - **全螢幕控制台（Console）**提供深色／淺色／跟隨系統主題與自訂強調色、英文／繁體中文即時切換、SQLite 持久化通知中心（關鍵字搜尋、來源篩選、JSON 匯出）、系統診斷與一鍵脫敏 ZIP 匯出、AI Agent Hooks 一鍵安裝精靈與擴充工具列。
  - **迷你控制列（Mini Dock）**與**多狀態系統匣圖示**（正常＝紫、聆聽＝青、斷線＝灰、勿擾＝紅、有更新＝綠點角標）。
  - **啟動畫面（Splash Screen）**與**多螢幕熱插拔保護**（拔除螢幕或變更解析度時自動拉回可視範圍）。
- **離線語音喚醒**：採用 sherpa-onnx 開放詞彙關鍵字偵測（KWS）；編輯 `models/keywords.txt` 即可自訂喚醒詞，無須重新訓練。
- **Android 伴侶 App**：以 Kotlin + Jetpack Compose 打造的全域懸浮桌寵（自由拖曳、貼邊半透明、雙擊指令），支援 mDNS 自動探索與 WebSocket 跨裝置連動。
- **共用通訊協議**：`shared-protocol/` 定義雙端共用的 JSON WebSocket 訊息格式。
- **自訂皮膚包**：請參閱 [皮膚包製作指南（docs/SKIN_PACK_GUIDE.md）](docs/SKIN_PACK_GUIDE.md)。

## 專案結構

```
PhantomShade/
├── desktop-win/                 # Windows 桌面端（Python + pywebview + Win32）
│   ├── main.py                  # 主程式進入點
│   ├── phantomshade/            # 核心套件（state_server / ws_server / api / i18n / display_guard / hotkey_manager / splash_window / hooks_wizard / ext/）
│   ├── scripts/                 # download_models.py、make_icons.py
│   ├── ui/                      # 原生 HTML/CSS/JS 前端（pet / console / palette / mini_dock / locales/）
│   ├── hooks/                   # Agent Hook 橋接腳本（phantom_hook.py）
│   ├── packaging/               # Inno Setup 安裝腳本（PhantomShade.iss）
│   ├── assets/                  # 應用程式圖示（icon.ico）
│   └── build.spec               # PyInstaller 單檔打包規格
├── android-app/                 # Android App（Kotlin + Jetpack Compose）
├── shared-protocol/             # 跨平台 JSON WebSocket 協議
├── scripts/check_versions.py    # 五處版號一致性驗證腳本
└── .github/workflows/           # 模組化 CI/CD（build.yml / release.yml / security.yml）
```

完整系統架構設計請參閱 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 快速開始

### Windows 桌面端安裝與執行

**方式 A：直接下載安裝（推薦）**
前往 GitHub Releases 下載：
- `PhantomShade-Setup-vX.Y.Z.exe`（正式 Windows 安裝程式，支援開始功能表捷徑、開機自啟選項與無感覆蓋升級）
- 或 `PhantomShade-Portable-vX.Y.Z.exe`（免安裝單檔綠色版）

**方式 B：從原始碼執行**

```powershell
cd desktop-win
pip install -r requirements.txt
python main.py
```

### 語音喚醒設定

首次啟動若尚未下載離線語音喚醒模型，桌寵會以氣泡詢問是否自動下載（中英雙語 `zh-en` 模型約 38 MB）。也可手動執行：

```powershell
python scripts/download_models.py              # 預設 zh-en（中英雙語，推薦）
python scripts/download_models.py --model zh   # 僅中文
python scripts/download_models.py --model en   # 僅英文
python scripts/download_models.py --list       # 查看安裝狀態
```

**自訂喚醒詞**（免重新訓練）：編輯 `models/keywords.txt`，每行一個喚醒詞（拼音聲母／韻母以空白分隔）：

```
x iǎo yǐng @小影
āi jìng lín @幻影精灵
```

### AI Agent 狀態連動設定（OpenCode / Claude Code / Antigravity）

1. 開啟控制台 → **AI Agent 連動設定（AI Agent Hooks Setup）** 區塊。
2. 點擊 **偵測 Agent 設定**，系統會自動掃描 OpenCode（`~/.config/opencode` 或 `%APPDATA%\opencode`）、Claude Code（`~/.claude`）與 Antigravity（`~/.antigravity`）。
3. 點擊 **Preview / Setup** 檢視即將寫入的完整 JSON，確認後點擊 **確認寫入**（原設定檔會自動備份為 `.bak`）。
4. 點擊 **發送模擬 Coding / Error 測試** 驗證本機 `127.0.0.1:47825/state` 是否正常回應。

也可直接以 HTTP POST 測試（需帶入 `config.json` 內的 `X-Phantom-Token`）：

```bash
curl -X POST http://127.0.0.1:47825/state \
  -H "Content-Type: application/json" \
  -H "X-Phantom-Token: <你的 token>" \
  -d '{"state":"coding","message":"Editing main.py","title":"PhantomShade"}'
```

## 快速配對教學（Windows ↔ Android）

1. **確保雙端在同一個 Wi-Fi / 區域網路**，並已啟動 Windows 桌面端（監聽 `0.0.0.0:47826` 與 mDNS `_phantomshade._tcp.`）。
2. **方式一：自動掃描 / QR 配對**：在 Android App 點擊 **掃描（Scan）**，或掃描桌面端顯示的配對資訊完成連線。
3. **方式二：手動輸入 IP 與 Token**：
   - 在桌面端對桌寵說或輸入 **`my ip`**（或「我的 IP」／「配對」），或在控制台「跨裝置連線」卡片一鍵 **複製** `192.168.x.x:47826`。
   - 將 IP、埠號 `47826`（以及若啟用驗證時的 Token）填入 Android App 後連線。
4. 連線成功後可使用：**尋找手機（Find my phone）**、**快速筆記（note ...）**、**遠端開啟網址（open url ...）**、**剪貼簿同步**（預設關閉，需手動啟用）與**手機電量回報**。

## 防火牆排除指南（含校園 Wi-Fi / Multicast 封鎖情境）

若 Android App 無法掃描或連上 Windows 桌面端，請依序檢查：

1. **Windows Defender 防火牆**：首次啟動若跳出「Windows 安全性警訊」，請務必勾選目前網路類型（私人／公用）並點擊「允許存取」。若誤按取消，可於「Windows Defender 防火牆 → 允許應用程式通過防火牆」允許 `PhantomShade.exe`，或放行入站 TCP `47826` 埠。
2. **校園 Wi-Fi / 企業網路封鎖 mDNS Multicast**：許多校園與公司 Wi-Fi 會封鎖 UDP `5353` 群播封包導致「自動掃描」找不到電腦。請改用**手動輸入 IP**（控制台一鍵複製 `IP:47826`）。
3. **AP Client Isolation（用戶端隔離）**：若連手動輸入 IP 都無法連線，代表路由器開啟了裝置隔離。請改用手機熱點或同一台家用 Wi-Fi 路由器，並在控制台「系統診斷」確認 `WS 47826` 狀態為 `in-use (active)`。

## 更新與發佈政策

沿用 PhantomCheck 的 **prerelease-first** 與免 Token 靜默檢查政策：

- 支援 **Stable（穩定版）** 與 **Beta（含預發佈版）** 通道切換。
- 控制台「更新」卡片會顯示完整 Markdown 更新日誌、安裝檔大小與 SHA-256 校驗狀態（✓／✗）。
- 支援背景下載、SHA-256 驗證與一鍵重新啟動套用；失敗時自動回滾，不留殘破安裝。

## 常見問題（FAQ）

- **Q：啟動時看到 3–6 秒載入畫面是正常的嗎？**
  A：正常。PyInstaller 單檔版解壓縮需要數秒，原生啟動畫面會在桌寵視窗就緒後自動淡出；若從原始碼執行且不需要，可在控制台「外觀與語言」關閉「啟動畫面」。
- **Q：拔除外接螢幕後桌寵不見了怎麼辦？**
  A：內建多螢幕保護（`DisplayGuard`）會自動將桌寵拉回主螢幕可視範圍；也可在控制台或系統匣點擊「重置至螢幕中央」。
- **Q：按下 `Alt+Space` 沒有反應？**
  A：代表 `Alt+Space` 已被其他工具（如 PowerToys Run）佔用，桌寵會於啟動時提示衝突。可在設定中調整快捷鍵，或改由控制台／系統匣開啟「快速指令面板」。
- **Q：遇到問題如何回報？**
  A：開啟控制台 → **系統診斷** → 點擊 **匯出診斷 ZIP**，系統會將已自動脫敏（遮罩 Token 與指紋）的設定檔、日誌與診斷資訊打包至 `%LOCALAPPDATA%\PhantomShade\exports\`，完全本機產生、絕不自動上傳。

## CI/CD 與工程治理

- `.github/workflows/build.yml`：PR / `main` 雙端建置與完整測試（桌面 `test_*.py` glob + Android 單元測試）。
- `.github/workflows/release.yml`：`prerelease/v*` 與 `release/v*` 雙階段發佈，產出 Portable exe、Inno Setup 安裝版 exe、Android APK、各別 `.sha256` 與 `SHA256SUMS.txt`。
- `.github/workflows/security.yml`：每週排程與 PR 安全掃描（gitleaks 密鑰檢測、`pip-audit`、Gradle 依賴提交掃描）。

## 授權條款

MIT © 2026 eric11yothelast-Hwanshen
