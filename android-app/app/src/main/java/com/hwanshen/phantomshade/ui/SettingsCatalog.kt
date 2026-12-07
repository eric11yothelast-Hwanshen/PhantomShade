package com.hwanshen.phantomshade.ui

import androidx.annotation.StringRes
import com.hwanshen.phantomshade.R

enum class SettingsCategory(@StringRes val titleRes: Int) {
    APPEARANCE(R.string.settings_appearance_category),
    LINK(R.string.settings_link_category),
    VOICE(R.string.settings_voice_category),
    KEEP_ALIVE(R.string.settings_keepalive_category),
    UPDATES(R.string.settings_updates_title),
    ABOUT(R.string.settings_about_title),
}

data class SettingsCatalogEntry(
    val id: String,
    val category: SettingsCategory,
    val keywords: List<String>,
)

/**
 * #60 Structured Settings Catalog & pure search filter (mirrors PhantomCheck's SettingsCatalog).
 */
object SettingsCatalog {
    const val ID_THEME = "theme_mode"
    const val ID_DYNAMIC_COLOR = "dynamic_color"
    const val ID_LANGUAGE = "app_language"
    const val ID_CLIPBOARD_SYNC = "clipboard_sync"
    const val ID_AUTO_CONNECT = "auto_connect"
    const val ID_VOICE_WAKE = "voice_wake"
    const val ID_AUTOSTART = "autostart"
    const val ID_KEEP_ALIVE = "keep_alive"
    const val ID_PERMISSION_HUB = "permission_hub"
    const val ID_UPDATES = "updates"
    const val ID_ABOUT = "about"

    val entries: List<SettingsCatalogEntry> = listOf(
        SettingsCatalogEntry(
            id = ID_THEME,
            category = SettingsCategory.APPEARANCE,
            keywords = listOf("theme", "dark", "light", "system", "appearance", "主題", "深色", "淺色", "外觀"),
        ),
        SettingsCatalogEntry(
            id = ID_DYNAMIC_COLOR,
            category = SettingsCategory.APPEARANCE,
            keywords = listOf("dynamic", "color", "material", "wallpaper", "動態", "取色", "配色", "桌布"),
        ),
        SettingsCatalogEntry(
            id = ID_LANGUAGE,
            category = SettingsCategory.APPEARANCE,
            keywords = listOf("language", "locale", "english", "chinese", "語言", "中文", "英文"),
        ),
        SettingsCatalogEntry(
            id = ID_CLIPBOARD_SYNC,
            category = SettingsCategory.LINK,
            keywords = listOf("clipboard", "sync", "copy", "desktop", "link", "剪貼簿", "同步", "連線"),
        ),
        SettingsCatalogEntry(
            id = ID_AUTO_CONNECT,
            category = SettingsCategory.LINK,
            keywords = listOf("auto", "reconnect", "connect", "link", "desktop", "自動", "重連", "連線"),
        ),
        SettingsCatalogEntry(
            id = ID_VOICE_WAKE,
            category = SettingsCategory.VOICE,
            keywords = listOf("voice", "wake", "mic", "offline", "sherpa", "onnx", "語音", "喚醒", "麥克風"),
        ),
        SettingsCatalogEntry(
            id = ID_AUTOSTART,
            category = SettingsCategory.KEEP_ALIVE,
            keywords = listOf("boot", "autostart", "startup", "pet", "開機", "自啟", "桌寵"),
        ),
        SettingsCatalogEntry(
            id = ID_KEEP_ALIVE,
            category = SettingsCategory.KEEP_ALIVE,
            keywords = listOf("keep", "alive", "watchdog", "heartbeat", "background", "保活", "看門狗", "背景"),
        ),
        SettingsCatalogEntry(
            id = ID_PERMISSION_HUB,
            category = SettingsCategory.KEEP_ALIVE,
            keywords = listOf("permission", "overlay", "battery", "notification", "miui", "權限", "中心", "電池", "懸浮"),
        ),
        SettingsCatalogEntry(
            id = ID_UPDATES,
            category = SettingsCategory.UPDATES,
            keywords = listOf("update", "channel", "stable", "beta", "apk", "release", "更新", "頻道", "版本"),
        ),
        SettingsCatalogEntry(
            id = ID_ABOUT,
            category = SettingsCategory.ABOUT,
            keywords = listOf("about", "version", "github", "repo", "關於", "版本", "倉庫"),
        ),
    )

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
