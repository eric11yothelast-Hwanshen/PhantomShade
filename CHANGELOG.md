# Changelog

## v0.8.1 (2026-12-08)

**Bridge hotfix for the packaged desktop build — every `window.pywebview.api` call failed with "Bridge method not available".**
**打包版桌面端橋接熱修復 —— 所有 `window.pywebview.api` 呼叫都回報 "Bridge method not available"。**

Two stacked root causes, verified by Vibe against the real GitHub build 雙層根因（Vibe 於 GitHub 實機驗證）：

1. **PyInstaller never bundled the dynamically loaded modules.** `build.spec` only listed `api_fragments.app_shell_api` as a hidden import; `pkgutil`-discovered `ext/*_ext.py` and `api_fragments/*.py` are invisible to static analysis, so the frozen exe started without them and their bridge methods did not exist.
   **打包缺模組**：`build.spec` 的 `hiddenimports` 漏掉以 `pkgutil` 動態載入的 `ext/*_ext.py` 與 `api_fragments/*.py`，靜態分析看不到，凍結後的 exe 根本沒有這些方法。
2. **pywebview 5.4 aborted the whole js_api injection.** Its `get_functions()` walks `dir(js_api)` with `getattr` and recurses into non-callables; `PetApi` exposes `server` / `voice` / `pet_manager` / `hotkey_manager` / pywebview `Window` objects, and one exception during that walk silently leaves `window.pywebview.api` empty.
   **pywebview 5.4 掃描失敗**：`get_functions()` 以 `dir()`＋`getattr` 遞迴掃描 `js_api`，`PetApi` 掛滿非方法協作者，掃描中任一例外就讓整個 API 注入靜默失敗，前端只拿到空物件。

Fixes 修正：

- New `phantomshade/bridge_facade.py`: `build_bridge_facade(api)` produces a flat object exposing **only** bridge methods (bound-method normalisation for closure-wrapped functions such as `set_setting`), plus `REQUIRED_BRIDGE_METHODS` (every name the UI actually calls) and `bridge_health()`.
  新增 `bridge_facade.py`：扁平化 facade 只暴露橋接方法（並把 closure 包裝的 `set_setting` 等正規化為 bound method），附 `REQUIRED_BRIDGE_METHODS` 與 `bridge_health()`。
- `main.py`: builds the facade after `load_extensions(api)`, hands it to **every** `create_window(..., js_api=...)` (main SPA, pet windows via `PetWindowManager`, palette, mini dock, aux windows), and self-checks the required list (`BRIDGE_SELFCHECK missing: ...` + warning bubble).
  `main.py`：擴充載入後建立 facade，所有視窗一律改傳 facade，並在啟動時自檢必要方法（缺漏記 error 並跳警告氣泡）。
- `build.spec`: `collect_submodules("phantomshade.ext")` + `collect_submodules("phantomshade.api_fragments")` appended to `hiddenimports`.
  `build.spec`：補上兩個 `collect_submodules(...)`。
- New `desktop-win/tests/test_bridge_v081.py`: facade flatness/required coverage, static UI bridge-call scan, build.spec assertions, and a verbatim port of pywebview 5.4's recursive scanner to prove it completes.
  新增交叉測試：facade 扁平性與必要方法、前端呼叫靜態掃描、build.spec 斷言、pywebview 5.4 掃描流程複刻。

- Legacy `get_settings` drift closed: `ui/palette.js` and `ui/floating_chat.html` call `get_settings`, which was never implemented on `PetApi`; `bridge_facade.py` now provides a token-redacted compat alias so the palette and floating chat no longer error.
  既有 `get_settings` 斷裂收口：該方法原本從未實作，現由 `bridge_facade.py` 提供 token 遮蔽的相容別名，palette 與懸浮聊天不再報錯。

## v0.8.0 (2026-12-08)

Six-shell parallel wave (planned & audited by Vibe, implemented by Antigravity with OpenCode finishing touches): a full-screen SPA main shell replaces the small-window desktop-first layout, a bilingual searchable settings center, a vector skin-pack ecosystem with rich pet interactions, an AI assistant with notes/clipboard/stats/tools hubs, a PhantomCheck-grade Android architecture, and engineering governance (protocol v2, bilingual installer, CI quality gates). All 105 tracked items (#01-#105) landed across six conflict-free shells.

本輪為六殼平行大改輪（Vibe 規劃與驗審、Antigravity 實作、OpenCode 收尾）：以全螢幕 SPA 主殼取代小視窗主介面、雙語可搜尋設定中心、向量皮膚包生態與桌寵互動、AI 助手與筆記/剪貼簿/統計/工具中心、幻訊級 Android 架構，以及工程治理收尾（協議 v2、雙語安裝包、CI 品質閘門）。105 項追蹤項目（#01-#105）全數落地，六殼零衝突合併。

## Shell 1 — 全螢幕 SPA 主殼、視覺系統與六殼共用契約 / Full-Screen SPA Main Shell, Visual System & Six-Shell Shared Contracts (v0.8.0)

### 新增功能 / Added
- **#01/#12 主從啟動反轉**: 啟動直接建立最大化無邊框 SPA 主視窗 (`ui/app.html`)，桌寵改由 `pet.residentEnabled` 獨立控制；`ui.closeBehavior` 預設縮小至系統匣並保持桌寵與連線駐守。 **#01/#12 Startup Inversion**: maximized frameless SPA main window on launch; floating pet gated by `pet.residentEnabled`; close defaults to minimize-to-tray with pet & link kept alive.
- **#02 自訂無邊框標題列**: Logo、連線膠囊、桌寵駐守開關、繁中/EN 即時切換、深淵快切與 Win32 6px 邊緣拖曳縮放。 **#02 Custom frameless titlebar** with connection capsule, resident toggle, live locale switch and 6px Win32 edge-resize.
- **#03/#04 單一 WebView2 SPA**: 可收合側欄（64px 窄軌/120-320px，Ctrl+B）；pairing/skin_studio/voice_studio 七個 820x600 彈窗檔全部遷入 SPA 並刪除，杜絕子視窗空白。 **#03/#04 single-WebView2 SPA**: collapsible sidebar; all legacy popup windows removed and migrated into SPA pages.
- **#05 Home Bento 總覽頁**（連線遙測、桌寵駐守、語音 VU、統計、快捷巨集）與 **#06-#11 外觀主題系統**（4 背景主題＋自訂桌布、6 強調色＋HEX、3 密度檔、全域字體縮放、玻璃/扁平、轉場樣式）。 **#05 Bento home overview; #06-#11 theme system** (backgrounds, custom wallpaper, accents, density, font scaling, glass/flat, transitions).
- **#13/#91/#93/#95 全介面繁中/EN 即時切換**: 主視窗、SPA 分頁、托盤選單 14 項、Command Palette，切換即廣播 `i18n.changed` 至全部存活視窗並重建托盤。 **#13/#91/#93/#95 full zh-TW/EN live switch** across all windows, tray and palette with `i18n.changed` broadcast + tray rebuild.
- **#14/#97 全域熱鍵升級 Ctrl+K**（4 組預設＋衝突氣泡提示）與視窗內快捷鍵（Ctrl+B/1..8/,/R）。 **#14/#97 global hotkey re-defaulted to Ctrl+K** with 4 presets and conflict bubble, plus in-window shortcuts.
- **#15 視覺無障礙**: 288 組主題x明暗x高對比x強調色組合通過 WCAG AA (>=4.5:1) 與高對比 AAA (>=7.0:1) 自動對比修復。 **#15 WCAG AA/AAA contrast auto-repair across 288 combos.**
- **#89/#90/#96 防空白三重修復**: `pywebviewready` 事件＋輪詢雙保險等待、ext 彈窗建立競態路徑移除、skin_studio 雙重初始化消除（SPA 骨架屏＋錯誤重試卡＋unmount 清理）。 **#89/#90/#96 triple blank-window fixes** (bridge readiness, race removal, init dedupe).

### 契約與架構 / Contracts & Architecture
- **C1** `config_schema.py`: 118 鍵統一宣告、型別/上下限/Enum 驗證與 v0.7.0 自動遷移（petScale->appearance.scale 單一真相、dnd.schedule*->dndSchedule.*、ws.port<->link.port）。 **C1 unified config schema + auto migration.**
- **C2** `ui/shared/bridge.js`: `safeBridgeCall/safeBridgeJson`（100ms 輪詢 10s 上限＋pywebviewready、8s timeout、3 次重試、前端錯誤回寫 PhantomShade.log）。 **C2 safe bridge with readiness guard, timeout, retries and front-end error logging.**
- **C3** `api.py` facade 化（`register_method`/`load_api_fragments` 註冊制，build.spec 已補 hiddenimports）。 **C3 API facade + fragment registry.**
- **C4** `PhantomApp.registerPage` 8 分頁註冊表＋`PhantomPalette.registerProvider` 供應者註冊表。 **C4 SPA page registry + palette provider registry.**
- **C5** `PetWindowManager` slot 1..3＋`AUX_WINDOW_SPECS` 5 輔助視窗（palette/mini_dock/widget_card/toast/floating_chat）＋`window_state.json` 大小/最大化持久化。 **C5 pet window factory + aux window registry + window state persistence.**
- **C6** `ws_server` handler 註冊表化（11 個 v1 handler 行為不變）、link ping/timeout/backoff 參數化；shared-protocol 凍結 v2 六型別（notes.sync/todo.sync/macro.list/skin.thumb.sync/approval.push/clipboard.history）。 **C6 WS handler registry, parameterized link timings, protocol v2 freeze (6 types).**
- **C7** i18n 命名空間化（app/pet/settings/studio/link/notif/common 100% en/zh-TW parity）。 **C7 namespaced i18n with full parity.**
- **C8** `tests/test_shell1_v080.py` 六殼測試骨架（16 tests，CI Windows runner 全綠）。 **C8 test skeleton for all six shells.**

## Shell 2 — 可搜尋設定中心、懸浮桌寵互動與通知系統 / Searchable Settings Center, Floating Pet Interactions & Notification System (v0.8.0)

### 新增功能 / Added
- **#16 六大分類雙語可搜尋設定中心**：新增 `ui/pages/settings.js`，頂部即時雙語搜尋框（中英標題＋keywords 三欄模糊比對）、左側六分類（連線與安全／桌寵與懸浮／語音與巨集／通知與氣泡／外觀與個人化／系統與關於），搜尋命中可自動切換分類、平滑捲動並高亮該設定卡；無結果時顯示「無符合設定」空狀態。  **#16 Six-Category Bilingual Searchable Settings Center**: Added `ui/pages/settings.js` with live bilingual search (zh/en title + keywords), six category rails, scroll-to-and-highlight navigation, and a "No matching settings" empty state.
- **#17 懸浮桌寵六種懸停資訊卡**：支援手機連線與電量、最新通知、今日指令統計、AI Agent 即時狀態、時鐘與日期、自訂座右銘；懸停 1.5 秒顯示毛玻璃資訊卡，設定即改即生效（`pet.hoverAction`）。  **#17 Six Hover Actions**: Connection/battery, latest notification, today's stats, live agent status, clock/date, and custom motto with a 1.5 s frosted info card, applied instantly via `pet.hoverAction`.
- **#18 單擊／雙擊／中鍵動作自訂**：三種滑鼠手勢各自可選環形選單、開啟主視窗、快速指令、語音聆聽、滑鼠穿透、勿擾、摸頭互動等動作；C1 未涵蓋的擴充值以 shell2 sidecar 保存。  **#18 Per-Gesture Click Actions**: Single, double and middle click can independently trigger the radial menu, main window, quick command, voice listening, click-through, DND, petting, and more.
- **#19 半圓環形快捷選單**：`pet.html`/`pet.js`/`pet.css` 將長條按鈕改為環繞桌寵的毛玻璃半圓選單（預設六項：主視窗／指令／勿擾／穿透／歷史／隱藏），可自訂 4–6 項（`pet.radialActions`），Esc 或點空白收合，並依螢幕邊緣自動翻轉方向。  **#19 Semi-Circular Radial Menu**: Replaced the long button column with an edge-aware frosted radial menu (default six actions, 4–6 configurable via `pet.radialActions`, Esc/outside-click to dismiss).
- **#20 滾輪無段縮放與多螢幕拖曳夾限**：Ctrl+滾輪（可切換為直接滾輪）於 50%–250% 無段縮放並寫入 C1 `appearance.scale`；拖曳以 `EnumDisplayMonitors` 的 rcWork 聯集夾限，絕不把桌寵拖出可視範圍。  **#20 Wheel Zoom & Monitor-Safe Dragging**: Ctrl+wheel (or direct wheel) zoom across 50%–250% writes the unified `appearance.scale`; dragging is clamped to the union of active monitor work areas via `EnumDisplayMonitors`.
- **#21 通知目標螢幕與拔除回主屏**：新增 `notify.screenMode`（主螢幕／跟隨滑鼠／跟隨桌寵／指定第 N 螢幕），桌寵與 toast 共用目標螢幕解析；`display_guard` 監聽顯示拓撲變化，指定螢幕拔除時自動回主屏並把 C1 模式還原為 primary。  **#21 Target Monitor & Unplug Fallback**: Added `notify.screenMode` (primary / follow mouse / follow pet / explicit monitor), shared monitor resolution for pet and toast, and automatic primary fallback on display-topology changes.
- **#22 右下角毛玻璃彈窗與氣泡自訂**：新增 `ui/toast.html`，可選小／中／大三尺寸、來源／標題預覽／完整內容三種詳細度、自訂背景色、3–30 秒自動關閉、四角或桌寵上方定位；設定頁提供「發送測試通知」並回報是否被 DND 抑制。  **#22 Corner Frosted Toast & Bubble Customization**: Added `ui/toast.html` with three sizes, three content levels, custom background, 3–30 s dismissal, corner/above-pet anchors, and a DND-aware test-notification button.
- **#23 四種通知鏡像模式與原生 Windows Toast**：支援桌寵氣泡／Windows 原生 Toast／自訂毛玻璃彈窗／同步顯示四模式；原生路徑優先 `win10toast`，失敗改用 PowerShell Toast，最終靜默降級回氣泡。  **#23 Four Mirror Modes & Native Windows Toast**: Bubble / native Windows toast / custom frosted toast / synced display, with best-effort `win10toast` → PowerShell → silent bubble fallback.
- **#24 勿擾模式與自動排程**：新增 `phantomshade/dnd.py`，保留手動 DND，支援跨午夜時段（如 23:00–08:00）、全螢幕自動勿擾、可編輯程序白名單與可注入時鐘／前景偵測；氣泡與 toast 被抑制時仍完整寫入歷史。  **#24 DND, Quiet Hours & Fullscreen Rules**: Added `phantomshade/dnd.py` with manual DND, cross-midnight schedules, fullscreen auto-DND, editable process whitelist, injectable clock/probes, and history-only suppression.
- **#25 桌面今日快覽小卡**：新增 `ui/widget_card.html`，顯示手機電量／連線狀態、待辦提醒數、今日通知與 Agent 任務數；支援拖曳、鎖定位置、置頂與位置記憶，經 C5 `create_aux_window("widget_card")` 開啟。  **#25 Today Overview Widget Card**: Added `ui/widget_card.html` with phone battery/link, todo reminders, notification and agent-task counts, drag/lock/pin state, position memory, and C5 aux-window registration.
- **#26／#98 迷你停靠工具列升級**：`ui/mini_dock.html` 支援貼邊吸附自動收合（12px 把手、hover 滑出）、位置記憶與常用巨集；按鈕涵蓋桌寵顯示切換、麥克風靜音、滑鼠穿透、主視窗與巨集觸發，修復固定居中與無法貼邊的問題。  **#26 / #98 Upgraded Mini Dock**: Edge snapping with a 12 px auto-collapse handle, hover reveal, position memory, and pet/mic/click-through/main-window/macro buttons; fixes the old fixed-center behavior.
- **#27 網路心跳、重連退避與埠號設定**：設定頁開放 Ping 間隔 10–60 秒、Ping 逾時、最大重連退避、mDNS 廣播名稱、WebSocket／HTTP 監聽埠；改埠前以 `check_port_in_use` 檢測衝突並提示，需重啟的欄位明確標示，HTTP 埠會在下次啟動時真正套用。  **#27 Heartbeat, Backoff & Port Settings**: Ping 10–60 s, timeout, max backoff, mDNS name, WS/HTTP ports, conflict probing via `check_port_in_use`, explicit restart badges, and the requested HTTP port is honored on next start.
- **#28 12／24 小時制與通知摘要長度**：新增 `time.hour12` 與 `time.previewLength`（40–1000 字），設定頁即時預覽時間格式；桌寵歷史、懸停時鐘、toast、widget 與通知摘要皆消費同一組鍵。  **#28 Time Format & Preview Length**: Added `time.hour12` and `time.previewLength`, live time preview, and shared consumption by pet history, hover clock, toast, widget and notification summaries.
- **#29 設定備份、還原與分區重設**：一鍵匯出完整設定（含巨集與外觀，token／secret／API key 自動脫敏）為 JSON、檔案選取匯入、schema 驗證失敗即拒絕且原設定不變、開啟設定／日誌資料夾，以及「僅重設外觀／重設全部」雙重確認對話框。  **#29 Settings Backup, Restore & Section Reset**: Full JSON export (macros + appearance, secrets redacted), file-picker import with schema rejection before any write, config/log folder shortcuts, and double-confirm appearance/all resets.
- **#30 首次啟動四步引導精靈**：新增 `ui/pages/onboarding.js` 覆蓋層：語言與主題、懸浮桌寵與開機自啟、防火牆與掃碼配對、離線語音模型與喚醒測試；可略過，完成狀態寫入 `hints.welcomeShown`，設定頁可重新播放。  **#30 Four-Step Onboarding Wizard**: Added a first-launch overlay for language/theme, resident pet/autostart, firewall/QR pairing, and offline voice wake test; skippable, persisted in `hints.welcomeShown`, replayable from Settings.
- **#91 托盤選單完整 i18n**：托盤所有 pystray 文字改讀 `tray.*` 詞庫，語言切換時透過 `on_tray_rebuild` 即時重建，Tools 子選單同步在地化。  **#91 Fully Localized Tray Menu**: Every pystray item reads `tray.*`, with live menu rebuild on locale change including the dynamic Tools submenu.
- **#92 桌寵／mini_dock／palette 詞庫接線**：pet.html 選單、pet.js 全部面板（About／History／Settings／引導氣泡）、mini_dock tooltip、懸停資訊卡與 palette 文案全數走 `pet.*`／`notify.*` 命名空間，`i18n.changed` 時即時重繪。  **#92 Pet / Mini Dock / Palette i18n Wiring**: All pet menus and panels, mini-dock tooltips, hover cards and palette strings now read `pet.*` / `notify.*` and repaint live on `i18n.changed`.
- **#99 連線進階設定介面**：設定中心「連線與安全」接入 C1 已預留的 `link.pingIntervalSec` / `link.pingTimeoutSec` / `link.maxBackoffSec` / `link.mdnsName` / `link.port` 與 `ws.*`，包含埠衝突檢測、重啟提示與 mDNS 名稱編輯。  **#99 Link Advanced Settings UI**: The Connection category now wires the reserved C1 `link.*` and `ws.*` keys with port-conflict checks, restart hints and mDNS name editing.

### 修正 / Fixed
- **備份匯出 AttributeError**：`settings_center_api.export_settings_backup()` 誤以 `self._build_backup_payload()` 呼叫 region 內的區域函式，導致 #29 匯出一律失敗；改為 `_build_backup_payload(self)` 並以測試鎖定。  **Backup Export AttributeError**: `export_settings_backup()` called a closure as if it were a bound method; switched to the local function and covered it with a regression test.
- **指定螢幕拔除後 UI 與執行期不一致**：`notify.screenMode` 以 `all` + `monitorIndex` 儲存 explicit 模式，螢幕拔除時僅清 index，UI 仍顯示未定義的 `all`；現在同步還原為 `primary`。  **Explicit-monitor Fallback Consistency**: Unplugging the chosen monitor now resets both the stored index and `notify.screenMode` to `primary`.
- **HTTP 監聽埠只存不用**：`httpPortRequested` 原先只寫入 sidecar，`StateServer.start()` 仍固定綁 47825；現在啟動時會讀取請求埠（預設不變），設定頁的 `activeHttpPort` 也回報實際綁定埠。  **HTTP Port Was Persisted but Ignored**: `StateServer.start()` now honors `httpPortRequested` on next launch and reports the live bound port.

### 測試 / Tests
- **Shell 2 驗收測試套件**：新增 `desktop-win/tests/test_shell2_v080.py`（152 項），涵蓋 C1 `link.*`／`time.*` 鍵與夾限、#21 多螢幕目標與拔除回退、#22/#23 toast 詳細度與四種鏡像、#24 跨午夜排程／全屏／白名單、#27 埠衝突與重啟標記、#28 12/24 小時制與摘要長度、#29 匯出脫敏／匯入拒絕回滾／分區重設、#30 引導狀態、#16 六分類搜尋與 #17–#20 桌寵純函式（Node）、以及 `settings.*`／`pet.*`／`notify.*` 的 en/zh-TW key parity。  **Shell 2 Acceptance Suite**: Added `desktop-win/tests/test_shell2_v080.py` (152 checks) covering C1 `link.*`/`time.*` keys, multi-monitor targeting/fallback, toast content and mirror modes, cross-midnight DND, port conflicts, 12/24-hour formatting, backup redaction/import rollback, onboarding state, settings search, pet pure functions via Node, and i18n parity.
- **既有測試維持全綠**：`test_logic.py`（127）、`test_shell1_v080.py`（16）、`test_shell2_skins.py`（86）、`test_shell1_link.py`（33）、`test_shell1_security.py`（25）全數通過。  **Existing Suites Stay Green**: `test_logic.py` (127), `test_shell1_v080.py` (16), `test_shell2_skins.py` (86), `test_shell1_link.py` (33), `test_shell1_security.py` (25) all pass.


## Shell 3 — 桌寵角色包生態、皮膚工坊與互動進化 / Pet Character Ecosystem, Skin Studio & Interactive Evolution (v0.8.0)

### 新增功能 / Added
- **#31 內建多套精選預設角色包**：於 `desktop-win/assets/skins/` 新增 4 套開箱即用向量 SVG 動畫角色包（幽靈幻影 `phantom-ghost`、像素小貓 `pixel-cat`、賽博機甲球 `cyber-orb`、極簡光球 `light-spirit`）與 `manifest.json`（單包 ≤ 60 KB、總計約 232 KB），每套具備 `idle`/`thinking`/`coding`/`building`/`listening`/`processing`/`error`/`done`/`sleeping`/`dragging`/`petting` 全狀態 CSS/SMIL 動效與游標注視瞳孔結構，`skin_engine.py` 自動載入並於工坊一鍵套用。
  **#31 Four Built-In Animated SVG Character Packs**: Added `phantom-ghost`, `pixel-cat`, `cyber-orb`, and `light-spirit` plus `manifest.json` under `desktop-win/assets/skins/` (total ~232 KB, all CSS/SMIL animated with gaze-ready pupils and 11-state coverage), auto-discovered by `skin_engine.py` for one-click apply.
- **#32 角色庫搜尋、分類標籤與收藏**：`skin_engine.py` 與重寫之 `ui/pages/skin-studio.js` 支援全部/內建/自訂匯入/收藏分類篩選、中英名稱與標籤搜尋、收藏星號、一鍵設為預設、角色命名與標籤編輯、內建包僅可停用不可刪除、自訂包可安全刪除。
  **#32 Character Gallery Search, Filters, Tags & Favorites**: Added category filtering (All/Built-in/Custom/Favorites), bilingual search, tag filtering, favorites, default selection, name/tag metadata editing, disable/enable for built-in packs, and custom-only deletion.
- **#33 上傳與匯入即時動作預覽器**：新增共用舞台元件 `ui/pages/pet-preview.js` 與 `skin_engine.inspect_image_asset()`，支援 PNG/GIF/APNG/WebP/SVG/Sprite Sheet 驗證與 OOM 安全降採樣（毀損或無效檔案顯示行內錯誤卡），右側舞台支援 10 狀態切換、50–250% 與 `Ctrl+滾輪` 縮放及缺檔佔位幽靈 fallback。
  **#33 Live Motion Preview Stage & Asset Inspector**: Added shared `ui/pages/pet-preview.js` and `skin_engine.inspect_image_asset()` supporting PNG/GIF/APNG/WebP/SVG/Sprite Sheets with inline corrupt-file error cards, 10-state preview switching, 50–250% / `Ctrl+Wheel` zoom, and ghost placeholder fallback.
- **#34 動作與 Agent 反應自由映射表**：支援針對每個角色自訂 `PreToolUse` / `Building` / `Error` / `Success` 對應之動畫狀態與 `sounds/` 相對音效（缺檔自動靜音），並提供「一鍵還原預設映射」。
  **#34 Agent Reaction Mapping**: Added per-skin customizable mappings from `PreToolUse` / `Building` / `Error` / `Success` to animation state + optional `sounds/` audio (silent skip when missing) and one-click restore defaults.
- **#35 游標注視與物理互動升級**：`pet_behavior.py` 新增 `compute_cursor_gaze`（最大 ±12°）、`compute_proximity_behavior`（關閉/迴避/招手）、`detect_shake_gesture` 與 `InteractionHookEngine`，點擊/摸頭/搖晃觸發對應台詞與愛心粒子（上限 20 顆、離開舞台即清）。
  **#35 Cursor Gaze & Physical Interactions**: Added bounded ±12° cursor eye tracking, proximity avoid/wave reactions, shake gesture detection, and interaction events triggering persona quotes and heart particles (capped at 20, cleared on pointer leave).
- **#36 多隻桌寵同屏（Slot 1–3）**：擴充 `pet_windows.py` 支援 1–3 隻槽位（Slot 1 主寵負責 AI 狀態與語音；Slot 2/3 為獨立座標、角色、縮放與低功耗漫步的陪伴寵），搭配 `pet_win32_ext.py` 處理多視窗透明度與 DPI 尺寸調整。
  **#36 Multi-Pet Desktop Slots (1–3)**: Extended `pet_windows.py` for 1–3 pet slots (Slot 1 primary AI & voice; Slots 2–3 independent companion roaming with separate skin/scale/position) and per-slot DPI/transparency helpers in `pet_win32_ext.py`.
- **#37 健康提醒與番茄鐘整合**：`pet_behavior.HealthReminderScheduler` 與 `CompanionMonitor` 整合可調間隔喝水提醒、伸展護眼提醒與 25/5 番茄鐘（消費 `focusMin`/`breakMin`），以 `bypassDnd=False` 發送溫和氣泡並提供「稍後提醒 5 分鐘」與忽略按鈕。
  **#37 Health Reminders & Pomodoro Integration**: Integrated configurable hydration and stretch/eye-rest reminders alongside `focusMin`/`breakMin` Pomodoro scheduling with non-intrusive `bypassDnd=False` prompts and 5-minute snooze.
- **#38 螢幕邊緣探頭隱藏模式**：新增 `EdgeProbeController` 與 `pet_win32_ext.smooth_move_window`，支援貼近左右邊緣半身縮進探頭，滑鼠靠近或新通知到達時自動滑出、冷卻後自動縮回（透過 fragment 合約同步，未修改 `ui/pet.*`）。
  **#38 Screen-Edge Probe Hide Mode**: Added `EdgeProbeController` and smooth easing move helpers for left/right edge half-body tucking with cursor/notification auto-reveal and cooldown re-hide via fragment hooks.
- **#39 專屬角色性格台詞庫**：`skin.json` 支援 `persona.quotes`（早安/寫碼鼓勵/錯誤安慰/閒置自言自語/摸頭/搖晃六類，每套內建包各具 4 句繁中與 4 句英文台詞），工坊可即時新增、刪除與試抽台詞。
  **#39 Character Persona Quotes**: Added bilingual `persona.quotes` support in `skin.json` (4+ quotes per category in zh-TW and en for all 4 built-in packs) with live add/remove/preview in Skin Studio.
- **#40 音樂節奏律動模式（可選）**：新增 `pet_win32_ext.WasapiLoopbackSampler` 與 `AudioRhythmController`（預設關閉，僅每 500ms 輕量讀取 RMS，不錄音不存檔、失敗靜默降級），開啟後隨音樂節拍輕微搖擺與顯示耳機徽章。
  **#40 Opt-In Music Beat Rhythm Mode**: Added read-only 500ms `WasapiLoopbackSampler` and `AudioRhythmController` (off by default, zero recording/disk writes, silent fallback on error) driving beat sway and headphone indicator.
- **#41 指令列開啟任意程式與網頁搜尋**：`pet_win32_ext.py` 掃描開始選單 `.lnk` 與 Windows `App Paths` 登錄檔並模糊比對，`commands.py` 新增「開啟 [名稱]」（找不到時提供建議清單）與「搜尋 [關鍵字]」（Google / DuckDuckGo 可設），完整保留既有全部中英指令正則。
  **#41 Command Bar App Launcher & Web Search**: Added Start Menu `.lnk` + App Paths discovery and fuzzy matching (`open <app>` with did-you-mean suggestions) and configurable Google/DuckDuckGo `search <query>` intents while preserving all existing bilingual patterns.
- **#42 角色獨立語音音色與語速**：`tts_engine.py` 新增 `voice.ttsProfile`（`voiceName`/`rate`/`pitch`）與系統語音列舉，切換角色時由 `SkinEngine` 同步套用至 `TtsEngine`，無指定時自動還原全域預設。
  **#42 Character-Specific TTS Voice Profile**: Added `voice.ttsProfile` normalization and `TtsEngine.apply_profile()` auto-synced on skin switch with automatic fallback to global defaults.
- **#43 互動特效開關**：新增 `effects.*`（點擊愛心粒子開關、狀態外發光強度、底部投影）持久化與預覽連動，粒子動畫鎖定 30fps 上限與 20 顆上限。
  **#43 Interaction Effects Toggles**: Added `effects.*` settings (`particles`, `glowIntensity`, `dropShadow`) with 30fps / 20-particle low-power cap.
- **#44 皮膚包範本一鍵匯出**：`skin_engine.export_skin_template()` 一鍵產出含逐欄註解之 `skin.json`、範例 SVG 與 4 格精靈圖 `sample_sprite.png` 的空白皮膚包範本資料夾，並可直接重新匯入。
  **#44 One-Click Blank Skin Template Export**: Added `skin_engine.export_skin_template()` generating an annotated `skin.json`, sample SVGs, valid 4-frame `sample_sprite.png`, and bilingual README ready for immediate re-import.
- **#105 時制格式對齊**：`commands.py` 的 `what time` / `幾點` 與日期查詢正式消費 C1 `time.hour12` 設定（24 小時制與 12 小時 AM/PM 制一致輸出）。
  **#105 12/24-Hour Command Time Formatting**: `commands.py` time/date responses now honor C1 `time.hour12`.

### 測試 / Tests
- **Shell 3 測試套件**：新增 `desktop-win/tests/test_shell3_v080.py`，涵蓋 4 套內建 SVG 角色包驗證、圖庫篩選、圖片損毀攔截、反應映射與無聲降級、游標 ±12° 注視與粒子上限/離場清除、多寵 Slot 1–3、健康提醒 5 分鐘延後、邊緣探頭、台詞庫、WASAPI stub、Start Menu / App Paths 模糊啟動與全量雙語指令回歸、TTS 音色切換、範本匯出重匯、JS Bridge 與 Node DOM 預覽測試，以及 `studio.*` 雙語鍵對齊。
  **Shell 3 Test Suite**: Added `desktop-win/tests/test_shell3_v080.py` covering all `#31–#44` + `#105` unit, bridge, Node DOM, legacy regex regression, and `studio.*` i18n parity checks.


# Shell 4 Changelog Fragment (v0.8.0)

## 新增功能 / Added

- **#45 內建 AI 助手對話分頁（BYOK 零預設上雲） / Built-in AI Assistant Page (Opt-in BYOK)**:
  - 新增 `phantomshade/ai_chat.py`、`api_fragments/assistant_api.py` 與 `ui/pages/assistant.js`；支援 OpenAI-compatible、DeepSeek、Mistral 與本機 Ollama 預設範本，未設定時顯示引導設定卡（防空白）。
  - API 金鑰僅於本機 `%LOCALAPPDATA%\PhantomShade\ai_byok.json` 以 Windows DPAPI（`CryptProtectData`／`CryptUnprotectData`）加密儲存，永不入庫或寫入診斷匯出；支援 SSE 串流回覆、防 XSS Markdown 程式碼高亮渲染與一鍵複製。
- **#46 懸浮快速對話小窗 / Floating Quick AI Chat Window**:
  - 新增 `ui/floating_chat.html`，支援 `SMALL`（320×420）／`MEDIUM`（420×560）／`LARGE`（560×720）三種尺寸記憶切換，與 `#45` 共用會話狀態，並提供 `handle_pet_double_click` 與 C5 `floating_chat` 輔助視窗對接。
- **#47 跨端雙向筆記與待辦同步 / Cross-Device Bidirectional Notes & Todos**:
  - 新增 `phantomshade/notes_sync.py`、`api_fragments/notes_api.py` 與 `ui/pages/notes.js`；資料存於 `%LOCALAPPDATA%\PhantomShade\notes.db`（SQLite WAL），註冊 C6 `notes.sync`／`todo.sync` 與增強版 `note.push` WS 處理器，支援 LWW 合併、離線佇列重連補發、拖曳排序與勾選完成。
- **#48 跨端剪貼簿歷史與圖片互傳 / Clipboard History & Image Transfer**:
  - 新增 `phantomshade/clipboard_history.py`（預設 30 筆、可調 `clipboard.historyMax`、OTP 驗證碼防護），圖片壓縮與縮圖於記憶體＋臨時資料夾暫存並在程式結束時自動清除，註冊 C6 `clipboard.history` 雙向處理器。
- **#49 視覺化 7 日統計儀表板 / Visual 7-Day Statistics Dashboard**:
  - 新增 `phantomshade/stats_store.py`、`api_fragments/stats_api.py` 與 `ui/pages/stats.js`（純手繪 SVG 圖表，零外部套件），唯讀彙整 `history.db`、`audit_log.jsonl`、`voice_history.jsonl`、Agent 狀態耗時與番茄鐘專注時長，無資料時顯示空狀態插圖。
- **#50 擴充式 AI Agent 鉤子管理中心 / Extensible AI Agent Hooks Hub**:
  - 升級 `phantomshade/hooks_wizard.py` 為可擴充 `AgentSpec` 註冊表（內建 OpenCode、Claude Code、Cursor、Windsurf、Pi、Antigravity），支援統一 Diff 預覽、`.bak` 自動備份安裝／移除、以及 `document.hidden` 自動暫停的 5 秒 `127.0.0.1:47825/health` 即時心跳燈。
- **#51 遠端控制手機工具箱 / Remote Phone Toolbox**:
  - 於 `api_fragments/tools_api.py` 與 `ui/pages/tools.js` 實作一鍵響鈴找手機、推送 HTTP(S) 連結、發送推播提醒、電量／RTT 狀態刷新與遠端切換手機懸浮精靈顯示／隱藏（優雅處理離線或未支援回應）。
- **#52 語音與巨集熱重載穩定化 / Non-blocking Voice & Macro Hot-Reload**:
  - 升級 `voice_wake.py`（無麥克風時靜默降級回傳 `REASON_NO_MIC` 不拋例外、`VoiceController.restart_async()` 背景合併重載）、`keywords_editor.py`、`macro_engine.py`（C6 `macro.list` v2 payload）、`voice_config.py`、新增 `api_fragments/voice_macro_api.py` 與重寫 `ui/pages/voice-macros.js`（修正巨集 action schema 與即時套用提示）。
- **#53 全域快速搜尋面板升級 / Multi-Module Command Palette Providers**:
  - 新增 `ui/palette_providers.js` 掛載 `PhantomPalette.registerProvider`，納入 C1 設定項、皮膚包、筆記與待辦、最近通知及 Shell 4 頁面／快捷動作並分組顯示。
- **#54 / #100 通知與審計中心進階過濾 / Notification & Audit Center Filtering & Export**:
  - 新增 `phantomshade/notif_center.py` 唯讀查詢 `history.db`，支援起訖日期區間、來源、等級三維組合篩選、單筆複製／刪除、批次刪除與 N 天清理，並另提供 `utf-8-sig` Excel 友善 CSV 與 JSON 雙格式匯出。
- **#55 高風險審批歷史與黑白名單規則 / Approval History & Blacklist/Whitelist Rules**:
  - 於 `notif_center.py` 實作 `ApprovalRuleEngine`（`approval_rules.json` 黑／白名單＋重啟即清的本會話白名單＋`approval_history.jsonl`＋`AuditLog` 紀錄），並於 `hooks/phantom_hook.py` 與 `tools_api.py` 串接自動放行／攔截與規則命中原因提示。
- **#56 Windows 開機自啟「靜默駐守」模式 / Windows Silent Resident Autostart**:
  - 於 `tools_api.py` 實作 `build_autostart_command` 與 `apply_autostart_mode`，支援關閉／一般啟動／`--resident` 靜默駐守系統匣模式設定與 HKCU Run 參數寫入。
- **#57 更新中心對話框整合 / Update Center Dialog Integration**:
  - 於 `tools_api.py` 與 `ui/pages/tools.js` 提供 `PhantomUpdateDialog` 與更新卡片，整合 Stable/Beta 通道切換、進度條、防 XSS Markdown 更新日誌與 `self_update.apply_update` 安全重啟更新。
- **雙語詞庫與驗證套件 / Locale Bundles & Verification Suite**:
  - 新增 `ui/locales/{chat,notes,stats,tools,voice,macro}.{en,zh-TW}.json`（100% key 對齊）與 `desktop-win/tests/test_shell4_v080.py`。


# Shell 5 — Android 端架構、視覺美學與深度自訂 (v0.8.0) / Android Architecture, Aesthetics & Deep Customization

## 繁體中文（台灣）

### 新增（Added）
- **#58 液態毛玻璃膠囊導覽列（`LiquidGlassTabBar`）**：升級底部導覽列為懸浮膠囊毛玻璃設計，結合 Canvas 貝茲曲線水滴指示器、`Animatable` 水平拖曳 `snapTo` 直接跟隨與 `CONTEXT_CLICK` 觸覺回饋，支援四個分頁（精靈／筆記／連線／設定）。
- **#59 幻訊 8 大分類可搜尋設定中心（`SettingsHomeScreen` / `SettingsCategoryRegistry`）**：重構設定頁為「頂部搜尋欄＋分組卡片入口」（快速設定、桌寵外觀、語音與模型、跨端連線、保活與權限、通知與勿擾、資料與備份、關於與更新），進階群組預設折疊並持久化記憶，搜尋點入自動展開並以主色外框高亮目標設定。
- **#60 首頁 2×2 Bento 資訊儀表板（`BentoSummaryGrid`）**：主頁頂部展示懸浮精靈狀態、電腦連線與延遲、今日語音指令數與未完成待辦／筆記數，點擊格塊直達對應工作流程。
- **#61 全域搜尋浮層（`GlobalSearchOverlay` / `GlobalSearchEngine`）**：TopAppBar 新增全域搜尋按鈕，支援跨設定項（含預設折疊項）、同步筆記待辦、指令紀錄、已配對電腦與巨集一次搜尋並提供最近搜尋與範圍篩選。
- **#62 自訂 App 背景圖、6 組強調色與 WCAG AAA 高對比（`BackgroundImageHelper` / `WallpaperPaletteExtractor` / `AccentPalette`）**：支援自訂 App 背景圖（EXIF 安全轉正、`inSampleSize` 降採樣、OOM fallback、原子寫入、Android 12+ 模糊度與自適應對比遮罩）、6 組與桌面端同步之強調色切換及 WCAG AAA 7:1+ 高對比模式。
- **#63 內建向量角色與頭像裁切工具（`AssistantAvatarHelper` / `PetCharacterPreset`）**：移除懸浮精靈預設 `"👽"` 表情符號，改為 4 套內建向量角色（幽靈／賽博貓／機甲／脈衝史萊姆），自訂頭像支援正方形／圓形預覽手勢縮放裁切並一鍵還原向量預設。
- **#64 統一彈簧物理動效、流體開關與左滑操作列（`PhantomMotion` / `FluidSwitch` / `SwipeToRevealRow`）**：統一畫面轉場 `PageEnter` / `PagePopExit`、`phantom_*.xml` 視窗動畫資源、流體物理開關與待辦／筆記左滑動作列。
- **#65 5 步驟互動式首次啟動導覽（`OnboardingScreen`）**：升級為歡迎介紹 → 語言與視覺主題 → 一站式權限授權與廠牌（MIUI/One UI/ColorOS/Funtouch/EMUI）受限設定引導 → 嵌入式 `QrScanActivity` 掃碼配對 → 離線語音模型下載導引。
- **#66 跨端雙向同步筆記與待辦分頁（`NotesTodoScreen` / `NotesTodoSyncManager`）**：Room 升級至 Schema v2（新增 `notes` / `todos` 資料表與 `MIGRATION_1_2`），接入 Protocol v2 `notes.sync` / `todo.sync` 雙向即時同步、斷線離線佇列與重連自動補發（LWW `updatedAt` 衝突解決），並於懸浮精靈扇形選單加入「速記」動作。
- **#67 Shizuku 選用進階保活（`ShizukuManager` / `ShizukuKeepAlive` / `ShizukuWatchdogService`）**：於「權限中心」與「設定 → 保活與權限」提供 Shizuku 權限偵測、指令白名單防護、`applyKeepAliveEnhancements` 殼級保活加速與 daemon 看門狗；未安裝 Shizuku 時完全隱藏入口且不影響一般保活。
- **#68 資料庫降級保護與備份維護（`DbDowngradeHelper` / `DbMaintenance`）**：導入非破壞性降級保護（降版僅清快取表並完整保留筆記／待辦主表）、歷史紀錄保留天數設定（30–180 天）、SQLite `.db` 空間統計及 SAF 匯出／還原驗證。
- **#69 Android Keystore 加密 BYOK 與手機端輕量 AI 對話（`EncryptedByokStore` / `ByokAiClient` / `AiChatSheet`）**：以 `AES256_GCM` MasterKey 加密保存使用者自備 OpenAI 相容端點與金鑰（零預設值＋Keystore 損毀自癒），未連電腦時可透過懸浮精靈或主頁直接對話並將回覆存為筆記。
- **#70 桌面小工具擴充與 Android 12+ 預覽補齊（`MacroLauncherWidgetProvider` / `TodoRingWidgetProvider` / `WidgetRingRenderer`）**：新增可長按設定 4 槽位巨集的「快速巨集發射台」與 Canvas 繪製完成環的「今日待辦／連線環形小工具」，並補齊全 5 款小工具之選擇器預覽圖與 `previewLayout`。
- **#71 前景服務通知列快速操作（`FloatingPetService` / `PetNotificationActionReceiver`）**：常駐通知直接提供「顯示／隱藏精靈」「觸發語音」「中斷連線」三顆 `FLAG_IMMUTABLE` 快速操作按鈕。
- **#72 遠端桌面審批互動通知（`ApprovalManager` / `ApprovalActionReceiver` / `ApprovalPromptActivity`）**：接收 `approval.push` 後發出高優先級互動通知（「允許／拒絕」直接回傳 `approval.response`），僅於鎖屏時啟用全螢幕提醒並於逾時自動回傳 `ask` 收合。
- **#73 更新中心體驗升級（`UpdateCenterSection` / `UpdateInstaller`）**：支援 Stable／Beta 頻道切換、下載百分比進度、完整雙語 Markdown 更新日誌渲染與 `sha256Url` 持久化快取異步雜湊驗證（失敗自動刪檔警示）。
- **#74 懸浮精靈鎖定位置、長按暫時隱藏與全螢幕自動隱藏（`PetInteractionLogic` / `ScreenStateReceiver`）**：支援點擊鎖定座標防誤拖（鎖定狀態長按 2 秒震動解鎖）、未鎖定長按 600ms 暫時隱藏、橫屏全螢幕影片／遊戲自動隱藏與桌面端 `pet.state` 遠端顯隱同步。
- **#104 `AppStateViewModel` 生命週期化（`AppStateViewModel` / `LifecyclePollingController`）**：將狀態管理與輪詢遷移至 Android `ViewModel` 與 `StateFlow`，旋轉不重建 `LinkClient`，並於 `ON_STOP` 取消輪詢、`ON_START` 自動重掛。
- **#65 測試強化**：新增 `Shell5V080UnitTests` 與 5 項 UI Smoke Tests（`BentoHomeSmokeTest`、`SearchOverlaySmokeTest`、`NotesTodoSmokeTest`、`ThemeAndLocaleSmokeTest`、`HighContrastSmokeTest`）。

---

## English

### Added & Upgraded
- **#58 Floating Liquid-Glass Navigation Bar (`LiquidGlassTabBar`)**: Upgraded bottom navigation to a translucent capsule pill with Canvas Bézier droplet stretch, `Animatable` direct `snapTo` drag tracking, `CONTEXT_CLICK` haptics, and 4 tabs (Pet / Notes / Link / Settings).
- **#59 8-Category Searchable Settings Hub (`SettingsHomeScreen` / `SettingsCategoryRegistry`)**: Replaced single-scroll settings with top search bar + 4 core / 4 collapsible advanced category cards (persisted collapsed state, auto-expand & highlight border on search deep-link).
- **#60 Home 2×2 Bento Dashboard (`BentoSummaryGrid`)**: Interactive top dashboard showing Floating Pet state, PC link + RTT latency, today's voice count, and open tasks/notes count with direct tap navigation.
- **#61 Global Search Overlay (`GlobalSearchOverlay` / `GlobalSearchEngine`)**: TopAppBar global search entry indexing settings (including folded items), notes, todos, voice/link commands, paired PCs, and macros with recent history and scope filters.
- **#62 Custom App Background, 6 Accent Presets & WCAG AAA Contrast (`BackgroundImageHelper` / `WallpaperPaletteExtractor` / `AccentPalette`)**: EXIF-safe downsampled background picker with atomic write, API 31+ blur & contrast-verified scrim sliders, 6 desktop-aligned accent presets, and 7:1+ high-contrast mode.
- **#63 Built-in Vector Characters & Avatar Cropper (`AssistantAvatarHelper` / `PetCharacterPreset`)**: Replaced `"👽"` fallback with 4 vector characters (Ghost / Neko / Bot / Slime) and added gesture square/circle avatar cropping with one-tap vector reset.
- **#64 Unified Motion, FluidSwitch & Swipe-to-Reveal (`PhantomMotion` / `FluidSwitch` / `SwipeToRevealRow`)**: Spring physics transitions (`PageEnter`/`PagePopExit`, `phantom_*.xml`), spring switch, and swipe-to-reveal action rows for Notes/Todos.
- **#65 5-Step Interactive Onboarding (`OnboardingScreen`)**: Guided flow covering Welcome, Language & Theme/Accent, One-Stop Permissions + Android 13+ Restricted Settings / OEM tips, embedded QR scanner pairing, and Offline Voice Models setup.
- **#66 Bidirectional Synced Notes & Todos (`NotesTodoScreen` / `NotesTodoSyncManager`)**: Room Schema v2 (`notes`, `todos`, `MIGRATION_1_2`) wired to Protocol v2 `notes.sync` / `todo.sync` with offline queuing, reconnect flush, LWW conflict resolution, and radial quick-note capture.
- **#67 Optional Shizuku Keep-Alive (`ShizukuManager` / `ShizukuKeepAlive` / `ShizukuWatchdogService`)**: Strictly hidden when Shizuku is absent; exposes binder/permission checks, allowlisted self-package shell optimizations, diagnostics, and daemon watchdog when installed.
- **#68 Non-Destructive DB Downgrade & Backup (`DbDowngradeHelper` / `DbMaintenance`)**: Pre-open SQLite downgrade protection preserving user tables (`notes`, `todos`, `pushed_items`), configurable retention pruning, DB size display, and SAF `.db` export/restore.
- **#69 Encrypted BYOK Key Store & Phone AI Chat (`EncryptedByokStore` / `ByokAiClient` / `AiChatSheet`)**: Hardware-backed Keystore AES256_GCM credential store with zero defaults, corruption recovery, OpenAI-compatible streaming chat sheet, and save-reply-to-notes.
- **#70 Home-Screen Widgets Expansion (`MacroLauncherWidgetProvider` / `TodoRingWidgetProvider` / `WidgetRingRenderer`)**: Added 4-slot reconfigurable Macro Launcher widget and Canvas Tasks/Link Progress Ring widget plus picker previews and Android 12+ rounded layouts for all 5 widgets.
- **#71 Persistent Notification Quick Controls (`FloatingPetService` / `PetNotificationActionReceiver`)**: Added Show/Hide Pet, Trigger Voice, and Disconnect PC notification actions (`FLAG_IMMUTABLE`).
- **#72 Remote Agent Approval Notifications (`ApprovalManager` / `ApprovalActionReceiver` / `ApprovalPromptActivity`)**: High-priority `approval.push` notifications with direct Allow/Deny actions, lock-screen-only full-screen prompt, and automatic timeout `"ask"` fallback.
- **#73 Update Center Upgrade (`UpdateCenterSection` / `UpdateInstaller`)**: Stable/Beta switcher, download % progress bar, scrollable Markdown release notes, and persistent `sha256Url` cache with off-main-thread verification and auto-delete on mismatch.
- **#74 Pet Position Lock, Long-Press Hide & Fullscreen Auto-Hide (`PetInteractionLogic` / `ScreenStateReceiver`)**: Coordinate drag lock (2s long-press unlock), 600ms hold temporary hide, landscape fullscreen auto-hide, and desktop `pet.state` remote visibility sync.
- **#104 ViewModel Lifecycle Migration (`AppStateViewModel` / `LifecyclePollingController`)**: Process-stable `AndroidViewModel` owning `AppStateHolder` and Room `StateFlow`s while bounding background polling strictly to `ON_START`–`ON_STOP`.
- **#65 Test Coverage**: Added `Shell5V080UnitTests` plus 5 Android UI Smoke Tests (`BentoHomeSmokeTest`, `SearchOverlaySmokeTest`, `NotesTodoSmokeTest`, `ThemeAndLocaleSmokeTest`, `HighContrastSmokeTest`).


## Shell 6 — 底層測試矩陣、協議 v2、雙語安裝包、CI 快取與工程化收尾（v0.8.0）
## Shell 6 — Core Test Matrices, Protocol v2, Bilingual Installer, CI Caching & Engineering Hardening (v0.8.0)

> 本片段涵蓋 `#75–#88` 與 `#101–#103`；未修改版號、未修改 `CHANGELOG.md`，且未改動任何禁改殼檔案（`desktop-win/phantomshade/**`、`desktop-win/main.py`、`desktop-win/build.spec`、`desktop-win/ui/**`、`android-app/**`、`shared-protocol/types/**`、`shared-protocol/schema/message-v1.json`）。
> This fragment covers `#75–#88` and `#101–#103`; repository version numbers and `CHANGELOG.md` remain untouched, and no forbidden shell-owned files (`desktop-win/phantomshade/**`, `desktop-win/main.py`, `desktop-win/build.spec`, `desktop-win/ui/**`, `android-app/**`, `shared-protocol/types/**`, `shared-protocol/schema/message-v1.json`) were modified.

### 測試與契約守護 / Tests & Contract Guards (`#75`, `#76`, `#77`, `#78`, `#79`, `#82`, `#85`, `#86`)
- **設定遷移與讀鍵收斂 (`#75`)**：於 `desktop-win/tests/test_shell6_v080.py` 建立 v0.5.0 / v0.6.0 / v0.7.0 三代設定檔樣本遷移矩陣測試與 `ui/**/*.js` 前端讀取設定鍵收斂測試，並記錄 `config_schema.py` 在 `load_config()` 路徑中的 `raw_stored` 交接觀察。
  *(Config migration matrix across v0.5.0/v0.6.0/v0.7.0 samples and static `ui/**/*.js` config-key convergence guard in `desktop-win/tests/test_shell6_v080.py`, with handoff notes for `config_schema.py`.)*
- **`safeBridgeCall` 契約測試 (`#76`)**：於 `desktop-win/tests/test_shell6_v080.py` 透過 Node.js 實測模擬 `window.pywebview` 延遲、斷流與超時三情境（重試、錯誤 Toast、`log_front_error` 呼叫）並驗證 `PhantomShade.log` 前端錯誤紀錄格式。
  *(Node.js contract verification in `desktop-win/tests/test_shell6_v080.py` covering `window.pywebview` delay, disconnect, and timeout retries, toast errors, `log_front_error`, and `PhantomShade.log` formatting.)*
- **PyInstaller 資源靜態檢查 (`#77`)**：靜態解析 `desktop-win/build.spec` `_MEIPASS` 打包清單與規則，驗證所有 `ui/` 頁面／共用腳本／語系與 `assets/` 圖示／hook 資源存在。
  *(Static `desktop-win/build.spec` verification for `ui/` assets, locales, icons, hooks, and skin-pack rules.)*
- **WebView2 背景節流與 idle 量測 (`#78`)**：新增 `docs/WEBVIEW_THROTTLE_SPEC.md` 與 `scripts/measure_idle_cpu.py`（支援 `--mock-samples` 跨平台取樣檢查 `< 1%` CPU 與 `< 250 MB` RAM），並建立 `ui/**/*.js` `setInterval` visibility 守護測試。
  *(Added `docs/WEBVIEW_THROTTLE_SPEC.md`, `scripts/measure_idle_cpu.py`, and static `setInterval` visibility-guard test for `< 1%` CPU / `< 250 MB` RAM targets.)*
- **託盤狀態與多語系 (`#79`, `#82`)**：新增 `desktop-win/tests/test_i18n_parity.py` 與 `scripts/check_i18n_parity.py`（8 個語系命名空間、`{placeholder}`、系統匣 `tray.*` 鍵值與未用孤立鍵檢查），補充四狀態（`normal` / `listening` / `dnd` / `disconnected`）圖示像素與 SPA 8 分頁 / `Ctrl+1..8` 路由靜態檢查，並擴充 `desktop-win/tests/test_logic.py`。
  *(Added `desktop-win/tests/test_i18n_parity.py`, `scripts/check_i18n_parity.py`, tray 4-state icon & SPA 8-tab/`Ctrl+1..8` route tests, and extended `desktop-win/tests/test_logic.py` without removing existing assertions.)*
- **診斷報告規格與遮罩規則 (`#86`)**：新增 `docs/DIAGNOSTICS_SPEC.md` 與 `desktop-win/tests/redact_rules.py`（Token、IP、API Key 遮罩規則與精簡診斷摘要格式），供桌面 `api.py` 與 Android 端實作對齊。
  *(Added `docs/DIAGNOSTICS_SPEC.md` and `desktop-win/tests/redact_rules.py` for standardized compact diagnostics and token/IP/API-key redaction rules.)*

### 協議 v2 與文件 / Protocol v2 & Documentation (`#83`, `#85`, `#87`, `#88`, `#102`, `#103`)
- **跨端協議 v2 Schema 與補遺 (`#85`, `#102`)**：新增 `shared-protocol/schema/message-v2.json`（涵蓋既有 20 個 v1 訊息型別與 6 個 v2 訊息型別：`notes.sync`、`todo.sync`、`macro.list`、`skin.thumb.sync`、`approval.push`、`clipboard.history`，保留未知 `type` 向前相容）與 `desktop-win/tests/test_protocol_v2_compat.py`；更新 `shared-protocol/PROTOCOL.md` 補齊 `§2.9`（`link.rtt`、`command.ack`、`error`、`macros.sync`）與 `§2.10`（v2 欄位表與時序圖）。
  *(Added `shared-protocol/schema/message-v2.json` and `desktop-win/tests/test_protocol_v2_compat.py` with backward/forward compatibility coverage; updated `shared-protocol/PROTOCOL.md` with §2.9 and §2.10.)*
- **Android E2E 規格與 Smoke 骨架 (`#83`)**：新增 `docs/E2E_TEST_PLAN.md`（`BentoHome`、`SearchOverlay`、`NotesTodo`、`ThemeAndLocale`、`HighContrast` 五份 smoke 規格）與 `scripts/smoke_android.sh`（支援 `--dry-run`，預設不於 CI 自動執行）。
  *(Added `docs/E2E_TEST_PLAN.md` for 5 v0.8.0 Android smoke suites and `scripts/smoke_android.sh` ADB smoke skeleton with `--dry-run`.)*
- **雙語文件與協作治理同步 (`#87`, `#88`, `#103`)**：同步更新 `README.md`、`README.zh-TW.md`、`ARCHITECTURE.md`、`docs/SKIN_PACK_GUIDE.md`（補充 `persona.quotes`、`voice.ttsProfile`、`reactions`）、新增 `docs/RELEASE_CHECKLIST_v0.8.0.md`（Windows + Poco F7 實機冒煙清單），並更新 `AGENTS.md`、`AGENT_REVIEW_BRIEF.md` 與 `CONTRIBUTING.md` 為六殼協作架構。
  *(Synchronized bilingual `README.md` and `README.zh-TW.md`, updated `ARCHITECTURE.md` and `docs/SKIN_PACK_GUIDE.md`, added `docs/RELEASE_CHECKLIST_v0.8.0.md`, and updated `AGENTS.md`, `AGENT_REVIEW_BRIEF.md`, and `CONTRIBUTING.md`.)*

### 安裝包、版號檢查與 CI/CD / Installer, Version Check & CI/CD (`#80`, `#81`, `#84`, `#101`)
- **版號檢查腳本擴充 (`#80`, `#101`)**：更新 `scripts/check_versions.py`，從 5 處擴展為 8 處版本一致性檢查（涵蓋 `PhantomShade.iss`、`__init__.py` 與前端 `get_about` / `get_shell_state` 版本來源），維持 `--tag` 相容性。
  *(Extended `scripts/check_versions.py` from 5 to 8 consistency checks including `PhantomShade.iss`, `__init__.py`, and frontend `get_about`/`get_shell_state` while keeping `--tag` compatibility.)*
- **Windows Inno Setup 雙語安裝包 (`#81`)**：新增 `desktop-win/packaging/Languages/ChineseTraditional.isl`（UTF-8 BOM）並更新 `desktop-win/packaging/PhantomShade.iss`，加入中英文 `[Languages]` 切換、同步 `MyAppVersion` 為 `0.7.0`、`PrepareToInstall` 視窗優雅關閉機制、可選桌面捷徑／開機自啟任務，以及解除安裝保留 `%LOCALAPPDATA%\PhantomShade` 資料預設選項。
  *(Added `desktop-win/packaging/Languages/ChineseTraditional.isl` and updated `desktop-win/packaging/PhantomShade.iss` with EN/zh-TW `[Languages]`, `MyAppVersion` sync to `0.7.0`, graceful `PrepareToInstall` shutdown, optional tasks, and uninstall user-data preservation prompt.)*
- **CI 快取與品質門檻 (`#84`)**：新增 `scripts/py_compile_all.py`，並更新 `.github/workflows/build.yml`、`.github/workflows/release.yml` 與 `.github/workflows/security.yml`（全數維持 YAML block scalar `run: |`、新增 `quality-gates` job、pip 與 Gradle 快取、`RELEASE_DEFAULT_PRERELEASE` 變數支援）。
  *(Added `scripts/py_compile_all.py` and updated `.github/workflows/{build,release,security}.yml` with block scalar `run: |`, `quality-gates` job, pip/Gradle caching, and `RELEASE_DEFAULT_PRERELEASE` support.)*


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
