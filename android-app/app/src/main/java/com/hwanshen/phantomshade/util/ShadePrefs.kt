package com.hwanshen.phantomshade.util

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Pure-JVM string list/history normalization helpers for [ShadePrefs] (unit-testable).
 */
object ShadePrefLogic {
    fun prependUniqueCapped(existing: List<String>, item: String, maxItems: Int): List<String> {
        val clean = item.trim()
        if (clean.isEmpty() || maxItems <= 0) return existing.take(maxItems.coerceAtLeast(0))
        return (listOf(clean) + existing.filterNot { it == clean }).take(maxItems)
    }

    fun removeFromList(existing: List<String>, item: String): List<String> =
        existing.filterNot { it == item }

    fun encodeList(items: List<String>): String = items.joinToString("\n")

    fun decodeList(raw: String?, maxItems: Int): List<String> {
        if (raw.isNullOrBlank()) return emptyList()
        return raw.split('\n')
            .map { it.trim() }
            .filter { it.isNotEmpty() }
            .distinct()
            .take(maxItems)
    }
}

/**
 * Process-wide reactive counter emitted whenever settings managed by [ShadePrefs] change.
 */
object ShadeSettingsBus {
    private val _version = MutableStateFlow(0L)
    val version: StateFlow<Long> = _version.asStateFlow()

    fun notifyChanged() {
        _version.value = _version.value + 1L
    }
}

/**
 * Centralized settings preferences store for PhantomShade v0.8.0 (Shell 5).
 * Reads/writes on the canonical `"phantomshade"` SharedPreferences file without telemetry.
 */
object ShadePrefs {
    const val PREFS_NAME = "phantomshade"

    const val KEY_SETTINGS_ADVANCED_EXPANDED = "settingsAdvancedExpanded"
    const val KEY_HIGH_CONTRAST = "highContrast"
    const val KEY_ACCENT_PRESET = "accentPreset"
    const val KEY_HAS_CUSTOM_BG = "hasCustomBackground"
    const val KEY_BG_BLUR_DP = "bgBlurDp"
    const val KEY_BG_SCRIM_ALPHA = "bgScrimAlpha"
    const val KEY_MOTION_MODE = "motionMode"
    const val KEY_DB_RETENTION_DAYS = "dbRetentionDays"
    const val KEY_SHIZUKU_WATCHDOG = "shizukuWatchdogEnabled"
    const val KEY_APPROVAL_LOCK_SCREEN = "approvalLockScreenEnabled"
    const val KEY_RECENT_SEARCHES = "globalRecentSearches"
    const val KEY_RECENT_SETTINGS = "recentSettingIds"
    const val KEY_DND_ENABLED = "dndEnabled"
    const val KEY_LAST_NOTES_REVISION = "notesSyncRevision"
    const val KEY_LAST_TODO_REVISION = "todosSyncRevision"
    const val KEY_CONNECTION_FEEDBACK = "connectionFeedback" // #22

    const val MOTION_BALANCED = "balanced"
    const val MOTION_POWER_SAVER = "power_saver"

    const val DEFAULT_RETENTION_DAYS = 90L
    const val MAX_RECENT_SEARCHES = 8
    const val MAX_RECENT_SETTINGS = 5

    fun prefs(context: Context): SharedPreferences =
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun isSettingsAdvancedExpanded(context: Context): Boolean =
        prefs(context).getBoolean(KEY_SETTINGS_ADVANCED_EXPANDED, false)

    fun setSettingsAdvancedExpanded(context: Context, expanded: Boolean) {
        prefs(context).edit().putBoolean(KEY_SETTINGS_ADVANCED_EXPANDED, expanded).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun isHighContrast(context: Context): Boolean =
        prefs(context).getBoolean(KEY_HIGH_CONTRAST, false)

    /** #22: connect/disconnect vibration + toast feedback (default on). */
    fun isConnectionFeedbackEnabled(context: Context): Boolean =
        prefs(context).getBoolean(KEY_CONNECTION_FEEDBACK, true)

    fun setConnectionFeedbackEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_CONNECTION_FEEDBACK, enabled).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun setHighContrast(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_HIGH_CONTRAST, enabled).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getAccentPresetId(context: Context): String =
        prefs(context).getString(KEY_ACCENT_PRESET, "purple") ?: "purple"

    fun setAccentPresetId(context: Context, presetId: String) {
        prefs(context).edit().putString(KEY_ACCENT_PRESET, presetId).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun hasCustomBackground(context: Context): Boolean =
        prefs(context).getBoolean(KEY_HAS_CUSTOM_BG, false)

    fun setHasCustomBackground(context: Context, has: Boolean) {
        prefs(context).edit().putBoolean(KEY_HAS_CUSTOM_BG, has).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getBgBlurDp(context: Context): Float =
        prefs(context).getFloat(KEY_BG_BLUR_DP, 8f).coerceIn(0f, 24f)

    fun setBgBlurDp(context: Context, blurDp: Float) {
        prefs(context).edit().putFloat(KEY_BG_BLUR_DP, blurDp.coerceIn(0f, 24f)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getBgScrimAlpha(context: Context): Float =
        prefs(context).getFloat(KEY_BG_SCRIM_ALPHA, 0.52f).coerceIn(0.15f, 0.88f)

    fun setBgScrimAlpha(context: Context, alpha: Float) {
        prefs(context).edit().putFloat(KEY_BG_SCRIM_ALPHA, alpha.coerceIn(0.15f, 0.88f)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getMotionMode(context: Context): String =
        prefs(context).getString(KEY_MOTION_MODE, MOTION_BALANCED) ?: MOTION_BALANCED

    fun setMotionMode(context: Context, mode: String) {
        val clean = if (mode == MOTION_POWER_SAVER) MOTION_POWER_SAVER else MOTION_BALANCED
        prefs(context).edit().putString(KEY_MOTION_MODE, clean).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getDbRetentionDays(context: Context): Long =
        prefs(context).getLong(KEY_DB_RETENTION_DAYS, DEFAULT_RETENTION_DAYS).coerceIn(7L, 365L)

    fun setDbRetentionDays(context: Context, days: Long) {
        prefs(context).edit().putLong(KEY_DB_RETENTION_DAYS, days.coerceIn(7L, 365L)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun isShizukuWatchdogEnabled(context: Context): Boolean =
        prefs(context).getBoolean(KEY_SHIZUKU_WATCHDOG, false)

    fun setShizukuWatchdogEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_SHIZUKU_WATCHDOG, enabled).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun isApprovalLockScreenEnabled(context: Context): Boolean =
        prefs(context).getBoolean(KEY_APPROVAL_LOCK_SCREEN, true)

    fun setApprovalLockScreenEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_APPROVAL_LOCK_SCREEN, enabled).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun isDndEnabled(context: Context): Boolean =
        prefs(context).getBoolean(KEY_DND_ENABLED, false)

    fun setDndEnabled(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_DND_ENABLED, enabled).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getNotesRevision(context: Context): Long =
        prefs(context).getLong(KEY_LAST_NOTES_REVISION, 0L)

    fun setNotesRevision(context: Context, rev: Long) {
        prefs(context).edit().putLong(KEY_LAST_NOTES_REVISION, rev).apply()
    }

    fun getTodoRevision(context: Context): Long =
        prefs(context).getLong(KEY_LAST_TODO_REVISION, 0L)

    fun setTodoRevision(context: Context, rev: Long) {
        prefs(context).edit().putLong(KEY_LAST_TODO_REVISION, rev).apply()
    }

    fun getRecentSearches(context: Context): List<String> =
        ShadePrefLogic.decodeList(prefs(context).getString(KEY_RECENT_SEARCHES, null), MAX_RECENT_SEARCHES)

    fun recordRecentSearch(context: Context, query: String) {
        val next = ShadePrefLogic.prependUniqueCapped(getRecentSearches(context), query, MAX_RECENT_SEARCHES)
        prefs(context).edit().putString(KEY_RECENT_SEARCHES, ShadePrefLogic.encodeList(next)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun removeRecentSearch(context: Context, query: String) {
        val next = ShadePrefLogic.removeFromList(getRecentSearches(context), query)
        prefs(context).edit().putString(KEY_RECENT_SEARCHES, ShadePrefLogic.encodeList(next)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun clearRecentSearches(context: Context) {
        prefs(context).edit().remove(KEY_RECENT_SEARCHES).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun getRecentSettingIds(context: Context): List<String> =
        ShadePrefLogic.decodeList(prefs(context).getString(KEY_RECENT_SETTINGS, null), MAX_RECENT_SETTINGS)

    fun recordRecentSetting(context: Context, settingId: String) {
        val next = ShadePrefLogic.prependUniqueCapped(getRecentSettingIds(context), settingId, MAX_RECENT_SETTINGS)
        prefs(context).edit().putString(KEY_RECENT_SETTINGS, ShadePrefLogic.encodeList(next)).apply()
        ShadeSettingsBus.notifyChanged()
    }

    fun clearRecentSettings(context: Context) {
        prefs(context).edit().remove(KEY_RECENT_SETTINGS).apply()
        ShadeSettingsBus.notifyChanged()
    }
}
