# PhantomShade v0.8.0 Release & Real-Device Smoke Checklist (#88)

> **Prerelease-First Mandatory Policy / 嚴格先 Pre-release 後正式版政策**：
>
> 1. 所有版號五處（＋`.iss`／前端）同步與 `CHANGELOG.md` 彙整，由 Vibe 於整合階段統一執行並先推送 **`prerelease/v0.8.0`**。
> 2. CI 自動建置 `PhantomShade-Portable-v0.8.0.exe`、`PhantomShade-Setup-v0.8.0.exe` 與 Android Debug/Release `.apk`（含 `.sha256` 與 `SHA256SUMS.txt`），並發佈為 GitHub **Pre-release**。
> 3. 必須在 **本機 Windows** 與 **實機 Xiaomi Poco F7** 完成下表全部項目實測通過後，才可由 Vibe 推送 `release/v0.8.0` 將同一個 tag 升格為正式版（Official Release）。

---

## 1. Pre-Tag Automated Engineering Gates (#01–#105 Baseline)

| Gate | Command / Workflow | Expected Result | Pass |
|---|---|---|---|
| Cross-platform version sync (8 places incl. `.iss` & frontend) | `python scripts/check_versions.py` | Exit `0`, all places match target `vX.Y.Z`, positive Android `versionCode` | [ ] |
| Bilingual i18n parity & zero raw keys | `python scripts/check_i18n_parity.py --report-unused` | Exit `0`, 0 missing/empty/placeholder-mismatched keys | [ ] |
| Python syntax compile all | `python scripts/py_compile_all.py` | Exit `0`, 0 syntax errors | [ ] |
| Full desktop pure-logic suite | `python desktop-win/tests/test_logic.py` + `test_shell1_*.py` + `test_shell2_skins.py` + `test_shell3_voice_macros.py` + `test_shell4_console.py` + `test_shell6_v080.py` + `test_i18n_parity.py` + `test_protocol_*.py` | 100% PASS, 0 failures, zero real side effects | [ ] |
| Android unit tests & Release R8 APK | `cd android-app && ./gradlew :app:testDebugUnitTest assembleDebug assembleRelease` | Exit `0`, APKs generated cleanly | [ ] |
| CI Security Scan | `.github/workflows/security.yml` (`gitleaks`, `pip-audit`, `gradle-audit`) | All 3 jobs green | [ ] |
| Windows Idle CPU / RAM Governance | `python scripts/measure_idle_cpu.py --name PhantomShade --include-children --duration 30` | `mean_cpu_pct < 1.0%`, `max_ram_mb < 250 MB` | [ ] |

---

## 2. 本機 Windows 實機冒煙驗收表（Local Windows Smoke Acceptance）

Test environment: Windows 11 (x64, DPI 100% & 125%/150%), Edge WebView2 Runtime installed, testing both `PhantomShade-Setup-v0.8.0.exe` and `PhantomShade-Portable-v0.8.0.exe`.

### A. 主視窗、導覽與快捷鍵 (#01–#15, #76, #82, #90, #97)
| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| W-01 | 主視窗首次最大化與狀態記憶 | 首次啟動直接開啟最大化無邊框 SPA 主視窗；調整尺寸／位置並重開後從 `window_state.json` 還原幾何狀態（最小不小於 `880×560`）。 | [ ] |
| W-02 | 8 分頁零空白（Zero Blank Screen） | 依序點選 `Home`、`Pet & Skins`、`Voice & Macros`、`Link & Devices`、`Notifications & Audit`、`Tools & Hooks`、`Diagnostics`、`Settings`；全部顯示骨架屏後正常載入，無 `undefined` 或白屏，`PhantomShade.log` 無 `ERROR [phantomshade.frontend]`。 | [ ] |
| W-03 | 快捷鍵系統 | `Ctrl+K` 全域喚出 Command Palette；`Ctrl+1..8` 切換 8 分頁；`Ctrl+B` 收合/展開側欄；`Ctrl+,` 跳設定；`Ctrl+R` 刷新目前分頁。 | [ ] |
| W-04 | 關閉視窗兩模式 (`ui.closeBehavior`) | 設為 `minimize_to_tray` 按右上角 `×`：主視窗隱藏至系統匣，桌寵與 WS 連線保持運作；設為 `exit_app` 按 `×`：全部視窗與背景執行緒乾淨結束。 | [ ] |

### B. 雙語、視覺主題、毛玻璃與縮放 (#06–#15, #79, #91–#95)
| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| W-05 | 全介面即時雙語切換（含托盤與氣泡） | 點擊標題列 `繁中 / EN` 按鈕：SPA 主視窗、Command Palette、懸浮桌寵選單、系統匣右鍵選單與狀態氣泡立即同步切換語言且無裸 key。 | [ ] |
| W-06 | 4 款背景主題＋自訂背景圖 | 切換 `Midnight` / `Aurora` / `Obsidian` / `Deep Ocean`；選擇自訂圖片作為桌布後即時預覽，並可用不透明度、遮罩暗度、毛玻璃模糊與 WCAG AAA 高對比微調。 | [ ] |
| W-07 | 桌寵縮放 `50%–250%` | 於 **Pet & Skins** 拖動縮放滑桿至 `50%`、`100%`、`250%`，透明視窗清晰不裁切、設定重開保留。 | [ ] |

### C. 駐守桌寵、多寵、半圓選單與氣泡/Toast (#14–#28, #42, #78, #79)
| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| W-08 | 半圓快速選單（Radial Menu） | 單擊駐守桌寵依螢幕左右靠邊方向自動向外扇形展開，點擊項目可開啟主視窗、語音、指令面板、DND、尋找手機或隱藏桌寵。 | [ ] |
| W-09 | 多寵同時駐守（最多 3 隻） | 將 `pet.slotsCount` 設為 `3`，三個透明桌寵槽位同時顯示、可獨立拖曳與關閉駐守。 | [ ] |
| W-10 | DND 排程與歷史靜音 | 啟用定時勿擾排程（`dndSchedule.*`）與手動 DND：一般通知不彈桌面氣泡且不同步至手機，但仍完整寫入 SQLite 歷史紀錄。 | [ ] |
| W-11 | Toast 四模式 | 切換浮動 Toast 開關、尺寸（small/medium/large）、內容詳細度（僅 App／寄件者／完整）與螢幕角落錨點，測試通知準確呈現。 | [ ] |

### D. 語音、AI BYOK、生產力同步、Hooks 與統計圖 (#29–#38, #48, #85, #86)
| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| W-12 | 設定匯出／匯入與舊版遷移 | 匯出設定檔並模擬舊版 `v0.5/v0.6/v0.7` `config.json` 覆蓋重啟：自動無損遷移補齊新鍵、不遺失 Token 與位置。 | [ ] |
| W-13 | AI BYOK 伴侶對話與懸浮窗 | 設定 Ollama 或 OpenAI/Anthropic/Gemini API Key，於主視窗與 `floating_chat` 懸浮對話窗進行對話測試正常回覆（API Key 不寫入明文 log）。 | [ ] |
| W-14 | 筆記／待辦雙向同步 | 桌面新增筆記與待辦事項並勾選完成，確認經 `notes.sync` / `todo.sync` 即時雙向同步至手機且與手機端編輯無衝突。 | [ ] |
| W-15 | 剪貼簿歷史（OTP 防護） | 複製一般文字出現在剪貼簿歷史並可跨端同步；複製 6 位數驗證碼／OTP 時受 `clipboard.otpGuard` 保護不外送。 | [ ] |
| W-16 | 今日統計圖表 | **Home** / **Notifications & Audit** 顯示今日氣泡數量、指令數與來源分佈統計。 | [ ] |
| W-17 | AI Agent Hooks 5 種探測與安裝 | 於 **Tools & Hooks** 掃描 5 款 Agent（OpenCode / Claude Code / Antigravity / Codex / Gemini），預覽與安裝皆自動 `.bak` 備份並通過模擬 `/state` 測試。 | [ ] |
| W-18 | 雙端診斷一鍵複製 | 點擊 **Copy Diagnostics Text**，剪貼簿取得精簡摘要且 Token 末碼、API Key 與區域網路 IP 末碼皆已自動遮罩。 | [ ] |

### E. 安裝、開機自啟與覆蓋升級 (#41, #81, #101)
| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| W-19 | 開機自啟兩模式 | 測試 (1) 安裝精靈勾選開機自啟任務、(2) App 內切換「隨 Windows 啟動」寫入 `HKCU\...\Run\PhantomShade`；登入 Windows 後自動啟動且無錯。 | [ ] |
| W-20 | 安裝版雙語介面與覆蓋升級 | 執行 `PhantomShade-Setup-v0.8.0.exe` 確認繁體中文／英文語系自動匹配；在軟體執行中進行覆蓋升級，精靈優雅關閉舊進程完成安裝且 `%LOCALAPPDATA%\PhantomShade` 資料完整保留。 | [ ] |
| W-21 | 解除安裝資料保留詢問 | 執行解除安裝，預設按鈕為「否（保留資料）」，選否時設定與歷史保留；選是時乾淨移除。 | [ ] |

---

## 3. Poco F7 Android 實機冒煙驗收表（Poco F7 Real-Device Smoke Acceptance）

Test device: **Xiaomi Poco F7** (HyperOS / Android 14+, USB debugging enabled). First run `./scripts/smoke_android.sh --apk android-app/app/build/outputs/apk/release/app-release.apk` to verify clean launch & 0 logcat crashes.

| # | 驗收項目 | 操作與預期結果 | Pass |
|---|---|---|---|
| A-01 | Bento 首頁總覽（BentoHome） | 安裝開啟 App 後 3 步引導或 Bento 首頁各卡片排布整齊、捲動流暢無裁切，連線狀態膠囊即時顯示。 | [ ] |
| A-02 | 全域搜尋浮層（SearchOverlay） | 點擊頂部搜尋列彈出 Search Overlay，輸入指令／頁面關鍵字即時篩選；查無結果顯示空狀態；返回鍵可關閉。 | [ ] |
| A-03 | 筆記與待辦同步（NotesTodo） | 新增置頂筆記、勾選完成待辦事項，殺掉 App 重開後 Room 資料保留，且與 Windows 桌面端雙向同步一致。 | [ ] |
| A-04 | 權限中心與 Shizuku 授權 | 於 **PermissionHub** 依序檢查／授權「顯示於其他應用程式上層」、「通知權限」、「忽略電池最佳化」與 **Shizuku** 授權狀態顯示正確。 | [ ] |
| A-05 | 桌面小工具 5 款（Widgets） | 將 5 款 PhantomShade 桌面小工具加入 Poco F7 主畫面：連線狀態、桌寵開關、語音喚醒、筆記/待辦快覽皆正常更新且點擊可觸發動作。 | [ ] |
| A-06 | 跨端審批推播通知（`approval.push`） | 桌面觸發 `/approval` 高風險指令後，手機端即時收到包含「允許 / 拒絕」按鈕的審批通知，點擊後桌面 Hook 立即解除阻塞。 | [ ] |
| A-07 | 應用內更新與 SHA-256 校驗 | 點擊檢查更新（Beta/Stable），下載 APK 時顯示進度與可取消按鈕、校驗 `.sha256` 後拉起系統安裝覆蓋現有版本且設定不遺失。 | [ ] |
| A-08 | 懸浮桌寵貼邊半透明隱藏（Edge-Snap） | 啟動 `FloatingPetService` 懸浮桌寵並拖曳至螢幕左/右邊緣：自動吸附貼邊並降低透明度防誤觸，雙擊仍可喚出指令輸入框。 | [ ] |
| A-09 | 深淺主題／雙語／WCAG 高對比 | 切換 Dark/Light/System、繁中/EN 與高對比模式，文字對比清晰且旋轉／重啟 Activity 後維持一致。 | [ ] |
| A-10 | `smoke_android.sh` 自動化煙霧檢查 | 執行 `./scripts/smoke_android.sh --no-monkey`（及預設 60-event Monkey），回傳碼 `0`，`logcat.txt` 無 `FATAL EXCEPTION` 或 `ANR`。 | [ ] |

---

## 4. Promotion Sign-Off（正式發佈簽核）

- [ ] All Automated Gates (§1) GREEN on `prerelease/v0.8.0`
- [ ] All Local Windows Smoke Checks (§2 `W-01` – `W-21`) PASSED
- [ ] All Poco F7 Android Smoke Checks (§3 `A-01` – `A-10`) PASSED
- [ ] Vibe promotes tag `v0.8.0` by pushing `release/v0.8.0` (do NOT modify code or tag before sign-off)
