package com.hwanshen.phantomshade.ui

import androidx.annotation.StringRes
import com.hwanshen.phantomshade.R

/**
 * #59 8 structured Settings Categories (ported from PhantomCheck SettingsCategoryRegistry pattern):
 * 4 core categories always visible + 4 advanced categories collapsed by default.
 */
enum class SettingsCategory(
    @StringRes val titleRes: Int,
    @StringRes val subtitleRes: Int,
) {
    QUICK(R.string.settings_cat_quick_title, R.string.settings_cat_quick_sub),
    PET_APPEARANCE(R.string.settings_cat_pet_title, R.string.settings_cat_pet_sub),
    VOICE_MODELS(R.string.settings_cat_voice_title, R.string.settings_cat_voice_sub),
    LINK(R.string.settings_cat_link_title, R.string.settings_cat_link_sub),
    KEEP_ALIVE(R.string.settings_cat_keepalive_title, R.string.settings_cat_keepalive_sub),
    NOTIF_DND(R.string.settings_cat_notif_title, R.string.settings_cat_notif_sub),
    DATA_BACKUP(R.string.settings_cat_data_title, R.string.settings_cat_data_sub),
    ABOUT_UPDATES(R.string.settings_cat_about_title, R.string.settings_cat_about_sub),
}

data class SettingsCatalogEntry(
    val id: String,
    val category: SettingsCategory,
    @StringRes val titleRes: Int,
    @StringRes val subtitleRes: Int,
    val keywords: List<String>,
)

/**
 * #59 / #60 Structured Settings Catalog & pure search filter across all 8 categories.
 */
object SettingsCatalog {
    // Core category item IDs (legacy IDs preserved for backward compatibility with tests)
    const val ID_QUICK_PET = "quick_pet"
    const val ID_CLIPBOARD_SYNC = "clipboard_sync"
    const val ID_AUTO_CONNECT = "auto_connect"
    const val ID_PAIRING_CELEBRATION = "pairing_celebration"

    const val ID_THEME = "theme_mode"
    const val ID_DYNAMIC_COLOR = "dynamic_color"
    const val ID_ACCENT = "accent_palette"
    const val ID_HIGH_CONTRAST = "high_contrast"
    const val ID_MOTION_MODE = "motion_mode"
    const val ID_CUSTOM_BG = "custom_background"
    const val ID_LANGUAGE = "app_language"
    const val ID_PET_LOCK = "pet_lock_position"
    const val ID_FULLSCREEN_HIDE = "pet_fullscreen_hide"

    const val ID_VOICE_WAKE = "voice_wake"
    const val ID_BYOK = "byok_phone_ai"

    // Advanced category item IDs (collapsed by default on Settings Home)
    const val ID_AUTOSTART = "autostart"
    const val ID_KEEP_ALIVE = "keep_alive"
    const val ID_PERMISSION_HUB = "permission_hub"
    const val ID_SHIZUKU = "shizuku_keep_alive"

    const val ID_TTS_DND = "tts_dnd"
    const val ID_APPROVAL_LOCKSCREEN = "approval_lockscreen"

    const val ID_DB_MAINTENANCE = "db_maintenance"
    const val ID_DB_BACKUP = "db_backup"

    const val ID_UPDATES = "updates"
    const val ID_REPLAY_ONBOARDING = "replay_onboarding"
    const val ID_ABOUT = "about"

    val entries: List<SettingsCatalogEntry> = listOf(
        SettingsCatalogEntry(
            id = ID_QUICK_PET,
            category = SettingsCategory.QUICK,
            titleRes = R.string.bento_pet_title,
            subtitleRes = R.string.settings_cat_quick_sub,
            keywords = listOf("quick", "pet", "floating", "toggle", "快速", "桌寵", "懸浮"),
        ),
        SettingsCatalogEntry(
            id = ID_CLIPBOARD_SYNC,
            category = SettingsCategory.LINK,
            titleRes = R.string.settings_clipboard_title,
            subtitleRes = R.string.settings_clipboard_subtitle,
            keywords = listOf("clipboard", "sync", "copy", "desktop", "link", "剪貼簿", "同步", "連線"),
        ),
        SettingsCatalogEntry(
            id = ID_AUTO_CONNECT,
            category = SettingsCategory.LINK,
            titleRes = R.string.settings_autoconnect_title,
            subtitleRes = R.string.settings_autoconnect_subtitle,
            keywords = listOf("auto", "reconnect", "connect", "link", "desktop", "自動", "重連", "連線"),
        ),
        SettingsCatalogEntry(
            id = ID_PAIRING_CELEBRATION,
            category = SettingsCategory.LINK,
            titleRes = R.string.settings_pairing_celebration_title,
            subtitleRes = R.string.settings_pairing_celebration_subtitle,
            keywords = listOf("pairing", "qr", "celebration", "confetti", "animation", "配對", "慶祝", "動效", "動畫"),
        ),
        SettingsCatalogEntry(
            id = ID_THEME,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_theme_title,
            subtitleRes = R.string.settings_theme_subtitle,
            keywords = listOf("theme", "dark", "light", "system", "appearance", "主題", "深色", "淺色", "外觀"),
        ),
        SettingsCatalogEntry(
            id = ID_DYNAMIC_COLOR,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_dynamic_color_title,
            subtitleRes = R.string.settings_dynamic_color_subtitle,
            keywords = listOf("dynamic", "color", "material", "wallpaper", "動態", "取色", "配色", "桌布"),
        ),
        SettingsCatalogEntry(
            id = ID_ACCENT,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_accent_title,
            subtitleRes = R.string.settings_accent_subtitle,
            keywords = listOf("accent", "palette", "purple", "blue", "pink", "強調色", "調色盤", "色票"),
        ),
        SettingsCatalogEntry(
            id = ID_HIGH_CONTRAST,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_high_contrast_title,
            subtitleRes = R.string.settings_high_contrast_subtitle,
            keywords = listOf("contrast", "wcag", "aaa", "accessibility", "高對比", "無障礙"),
        ),
        SettingsCatalogEntry(
            id = ID_MOTION_MODE,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_motion_mode_title,
            subtitleRes = R.string.settings_motion_balanced,
            keywords = listOf("motion", "animation", "spring", "power", "動畫", "彈簧", "省電"),
        ),
        SettingsCatalogEntry(
            id = ID_CUSTOM_BG,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_custom_bg_title,
            subtitleRes = R.string.settings_custom_bg_subtitle,
            keywords = listOf("background", "wallpaper", "blur", "scrim", "背景", "圖片", "模糊", "遮罩"),
        ),
        SettingsCatalogEntry(
            id = ID_LANGUAGE,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.settings_language_title,
            subtitleRes = R.string.settings_language_subtitle,
            keywords = listOf("language", "locale", "english", "chinese", "語言", "中文", "英文"),
        ),
        SettingsCatalogEntry(
            id = ID_PET_LOCK,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.pet_lock_position_title,
            subtitleRes = R.string.pet_lock_position_subtitle,
            keywords = listOf("lock", "position", "drag", "pet", "鎖定", "位置", "誤觸"),
        ),
        SettingsCatalogEntry(
            id = ID_FULLSCREEN_HIDE,
            category = SettingsCategory.PET_APPEARANCE,
            titleRes = R.string.pet_fullscreen_hide_title,
            subtitleRes = R.string.pet_fullscreen_hide_subtitle,
            keywords = listOf("fullscreen", "video", "game", "hide", "全螢幕", "自動隱藏"),
        ),
        SettingsCatalogEntry(
            id = ID_VOICE_WAKE,
            category = SettingsCategory.VOICE_MODELS,
            titleRes = R.string.settings_voice_ready_title,
            subtitleRes = R.string.settings_voice_ready_subtitle,
            keywords = listOf("voice", "wake", "mic", "offline", "sherpa", "onnx", "語音", "喚醒", "麥克風"),
        ),
        SettingsCatalogEntry(
            id = ID_BYOK,
            category = SettingsCategory.VOICE_MODELS,
            titleRes = R.string.byok_section_title,
            subtitleRes = R.string.byok_chat_empty_guide,
            keywords = listOf("byok", "ai", "openai", "api", "key", "keystore", "chat", "金鑰", "對話"),
        ),
        SettingsCatalogEntry(
            id = ID_AUTOSTART,
            category = SettingsCategory.KEEP_ALIVE,
            titleRes = R.string.settings_autostart_title,
            subtitleRes = R.string.settings_autostart_subtitle,
            keywords = listOf("boot", "autostart", "startup", "pet", "開機", "自啟", "桌寵"),
        ),
        SettingsCatalogEntry(
            id = ID_KEEP_ALIVE,
            category = SettingsCategory.KEEP_ALIVE,
            titleRes = R.string.settings_keepalive_title,
            subtitleRes = R.string.settings_keepalive_subtitle,
            keywords = listOf("keep", "alive", "watchdog", "heartbeat", "background", "保活", "看門狗", "背景"),
        ),
        SettingsCatalogEntry(
            id = ID_PERMISSION_HUB,
            category = SettingsCategory.KEEP_ALIVE,
            titleRes = R.string.settings_perm_hub_title,
            subtitleRes = R.string.settings_perm_hub_subtitle,
            keywords = listOf("permission", "overlay", "battery", "notification", "miui", "權限", "中心", "電池", "懸浮"),
        ),
        SettingsCatalogEntry(
            id = ID_SHIZUKU,
            category = SettingsCategory.KEEP_ALIVE,
            titleRes = R.string.shizuku_section_title,
            subtitleRes = R.string.shizuku_watchdog_subtitle,
            keywords = listOf("shizuku", "adb", "binder", "watchdog", "boost", "進階保活", "休眠"),
        ),
        SettingsCatalogEntry(
            id = ID_TTS_DND,
            category = SettingsCategory.NOTIF_DND,
            titleRes = R.string.s3_tts_dnd_title,
            subtitleRes = R.string.s3_tts_dnd_subtitle,
            keywords = listOf("dnd", "tts", "voice", "quiet", "notification", "勿擾", "朗讀", "靜音"),
        ),
        SettingsCatalogEntry(
            id = ID_APPROVAL_LOCKSCREEN,
            category = SettingsCategory.NOTIF_DND,
            titleRes = R.string.approval_lockscreen_title,
            subtitleRes = R.string.approval_lockscreen_subtitle,
            keywords = listOf("approval", "lockscreen", "notification", "fullscreen", "審批", "鎖屏", "通知"),
        ),
        SettingsCatalogEntry(
            id = ID_DB_MAINTENANCE,
            category = SettingsCategory.DATA_BACKUP,
            titleRes = R.string.db_retention_title,
            subtitleRes = R.string.db_prune_now_subtitle,
            keywords = listOf("database", "retention", "prune", "clean", "sqlite", "資料庫", "清理", "保留"),
        ),
        SettingsCatalogEntry(
            id = ID_DB_BACKUP,
            category = SettingsCategory.DATA_BACKUP,
            titleRes = R.string.db_export_title,
            subtitleRes = R.string.db_export_subtitle,
            keywords = listOf("backup", "export", "restore", "db", "saf", "備份", "匯出", "還原"),
        ),
        SettingsCatalogEntry(
            id = ID_UPDATES,
            category = SettingsCategory.ABOUT_UPDATES,
            titleRes = R.string.settings_updates_title,
            subtitleRes = R.string.settings_channel_subtitle,
            keywords = listOf("update", "channel", "stable", "beta", "apk", "sha256", "release", "更新", "頻道", "版本"),
        ),
        SettingsCatalogEntry(
            id = ID_REPLAY_ONBOARDING,
            category = SettingsCategory.ABOUT_UPDATES,
            titleRes = R.string.onboarding_replay_title,
            subtitleRes = R.string.onboarding_replay_subtitle,
            keywords = listOf("onboarding", "tour", "guide", "welcome", "導覽", "引導", "重播"),
        ),
        SettingsCatalogEntry(
            id = ID_ABOUT,
            category = SettingsCategory.ABOUT_UPDATES,
            titleRes = R.string.settings_about_title,
            subtitleRes = R.string.settings_about_tagline,
            keywords = listOf("about", "version", "github", "repo", "關於", "版本", "倉庫"),
        ),
    )

    fun entryById(id: String): SettingsCatalogEntry? = entries.firstOrNull { it.id == id }

    /**
     * Pure filter function (unit-testable): returns matching entry IDs for a query.
     * Blank queries return all IDs.
     */
    fun filterMatchingIds(query: String, extraLabels: Map<String, String> = emptyMap()): Set<String> {
        val tokens = query.trim().lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (tokens.isEmpty()) return entries.mapTo(LinkedHashSet()) { it.id }

        return entries.filter { entry ->
            val haystack = buildString {
                append(entry.id)
                append(' ')
                append(entry.category.name.lowercase())
                append(' ')
                entry.keywords.forEach {
                    append(it.lowercase())
                    append(' ')
                }
                extraLabels[entry.id]?.let {
                    append(it.lowercase())
                }
            }
            tokens.all { token -> haystack.contains(token) }
        }.mapTo(LinkedHashSet()) { it.id }
    }
}
