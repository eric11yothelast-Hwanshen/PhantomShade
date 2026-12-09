/* PhantomShade v0.8.0 — 6-Category Bilingual Searchable Settings Center (#16-#30, #99) */
(function (root, factory) {
  var mod = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = mod;
  } else if (root.PhantomApp) {
    if (typeof root.PhantomApp.registerPage === "function") {
      root.PhantomApp.registerPage(mod.id, mod);
    } else if (root.PhantomApp.app && typeof root.PhantomApp.app.registerPage === "function") {
      root.PhantomApp.app.registerPage(mod.id, mod);
    }
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  // Browser-only aux-window routing & onboarding loader (preserves ui/app.html untouched)
  if (typeof window !== "undefined" && typeof document !== "undefined" && document.head) {
    var rawHash = (typeof location !== "undefined" && location.hash) ? String(location.hash) : "";
    if (rawHash.indexOf("aux=widget_card") >= 0 && typeof location.replace === "function") {
      location.replace("widget_card.html");
    } else if (rawHash.indexOf("aux=toast") >= 0 && typeof location.replace === "function") {
      location.replace("toast.html");
    }
    if (!document.getElementById("ps-onboarding-script") && rawHash.indexOf("aux=") < 0) {
      var obScript = document.createElement("script");
      obScript.id = "ps-onboarding-script";
      obScript.src = "pages/onboarding.js";
      document.head.appendChild(obScript);
    }
  }

  var CATEGORIES = [
    { id: "CONNECTION", icon: "🔗", titleKey: "settings.cat.CONNECTION", titleZh: "連線與安全", titleEn: "Connection & Security" },
    { id: "PET_FLOATING", icon: "👻", titleKey: "settings.cat.PET_FLOATING", titleZh: "桌寵與懸浮", titleEn: "Floating Pet & Interactions" },
    { id: "VOICE_MACRO", icon: "🎙️", titleKey: "settings.cat.VOICE_MACRO", titleZh: "語音與巨集", titleEn: "Voice & Macros" },
    { id: "NOTIFICATIONS", icon: "🔔", titleKey: "settings.cat.NOTIFICATIONS", titleZh: "通知與氣泡", titleEn: "Notifications & Bubbles" },
    { id: "APPEARANCE", icon: "🎨", titleKey: "settings.cat.APPEARANCE", titleZh: "外觀與個人化", titleEn: "Appearance & Personalization" },
    { id: "SYSTEM_ABOUT", icon: "⚙️", titleKey: "settings.cat.SYSTEM_ABOUT", titleZh: "系統與關於", titleEn: "System & About" },
  ];

  var CATALOG = [
    // Section-level anchors (preserved for existing compatibility)
    { id: "network_ports", sectionId: "network_ports", controlId: "set-ws-port", cat: "CONNECTION", titleKey: "settings.sec.network", titleZh: "埠號、心跳與重連退避參數", titleEn: "Ports, Heartbeat & Reconnect Backoff", keywords: "port ws http 47825 47826 mdns ping backoff interval timeout reconnect tls auth 埠號 連接埠 心跳 重連 退避 伺服器" },
    { id: "firewall_link", sectionId: "firewall_link", controlId: "set-open-pairing", cat: "CONNECTION", titleKey: "settings.sec.firewall_link", titleZh: "跨端配對與 Windows 防火牆", titleEn: "Cross-Device Pairing & Firewall", keywords: "firewall pairing qr uac lan ip token celebration 防火牆 配對 掃碼 連線 安全" },
    { id: "pet_hover", sectionId: "pet_hover", controlId: "set-pet-hover", cat: "PET_FLOATING", titleKey: "settings.sec.pet_hover", titleZh: "懸浮懸停資訊與滑鼠點擊動作", titleEn: "Hover Card & Click Actions", keywords: "hover action click double middle clickthrough petting motto 懸停 單擊 雙擊 中鍵 穿透 摸頭 座右銘 桌寵" },
    { id: "pet_radial", sectionId: "pet_radial", controlId: "set-entry-pet_radial", cat: "PET_FLOATING", titleKey: "settings.sec.pet_radial", titleZh: "半圓環形快捷選單（4–6 個動作）", titleEn: "Semi-Circular Radial Menu (4–6 items)", keywords: "radial menu ring circular quick actions 半圓 環形 快捷選單 桌寵" },
    { id: "pet_scale_widgets", sectionId: "pet_scale_widgets", controlId: "set-pet-scale", cat: "PET_FLOATING", titleKey: "settings.sec.pet_scale_widgets", titleZh: "滾輪縮放與桌面輔助小卡", titleEn: "Wheel Zoom & Desktop Auxiliary Widgets", keywords: "scale wheel ctrl zoom 50 250 resident widget card mini dock edge snap 縮放 滾輪 駐守 快覽 小卡 迷你 停靠列" },
    { id: "voice_macro", sectionId: "voice_macro", controlId: "set-voice-en", cat: "VOICE_MACRO", titleKey: "settings.sec.voice_macro", titleZh: "離線語音喚醒、ASR/TTS 與巨集", titleEn: "Offline Voice Wake, ASR/TTS & Macros", keywords: "voice wake kws threshold asr vad tts volume sound macro sync approval 語音 喚醒 音效 聲音 巨集 麥克風" },
    { id: "notify_screen", sectionId: "notify_screen", controlId: "set-scr-mode", cat: "NOTIFICATIONS", titleKey: "settings.sec.notify_screen", titleZh: "通知目標螢幕與鏡像模式", titleEn: "Target Monitor & Mirror Mode", keywords: "screen monitor primary mouse follow display mirror native toast bubble sound 螢幕 多螢幕 目標 鏡像 原生 彈窗 氣泡 音效" },
    { id: "toast_custom", sectionId: "toast_custom", controlId: "set-toast-size", cat: "NOTIFICATIONS", titleKey: "settings.sec.toast_custom", titleZh: "右下角毛玻璃彈窗與氣泡自訂", titleEn: "Corner Toast & Bubble Customization", keywords: "toast size color duration ttl position above pet content preview test notification 彈窗 氣泡 尺寸 顏色 秒數 測試通知" },
    { id: "dnd_schedule", sectionId: "dnd_schedule", controlId: "set-dnd-manual", cat: "NOTIFICATIONS", titleKey: "settings.sec.dnd_schedule", titleZh: "勿擾模式、自動排程與全螢幕規則", titleEn: "Do Not Disturb, Quiet Hours & Fullscreen Rules", keywords: "dnd quiet hours schedule 23:00 08:00 fullscreen whitelist process 勿擾 靜音 排程 全螢幕 白名單" },
    { id: "theme", sectionId: "theme", controlId: "set-theme", cat: "APPEARANCE", titleKey: "settings.sec.theme", titleZh: "背景與色彩主題", titleEn: "Background & Theme", keywords: "theme dark light system midnight aurora obsidian deep ocean high contrast 主題 深色 淺色 高對比 背景" },
    { id: "custom_bg", sectionId: "custom_bg", controlId: "set-bg-pick", cat: "APPEARANCE", titleKey: "settings.sec.custom_bg", titleZh: "自訂背景圖片與玻璃材質", titleEn: "Custom Background & Glass", keywords: "wallpaper custom background opacity scrim blur glass 透明度 不透明度 遮罩 毛玻璃 桌布 背景" },
    { id: "accent", sectionId: "accent", controlId: "set-accent-color", cat: "APPEARANCE", titleKey: "settings.sec.accent", titleZh: "強調色系統", titleEn: "Accent Color", keywords: "accent color hex purple blue green orange pink cyan 強調色 顏色 色碼" },
    { id: "layout", sectionId: "layout", controlId: "set-density", cat: "APPEARANCE", titleKey: "settings.sec.layout", titleZh: "密度、字級與卡片外觀", titleEn: "Density, Scale & Cards", keywords: "density font scale bubble radius card glass flat 密度 字級 字體 圓角 卡片" },
    { id: "motion", sectionId: "motion", controlId: "set-anim", cat: "APPEARANCE", titleKey: "settings.sec.motion", titleZh: "動效與分頁轉場", titleEn: "Motion & Transitions", keywords: "animation motion power saver page transition fade slide scale 動畫 動效 省電 轉場" },
    { id: "language_time", sectionId: "language_time", controlId: "set-locale", cat: "SYSTEM_ABOUT", titleKey: "settings.sec.language", titleZh: "語言、時間格式與摘要預覽", titleEn: "Language, Time Format & Preview", keywords: "language locale zh-tw en english chinese 12h 24h hour12 time preview length 語言 繁中 英文 時間 12小時 24小時 預覽 長度" },
    { id: "window_startup", sectionId: "window_startup", controlId: "set-close-beh", cat: "SYSTEM_ABOUT", titleKey: "settings.sec.window", titleZh: "視窗關閉、啟動與駐守", titleEn: "Window, Startup & Resident", keywords: "close tray exit startup tab autostart splash titlebar windows 關閉 系統匣 開機 自啟 起始頁" },
    { id: "shortcuts", sectionId: "shortcuts", controlId: "set-hk-en", cat: "SYSTEM_ABOUT", titleKey: "settings.sec.shortcuts", titleZh: "快捷鍵與全域熱鍵", titleEn: "Shortcuts & Global Hotkey", keywords: "hotkey shortcut ctrl+k keyboard 熱鍵 快捷鍵 面板" },
    { id: "backup_reset", sectionId: "backup_reset", controlId: "set-export-json", cat: "SYSTEM_ABOUT", titleKey: "settings.sec.backup_reset", titleZh: "設定備份匯出、還原與重設", titleEn: "Backup, Folders & Reset", keywords: "backup export import json folder config log reset appearance 備份 匯出 匯入 還原 資料夾 日誌 重設" },
    { id: "about_updates", sectionId: "about_updates", controlId: "set-upd-ch", cat: "SYSTEM_ABOUT", titleKey: "settings.sec.about_updates", titleZh: "關於、新手引導與更新", titleEn: "About, Onboarding & Updates", keywords: "about version update channel stable beta onboarding wizard 關於 版本 更新 通道 引導 精靈" },

    // Fine-grained per-control anchors (#23 Settings Search & Deep-Link Highlight)
    { id: "ws_enabled", sectionId: "network_ports", controlId: "set-ws-en", schemaKey: "ws.enabled", cat: "CONNECTION", titleKey: "settings.ws_enabled", titleZh: "啟用 WebSocket 跨端伺服器", titleEn: "Enable WebSocket Server", keywords: "ws websocket server enable android 跨端 連線 伺服器" },
    { id: "ws_port", sectionId: "network_ports", controlId: "set-ws-port", schemaKey: "ws.port", cat: "CONNECTION", titleKey: "settings.ws_port", titleZh: "WebSocket 連接埠 (47826)", titleEn: "WebSocket Port", keywords: "ws.port websocket port 47826 埠號 連接埠" },
    { id: "http_port", sectionId: "network_ports", controlId: "set-http-port", schemaKey: "httpPort", cat: "CONNECTION", titleKey: "settings.http_port", titleZh: "HTTP 狀態埠 (47825)", titleEn: "HTTP State Port", keywords: "http port 47825 state server 埠號 狀態" },
    { id: "ws_tls", sectionId: "network_ports", controlId: "set-ws-tls", schemaKey: "ws.tls", cat: "CONNECTION", titleKey: "settings.ws_tls", titleZh: "自簽 TLS 加密連線 (WSS)", titleEn: "Self-Signed TLS (WSS)", keywords: "ws.tls tls wss ssl encrypt 安全 憑證 加密" },
    { id: "ws_auth_mode", sectionId: "network_ports", controlId: "set-ws-auth", schemaKey: "ws.authMode", cat: "CONNECTION", titleKey: "settings.ws_auth_mode", titleZh: "配對驗證模式 (嚴格 / 相容)", titleEn: "Auth Mode (Strict / Compatible)", keywords: "ws.authMode auth strict compatible token pairing 驗證 嚴格 相容" },
    { id: "mdns_enabled", sectionId: "network_ports", controlId: "set-mdns-en", schemaKey: "mdns.enabled", cat: "CONNECTION", titleKey: "settings.mdns_enabled", titleZh: "區域網路 mDNS 自動探索廣播", titleEn: "mDNS Discovery Broadcast", keywords: "mdns.enabled mdns bonjour zeroconf discovery lan 廣播 探索" },
    { id: "ping_heartbeat", sectionId: "network_ports", controlId: "set-ping-int", schemaKey: "link.pingIntervalSec", cat: "CONNECTION", titleKey: "settings.ping_interval", titleZh: "心跳間隔與斷線重連退避", titleEn: "Heartbeat Interval & Reconnect Backoff", keywords: "link.pingIntervalSec link.pingTimeoutSec link.maxBackoffSec heartbeat backoff timeout 心跳 重連" },
    { id: "pet_hover_mode", sectionId: "pet_hover", controlId: "set-pet-hover", schemaKey: "pet.hoverAction", cat: "PET_FLOATING", titleKey: "settings.hover_action", titleZh: "桌寵懸停 1.5 秒顯示資訊模式", titleEn: "Pet Hover Card Mode (1.5s Dwell)", keywords: "pet.hoverAction hover battery todo notice motto 懸停 資訊卡 電量 待辦" },
    { id: "pet_click_actions", sectionId: "pet_hover", controlId: "set-pet-click", schemaKey: "pet.clickAction", cat: "PET_FLOATING", titleKey: "settings.click_action", titleZh: "桌寵單擊 / 雙擊 / 中鍵觸發動作", titleEn: "Pet Click / Double / Middle Actions", keywords: "pet.clickAction pet.doubleClickAction pet.middleClickAction click middle mouse 單擊 雙擊 中鍵" },
    { id: "pet_scale_zoom", sectionId: "pet_scale_widgets", controlId: "set-pet-scale", schemaKey: "appearance.scale", cat: "PET_FLOATING", titleKey: "settings.pet_scale", titleZh: "懸浮桌寵縮放比例 (50%–250%)", titleEn: "Floating Pet Scale (50%–250%)", keywords: "appearance.scale pet.scaleMode scale size zoom 50 250 縮放 大小" },
    { id: "pet_widget_card", sectionId: "pet_scale_widgets", controlId: "set-widget-en", schemaKey: "widgetCard.enabled", cat: "PET_FLOATING", titleKey: "settings.widget_card_enabled", titleZh: "今日快覽桌面小卡", titleEn: "Today Overview Widget Card", keywords: "widget card overview pinned lock 小卡 今日快覽 鎖定" },
    { id: "pet_mini_dock", sectionId: "pet_scale_widgets", controlId: "set-dock-en", schemaKey: "miniDock.enabled", cat: "PET_FLOATING", titleKey: "settings.mini_dock_enabled", titleZh: "螢幕貼邊迷你停靠控制列 (Mini Dock)", titleEn: "Screen-Edge Mini Dock Toolbar", keywords: "miniDock mini dock edge snap toolbar 迷你 停靠列 貼邊" },
    { id: "voice_wake_en", sectionId: "voice_macro", controlId: "set-voice-en", schemaKey: "voice.enabled", cat: "VOICE_MACRO", titleKey: "settings.voice_enabled", titleZh: "離線語音喚醒 (KWS) 與靈敏度", titleEn: "Offline Voice Wake (KWS) & Sensitivity", keywords: "voice.enabled voice.keywordsThreshold voice wake kws sensitivity 語音 喚醒 靈敏度" },
    { id: "voice_asr_vad", sectionId: "voice_macro", controlId: "set-asr-en", schemaKey: "voice.asrEnabled", cat: "VOICE_MACRO", titleKey: "settings.asr_enabled", titleZh: "離線語音辨識 (ASR) 與 VAD 門檻", titleEn: "Offline Speech Recognition (ASR) & VAD", keywords: "voice.asrEnabled voice.vadThreshold asr vad sherpa onnx 語音辨識" },
    { id: "voice_tts_vol", sectionId: "voice_macro", controlId: "set-tts-en", schemaKey: "voice.ttsEnabled", cat: "VOICE_MACRO", titleKey: "settings.tts_enabled", titleZh: "離線語音回覆朗讀 (TTS) 與音量", titleEn: "Offline Voice Reply (TTS) & Volume", keywords: "voice.ttsEnabled voice.ttsVolume tts speak volume 朗讀 語音回覆 音量" },
    { id: "macro_approval", sectionId: "voice_macro", controlId: "set-macro-sync", schemaKey: "macro.syncOnSave", cat: "VOICE_MACRO", titleKey: "settings.macro_sync", titleZh: "巨集存檔同步手機與腳本審批", titleEn: "Macro Phone Sync & Script Approval", keywords: "macro.syncOnSave macro.requireApprovalForScripts macro approval script 巨集 審批 同步" },
    { id: "notify_monitor", sectionId: "notify_screen", controlId: "set-scr-mode", schemaKey: "notify.screenMode", cat: "NOTIFICATIONS", titleKey: "notify.screen_mode", titleZh: "通知目標螢幕與桌寵音效", titleEn: "Target Monitor & Notification Sound", keywords: "notify.screenMode notify.soundEnabled monitor display sound multi-screen 螢幕 音效 提示音" },
    { id: "toast_style", sectionId: "toast_custom", controlId: "set-toast-dur", schemaKey: "toast.durationSec", cat: "NOTIFICATIONS", titleKey: "notify.toast_duration", titleZh: "彈窗停留秒數、位置與氣泡持續時間", titleEn: "Toast Duration, Corner Position & Bubble TTL", keywords: "toast.durationSec toast.size toast.position bubble.ttlSec toast bubble ttl 秒數 角落 彈窗" },
    { id: "dnd_manual", sectionId: "dnd_schedule", controlId: "set-dnd-manual", schemaKey: "dnd", cat: "NOTIFICATIONS", titleKey: "notify.dnd_manual", titleZh: "手動切換勿擾模式", titleEn: "Manual Do Not Disturb", keywords: "dnd quiet mute manual 勿擾 靜音 開關" },
    { id: "dnd_quiet_hours", sectionId: "dnd_schedule", controlId: "set-dnd-sched-en", schemaKey: "dndSchedule.enabled", cat: "NOTIFICATIONS", titleKey: "notify.dnd_sched_enabled", titleZh: "定時勿擾排程與全螢幕自動靜音", titleEn: "Scheduled Quiet Hours & Fullscreen Auto-Mute", keywords: "dndSchedule.enabled dndSchedule.scheduleStart dndSchedule.fullscreenAutoDnd quiet hours fullscreen 排程 全螢幕 白名單" },
    { id: "theme_polarity", sectionId: "theme", controlId: "set-theme", schemaKey: "ui.theme", cat: "APPEARANCE", titleKey: "settings.theme_mode", titleZh: "深色 / 淺色 / 跟隨系統色彩模式", titleEn: "Dark / Light / System Color Mode", keywords: "ui.theme theme dark light system color mode polarity 深色 淺色 跟隨系統 主題" },
    { id: "theme_high_contrast", sectionId: "theme", controlId: "set-hc", schemaKey: "ui.highContrast", cat: "APPEARANCE", titleKey: "settings.high_contrast", titleZh: "高對比文字模式 (WCAG AAA)", titleEn: "High-Contrast Text (WCAG AAA)", keywords: "ui.highContrast contrast accessibility wcag aaa 高對比 無障礙" },
    { id: "glass_opacity", sectionId: "custom_bg", controlId: "set-op", schemaKey: "ui.surfaceOpacity", cat: "APPEARANCE", titleKey: "settings.surface_opacity", titleZh: "背景桌布、卡片不透明度與毛玻璃模糊", titleEn: "Custom Wallpaper, Surface Opacity & Blur", keywords: "ui.surfaceOpacity ui.scrimAlpha ui.blurLevel ui.bgTheme opacity scrim blur wallpaper 不透明度 透明度 毛玻璃 背景圖" },
    { id: "accent_hex", sectionId: "accent", controlId: "set-accent-color", schemaKey: "ui.accent", cat: "APPEARANCE", titleKey: "settings.accent_hex", titleZh: "強調色盤與自訂 HEX 色碼", titleEn: "Accent Color Palette & Custom HEX", keywords: "ui.accent ui.accentPreset color hex purple blue green pink cyan 強調色 色碼" },
    { id: "layout_font", sectionId: "layout", controlId: "set-font-scale", schemaKey: "ui.fontScale", cat: "APPEARANCE", titleKey: "settings.font_scale", titleZh: "介面密度、全域字體大小與卡片圓角", titleEn: "Density, Font Scale & Corner Radius", keywords: "ui.density ui.fontScale ui.bubbleFontScale ui.cardStyle ui.cornerRadius font scale radius density 字級 字體 圓角 密度" },
    { id: "motion_level", sectionId: "motion", controlId: "set-anim", schemaKey: "ui.animMode", cat: "APPEARANCE", titleKey: "settings.anim_mode", titleZh: "動畫等級與分頁轉場效果", titleEn: "Animation Level & Page Transitions", keywords: "ui.animMode ui.pageTransition animation motion fade slide 動效 動畫 轉場" },
    { id: "system_locale", sectionId: "language_time", controlId: "set-locale", schemaKey: "ui.locale", cat: "SYSTEM_ABOUT", titleKey: "settings.locale", titleZh: "介面語言 (繁體中文 / English)", titleEn: "Display Language (zh-TW / English)", keywords: "ui.locale ui.language locale language chinese english 語言 繁中 英文" },
    { id: "system_time_fmt", sectionId: "language_time", controlId: "set-hour12", schemaKey: "time.hour12", cat: "SYSTEM_ABOUT", titleKey: "settings.hour12", titleZh: "時間格式 (12h / 24h) 與通知摘要長度", titleEn: "Time Format (12h / 24h) & Preview Length", keywords: "time.hour12 time.previewLength clock hour12 preview 時間 12小時 24小時 摘要" },
    { id: "system_startup", sectionId: "window_startup", controlId: "set-autostart", schemaKey: "autostart", cat: "SYSTEM_ABOUT", titleKey: "settings.autostart", titleZh: "Windows 開機自啟、啟動分頁與關閉行為", titleEn: "Windows Autostart, Startup Tab & Close Behavior", keywords: "autostart ui.startupTab ui.closeBehavior ui.splash ui.useCustomTitleBar startup tray 開機自啟 關閉 系統匣 啟動頁" },
    { id: "system_hotkey", sectionId: "shortcuts", controlId: "set-hk-preset", schemaKey: "hotkey.enabled", cat: "SYSTEM_ABOUT", titleKey: "settings.hotkey_enabled", titleZh: "全域命令列快捷鍵 (Ctrl+K) 與快速鍵總覽", titleEn: "Global Hotkey (Ctrl+K) & Shortcut Catalog", keywords: "hotkey.enabled hotkey.label shortcut ctrl+k palette 熱鍵 快捷鍵" },
    { id: "system_reset", sectionId: "backup_reset", controlId: "set-reset-all", schemaKey: "backup", cat: "SYSTEM_ABOUT", titleKey: "settings.reset_all", titleZh: "重設外觀 / 重設全部設定 / 匯出備份", titleEn: "Backup Export, Import & Factory Reset", keywords: "backup export import reset config folder log 備份 匯出 匯入 重設 還原" },
    { id: "system_updates", sectionId: "about_updates", controlId: "set-check-upd", schemaKey: "update.channel", cat: "SYSTEM_ABOUT", titleKey: "settings.update_channel", titleZh: "檢查版本更新、更新通道與新手引導精靈", titleEn: "App Updates, Channel & Onboarding Tour", keywords: "update.channel update beta stable onboarding wizard about version 更新 檢查更新 引導 關於" },
  ];

  var BG_THEMES = ["midnight", "aurora", "obsidian", "deep_ocean"];
  var ACCENT_SWATCHES = [
    { id: "purple", hex: "#a78bfa", key: "settings.accent_purple" },
    { id: "blue", hex: "#60a5fa", key: "settings.accent_blue" },
    { id: "green", hex: "#34d399", key: "settings.accent_green" },
    { id: "orange", hex: "#fb923c", key: "settings.accent_orange" },
    { id: "pink", hex: "#f472b6", key: "settings.accent_pink" },
    { id: "cyan", hex: "#22d3ee", key: "settings.accent_cyan" },
  ];
  var RADIAL_ACTIONS = [
    { id: "open_main", key: "pet.menu.open_main" },
    { id: "command", key: "pet.menu.command" },
    { id: "dnd", key: "pet.menu.dnd_toggle" },
    { id: "clickthrough", key: "pet.menu.click_through" },
    { id: "history", key: "pet.menu.history" },
    { id: "hide", key: "pet.menu.hide" },
    { id: "voice", key: "pet.menu.voice_toggle" },
    { id: "palette", key: "pet.quick.palette" },
    { id: "find_phone", key: "pet.quick.find_phone" },
    { id: "settings", key: "pet.menu.settings" },
    { id: "tools", key: "pet.menu.tools" },
    { id: "about", key: "pet.menu.about" },
    { id: "widget_card", key: "pet.menu.widget_card" },
    { id: "mini_dock", key: "pet.menu.mini_dock" },
    { id: "quit", key: "pet.menu.quit" },
  ];

  // Android SettingsCatalog.kt IDs + Desktop C1 schema paths -> Desktop anchor entry
  var ANCHOR_ALIASES = {
    theme_mode: "theme_polarity",
    accent_palette: "accent_hex",
    high_contrast: "theme_high_contrast",
    motion_mode: "motion_level",
    custom_background: "glass_opacity",
    app_language: "system_locale",
    quick_pet: "pet_scale_zoom",
    voice_wake: "voice_wake_en",
    tts_dnd: "dnd_quiet_hours",
    db_backup: "system_reset",
    updates: "system_updates",
    replay_onboarding: "system_updates",
    about: "about_updates",
    "link.celebrationEnabled": "firewall_link",
    "dndSchedule.scheduleStart": "dnd_quiet_hours",
    "dndSchedule.scheduleEnd": "dnd_quiet_hours",
    "dndSchedule.fullscreenAutoDnd": "dnd_quiet_hours",
    "dndSchedule.whitelist": "dnd_quiet_hours",
    "pet.clickAction": "pet_click_actions",
    "pet.doubleClickAction": "pet_click_actions",
    "pet.middleClickAction": "pet_click_actions",
    "pet.radialActions": "pet_radial",
    "pet.residentEnabled": "pet_scale_widgets",
    "ui.bgTheme": "theme",
    "ui.scrimAlpha": "glass_opacity",
    "ui.blurLevel": "glass_opacity",
    "ui.accentPreset": "accent_hex",
    "ui.density": "layout_font",
    "ui.bubbleFontScale": "layout_font",
    "ui.cardStyle": "layout_font",
    "ui.cornerRadius": "layout_font",
    "ui.pageTransition": "motion_level",
    "ui.language": "system_locale",
    "ui.startupTab": "system_startup",
    "ui.closeBehavior": "system_startup",
    "ui.useCustomTitleBar": "system_startup",
    "ui.splash": "system_startup",
    "link.pingTimeoutSec": "ping_heartbeat",
    "link.maxBackoffSec": "ping_heartbeat",
    "link.mdnsName": "mdns_enabled",
    "voice.keywordsThreshold": "voice_wake_en",
    "voice.vadThreshold": "voice_asr_vad",
    "voice.ttsVolume": "voice_tts_vol",
    "macro.requireApprovalForScripts": "macro_approval",
    "notify.soundEnabled": "notify_monitor",
    "toast.size": "toast_style",
    "toast.position": "toast_style",
    "toast.contentLevel": "toast_style",
    "toast.bgColor": "toast_style",
    "bubble.ttlSec": "toast_style",
    "time.previewLength": "system_time_fmt",
  };

  var _activeCat = "CONNECTION";
  var _searchQuery = "";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function resolveAnchor(rawAnchor) {
    var raw = String(rawAnchor || "").trim();
    if (!raw) return null;
    var mappedId = ANCHOR_ALIASES[raw] || raw;
    var found = null;
    for (var i = 0; i < CATALOG.length; i++) {
      var item = CATALOG[i];
      if (item.id === mappedId || item.schemaKey === raw || item.controlId === raw) {
        found = item;
        break;
      }
    }
    if (!found) {
      var hits = searchSettings(raw);
      if (hits.length) found = hits[0];
    }
    if (!found) return null;
    return {
      cat: found.cat,
      entryId: found.sectionId || found.id,
      controlId: found.controlId || "",
      catalogId: found.id,
      titleKey: found.titleKey,
      titleZh: found.titleZh,
      titleEn: found.titleEn,
    };
  }

  function scoreCatalogEntry(entry, tokens, fullQuery) {
    var eid = String(entry.id || "").toLowerCase();
    var sk = String(entry.schemaKey || "").toLowerCase();
    var tz = String(entry.titleZh || "").toLowerCase();
    var te = String(entry.titleEn || "").toLowerCase();
    var kw = String(entry.keywords || "").toLowerCase();
    var hay = eid + " " + sk + " " + tz + " " + te + " " + kw;

    for (var i = 0; i < tokens.length; i++) {
      if (hay.indexOf(tokens[i]) < 0) return -1;
    }

    var score = 0;
    if (eid === fullQuery || sk === fullQuery) score += 220;
    else if (tz === fullQuery || te === fullQuery) score += 170;
    else if (sk.indexOf(fullQuery) === 0 || eid.indexOf(fullQuery) === 0) score += 110;
    else if (tz.indexOf(fullQuery) >= 0 || te.indexOf(fullQuery) >= 0) score += 70;

    tokens.forEach(function (tok) {
      if (tz.indexOf(tok) >= 0 || te.indexOf(tok) >= 0) score += 24;
      else if (sk.indexOf(tok) >= 0 || eid.indexOf(tok) >= 0) score += 18;
      else score += 8;
    });
    return score;
  }

  function searchSettings(query) {
    var q = String(query || "").trim().toLowerCase();
    if (!q) return [];
    var tokens = q.split(/\s+/).filter(Boolean);
    if (!tokens.length) return [];
    var scored = [];
    for (var i = 0; i < CATALOG.length; i++) {
      var sc = scoreCatalogEntry(CATALOG[i], tokens, q);
      if (sc >= 0) {
        scored.push({ entry: CATALOG[i], score: sc, idx: i });
      }
    }
    scored.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.idx - b.idx;
    });
    return scored.map(function (item) { return item.entry; });
  }

  function formatTimeSample(dateObj, hour12) {
    var d = dateObj instanceof Date ? dateObj : new Date(2026, 11, 7, 14, 30);
    var m = String(d.getMinutes()).padStart(2, "0");
    if (hour12) {
      var h = d.getHours() % 12 || 12;
      var ap = d.getHours() < 12 ? "AM" : "PM";
      return h + ":" + m + " " + ap;
    }
    return String(d.getHours()).padStart(2, "0") + ":" + m;
  }

  function injectStyles() {
    if (typeof document === "undefined" || !document.head || document.getElementById("ps-settings-shell2-style")) return;
    var st = document.createElement("style");
    st.id = "ps-settings-shell2-style";
    st.textContent =
      ".set-search-bar{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:8px;padding:10px 12px;background:var(--popup-bg);border:1px solid var(--border);border-radius:var(--card-radius);backdrop-filter:blur(var(--glass-blur))}" +
      ".set-search-input{flex:1;min-width:160px}" +
      ".set-kbd{display:inline-flex;align-items:center;padding:2px 6px;border-radius:6px;border:1px solid var(--border);background:var(--surface-elevated);color:var(--text-secondary);font-size:11px;font-family:var(--font-mono,monospace)}" +
      ".set-search-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}" +
      ".set-search-results{display:flex;flex-direction:column;gap:6px;margin-top:8px;max-height:280px;overflow-y:auto}" +
      ".set-search-hit{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface-elevated);color:var(--text-primary);cursor:pointer;text-align:left}" +
      ".set-search-hit:hover,.set-search-hit.is-focused{border-color:var(--accent);background:var(--selected-bg)}" +
      ".set-hit-meta{display:inline-flex;align-items:center;gap:6px;flex-shrink:0}" +
      ".set-located-banner{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 12px;margin-bottom:8px;border-radius:10px;border:1px solid var(--accent);background:var(--selected-bg);color:var(--text-primary);font-size:12.5px}" +
      ".set-located-banner.hidden{display:none}" +
      ".set-layout{display:grid;grid-template-columns:220px minmax(0,1fr);gap:14px;align-items:start}" +
      "@media(max-width:860px){.set-layout{grid-template-columns:1fr}}" +
      ".set-cat-rail{position:sticky;top:68px;display:flex;flex-direction:column;gap:5px;padding:8px}" +
      ".set-cat-btn{display:flex;align-items:center;gap:9px;padding:9px 10px;border-radius:10px;border:1px solid transparent;background:transparent;color:var(--text-secondary);font-size:calc(13px * var(--font-scale));cursor:pointer;text-align:left;width:100%}" +
      ".set-cat-btn:hover{background:var(--hover-overlay);color:var(--text-primary)}" +
      ".set-cat-btn.active{background:var(--selected-bg);border-color:var(--accent);color:var(--accent-text);font-weight:700}" +
      ".set-pane{display:flex;flex-direction:column;gap:var(--list-gap)}" +
      ".set-radial-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:6px;width:100%}" +
      ".set-radial-item{display:flex;align-items:center;gap:6px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;background:var(--surface-elevated);font-size:12px;cursor:pointer}" +
      "@keyframes setPulse{0%{box-shadow:0 0 0 2px var(--accent),0 0 18px var(--accent)}100%{box-shadow:0 0 0 1px rgba(167,139,250,0.45)}}" +
      ".set-highlight-pulse{border-color:var(--accent)!important;border-radius:10px;background:rgba(167,139,250,0.09);animation:setPulse 1.8s ease-out forwards}" +
      ".set-modal-bg{position:fixed;inset:0;z-index:8800;background:rgba(5,9,18,0.68);backdrop-filter:blur(6px);display:flex;align-items:center;justify-content:center;padding:18px}" +
      ".set-modal{width:min(440px,95vw);background:var(--popup-bg);border:1px solid var(--error);border-radius:14px;padding:18px;display:flex;flex-direction:column;gap:12px}";
    document.head.appendChild(st);
  }

  function renderCategoryPane(catId, ctx, extras) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var st = (ctx && ctx.getState && ctx.getState()) || {};
    var cfg = st.config || {};
    var ui = cfg.ui || {};
    var pet = cfg.pet || {};
    var hk = cfg.hotkey || {};
    var voice = cfg.voice || {};
    var macro = cfg.macro || {};
    var upd = cfg.update || {};
    var tm = cfg.time || {};
    var loc = st.locale || ui.locale || "zh-TW";
    var net = (extras && extras.network) || {};
    var notif = (extras && extras.notify) || {};
    var petCfg = (extras && extras.petCfg) || {};

    if (catId === "CONNECTION") {
      var wsEn = net.wsEnabled != null ? net.wsEnabled : (cfg.ws ? cfg.ws.enabled !== false : true);
      var wsPort = net.wsPort || (cfg.ws && cfg.ws.port) || 47826;
      var httpPort = net.httpPort || st.httpPort || 47825;
      var wsTls = net.wsTls != null ? net.wsTls : (cfg.ws ? cfg.ws.tls !== false : true);
      var authMode = net.wsAuthMode || (cfg.ws && cfg.ws.authMode) || "compatible";
      var mdnsEn = net.mdnsEnabled != null ? net.mdnsEnabled : (cfg.mdns ? cfg.mdns.enabled !== false : true);
      var mdnsName = net.mdnsName || (cfg.link && cfg.link.mdnsName) || "PhantomShade";
      var pingInt = net.pingIntervalSec || (cfg.link && cfg.link.pingIntervalSec) || 20;
      var pingTo = net.pingTimeoutSec || (cfg.link && cfg.link.pingTimeoutSec) || 60;
      var maxBo = net.maxBackoffSec || (cfg.link && cfg.link.maxBackoffSec) || 30;

      return (
        '<section id="set-entry-network_ports" class="card">' +
        '  <div class="card-head"><h3>' + esc(t("settings.sec.network", "Ports, Heartbeat & Reconnect Backoff")) + '</h3>' +
        '    <span class="badge warn">' + esc(t("settings.restart_badge", "Restart required")) + '</span></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ws-en">' + esc(t("settings.ws_enabled", "Enable WebSocket Server")) + '</label></div>' +
        '    <input id="set-ws-en" type="checkbox"' + (wsEn ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ws-port">' + esc(t("settings.ws_port", "WebSocket Port")) + '</label><span class="muted">' + esc(t("settings.restart_badge", "Restart required")) + '</span></div>' +
        '    <input id="set-ws-port" type="number" min="1024" max="65535" value="' + esc(wsPort) + '" style="width:110px" /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-http-port">' + esc(t("settings.http_port", "HTTP State Port")) + '</label><span class="muted">' + esc(t("settings.restart_badge", "Restart required")) + '</span></div>' +
        '    <input id="set-http-port" type="number" min="1024" max="65535" value="' + esc(httpPort) + '" style="width:110px" /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ws-tls">' + esc(t("settings.ws_tls", "Self-Signed TLS (WSS)")) + '</label></div>' +
        '    <input id="set-ws-tls" type="checkbox"' + (wsTls ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ws-auth">' + esc(t("settings.ws_auth_mode", "Auth Mode")) + '</label></div>' +
        '    <select id="set-ws-auth">' +
        '      <option value="compatible"' + (authMode === "compatible" ? " selected" : "") + '>' + esc(t("settings.ws_auth_compatible", "Compatible")) + '</option>' +
        '      <option value="strict"' + (authMode === "strict" ? " selected" : "") + '>' + esc(t("settings.ws_auth_strict", "Strict")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-mdns-en">' + esc(t("settings.mdns_enabled", "mDNS Broadcast")) + '</label></div>' +
        '    <input id="set-mdns-en" type="checkbox"' + (mdnsEn ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-mdns-name">' + esc(t("settings.mdns_name", "mDNS Name")) + '</label></div>' +
        '    <input id="set-mdns-name" type="text" value="' + esc(mdnsName) + '" style="width:180px" /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ping-int">' + esc(t("settings.ping_interval", "Ping Interval (10–60s)")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-ping-int" type="range" min="10" max="60" step="5" value="' + esc(pingInt) + '" /><span id="set-ping-int-val" class="mono">' + esc(pingInt) + 's</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-ping-to">' + esc(t("settings.ping_timeout", "Ping Timeout (s)")) + '</label></div>' +
        '    <input id="set-ping-to" type="number" min="10" max="300" value="' + esc(pingTo) + '" style="width:95px" /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-max-backoff">' + esc(t("settings.max_backoff", "Max Reconnect Backoff (s)")) + '</label></div>' +
        '    <input id="set-max-backoff" type="number" min="5" max="300" value="' + esc(maxBo) + '" style="width:95px" /></div>' +
        '  <div class="ctrl"><button id="set-net-save" type="button" class="btn primary">' + esc(t("settings.network_save", "Save & Check Ports")) + '</button>' +
        '    <span id="set-net-msg" class="muted"></span></div>' +
        '</section>' +
        '<section id="set-entry-firewall_link" class="card">' +
        '  <h3>' + esc(t("settings.sec.firewall_link", "Cross-Device Pairing & Firewall")) + '</h3>' +
        '  <div class="ctrl"><button id="set-open-pairing" type="button" class="btn">' + esc(t("settings.open_pairing", "Open Link & Firewall Page")) + '</button></div>' +
        '</section>'
      );
    }

    if (catId === "PET_FLOATING") {
      var hoverAct = petCfg.hoverAction || pet.hoverAction || "connection_battery";
      var hoverCustom = petCfg.hoverCustomText || "";
      var clkAct = petCfg.clickAction || pet.clickAction || "quick_menu";
      var dblAct = petCfg.doubleClickAction || pet.doubleClickAction || "command_input";
      var midAct = petCfg.middleClickAction || pet.middleClickAction || "toggle_dnd";
      var radList = Array.isArray(petCfg.radialActions) ? petCfg.radialActions : (Array.isArray(pet.radialActions) ? pet.radialActions : ["open_main", "command", "dnd", "clickthrough", "history", "hide"]);
      var petScale = Number(petCfg.scale != null ? petCfg.scale : (cfg.appearance && cfg.appearance.scale != null ? cfg.appearance.scale : 1.0));
      var wheelCtrl = petCfg.wheelRequiresCtrl != null ? petCfg.wheelRequiresCtrl : true;
      var wState = (extras && extras.widget) || {};
      var dState = (extras && extras.dock) || {};

      var hoverOpts = ["connection_battery", "latest_notif", "today_stats", "agent_status", "clock_date", "custom_text", "none"].map(function (h) {
        return '<option value="' + h + '"' + (hoverAct === h ? " selected" : "") + '>' + esc(t("settings.hover_" + h, h)) + '</option>';
      }).join("");

      function clickOpts(selVal) {
        return ["quick_menu", "open_main", "command_input", "toggle_voice", "toggle_click_through", "petting", "toggle_dnd", "open_palette", "none"].map(function (a) {
          return '<option value="' + a + '"' + (selVal === a ? " selected" : "") + '>' + esc(t("settings.act_" + a, a)) + '</option>';
        }).join("");
      }

      var radChecks = RADIAL_ACTIONS.map(function (ra) {
        var on = radList.indexOf(ra.id) >= 0;
        return '<label class="set-radial-item"><input class="set-rad-chk" type="checkbox" value="' + ra.id + '"' + (on ? " checked" : "") + ' /><span>' + esc(t(ra.key, ra.id)) + '</span></label>';
      }).join("");

      return (
        '<section id="set-entry-pet_hover" class="card">' +
        '  <h3>' + esc(t("settings.sec.pet_hover", "Hover Card & Click Actions")) + '</h3>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-hover">' + esc(t("settings.hover_action", "Hover Action (1.5s)")) + '</label></div>' +
        '    <select id="set-pet-hover">' + hoverOpts + '</select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-motto">' + esc(t("settings.hover_custom_input", "Custom Motto")) + '</label></div>' +
        '    <input id="set-pet-motto" type="text" value="' + esc(hoverCustom) + '" placeholder="' + esc(t("settings.hover_custom_placeholder", "")) + '" style="min-width:220px" /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-click">' + esc(t("settings.click_action", "Single-Click")) + '</label></div>' +
        '    <select id="set-pet-click">' + clickOpts(clkAct) + '</select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-dbl">' + esc(t("settings.double_click_action", "Double-Click")) + '</label></div>' +
        '    <select id="set-pet-dbl">' + clickOpts(dblAct) + '</select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-mid">' + esc(t("settings.middle_click_action", "Middle-Click")) + '</label></div>' +
        '    <select id="set-pet-mid">' + clickOpts(midAct) + '</select></div>' +
        '</section>' +
        '<section id="set-entry-pet_radial" class="card">' +
        '  <div class="card-head"><h3>' + esc(t("settings.sec.pet_radial", "Semi-Circular Radial Menu")) + '</h3>' +
        '    <span id="set-rad-count" class="badge">' + esc(t("settings.radial_selected", "{count} / 6 selected", { count: radList.length })) + '</span></div>' +
        '  <div class="muted">' + esc(t("settings.radial_hint", "")) + '</div>' +
        '  <div class="set-radial-grid">' + radChecks + '</div>' +
        '</section>' +
        '<section id="set-entry-pet_scale_widgets" class="card">' +
        '  <h3>' + esc(t("settings.sec.pet_scale_widgets", "Wheel Zoom & Widgets")) + '</h3>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-res2">' + esc(t("settings.resident_enabled", "Floating Pet Resident")) + '</label></div>' +
        '    <input id="set-pet-res2" type="checkbox"' + (pet.residentEnabled !== false ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-pet-scale">' + esc(t("settings.pet_scale", "Pet Scale (50–250%)")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-pet-scale" type="range" min="0.5" max="2.5" step="0.05" value="' + esc(petScale) + '" /><span id="set-pet-scale-val" class="mono">' + Math.round(petScale * 100) + '%</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-wheel-ctrl">' + esc(t("settings.wheel_ctrl", "Require Ctrl+Wheel to Zoom")) + '</label></div>' +
        '    <input id="set-wheel-ctrl" type="checkbox"' + (wheelCtrl ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-widget-en">' + esc(t("settings.widget_card_enabled", "Today Overview Widget Card")) + '</label></div>' +
        '    <input id="set-widget-en" type="checkbox"' + (wState.enabled ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-widget-lock">' + esc(t("settings.widget_card_locked", "Lock Widget Position")) + '</label></div>' +
        '    <input id="set-widget-lock" type="checkbox"' + (wState.locked ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-widget-pin">' + esc(t("settings.widget_card_pinned", "Pin Widget on Top")) + '</label></div>' +
        '    <input id="set-widget-pin" type="checkbox"' + (wState.pinned !== false ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dock-en">' + esc(t("settings.mini_dock_enabled", "Edge-Snapped Mini Dock")) + '</label></div>' +
        '    <input id="set-dock-en" type="checkbox"' + ((cfg.miniDock && cfg.miniDock.enabled) ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dock-edge">' + esc(t("settings.mini_dock_edge", "Mini Dock Edge")) + '</label></div>' +
        '    <select id="set-dock-edge">' +
        '      <option value="right"' + ((dState.edge || "right") === "right" ? " selected" : "") + '>' + esc(t("settings.mini_dock_right", "Right")) + '</option>' +
        '      <option value="left"' + (dState.edge === "left" ? " selected" : "") + '>' + esc(t("settings.mini_dock_left", "Left")) + '</option>' +
        '      <option value="top"' + (dState.edge === "top" ? " selected" : "") + '>' + esc(t("settings.mini_dock_top", "Top")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dock-col">' + esc(t("settings.mini_dock_auto_collapse", "Auto-Collapse Handle")) + '</label></div>' +
        '    <input id="set-dock-col" type="checkbox"' + (dState.autoCollapse !== false ? " checked" : "") + ' /></div>' +
        '</section>'
      );
    }

    if (catId === "VOICE_MACRO") {
      var kwsThresh = voice.keywordsThreshold != null ? voice.keywordsThreshold : 0.25;
      var vadThresh = voice.vadThreshold != null ? voice.vadThreshold : 0.5;
      var ttsVol = voice.ttsVolume != null ? voice.ttsVolume : 0.85;
      return (
        '<section id="set-entry-voice_macro" class="card">' +
        '  <h3>' + esc(t("settings.sec.voice_macro", "Voice Wake, ASR/TTS & Macros")) + '</h3>' +
        '  <div class="row"><div class="row-label"><label for="set-voice-en">' + esc(t("settings.voice_enabled", "Enable Voice Wake")) + '</label></div>' +
        '    <input id="set-voice-en" type="checkbox"' + (voice.enabled !== false ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-voice-th">' + esc(t("settings.voice_threshold", "Wake Sensitivity")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-voice-th" type="range" min="0.1" max="0.6" step="0.05" value="' + esc(kwsThresh) + '" /><span id="set-voice-th-val" class="mono">' + esc(kwsThresh) + '</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-asr-en">' + esc(t("settings.asr_enabled", "Enable Offline ASR")) + '</label></div>' +
        '    <input id="set-asr-en" type="checkbox"' + (voice.asrEnabled !== false ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-vad-th">' + esc(t("settings.vad_threshold", "VAD Threshold")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-vad-th" type="range" min="0.1" max="0.95" step="0.05" value="' + esc(vadThresh) + '" /><span id="set-vad-th-val" class="mono">' + esc(vadThresh) + '</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-tts-en">' + esc(t("settings.tts_enabled", "Enable Offline TTS")) + '</label></div>' +
        '    <input id="set-tts-en" type="checkbox"' + (voice.ttsEnabled ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-tts-vol">' + esc(t("settings.tts_volume", "TTS Volume")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-tts-vol" type="range" min="0" max="1" step="0.05" value="' + esc(ttsVol) + '" /><span id="set-tts-vol-val" class="mono">' + Math.round(ttsVol * 100) + '%</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-macro-sync">' + esc(t("settings.macro_sync", "Sync Macros on Save")) + '</label></div>' +
        '    <input id="set-macro-sync" type="checkbox"' + (macro.syncOnSave !== false ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-macro-app">' + esc(t("settings.macro_approval", "Require Script Approval")) + '</label></div>' +
        '    <input id="set-macro-app" type="checkbox"' + (macro.requireApprovalForScripts !== false ? " checked" : "") + ' /></div>' +
        '  <div class="ctrl"><button id="set-open-voice" type="button" class="btn">' + esc(t("settings.open_voice_macros", "Open Voice & Macros Studio")) + '</button></div>' +
        '</section>'
      );
    }

    if (catId === "NOTIFICATIONS") {
      var nObj = notif.notify || cfg.notify || {};
      var tObj = notif.toast || cfg.toast || {};
      var bTtl = (notif.bubble && notif.bubble.ttlSec) || (cfg.bubble && cfg.bubble.ttlSec) || 8;
      var scrMode = nObj.screenMode || "primary";
      var monIdx = nObj.monitorIndex != null ? nObj.monitorIndex : -1;
      var monitors = Array.isArray(notif.monitors) ? notif.monitors : [];
      var mMode = notif.mirrorMode || "both";
      var tSize = tObj.size || "medium";
      var tContent = tObj.contentLevel || "sender_preview";
      var tBg = tObj.bgColor || "";
      var tDur = tObj.durationSec != null ? tObj.durationSec : 5;
      var tPos = tObj.position || "bottom_right";
      var dndManual = notif.dnd != null ? notif.dnd : Boolean(cfg.dnd);
      var dndSched = notif.dndSchedule || cfg.dndSchedule || {};
      var dndStat = notif.dndStatus || { active: dndManual, reason: dndManual ? "manual" : "off" };
      var wlStr = Array.isArray(dndSched.whitelist) ? dndSched.whitelist.join(", ") : "";

      var monOpts = monitors.map(function (m) {
        var mk = m.monitor || [0, 0, 1920, 1080];
        var lbl = t("notify.monitor_item", "Monitor {index}: {device} ({w}×{h}){primary}", {
          index: m.index + 1,
          device: m.device || ("DISPLAY" + (m.index + 1)),
          w: mk[2] - mk[0],
          h: mk[3] - mk[1],
          primary: m.primary ? t("notify.monitor_primary_tag", " [Primary]") : "",
        });
        return '<option value="' + m.index + '"' + (monIdx === m.index ? " selected" : "") + '>' + esc(lbl) + '</option>';
      }).join("");

      return (
        '<section id="set-entry-notify_screen" class="card">' +
        '  <h3>' + esc(t("settings.sec.notify_screen", "Target Monitor & Mirror Mode")) + '</h3>' +
        '  <div class="row"><div class="row-label"><label for="set-scr-mode">' + esc(t("notify.screen_mode", "Target Screen")) + '</label></div>' +
        '    <select id="set-scr-mode">' +
        '      <option value="primary"' + (scrMode === "primary" ? " selected" : "") + '>' + esc(t("notify.screen_primary", "Primary")) + '</option>' +
        '      <option value="follow_mouse"' + (scrMode === "follow_mouse" ? " selected" : "") + '>' + esc(t("notify.screen_follow_mouse", "Follow Mouse")) + '</option>' +
        '      <option value="follow_pet"' + (scrMode === "follow_pet" ? " selected" : "") + '>' + esc(t("notify.screen_follow_pet", "Follow Pet")) + '</option>' +
        '      <option value="explicit"' + (scrMode === "explicit" ? " selected" : "") + '>' + esc(t("notify.screen_explicit", "Monitor #N")) + '</option>' +
        '    </select></div>' +
        '  <div class="row' + (scrMode === "explicit" ? "" : " hidden") + '" id="set-mon-idx-row"><div class="row-label"><label for="set-mon-idx">' + esc(t("notify.monitor_select", "Monitor")) + '</label></div>' +
        '    <select id="set-mon-idx">' + (monOpts || '<option value="0">Monitor 1</option>') + '</select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-mirror-mode">' + esc(t("notify.mirror_mode", "Display Mode")) + '</label></div>' +
        '    <select id="set-mirror-mode">' +
        '      <option value="bubble"' + (mMode === "bubble" ? " selected" : "") + '>' + esc(t("notify.mirror_bubble", "Pet Bubble")) + '</option>' +
        '      <option value="native"' + (mMode === "native" ? " selected" : "") + '>' + esc(t("notify.mirror_native", "Windows Native")) + '</option>' +
        '      <option value="toast"' + (mMode === "toast" ? " selected" : "") + '>' + esc(t("notify.mirror_toast", "Corner Toast")) + '</option>' +
        '      <option value="both"' + (mMode === "both" ? " selected" : "") + '>' + esc(t("notify.mirror_both", "Synced Display")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-notify-sound">' + esc(t("notify.sound_enabled", "Notification Sound")) + '</label></div>' +
        '    <input id="set-notify-sound" type="checkbox"' + (nObj.soundEnabled !== false ? " checked" : "") + ' /></div>' +
        '  <div class="ctrl"><button id="set-move-pet-mon" type="button" class="btn sm">' + esc(t("notify.move_pet_screen", "Move Pet to Target Screen")) + '</button></div>' +
        '</section>' +
        '<section id="set-entry-toast_custom" class="card">' +
        '  <div class="card-head"><h3>' + esc(t("settings.sec.toast_custom", "Toast & Bubble Customization")) + '</h3>' +
        '    <button id="set-test-notif" type="button" class="btn primary sm">' + esc(t("notify.send_test", "Send Test Notification")) + '</button></div>' +
        '  <div class="row"><div class="row-label"><label for="set-toast-size">' + esc(t("notify.toast_size", "Toast Size")) + '</label></div>' +
        '    <select id="set-toast-size">' +
        '      <option value="small"' + (tSize === "small" ? " selected" : "") + '>' + esc(t("notify.toast_size_small", "Small")) + '</option>' +
        '      <option value="medium"' + (tSize === "medium" ? " selected" : "") + '>' + esc(t("notify.toast_size_medium", "Medium")) + '</option>' +
        '      <option value="large"' + (tSize === "large" ? " selected" : "") + '>' + esc(t("notify.toast_size_large", "Large")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-toast-content">' + esc(t("notify.toast_content", "Detail Level")) + '</label></div>' +
        '    <select id="set-toast-content">' +
        '      <option value="app_only"' + (tContent === "app_only" ? " selected" : "") + '>' + esc(t("notify.toast_app_only", "Source Only")) + '</option>' +
        '      <option value="sender_preview"' + (tContent === "sender_preview" ? " selected" : "") + '>' + esc(t("notify.toast_sender_preview", "Title & Preview")) + '</option>' +
        '      <option value="full_preview"' + (tContent === "full_preview" ? " selected" : "") + '>' + esc(t("notify.toast_full_preview", "Full Content")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-toast-bg">' + esc(t("notify.toast_bg_color", "Toast Background HEX")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-toast-bg-pick" type="color" value="' + esc(tBg || "#182032") + '" />' +
        '    <input id="set-toast-bg" type="text" value="' + esc(tBg) + '" placeholder="#182032" style="width:100px" />' +
        '    <button id="set-toast-bg-clr" type="button" class="btn sm">' + esc(t("notify.toast_bg_clear", "Default")) + '</button></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-toast-dur">' + esc(t("notify.toast_duration", "Toast Duration (3–30s)")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-toast-dur" type="range" min="3" max="30" step="1" value="' + esc(tDur) + '" /><span id="set-toast-dur-val" class="mono">' + esc(tDur) + 's</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-bubble-ttl">' + esc(t("notify.bubble_ttl", "Bubble Duration (3–20s)")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-bubble-ttl" type="range" min="3" max="20" step="1" value="' + esc(bTtl) + '" /><span id="set-bubble-ttl-val" class="mono">' + esc(bTtl) + 's</span></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-toast-pos">' + esc(t("notify.toast_position", "Toast Position")) + '</label></div>' +
        '    <select id="set-toast-pos">' +
        '      <option value="bottom_right"' + (tPos === "bottom_right" ? " selected" : "") + '>' + esc(t("notify.pos_bottom_right", "Bottom Right")) + '</option>' +
        '      <option value="bottom_left"' + (tPos === "bottom_left" ? " selected" : "") + '>' + esc(t("notify.pos_bottom_left", "Bottom Left")) + '</option>' +
        '      <option value="top_right"' + (tPos === "top_right" ? " selected" : "") + '>' + esc(t("notify.pos_top_right", "Top Right")) + '</option>' +
        '      <option value="top_left"' + (tPos === "top_left" ? " selected" : "") + '>' + esc(t("notify.pos_top_left", "Top Left")) + '</option>' +
        '      <option value="above_pet"' + (tPos === "above_pet" ? " selected" : "") + '>' + esc(t("notify.pos_above_pet", "Above Pet")) + '</option>' +
        '    </select></div>' +
        '  <div id="set-test-notif-msg" class="muted"></div>' +
        '</section>' +
        '<section id="set-entry-dnd_schedule" class="card">' +
        '  <div class="card-head"><h3>' + esc(t("settings.sec.dnd_schedule", "DND & Quiet Hours")) + '</h3>' +
        '    <span id="set-dnd-badge" class="badge ' + (dndStat.active ? "warn" : "ok") + '">' +
        (dndStat.active
          ? esc(t("notify.dnd_status_active", "DND Active ({reason})", { reason: t("notify.dnd_reason_" + dndStat.reason, dndStat.reason) }))
          : esc(t("notify.dnd_status_off", "Notifications Active"))) +
        '    </span></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-manual">' + esc(t("notify.dnd_manual", "Manual Do Not Disturb")) + '</label></div>' +
        '    <input id="set-dnd-manual" type="checkbox"' + (dndManual ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-sched-en">' + esc(t("notify.dnd_sched_enabled", "Enable Scheduled Quiet Hours")) + '</label></div>' +
        '    <input id="set-dnd-sched-en" type="checkbox"' + (dndSched.enabled ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-start">' + esc(t("notify.dnd_sched_start", "Start (HH:MM)")) + '</label></div>' +
        '    <div class="ctrl"><input id="set-dnd-start" type="time" value="' + esc(dndSched.scheduleStart || "23:00") + '" />' +
        '    <span>–</span>' +
        '    <input id="set-dnd-end" type="time" value="' + esc(dndSched.scheduleEnd || "07:00") + '" /></div></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-fs-pol">' + esc(t("notify.dnd_fullscreen_policy", "Fullscreen Pet Policy")) + '</label></div>' +
        '    <select id="set-dnd-fs-pol">' +
        '      <option value="auto_hide"' + ((dndSched.autoFullscreenHide || "auto_hide") === "auto_hide" ? " selected" : "") + '>' + esc(t("notify.dnd_fs_auto_hide", "Auto-hide")) + '</option>' +
        '      <option value="hide_with_hint"' + (dndSched.autoFullscreenHide === "hide_with_hint" ? " selected" : "") + '>' + esc(t("notify.dnd_fs_hide_with_hint", "Hide with hint")) + '</option>' +
        '      <option value="never_hide"' + (dndSched.autoFullscreenHide === "never_hide" ? " selected" : "") + '>' + esc(t("notify.dnd_fs_never_hide", "Never hide")) + '</option>' +
        '    </select></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-fs-auto">' + esc(t("notify.dnd_fullscreen_auto", "Auto-DND in Fullscreen")) + '</label></div>' +
        '    <input id="set-dnd-fs-auto" type="checkbox"' + (dndSched.fullscreenAutoDnd ? " checked" : "") + ' /></div>' +
        '  <div class="row"><div class="row-label"><label for="set-dnd-wl">' + esc(t("notify.dnd_whitelist", "Whitelist Processes")) + '</label></div>' +
        '    <textarea id="set-dnd-wl" rows="2" placeholder="' + esc(t("notify.dnd_whitelist_placeholder", "")) + '" style="min-width:260px;background:var(--surface-elevated);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:6px 8px">' + esc(wlStr) + '</textarea></div>' +
        '</section>'
      );
    }

    if (catId === "APPEARANCE") {
      var bgTheme = ui.bgTheme || "midnight";
      var themeMode = ui.theme || "dark";
      var accentPreset = ui.accentPreset || "purple";
      var accentHex = ui.accent || "#a78bfa";
      var op = ui.surfaceOpacity != null ? ui.surfaceOpacity : 0.78;
      var scrim = ui.scrimAlpha != null ? ui.scrimAlpha : 0.52;
      var blur = ui.blurLevel || "medium";
      var density = ui.density || "standard";
      var fScale = ui.fontScale != null ? ui.fontScale : 1.0;
      var bScale = ui.bubbleFontScale != null ? ui.bubbleFontScale : 1.0;
      var cardStyle = ui.cardStyle || "glass";
      var radius = ui.cornerRadius != null ? ui.cornerRadius : 14;
      var anim = ui.animMode || "balanced";
      var trans = ui.pageTransition || "fade";

      var bgBtns = BG_THEMES.map(function (b) {
        return '<button type="button" class="btn opt set-bg-btn' + (bgTheme === b ? " active" : "") + '" data-bg="' + b + '">' + esc(t("settings.bg_" + b, b)) + "</button>";
      }).join("");
      var swatches = ACCENT_SWATCHES.map(function (sw) {
        return '<button type="button" class="swatch-btn' + (accentPreset === sw.id ? " active" : "") + '" data-preset="' + sw.id + '" data-hex="' + sw.hex + '">' +
          '<span class="swatch-dot" style="background:' + sw.hex + '"></span><span>' + esc(t(sw.key, sw.id)) + "</span></button>";
      }).join("");

      return (
        '<section id="set-entry-theme" class="card">' +
        '  <h3>' + esc(t("settings.sec.theme", "Background & Theme")) + "</h3>" +
        '  <div class="row"><div class="row-label"><label for="set-theme">' + esc(t("settings.theme_mode", "Color Mode")) + "</label></div>" +
        '    <select id="set-theme">' +
        '      <option value="dark"' + (themeMode === "dark" ? " selected" : "") + ">" + esc(t("settings.theme_dark", "Dark")) + "</option>" +
        '      <option value="light"' + (themeMode === "light" ? " selected" : "") + ">" + esc(t("settings.theme_light", "Light")) + "</option>" +
        '      <option value="system"' + (themeMode === "system" ? " selected" : "") + ">" + esc(t("settings.theme_system", "System")) + "</option>" +
        "    </select></div>" +
        '  <div class="row"><div class="row-label"><strong>' + esc(t("settings.bg_preset", "Background Preset")) + "</strong></div>" +
        '    <div class="ctrl">' + bgBtns + "</div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-hc">' + esc(t("settings.high_contrast", "High-Contrast Text")) + "</label></div>" +
        '    <input id="set-hc" type="checkbox"' + (ui.highContrast ? " checked" : "") + " /></div>" +
        "</section>" +
        '<section id="set-entry-custom_bg" class="card">' +
        '  <h3>' + esc(t("settings.sec.custom_bg", "Custom Background & Glass")) + "</h3>" +
        '  <div class="row"><div class="row-label"><strong>' + esc(t("settings.custom_bg_image", "Custom Wallpaper")) + "</strong>" +
        '    <span class="muted">' + esc(ui.customBgPath ? ui.customBgPath : t("settings.custom_bg_none", "")) + "</span></div>" +
        '    <div class="ctrl"><button id="set-bg-pick" type="button" class="btn">' + esc(t("settings.custom_bg_pick", "Choose Image…")) + "</button>" +
        '    <button id="set-bg-clear" type="button" class="btn"' + (ui.customBgPath ? "" : " disabled") + ">" + esc(t("settings.custom_bg_clear", "Remove")) + "</button></div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-op">' + esc(t("settings.surface_opacity", "Card Opacity")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-op" type="range" min="0.55" max="0.96" step="0.01" value="' + esc(op) + '" /><span id="set-op-val" class="mono">' + Math.round(op * 100) + "%</span></div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-scrim">' + esc(t("settings.scrim_alpha", "Scrim Darkness")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-scrim" type="range" min="0.15" max="0.85" step="0.01" value="' + esc(scrim) + '" /><span id="set-scrim-val" class="mono">' + Math.round(scrim * 100) + "%</span></div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-blur">' + esc(t("settings.blur_level", "Backdrop Blur")) + "</label></div>" +
        '    <select id="set-blur">' +
        '      <option value="low"' + (blur === "low" ? " selected" : "") + ">" + esc(t("settings.blur_low", "Low")) + "</option>" +
        '      <option value="medium"' + (blur === "medium" ? " selected" : "") + ">" + esc(t("settings.blur_medium", "Medium")) + "</option>" +
        '      <option value="high"' + (blur === "high" ? " selected" : "") + ">" + esc(t("settings.blur_high", "High")) + "</option>" +
        "    </select></div>" +
        "</section>" +
        '<section id="set-entry-accent" class="card">' +
        '  <h3>' + esc(t("settings.sec.accent", "Accent Color")) + "</h3>" +
        '  <div class="swatch-grid">' + swatches + "</div>" +
        '  <div class="row"><div class="row-label"><label for="set-accent-hex">' + esc(t("settings.accent_hex", "Custom HEX")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-accent-color" type="color" value="' + esc(accentHex) + '" />' +
        '    <input id="set-accent-hex" type="text" value="' + esc(accentHex) + '" style="width:105px" /></div></div>' +
        "</section>" +
        '<section id="set-entry-layout" class="card">' +
        '  <h3>' + esc(t("settings.sec.layout", "Density, Scale & Cards")) + "</h3>" +
        '  <div class="row"><div class="row-label"><label for="set-density">' + esc(t("settings.density", "UI Density")) + "</label></div>" +
        '    <select id="set-density">' +
        '      <option value="compact"' + (density === "compact" ? " selected" : "") + ">" + esc(t("settings.density_compact", "Compact")) + "</option>" +
        '      <option value="standard"' + (density === "standard" ? " selected" : "") + ">" + esc(t("settings.density_standard", "Standard")) + "</option>" +
        '      <option value="comfortable"' + (density === "comfortable" ? " selected" : "") + ">" + esc(t("settings.density_comfortable", "Comfortable")) + "</option>" +
        "    </select></div>" +
        '  <div class="row"><div class="row-label"><label for="set-font-scale">' + esc(t("settings.font_scale", "Global Font Scale")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-font-scale" type="range" min="0.85" max="1.30" step="0.05" value="' + esc(fScale) + '" /><span id="set-font-scale-val" class="mono">' + Math.round(fScale * 100) + "%</span></div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-bubble-scale">' + esc(t("settings.bubble_font_scale", "Bubble Font Scale")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-bubble-scale" type="range" min="0.85" max="1.30" step="0.05" value="' + esc(bScale) + '" /><span id="set-bubble-scale-val" class="mono">' + Math.round(bScale * 100) + "%</span></div></div>" +
        '  <div class="row"><div class="row-label"><label for="set-card-style">' + esc(t("settings.card_style", "Card Style")) + "</label></div>" +
        '    <select id="set-card-style">' +
        '      <option value="glass"' + (cardStyle === "glass" ? " selected" : "") + ">" + esc(t("settings.card_glass", "Glass")) + "</option>" +
        '      <option value="flat"' + (cardStyle === "flat" ? " selected" : "") + ">" + esc(t("settings.card_flat", "Flat")) + "</option>" +
        "    </select></div>" +
        '  <div class="row"><div class="row-label"><label for="set-radius">' + esc(t("settings.corner_radius", "Corner Radius")) + "</label></div>" +
        '    <div class="ctrl"><input id="set-radius" type="range" min="4" max="24" step="1" value="' + esc(radius) + '" /><span id="set-radius-val" class="mono">' + esc(radius) + " px</span></div></div>" +
        "</section>" +
        '<section id="set-entry-motion" class="card">' +
        '  <h3>' + esc(t("settings.sec.motion", "Motion & Transitions")) + "</h3>" +
        '  <div class="row"><div class="row-label"><label for="set-anim">' + esc(t("settings.anim_mode", "Animation Mode")) + "</label></div>" +
        '    <select id="set-anim">' +
        '      <option value="balanced"' + (anim === "balanced" ? " selected" : "") + ">" + esc(t("settings.anim_balanced", "Balanced")) + "</option>" +
        '      <option value="power_saver"' + (anim === "power_saver" ? " selected" : "") + ">" + esc(t("settings.anim_power_saver", "Power Saver")) + "</option>" +
        "    </select></div>" +
        '  <div class="row"><div class="row-label"><label for="set-trans">' + esc(t("settings.page_transition", "Page Transition")) + "</label></div>" +
        '    <select id="set-trans">' +
        '      <option value="fade"' + (trans === "fade" ? " selected" : "") + ">" + esc(t("settings.trans_fade", "Fade")) + "</option>" +
        '      <option value="slide"' + (trans === "slide" ? " selected" : "") + ">" + esc(t("settings.trans_slide", "Slide")) + "</option>" +
        '      <option value="scale"' + (trans === "scale" ? " selected" : "") + ">" + esc(t("settings.trans_scale", "Scale")) + "</option>" +
        '      <option value="slide_fade"' + (trans === "slide_fade" ? " selected" : "") + ">" + esc(t("settings.trans_slide_fade", "Slide + Fade")) + "</option>" +
        '      <option value="none"' + (trans === "none" ? " selected" : "") + ">" + esc(t("settings.trans_none", "None")) + "</option>" +
        "    </select></div>" +
        "</section>"
      );
    }

    // SYSTEM_ABOUT
    var closeBeh = ui.closeBehavior || "minimize_to_tray";
    var startupTab = ui.startupTab || "home";
    var curHkLabel = hk.label || "Ctrl+K";
    var presets = st.hotkeyPresets || [
      { id: "ctrl_k", modifiers: ["ctrl"], vk: 0x4b, label: "Ctrl+K" },
      { id: "alt_space", modifiers: ["alt"], vk: 0x20, label: "Alt+Space" },
      { id: "ctrl_shift_k", modifiers: ["ctrl", "shift"], vk: 0x4b, label: "Ctrl+Shift+K" },
      { id: "ctrl_alt_p", modifiers: ["ctrl", "alt"], vk: 0x50, label: "Ctrl+Alt+P" },
    ];
    var hkOptionsHtml = presets.map(function (p) {
      return '<option value="' + esc(p.id) + '"' + (p.label === curHkLabel ? " selected" : "") + ">" + esc(p.label) + "</option>";
    }).join("");
    var tabsList = ["home", "pet-skins", "voice-macros", "link", "notifications", "tools-hooks", "diagnostics", "settings"].map(function (tb) {
      return '<option value="' + tb + '"' + (startupTab === tb ? " selected" : "") + ">" + esc(tb) + "</option>";
    }).join("");
    var h12 = Boolean(tm.hour12);
    var prevLen = tm.previewLength != null ? tm.previewLength : 200;
    var ch = upd.channel || "stable";

    return (
      '<section id="set-entry-language_time" class="card">' +
      '  <h3>' + esc(t("settings.sec.language", "Language, Time & Preview")) + '</h3>' +
      '  <div class="row"><div class="row-label"><label for="set-locale">' + esc(t("settings.locale", "Display Language")) + '</label></div>' +
      '    <select id="set-locale">' +
      '      <option value="zh-TW"' + (loc === "zh-TW" ? " selected" : "") + '>' + esc(t("settings.locale_zh", "繁體中文")) + '</option>' +
      '      <option value="en"' + (loc === "en" ? " selected" : "") + '>' + esc(t("settings.locale_en", "English")) + '</option>' +
      '    </select></div>' +
      '  <div class="row"><div class="row-label"><label for="set-hour12">' + esc(t("settings.hour12", "Time Format")) + '</label>' +
      '    <span id="set-hour12-sample" class="muted">' + esc(formatTimeSample(new Date(), h12)) + '</span></div>' +
      '    <select id="set-hour12">' +
      '      <option value="false"' + (!h12 ? " selected" : "") + '>' + esc(t("settings.hour12_24", "24-hour")) + '</option>' +
      '      <option value="true"' + (h12 ? " selected" : "") + '>' + esc(t("settings.hour12_12", "12-hour")) + '</option>' +
      '    </select></div>' +
      '  <div class="row"><div class="row-label"><label for="set-prev-len">' + esc(t("settings.preview_length", "Preview Max Chars")) + '</label></div>' +
      '    <div class="ctrl"><input id="set-prev-len" type="range" min="40" max="1000" step="20" value="' + esc(prevLen) + '" /><span id="set-prev-len-val" class="mono">' + esc(prevLen) + '</span></div></div>' +
      '</section>' +
      '<section id="set-entry-window_startup" class="card">' +
      '  <h3>' + esc(t("settings.sec.window", "Window, Startup & Resident")) + '</h3>' +
      '  <div class="row"><div class="row-label"><label for="set-close-beh">' + esc(t("settings.close_behavior", "Close Behavior")) + '</label></div>' +
      '    <select id="set-close-beh">' +
      '      <option value="minimize_to_tray"' + (closeBeh === "minimize_to_tray" ? " selected" : "") + '>' + esc(t("settings.close_tray", "Minimize to Tray")) + '</option>' +
      '      <option value="exit_app"' + (closeBeh === "exit_app" ? " selected" : "") + '>' + esc(t("settings.close_exit", "Quit")) + '</option>' +
      '    </select></div>' +
      '  <div class="row"><div class="row-label"><label for="set-startup-tab">' + esc(t("settings.startup_tab", "Startup Page")) + '</label></div>' +
      '    <select id="set-startup-tab">' + tabsList + '</select></div>' +
      '  <div class="row"><div class="row-label"><label for="set-splash">' + esc(t("settings.splash_enabled", "Startup Splash")) + '</label></div>' +
      '    <input id="set-splash" type="checkbox"' + (ui.splash !== false ? " checked" : "") + ' /></div>' +
      '  <div class="row"><div class="row-label"><label for="set-autostart">' + esc(t("settings.autostart", "Launch with Windows")) + '</label></div>' +
      '    <input id="set-autostart" type="checkbox"' + (st.autostart ? " checked" : "") + ' /></div>' +
      '  <div class="row"><div class="row-label"><label for="set-titlebar">' + esc(t("settings.custom_titlebar", "Custom Frameless Titlebar")) + '</label></div>' +
      '    <input id="set-titlebar" type="checkbox"' + (ui.useCustomTitleBar !== false ? " checked" : "") + ' /></div>' +
      '</section>' +
      '<section id="set-entry-shortcuts" class="card">' +
      '  <div class="card-head"><h3>' + esc(t("settings.sec.shortcuts", "Shortcuts & Global Hotkey")) + '</h3>' +
      '    <span id="set-hk-cur" class="badge">' + esc(t("settings.hotkey_current", "Active Shortcut")) + ': ' + esc(curHkLabel) + '</span></div>' +
      '  <div class="row"><div class="row-label"><label for="set-hk-en">' + esc(t("settings.hotkey_enabled", "Enable Global Hotkey")) + '</label></div>' +
      '    <input id="set-hk-en" type="checkbox"' + (hk.enabled !== false ? " checked" : "") + ' /></div>' +
      '  <div class="row"><div class="row-label"><label for="set-hk-preset">' + esc(t("settings.hotkey_combo", "Hotkey Preset")) + '</label></div>' +
      '    <div class="ctrl"><select id="set-hk-preset">' + hkOptionsHtml + '</select>' +
      '    <button id="set-hk-apply" type="button" class="btn primary sm">' + esc(t("settings.hotkey_apply", "Apply")) + '</button></div></div>' +
      '  <table class="data-table"><tbody id="set-shortcuts-body"></tbody></table>' +
      '</section>' +
      '<section id="set-entry-backup_reset" class="card">' +
      '  <h3>' + esc(t("settings.sec.backup_reset", "Backup, Folders & Reset")) + '</h3>' +
      '  <div class="ctrl">' +
      '    <button id="set-export-json" type="button" class="btn primary">' + esc(t("settings.backup_export", "Export Settings (.json)")) + '</button>' +
      '    <button id="set-import-json" type="button" class="btn">' + esc(t("settings.backup_import", "Import Settings (.json)")) + '</button>' +
      '    <button id="set-open-cfg-dir" type="button" class="btn">' + esc(t("settings.open_config_dir", "Open Config Folder")) + '</button>' +
      '    <button id="set-open-log-dir" type="button" class="btn">' + esc(t("settings.open_log_dir", "Open Logs Folder")) + '</button>' +
      '  </div>' +
      '  <div class="ctrl">' +
      '    <button id="set-reset-app" type="button" class="btn">' + esc(t("settings.reset_appearance", "Reset Appearance Only")) + '</button>' +
      '    <button id="set-reset-all" type="button" class="btn danger">' + esc(t("settings.reset_all", "Reset All Settings")) + '</button>' +
      '  </div>' +
      '  <div id="set-backup-msg" class="muted"></div>' +
      '</section>' +
      '<section id="set-entry-about_updates" class="card">' +
      '  <div class="card-head"><h3>' + esc(t("settings.sec.about_updates", "About, Onboarding & Updates")) + '</h3>' +
      '    <span class="badge">v' + esc(st.version || "—") + '</span></div>' +
      '  <div class="row"><div class="row-label"><label for="set-upd-ch">' + esc(t("settings.update_channel", "Update Channel")) + '</label></div>' +
      '    <select id="set-upd-ch">' +
      '      <option value="stable"' + (ch === "stable" ? " selected" : "") + '>' + esc(t("settings.channel_stable", "Stable")) + '</option>' +
      '      <option value="beta"' + (ch === "beta" ? " selected" : "") + '>' + esc(t("settings.channel_beta", "Beta")) + '</option>' +
      '    </select></div>' +
      '  <div class="ctrl">' +
      '    <button id="set-check-upd" type="button" class="btn primary">' + esc(t("settings.check_updates", "Check for Updates")) + '</button>' +
      '    <button id="set-replay-onboard" type="button" class="btn">' + esc(t("settings.replay_onboarding", "Launch Onboarding Wizard")) + '</button>' +
      '  </div>' +
      '  <div id="set-upd-msg" class="muted"></div>' +
      '</section>'
    );
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var catButtons = CATEGORIES.map(function (c) {
      return '<button type="button" class="set-cat-btn' + (_activeCat === c.id ? " active" : "") + '" data-cat="' + c.id + '">' +
        '<span>' + c.icon + '</span><span>' + esc(t(c.titleKey, c.titleEn)) + '</span></button>';
    }).join("");

    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("settings.title", "Settings Center")) + '</h1>' +
      '  <p class="page-subtitle">' + esc(t("settings.subtitle", "")) + '</p></div>' +
      '</div>' +
      '<div class="set-search-bar">' +
      '  <span>🔍</span>' +
      '  <input id="set-search-input" class="set-search-input" type="search" value="' + esc(_searchQuery) + '" placeholder="' + esc(t("settings.search_placeholder", "Search settings…")) + '" />' +
      '  <kbd class="set-kbd" title="' + esc(t("settings.search_shortcut_hint", "Press / to search")) + '">/</kbd>' +
      '  <button id="set-search-clear" type="button" class="btn sm">' + esc(t("settings.search_clear", "Clear")) + '</button>' +
      '</div>' +
      '<div id="set-search-panel"></div>' +
      '<div class="set-layout">' +
      '  <aside class="card set-cat-rail">' + catButtons + '</aside>' +
      '  <div class="set-stage-col">' +
      '    <div id="set-located-banner" class="set-located-banner hidden" role="status">' +
      '      <span id="set-located-text"></span>' +
      '      <button id="set-located-dismiss" type="button" class="btn sm">' + esc(t("settings.located_dismiss", "Dismiss")) + '</button>' +
      '    </div>' +
      '    <div id="set-cat-stage" class="set-pane">' + renderCategoryPane(_activeCat, ctx, null) + '</div>' +
      '  </div>' +
      '</div>'
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    injectStyles();
    var alive = true;
    var extras = { network: null, notify: null, petCfg: null, widget: null, dock: null };
    var _searchFocusIdx = -1;
    var _currentHits = [];
    var _pendingHighlight = null;
    function qs(sel) { return rootEl.querySelector(sel); }

    function previewTheme(patch) {
      var st = ctx.getState();
      if (!st || !st.config) return;
      var uiState = st.config.ui || (st.config.ui = {});
      Object.assign(uiState, patch || {});
      if (ctx.applyTheme) ctx.applyTheme(uiState, st.customBgDataUrl || "");
    }

    async function saveSetting(key, val, uiPatch) {
      if (uiPatch) previewTheme(uiPatch);
      if (ctx.safeCall) await ctx.safeCall("set_setting", key, val);
    }

    function updateLocatedBanner(visible, text) {
      var banner = qs("#set-located-banner");
      var txtEl = qs("#set-located-text");
      if (!banner) return;
      if (!visible) {
        banner.classList.add("hidden");
        return;
      }
      var t = ctx.t || function (_k, fb) { return fb || ""; };
      if (txtEl) {
        txtEl.textContent = "📍 " + t("settings.located_banner", "Located setting: {label}", { label: text || "" });
      }
      banner.classList.remove("hidden");
    }

    function activateSearchHit(idx) {
      var hit = _currentHits[idx];
      if (!hit) return;
      var t = ctx.t || function (_k, fb) { return fb || ""; };
      var hitLabel = t(hit.titleKey, hit.titleEn || hit.titleZh || hit.id);
      selectCategory(hit.cat, hit.sectionId || hit.id, hit.controlId || "", hitLabel);
    }

    function renderSearchBox() {
      var panel = qs("#set-search-panel");
      if (!panel) return;
      var t = ctx.t || function (_k, fb) { return fb || ""; };
      var q = String(_searchQuery || "").trim();
      if (!q) {
        _currentHits = [];
        _searchFocusIdx = -1;
        panel.innerHTML = "";
        return;
      }
      _currentHits = searchSettings(q);
      if (!_currentHits.length) {
        _searchFocusIdx = -1;
        panel.innerHTML =
          '<div id="set-search-empty" class="card">' +
          '  <div class="card-head"><h3>' + esc(t("settings.search_empty_title", "No matching settings")) + '</h3>' +
          '  <button id="set-search-empty-clr" type="button" class="btn sm">' + esc(t("settings.search_clear", "Clear")) + '</button></div>' +
          '  <div class="muted">' + esc(t("settings.search_empty_desc", "")) + '</div>' +
          '</div>';
        var clr = qs("#set-search-empty-clr");
        if (clr) clr.addEventListener("click", function () {
          _searchQuery = "";
          if (qs("#set-search-input")) qs("#set-search-input").value = "";
          renderSearchBox();
        });
        return;
      }
      if (_searchFocusIdx >= _currentHits.length) _searchFocusIdx = 0;
      var rowsHtml = _currentHits.map(function (h, i) {
        var catObj = CATEGORIES.find(function (c) { return c.id === h.cat; });
        var catLbl = catObj ? t(catObj.titleKey, catObj.titleEn) : h.cat;
        var keyBadge = h.schemaKey ? ('<span class="set-kbd">' + esc(h.schemaKey) + '</span>') : "";
        var focusCls = i === _searchFocusIdx ? " is-focused" : "";
        return '<button type="button" class="set-search-hit' + focusCls + '" data-hit-idx="' + i + '" data-hit-id="' + esc(h.sectionId || h.id) + '" data-ctrl-id="' + esc(h.controlId || "") + '" data-hit-cat="' + esc(h.cat) + '">' +
          '<span>' + esc(t(h.titleKey, h.titleEn)) + '</span>' +
          '<span class="set-hit-meta">' + keyBadge + '<span class="badge">' + esc(catLbl) + '</span></span></button>';
      }).join("");
      panel.innerHTML =
        '<div class="card">' +
        '  <div class="set-search-head">' +
        '    <span class="muted">' + esc(t("settings.search_results", "{count} match(es)", { count: _currentHits.length })) + '</span>' +
        '    <span class="muted" style="font-size:11.5px">' + esc(t("settings.search_kbd_hint", "↑↓ Navigate · Enter Jump · Esc Clear")) + '</span>' +
        '  </div>' +
        '  <div class="set-search-results">' + rowsHtml + '</div>' +
        '</div>';
      panel.querySelectorAll(".set-search-hit").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var hitIdx = Number(btn.getAttribute("data-hit-idx"));
          if (Number.isFinite(hitIdx)) {
            _searchFocusIdx = hitIdx;
            activateSearchHit(hitIdx);
          } else {
            var targetCat = btn.getAttribute("data-hit-cat") || "CONNECTION";
            var targetId = btn.getAttribute("data-hit-id") || "";
            var ctrlId = btn.getAttribute("data-ctrl-id") || "";
            selectCategory(targetCat, targetId, ctrlId, btn.textContent || "");
          }
        });
      });
    }

    function highlightEntry(entryId, controlId, label) {
      if (!entryId && !controlId) return;
      _pendingHighlight = {
        cat: _activeCat,
        entryId: entryId || "",
        controlId: controlId || "",
        label: label || entryId || controlId,
      };
      updateLocatedBanner(true, _pendingHighlight.label);
      var ctrlNode = controlId ? qs("#" + controlId) : null;
      var rowNode = (ctrlNode && typeof ctrlNode.closest === "function") ? (ctrlNode.closest(".row") || ctrlNode.closest(".ctrl")) : null;
      var secNode = entryId ? qs("#set-entry-" + entryId) : null;
      var targetEl = rowNode || ctrlNode || secNode;
      if (!targetEl) return;
      if (typeof targetEl.scrollIntoView === "function") targetEl.scrollIntoView({ behavior: "smooth", block: "center" });
      if (targetEl.classList) {
        targetEl.classList.remove("set-highlight-pulse");
        void targetEl.offsetWidth;
        targetEl.classList.add("set-highlight-pulse");
      }
    }

    function selectCategory(catId, focusEntryId, controlId, label) {
      _activeCat = catId;
      if (!focusEntryId && !controlId) {
        _pendingHighlight = null;
        updateLocatedBanner(false, "");
      }
      rootEl.querySelectorAll(".set-cat-btn").forEach(function (b) {
        if (b.classList) b.classList.toggle("active", b.getAttribute("data-cat") === catId);
      });
      var stage = qs("#set-cat-stage");
      if (stage) {
        stage.innerHTML = renderCategoryPane(catId, ctx, extras);
        bindPaneEvents();
        if (focusEntryId || controlId) highlightEntry(focusEntryId, controlId, label);
      }
    }

    function openDoubleConfirmModal(titleTxt, bodyTxt, onConfirm) {
      var t = ctx.t || function (_k, fb) { return fb || ""; };
      if (typeof document === "undefined" || !document.body) return;
      var bg = document.createElement("div");
      bg.className = "set-modal-bg";
      bg.innerHTML =
        '<div class="set-modal" role="dialog" aria-modal="true">' +
        '  <h3 style="margin:0">' + esc(titleTxt) + '</h3>' +
        '  <div class="muted">' + esc(bodyTxt) + '</div>' +
        '  <label class="ctrl"><input id="set-confirm-chk" type="checkbox" /><span>' + esc(t("settings.confirm_step2_check", "I understand")) + '</span></label>' +
        '  <div class="ctrl" style="justify-content:flex-end">' +
        '    <button id="set-confirm-cancel" type="button" class="btn">' + esc(t("settings.confirm_cancel", "Cancel")) + '</button>' +
        '    <button id="set-confirm-ok" type="button" class="btn danger" disabled>' + esc(t("settings.confirm_proceed", "Confirm Reset")) + '</button>' +
        '  </div>' +
        '</div>';
      document.body.appendChild(bg);
      var chk = bg.querySelector("#set-confirm-chk");
      var okBtn = bg.querySelector("#set-confirm-ok");
      var canBtn = bg.querySelector("#set-confirm-cancel");
      if (chk && okBtn) chk.addEventListener("change", function () { okBtn.disabled = !chk.checked; });
      if (canBtn) canBtn.addEventListener("click", function () { if (bg.parentNode) bg.parentNode.removeChild(bg); });
      if (okBtn) okBtn.addEventListener("click", async function () {
        if (bg.parentNode) bg.parentNode.removeChild(bg);
        await onConfirm();
      });
    }

    function bindPaneEvents() {
      var t = ctx.t || function (_k, fb) { return fb || ""; };

      // ── CONNECTION ──
      if (qs("#set-ping-int")) qs("#set-ping-int").addEventListener("input", function () {
        if (qs("#set-ping-int-val")) qs("#set-ping-int-val").textContent = qs("#set-ping-int").value + "s";
      });
      if (qs("#set-net-save")) qs("#set-net-save").addEventListener("click", async function () {
        var patch = {
          "ws.enabled": Boolean(qs("#set-ws-en") && qs("#set-ws-en").checked),
          "ws.port": Number(qs("#set-ws-port") ? qs("#set-ws-port").value : 47826),
          "httpPort": Number(qs("#set-http-port") ? qs("#set-http-port").value : 47825),
          "ws.tls": Boolean(qs("#set-ws-tls") && qs("#set-ws-tls").checked),
          "ws.authMode": qs("#set-ws-auth") ? qs("#set-ws-auth").value : "compatible",
          "mdns.enabled": Boolean(qs("#set-mdns-en") && qs("#set-mdns-en").checked),
          "link.mdnsName": qs("#set-mdns-name") ? qs("#set-mdns-name").value : "PhantomShade",
          "link.pingIntervalSec": Number(qs("#set-ping-int") ? qs("#set-ping-int").value : 20),
          "link.pingTimeoutSec": Number(qs("#set-ping-to") ? qs("#set-ping-to").value : 60),
          "link.maxBackoffSec": Number(qs("#set-max-backoff") ? qs("#set-max-backoff").value : 30),
        };
        var res = await ctx.safeJson("save_network_settings", JSON.stringify(patch));
        if (!alive || !res) return;
        if (res.conflict) {
          var cMsg = t("settings.port_conflict_msg", "Port {port} in use", { port: res.conflictPort });
          if (qs("#set-net-msg")) qs("#set-net-msg").textContent = cMsg;
          ctx.toast(cMsg, "error");
        } else if (res.ok) {
          extras.network = res.settings || extras.network;
          var msg = (res.restartRequired && res.restartRequired.length)
            ? t("settings.network_restart_note", "Restart required", { fields: res.restartRequired.join(", ") })
            : t("settings.network_saved", "Network settings saved");
          if (qs("#set-net-msg")) qs("#set-net-msg").textContent = msg;
          ctx.toast(msg, "success");
        }
      });
      if (qs("#set-open-pairing")) qs("#set-open-pairing").addEventListener("click", function () { ctx.navigate("link"); });

      // ── PET_FLOATING ──
      async function savePetPatch(patch) {
        var res = await ctx.safeJson("set_pet_interaction_prefs", JSON.stringify(patch));
        if (alive && res && res.config) extras.petCfg = res.config;
        return res;
      }
      if (qs("#set-pet-hover")) qs("#set-pet-hover").addEventListener("change", function () { savePetPatch({ "pet.hoverAction": qs("#set-pet-hover").value }); });
      if (qs("#set-pet-motto")) qs("#set-pet-motto").addEventListener("change", function () { savePetPatch({ "pet.hoverCustomText": qs("#set-pet-motto").value }); });
      if (qs("#set-pet-click")) qs("#set-pet-click").addEventListener("change", function () { savePetPatch({ "pet.clickAction": qs("#set-pet-click").value }); });
      if (qs("#set-pet-dbl")) qs("#set-pet-dbl").addEventListener("change", function () { savePetPatch({ "pet.doubleClickAction": qs("#set-pet-dbl").value }); });
      if (qs("#set-pet-mid")) qs("#set-pet-mid").addEventListener("change", function () { savePetPatch({ "pet.middleClickAction": qs("#set-pet-mid").value }); });
      rootEl.querySelectorAll(".set-rad-chk").forEach(function (chk) {
        chk.addEventListener("change", async function () {
          var chosen = [];
          rootEl.querySelectorAll(".set-rad-chk").forEach(function (c) { if (c.checked) chosen.push(c.value); });
          if (chosen.length < 4 || chosen.length > 6) {
            chk.checked = !chk.checked;
            ctx.toast(t("settings.radial_range_err", "Select 4–6 actions"), "error");
            return;
          }
          if (qs("#set-rad-count")) qs("#set-rad-count").textContent = t("settings.radial_selected", "{count} / 6", { count: chosen.length });
          await savePetPatch({ "pet.radialActions": chosen });
        });
      });
      if (qs("#set-pet-res2")) qs("#set-pet-res2").addEventListener("change", async function () {
        await ctx.safeJson("toggle_pet_resident", Boolean(qs("#set-pet-res2").checked));
        if (ctx.refreshState) await ctx.refreshState();
      });
      if (qs("#set-pet-scale")) {
        qs("#set-pet-scale").addEventListener("input", function () {
          if (qs("#set-pet-scale-val")) qs("#set-pet-scale-val").textContent = Math.round(Number(qs("#set-pet-scale").value) * 100) + "%";
        });
        qs("#set-pet-scale").addEventListener("change", function () {
          savePetPatch({ "appearance.scale": Number(qs("#set-pet-scale").value) });
        });
      }
      if (qs("#set-wheel-ctrl")) qs("#set-wheel-ctrl").addEventListener("change", function () {
        savePetPatch({ "pet.wheelRequiresCtrl": Boolean(qs("#set-wheel-ctrl").checked) });
      });
      if (qs("#set-widget-en")) qs("#set-widget-en").addEventListener("change", async function () {
        var res = await ctx.safeJson("set_widget_card_prefs", JSON.stringify({ enabled: Boolean(qs("#set-widget-en").checked) }));
        if (alive && res && res.state) extras.widget = res.state;
      });
      if (qs("#set-widget-lock")) qs("#set-widget-lock").addEventListener("change", function () {
        ctx.safeJson("set_widget_card_prefs", JSON.stringify({ locked: Boolean(qs("#set-widget-lock").checked) }));
      });
      if (qs("#set-widget-pin")) qs("#set-widget-pin").addEventListener("change", function () {
        ctx.safeJson("set_widget_card_prefs", JSON.stringify({ pinned: Boolean(qs("#set-widget-pin").checked) }));
      });
      if (qs("#set-dock-en")) qs("#set-dock-en").addEventListener("change", function () {
        ctx.safeCall(qs("#set-dock-en").checked ? "open_mini_dock" : "close_mini_dock");
      });
      if (qs("#set-dock-edge")) qs("#set-dock-edge").addEventListener("change", function () {
        ctx.safeJson("mini_dock_set_prefs", JSON.stringify({ edge: qs("#set-dock-edge").value }));
      });
      if (qs("#set-dock-col")) qs("#set-dock-col").addEventListener("change", function () {
        ctx.safeJson("mini_dock_set_prefs", JSON.stringify({ autoCollapse: Boolean(qs("#set-dock-col").checked) }));
      });

      // ── VOICE_MACRO ──
      if (qs("#set-voice-en")) qs("#set-voice-en").addEventListener("change", function () { saveSetting("voice.enabled", Boolean(qs("#set-voice-en").checked)); });
      if (qs("#set-voice-th")) {
        qs("#set-voice-th").addEventListener("input", function () { if (qs("#set-voice-th-val")) qs("#set-voice-th-val").textContent = qs("#set-voice-th").value; });
        qs("#set-voice-th").addEventListener("change", function () { saveSetting("voice.keywordsThreshold", Number(qs("#set-voice-th").value)); });
      }
      if (qs("#set-asr-en")) qs("#set-asr-en").addEventListener("change", function () { saveSetting("voice.asrEnabled", Boolean(qs("#set-asr-en").checked)); });
      if (qs("#set-vad-th")) {
        qs("#set-vad-th").addEventListener("input", function () { if (qs("#set-vad-th-val")) qs("#set-vad-th-val").textContent = qs("#set-vad-th").value; });
        qs("#set-vad-th").addEventListener("change", function () { saveSetting("voice.vadThreshold", Number(qs("#set-vad-th").value)); });
      }
      if (qs("#set-tts-en")) qs("#set-tts-en").addEventListener("change", function () { saveSetting("voice.ttsEnabled", Boolean(qs("#set-tts-en").checked)); });
      if (qs("#set-tts-vol")) {
        qs("#set-tts-vol").addEventListener("input", function () { if (qs("#set-tts-vol-val")) qs("#set-tts-vol-val").textContent = Math.round(Number(qs("#set-tts-vol").value) * 100) + "%"; });
        qs("#set-tts-vol").addEventListener("change", function () { saveSetting("voice.ttsVolume", Number(qs("#set-tts-vol").value)); });
      }
      if (qs("#set-macro-sync")) qs("#set-macro-sync").addEventListener("change", function () { saveSetting("macro.syncOnSave", Boolean(qs("#set-macro-sync").checked)); });
      if (qs("#set-macro-app")) qs("#set-macro-app").addEventListener("change", function () { saveSetting("macro.requireApprovalForScripts", Boolean(qs("#set-macro-app").checked)); });
      if (qs("#set-open-voice")) qs("#set-open-voice").addEventListener("click", function () { ctx.navigate("voice-macros"); });

      // ── NOTIFICATIONS ──
      async function saveNotifyPatch(patch) {
        var res = await ctx.safeJson("set_notify_prefs", JSON.stringify(patch));
        if (alive && res && res.settings) {
          extras.notify = res.settings;
          var badge = qs("#set-dnd-badge");
          var ds = res.settings.dndStatus;
          if (badge && ds) {
            badge.className = "badge " + (ds.active ? "warn" : "ok");
            badge.textContent = ds.active
              ? t("notify.dnd_status_active", "DND Active", { reason: t("notify.dnd_reason_" + ds.reason, ds.reason) })
              : t("notify.dnd_status_off", "Active");
          }
        }
        return res;
      }
      if (qs("#set-scr-mode")) qs("#set-scr-mode").addEventListener("change", function () {
        var v = qs("#set-scr-mode").value;
        if (qs("#set-mon-idx-row") && qs("#set-mon-idx-row").classList) qs("#set-mon-idx-row").classList.toggle("hidden", v !== "explicit");
        var payload = { "notify.screenMode": v };
        if (v === "explicit" && qs("#set-mon-idx")) payload.notifyMonitorIndex = Number(qs("#set-mon-idx").value);
        saveNotifyPatch(payload);
      });
      if (qs("#set-mon-idx")) qs("#set-mon-idx").addEventListener("change", function () { saveNotifyPatch({ notifyMonitorIndex: Number(qs("#set-mon-idx").value) }); });
      if (qs("#set-mirror-mode")) qs("#set-mirror-mode").addEventListener("change", function () { saveNotifyPatch({ mirrorMode: qs("#set-mirror-mode").value }); });
      if (qs("#set-notify-sound")) qs("#set-notify-sound").addEventListener("change", function () { saveNotifyPatch({ "notify.soundEnabled": Boolean(qs("#set-notify-sound").checked) }); });
      if (qs("#set-move-pet-mon")) qs("#set-move-pet-mon").addEventListener("click", function () { ctx.safeJson("move_pet_to_target_screen"); });
      if (qs("#set-toast-size")) qs("#set-toast-size").addEventListener("change", function () { saveNotifyPatch({ "toast.size": qs("#set-toast-size").value }); });
      if (qs("#set-toast-content")) qs("#set-toast-content").addEventListener("change", function () { saveNotifyPatch({ "toast.contentLevel": qs("#set-toast-content").value }); });
      if (qs("#set-toast-bg-pick")) qs("#set-toast-bg-pick").addEventListener("change", function () {
        var hx = qs("#set-toast-bg-pick").value;
        if (qs("#set-toast-bg")) qs("#set-toast-bg").value = hx;
        saveNotifyPatch({ "toast.bgColor": hx });
      });
      if (qs("#set-toast-bg")) qs("#set-toast-bg").addEventListener("change", function () { saveNotifyPatch({ "toast.bgColor": qs("#set-toast-bg").value }); });
      if (qs("#set-toast-bg-clr")) qs("#set-toast-bg-clr").addEventListener("click", function () {
        if (qs("#set-toast-bg")) qs("#set-toast-bg").value = "";
        saveNotifyPatch({ "toast.bgColor": "" });
      });
      if (qs("#set-toast-dur")) {
        qs("#set-toast-dur").addEventListener("input", function () { if (qs("#set-toast-dur-val")) qs("#set-toast-dur-val").textContent = qs("#set-toast-dur").value + "s"; });
        qs("#set-toast-dur").addEventListener("change", function () { saveNotifyPatch({ "toast.durationSec": Number(qs("#set-toast-dur").value) }); });
      }
      if (qs("#set-bubble-ttl")) {
        qs("#set-bubble-ttl").addEventListener("input", function () { if (qs("#set-bubble-ttl-val")) qs("#set-bubble-ttl-val").textContent = qs("#set-bubble-ttl").value + "s"; });
        qs("#set-bubble-ttl").addEventListener("change", function () { saveNotifyPatch({ "bubble.ttlSec": Number(qs("#set-bubble-ttl").value) }); });
      }
      if (qs("#set-toast-pos")) qs("#set-toast-pos").addEventListener("change", function () { saveNotifyPatch({ "toast.position": qs("#set-toast-pos").value }); });
      if (qs("#set-test-notif")) qs("#set-test-notif").addEventListener("click", async function () {
        var res = await ctx.safeJson("send_test_notification", "");
        if (!alive || !res) return;
        if (qs("#set-test-notif-msg")) qs("#set-test-notif-msg").textContent = res.message || "";
        ctx.toast(res.message || "OK", res.suppressedByDnd ? "info" : "success");
      });
      if (qs("#set-dnd-manual")) qs("#set-dnd-manual").addEventListener("change", function () { saveNotifyPatch({ dnd: Boolean(qs("#set-dnd-manual").checked) }); });
      if (qs("#set-dnd-sched-en")) qs("#set-dnd-sched-en").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.enabled": Boolean(qs("#set-dnd-sched-en").checked) }); });
      if (qs("#set-dnd-start")) qs("#set-dnd-start").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.scheduleStart": qs("#set-dnd-start").value }); });
      if (qs("#set-dnd-end")) qs("#set-dnd-end").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.scheduleEnd": qs("#set-dnd-end").value }); });
      if (qs("#set-dnd-fs-pol")) qs("#set-dnd-fs-pol").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.autoFullscreenHide": qs("#set-dnd-fs-pol").value }); });
      if (qs("#set-dnd-fs-auto")) qs("#set-dnd-fs-auto").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.fullscreenAutoDnd": Boolean(qs("#set-dnd-fs-auto").checked) }); });
      if (qs("#set-dnd-wl")) qs("#set-dnd-wl").addEventListener("change", function () { saveNotifyPatch({ "dndSchedule.whitelist": qs("#set-dnd-wl").value }); });

      // ── APPEARANCE ──
      if (qs("#set-theme")) qs("#set-theme").addEventListener("change", function () { saveSetting("ui.theme", qs("#set-theme").value, { theme: qs("#set-theme").value }); });
      rootEl.querySelectorAll(".set-bg-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var bg = btn.getAttribute("data-bg") || "midnight";
          rootEl.querySelectorAll(".set-bg-btn").forEach(function (b) { if (b.classList) b.classList.toggle("active", b === btn); });
          saveSetting("ui.bgTheme", bg, { bgTheme: bg });
        });
      });
      if (qs("#set-hc")) qs("#set-hc").addEventListener("change", function () { var on = Boolean(qs("#set-hc").checked); saveSetting("ui.highContrast", on, { highContrast: on }); });
      if (qs("#set-bg-pick")) qs("#set-bg-pick").addEventListener("click", async function () {
        var res = await ctx.safeJson("pick_custom_background");
        if (alive && res && res.ok) {
          if (ctx.refreshState) await ctx.refreshState();
          if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.rerenderCurrent();
        }
      });
      if (qs("#set-bg-clear")) qs("#set-bg-clear").addEventListener("click", async function () {
        await ctx.safeJson("clear_custom_background");
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.rerenderCurrent();
      });
      if (qs("#set-op")) {
        qs("#set-op").addEventListener("input", function () {
          var v = Number(qs("#set-op").value);
          if (qs("#set-op-val")) qs("#set-op-val").textContent = Math.round(v * 100) + "%";
          previewTheme({ surfaceOpacity: v });
        });
        qs("#set-op").addEventListener("change", function () { saveSetting("ui.surfaceOpacity", Number(qs("#set-op").value)); });
      }
      if (qs("#set-scrim")) {
        qs("#set-scrim").addEventListener("input", function () {
          var v = Number(qs("#set-scrim").value);
          if (qs("#set-scrim-val")) qs("#set-scrim-val").textContent = Math.round(v * 100) + "%";
          previewTheme({ scrimAlpha: v });
        });
        qs("#set-scrim").addEventListener("change", function () { saveSetting("ui.scrimAlpha", Number(qs("#set-scrim").value)); });
      }
      if (qs("#set-blur")) qs("#set-blur").addEventListener("change", function () { saveSetting("ui.blurLevel", qs("#set-blur").value, { blurLevel: qs("#set-blur").value }); });
      rootEl.querySelectorAll(".swatch-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var preset = btn.getAttribute("data-preset") || "purple";
          var hex = btn.getAttribute("data-hex") || "#a78bfa";
          rootEl.querySelectorAll(".swatch-btn").forEach(function (b) { if (b.classList) b.classList.toggle("active", b === btn); });
          if (qs("#set-accent-hex")) qs("#set-accent-hex").value = hex;
          if (qs("#set-accent-color")) qs("#set-accent-color").value = hex;
          previewTheme({ accentPreset: preset, accent: hex });
          await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": preset, "ui.accent": hex }));
        });
      });
      if (qs("#set-accent-color")) qs("#set-accent-color").addEventListener("change", async function () {
        var hex = qs("#set-accent-color").value;
        if (qs("#set-accent-hex")) qs("#set-accent-hex").value = hex;
        previewTheme({ accentPreset: "custom", accent: hex });
        await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": "custom", "ui.accent": hex }));
      });
      if (qs("#set-accent-hex")) qs("#set-accent-hex").addEventListener("change", async function () {
        var hex = String(qs("#set-accent-hex").value || "").trim();
        if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return;
        if (qs("#set-accent-color")) qs("#set-accent-color").value = hex;
        previewTheme({ accentPreset: "custom", accent: hex });
        await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": "custom", "ui.accent": hex }));
      });
      if (qs("#set-density")) qs("#set-density").addEventListener("change", function () { saveSetting("ui.density", qs("#set-density").value, { density: qs("#set-density").value }); });
      if (qs("#set-font-scale")) {
        qs("#set-font-scale").addEventListener("input", function () {
          var v = Number(qs("#set-font-scale").value);
          if (qs("#set-font-scale-val")) qs("#set-font-scale-val").textContent = Math.round(v * 100) + "%";
          previewTheme({ fontScale: v });
        });
        qs("#set-font-scale").addEventListener("change", function () { saveSetting("ui.fontScale", Number(qs("#set-font-scale").value)); });
      }
      if (qs("#set-bubble-scale")) {
        qs("#set-bubble-scale").addEventListener("input", function () {
          if (qs("#set-bubble-scale-val")) qs("#set-bubble-scale-val").textContent = Math.round(Number(qs("#set-bubble-scale").value) * 100) + "%";
        });
        qs("#set-bubble-scale").addEventListener("change", function () { saveSetting("ui.bubbleFontScale", Number(qs("#set-bubble-scale").value)); });
      }
      if (qs("#set-card-style")) qs("#set-card-style").addEventListener("change", function () { saveSetting("ui.cardStyle", qs("#set-card-style").value, { cardStyle: qs("#set-card-style").value }); });
      if (qs("#set-radius")) {
        qs("#set-radius").addEventListener("input", function () {
          var v = parseInt(qs("#set-radius").value, 10);
          if (qs("#set-radius-val")) qs("#set-radius-val").textContent = v + " px";
          previewTheme({ cornerRadius: v });
        });
        qs("#set-radius").addEventListener("change", function () { saveSetting("ui.cornerRadius", parseInt(qs("#set-radius").value, 10)); });
      }
      if (qs("#set-anim")) qs("#set-anim").addEventListener("change", function () { saveSetting("ui.animMode", qs("#set-anim").value, { animMode: qs("#set-anim").value }); });
      if (qs("#set-trans")) qs("#set-trans").addEventListener("change", function () { saveSetting("ui.pageTransition", qs("#set-trans").value, { pageTransition: qs("#set-trans").value }); });

      // ── SYSTEM_ABOUT ──
      if (qs("#set-locale")) qs("#set-locale").addEventListener("change", async function () {
        var val = qs("#set-locale").value;
        await ctx.safeCall("set_setting", "locale", val);
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.onLocaleUpdated();
      });
      if (qs("#set-hour12")) qs("#set-hour12").addEventListener("change", function () {
        var h12 = qs("#set-hour12").value === "true";
        if (qs("#set-hour12-sample")) qs("#set-hour12-sample").textContent = formatTimeSample(new Date(), h12);
        saveSetting("time.hour12", h12);
      });
      if (qs("#set-prev-len")) {
        qs("#set-prev-len").addEventListener("input", function () { if (qs("#set-prev-len-val")) qs("#set-prev-len-val").textContent = qs("#set-prev-len").value; });
        qs("#set-prev-len").addEventListener("change", function () { saveSetting("time.previewLength", Number(qs("#set-prev-len").value)); });
      }
      if (qs("#set-close-beh")) qs("#set-close-beh").addEventListener("change", function () { saveSetting("ui.closeBehavior", qs("#set-close-beh").value); });
      if (qs("#set-startup-tab")) qs("#set-startup-tab").addEventListener("change", function () { saveSetting("ui.startupTab", qs("#set-startup-tab").value); });
      if (qs("#set-splash")) qs("#set-splash").addEventListener("change", function () { saveSetting("ui.splash", Boolean(qs("#set-splash").checked)); });
      if (qs("#set-autostart")) qs("#set-autostart").addEventListener("change", function () { saveSetting("autostart", Boolean(qs("#set-autostart").checked)); });
      if (qs("#set-titlebar")) qs("#set-titlebar").addEventListener("change", function () { saveSetting("ui.useCustomTitleBar", Boolean(qs("#set-titlebar").checked)); });

      if (qs("#set-hk-apply")) qs("#set-hk-apply").addEventListener("click", async function () {
        var st = ctx.getState() || {};
        var presets = st.hotkeyPresets || [{ id: "ctrl_k", modifiers: ["ctrl"], vk: 0x4b, label: "Ctrl+K" }];
        var selId = qs("#set-hk-preset") ? qs("#set-hk-preset").value : "ctrl_k";
        var chosen = presets.find(function (p) { return p.id === selId; }) || presets[0];
        var enabled = Boolean(qs("#set-hk-en") && qs("#set-hk-en").checked);
        var res = await ctx.safeJson("update_hotkey", JSON.stringify(chosen.modifiers), chosen.vk, enabled);
        if (!alive || !res) return;
        if (res.conflict) {
          ctx.toast(t("settings.hotkey_conflict", "Hotkey conflict"), "error");
        } else {
          if (qs("#set-hk-cur")) qs("#set-hk-cur").textContent = t("settings.hotkey_current", "Active") + ": " + (res.label || chosen.label);
          ctx.toast(t("settings.hotkey_saved", "Saved", { label: res.label || chosen.label }), "success");
        }
        loadShortcuts();
      });

      if (qs("#set-export-json")) qs("#set-export-json").addEventListener("click", async function () {
        var res = await ctx.safeJson("export_settings_backup", "", true);
        if (!alive || !res || res.cancelled) return;
        var msg = res.ok ? t("settings.backup_exported", "Exported", { path: res.path }) : (res.error || "Failed");
        if (qs("#set-backup-msg")) qs("#set-backup-msg").textContent = msg;
        ctx.toast(msg, res.ok ? "success" : "error");
      });

      if (qs("#set-import-json")) qs("#set-import-json").addEventListener("click", async function () {
        var res = await ctx.safeJson("pick_and_import_settings_backup");
        if (!alive || !res || res.cancelled) return;
        var msg = res.ok
          ? t("settings.backup_imported", "Restored", { count: res.restoredKeys || 0 })
          : t("settings.backup_failed", "Failed", { error: res.error || "invalid" });
        if (qs("#set-backup-msg")) qs("#set-backup-msg").textContent = msg;
        ctx.toast(msg, res.ok ? "success" : "error");
        if (res.ok && ctx.refreshState) {
          await ctx.refreshState();
          if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.onLocaleUpdated();
        }
      });

      if (qs("#set-open-cfg-dir")) qs("#set-open-cfg-dir").addEventListener("click", async function () {
        var res = await ctx.safeJson("open_config_folder");
        if (alive && res && qs("#set-backup-msg")) qs("#set-backup-msg").textContent = t("settings.folder_path_note", "Path: {path}", { path: res.path || "" });
      });

      if (qs("#set-open-log-dir")) qs("#set-open-log-dir").addEventListener("click", async function () {
        var res = await ctx.safeJson("open_log_folder");
        if (alive && res && qs("#set-backup-msg")) qs("#set-backup-msg").textContent = t("settings.folder_path_note", "Path: {path}", { path: res.path || "" });
      });

      if (qs("#set-reset-app")) qs("#set-reset-app").addEventListener("click", function () {
        openDoubleConfirmModal(
          t("settings.confirm_reset_appearance_title", "Reset Appearance?"),
          t("settings.confirm_reset_appearance_body", ""),
          async function () {
            var res = await ctx.safeJson("reset_settings_section", "appearance");
            if (res && res.ok) {
              ctx.toast(t("settings.reset_done", "Reset done", { section: "appearance" }), "success");
              if (ctx.refreshState) await ctx.refreshState();
              if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.rerenderCurrent();
            }
          }
        );
      });

      if (qs("#set-reset-all")) qs("#set-reset-all").addEventListener("click", function () {
        openDoubleConfirmModal(
          t("settings.confirm_reset_all_title", "Reset All Settings?"),
          t("settings.confirm_reset_all_body", ""),
          async function () {
            var res = await ctx.safeJson("reset_settings_section", "all");
            if (res && res.ok) {
              ctx.toast(t("settings.reset_done", "Reset done", { section: "all" }), "success");
              if (ctx.refreshState) await ctx.refreshState();
              if (alive && root.PhantomApp && root.PhantomApp.app) root.PhantomApp.app.onLocaleUpdated();
            }
          }
        );
      });

      if (qs("#set-upd-ch")) qs("#set-upd-ch").addEventListener("change", function () { saveSetting("update.channel", qs("#set-upd-ch").value); });
      if (qs("#set-check-upd")) qs("#set-check-upd").addEventListener("click", async function () {
        var res = await ctx.safeJson("check_update_sync");
        if (!alive || !res) return;
        var msg = res.failed
          ? t("pet.panel.update_failed", "Update check failed")
          : (res.isNewer ? t("pet.panel.update_avail", "New version {ver}", { ver: res.latest }) : t("pet.panel.up_to_date", "Up to date", { ver: res.latest || "" }));
        if (qs("#set-upd-msg")) qs("#set-upd-msg").textContent = msg;
      });
      if (qs("#set-replay-onboard")) qs("#set-replay-onboard").addEventListener("click", function () {
        if (root.PhantomOnboarding && typeof root.PhantomOnboarding.open === "function") {
          root.PhantomOnboarding.open(1);
        }
      });

      if (_activeCat === "SYSTEM_ABOUT") loadShortcuts();
    }

    async function loadShortcuts() {
      var tbody = qs("#set-shortcuts-body");
      if (!tbody || !ctx.safeJson) return;
      try {
        var rows = await ctx.safeJson("get_shortcuts_catalog");
        if (!alive || !Array.isArray(rows)) return;
        tbody.innerHTML = "";
        rows.forEach(function (r) {
          var tr = document.createElement("tr");
          var tdC = document.createElement("td");
          var code = document.createElement("code");
          code.textContent = r.combo || "";
          tdC.appendChild(code);
          var tdD = document.createElement("td");
          tdD.textContent = r.desc || "";
          var tdS = document.createElement("td");
          tdS.className = "muted";
          tdS.textContent = r.scope || "";
          tr.append(tdC, tdD, tdS);
          tbody.appendChild(tr);
        });
      } catch (_) {}
    }

    rootEl.querySelectorAll(".set-cat-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        selectCategory(btn.getAttribute("data-cat") || "CONNECTION");
      });
    });

    var searchInput = qs("#set-search-input");
    if (searchInput) {
      searchInput.addEventListener("input", function () {
        _searchQuery = searchInput.value || "";
        _searchFocusIdx = -1;
        renderSearchBox();
      });
      searchInput.addEventListener("keydown", function (kbdEvt) {
        if (!_currentHits.length) {
          if (kbdEvt.key === "Escape" && _searchQuery) {
            _searchQuery = "";
            searchInput.value = "";
            renderSearchBox();
          }
          return;
        }
        if (kbdEvt.key === "ArrowDown") {
          kbdEvt.preventDefault();
          _searchFocusIdx = (_searchFocusIdx + 1) % _currentHits.length;
          renderSearchBox();
        } else if (kbdEvt.key === "ArrowUp") {
          kbdEvt.preventDefault();
          _searchFocusIdx = (_searchFocusIdx <= 0 ? _currentHits.length - 1 : _searchFocusIdx - 1);
          renderSearchBox();
        } else if (kbdEvt.key === "Enter") {
          kbdEvt.preventDefault();
          var targetIdx = _searchFocusIdx >= 0 ? _searchFocusIdx : 0;
          activateSearchHit(targetIdx);
        } else if (kbdEvt.key === "Escape") {
          kbdEvt.preventDefault();
          _searchQuery = "";
          _searchFocusIdx = -1;
          searchInput.value = "";
          renderSearchBox();
        }
      });
    }
    if (qs("#set-search-clear")) qs("#set-search-clear").addEventListener("click", function () {
      _searchQuery = "";
      _searchFocusIdx = -1;
      if (qs("#set-search-input")) qs("#set-search-input").value = "";
      renderSearchBox();
    });
    if (qs("#set-located-dismiss")) qs("#set-located-dismiss").addEventListener("click", function () {
      _pendingHighlight = null;
      updateLocatedBanner(false, "");
      rootEl.querySelectorAll(".set-highlight-pulse").forEach(function (node) {
        if (node.classList) node.classList.remove("set-highlight-pulse");
      });
    });

    function applyRouteParams(paramObj) {
      if (!paramObj || typeof paramObj !== "object") return;
      if (paramObj.q != null && String(paramObj.q).trim()) {
        _searchQuery = String(paramObj.q).trim();
        if (searchInput) searchInput.value = _searchQuery;
      }
      if (paramObj.anchor) {
        var resolved = resolveAnchor(paramObj.anchor);
        if (resolved) {
          var t = ctx.t || function (_k, fb) { return fb || ""; };
          var lbl = t(resolved.titleKey, resolved.titleEn || resolved.titleZh || resolved.catalogId);
          selectCategory(resolved.cat, resolved.entryId, resolved.controlId, lbl);
        }
      }
      renderSearchBox();
    }

    function handleWindowKeydown(kbdEvt) {
      if (!alive || !kbdEvt) return;
      var kLow = String(kbdEvt.key || "").toLowerCase();
      if ((kbdEvt.ctrlKey || kbdEvt.metaKey) && kLow === "f") {
        if (searchInput) {
          kbdEvt.preventDefault();
          searchInput.focus();
          if (typeof searchInput.select === "function") searchInput.select();
        }
        return;
      }
      if (kbdEvt.key === "/" && !kbdEvt.ctrlKey && !kbdEvt.metaKey && !kbdEvt.altKey) {
        var activeTag = document.activeElement && document.activeElement.tagName
          ? document.activeElement.tagName.toLowerCase()
          : "";
        if (activeTag !== "input" && activeTag !== "textarea" && activeTag !== "select" && searchInput) {
          kbdEvt.preventDefault();
          searchInput.focus();
          if (typeof searchInput.select === "function") searchInput.select();
        }
      }
    }

    function handlePageParams(ev) {
      if (!alive || !ev || !ev.detail) return;
      if (ev.detail.pageId === "settings" && ev.detail.params) {
        applyRouteParams(ev.detail.params);
      }
    }

    if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
      window.addEventListener("keydown", handleWindowKeydown);
      window.addEventListener("page.params", handlePageParams);
    }

    renderSearchBox();
    bindPaneEvents();
    var initialParams = typeof ctx.consumePageParams === "function" ? ctx.consumePageParams("settings") : null;
    if (initialParams) applyRouteParams(initialParams);

    // Hydrate dynamic Shell 2 settings asynchronously without blocking initial render (anti-blank)
    Promise.all([
      ctx.safeJson ? ctx.safeJson("get_network_settings").catch(function () { return null; }) : null,
      ctx.safeJson ? ctx.safeJson("get_notify_settings").catch(function () { return null; }) : null,
      ctx.safeJson ? ctx.safeJson("get_pet_interaction_config").catch(function () { return null; }) : null,
      ctx.safeJson ? ctx.safeJson("get_widget_card_state").catch(function () { return null; }) : null,
      ctx.safeJson ? ctx.safeJson("get_dock_state_v2").catch(function () { return null; }) : null,
    ]).then(function (arr) {
      if (!alive) return;
      if (arr[0] && typeof arr[0] === "object" && !Array.isArray(arr[0])) extras.network = arr[0];
      if (arr[1] && typeof arr[1] === "object" && !Array.isArray(arr[1])) extras.notify = arr[1];
      if (arr[2] && typeof arr[2] === "object" && !Array.isArray(arr[2])) extras.petCfg = arr[2];
      if (arr[3] && typeof arr[3] === "object" && !Array.isArray(arr[3])) extras.widget = arr[3];
      if (arr[4] && typeof arr[4] === "object" && !Array.isArray(arr[4])) extras.dock = arr[4];
      var stage = qs("#set-cat-stage");
      if (stage) {
        stage.innerHTML = renderCategoryPane(_activeCat, ctx, extras);
        bindPaneEvents();
        if (_pendingHighlight && _pendingHighlight.cat === _activeCat) {
          highlightEntry(_pendingHighlight.entryId, _pendingHighlight.controlId, _pendingHighlight.label);
        }
      }
    }).catch(function () {});

    return function unmount() {
      alive = false;
      if (typeof window !== "undefined" && typeof window.removeEventListener === "function") {
        window.removeEventListener("keydown", handleWindowKeydown);
        window.removeEventListener("page.params", handlePageParams);
      }
    };
  }

  return {
    id: "settings",
    order: 80,
    icon: "⚙️",
    titleKey: "nav.settings",
    title: "Settings",
    CATEGORIES: CATEGORIES,
    CATALOG: CATALOG,
    resolveAnchor: resolveAnchor,
    searchSettings: searchSettings,
    formatTimeSample: formatTimeSample,
    render: renderPage,
    mount: mountPage,
  };
});
