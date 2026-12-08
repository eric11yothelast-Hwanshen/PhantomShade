package com.hwanshen.phantomshade.ui

/**
 * #59 Settings category registry dividing the 8 categories into
 * Core (always shown) and Advanced (collapsed by default via [ShadePrefs]).
 * Mirrors PhantomCheck SettingsCategoryRegistry consistency contracts.
 */
object SettingsCategoryRegistry {

    val PRIMARY_CATEGORIES: List<SettingsCategory> = listOf(
        SettingsCategory.QUICK,
        SettingsCategory.PET_APPEARANCE,
        SettingsCategory.VOICE_MODELS,
        SettingsCategory.LINK,
    )

    val ADVANCED_CATEGORIES: List<SettingsCategory> = listOf(
        SettingsCategory.KEEP_ALIVE,
        SettingsCategory.NOTIF_DND,
        SettingsCategory.DATA_BACKUP,
        SettingsCategory.ABOUT_UPDATES,
    )

    val ADVANCED_CATEGORY_SET: Set<SettingsCategory> = ADVANCED_CATEGORIES.toSet()

    val FOLDED_BY_DEFAULT_IDS: Set<String> by lazy {
        SettingsCatalog.entries
            .filter { it.category in ADVANCED_CATEGORY_SET }
            .mapTo(LinkedHashSet()) { it.id }
    }

    fun isFoldedByDefault(entryId: String): Boolean = entryId in FOLDED_BY_DEFAULT_IDS

    fun isAdvancedCategory(category: SettingsCategory): Boolean = category in ADVANCED_CATEGORY_SET

    fun entriesFor(
        category: SettingsCategory,
        shizukuInstalled: Boolean = true,
    ): List<SettingsCatalogEntry> =
        SettingsCatalog.entries.filter {
            it.category == category && (shizukuInstalled || it.id != SettingsCatalog.ID_SHIZUKU)
        }

    fun verifyCatalogConsistency(): Boolean {
        val uniqueIds = HashSet<String>()
        for (entry in SettingsCatalog.entries) {
            if (!uniqueIds.add(entry.id)) return false
        }
        val combined = PRIMARY_CATEGORIES + ADVANCED_CATEGORIES
        if (combined.size != SettingsCategory.entries.size) return false
        if (combined.toSet() != SettingsCategory.entries.toSet()) return false
        return SettingsCategory.entries.all { cat ->
            SettingsCatalog.entries.any { it.category == cat }
        }
    }
}
