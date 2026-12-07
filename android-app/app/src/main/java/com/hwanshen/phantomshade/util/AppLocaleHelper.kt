package com.hwanshen.phantomshade.util

import android.app.Activity
import android.app.LocaleManager
import android.content.Context
import android.content.res.Configuration
import android.os.Build
import android.os.LocaleList
import java.util.Locale

/**
 * #58 Per-app language helper (mirrors PhantomCheck's AppLocaleHelper).
 *
 * - API 33+ (Android 13+): delegates to system [LocaleManager.setApplicationLocales]
 *   (paired with android:localeConfig="@xml/locales_config").
 * - API 26-32: wraps Activity/non-Activity Contexts via [Context.createConfigurationContext]
 *   and posts Activity.recreate() on change.
 */
object AppLocaleHelper {
    const val PREFS_NAME = "phantomshade"
    const val KEY_LANGUAGE_MODE = "appLanguageMode"

    const val MODE_SYSTEM = "system"
    const val MODE_EN = "en"
    const val MODE_ZH_TW = "zh-TW"

    val SUPPORTED_MODES = listOf(MODE_SYSTEM, MODE_EN, MODE_ZH_TW)

    @Volatile
    private var cachedLocalizedPair: Pair<String, Context>? = null

    fun normalizeMode(raw: String?): String = when (raw?.trim()) {
        MODE_EN, "en-US", "en-GB" -> MODE_EN
        MODE_ZH_TW, "zh-Hant", "zh-Hant-TW", "zh_TW" -> MODE_ZH_TW
        else -> MODE_SYSTEM
    }

    fun getSavedMode(context: Context): String {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return normalizeMode(prefs.getString(KEY_LANGUAGE_MODE, MODE_SYSTEM))
    }

    fun getEffectiveMode(context: Context): String {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val lm = context.getSystemService(LocaleManager::class.java)
            val locales = lm?.applicationLocales
            val mode = if (locales == null || locales.isEmpty) {
                MODE_SYSTEM
            } else {
                normalizeMode(locales.toLanguageTags().substringBefore(','))
            }
            // Keep prefs synced with system per-app language
            val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            if (prefs.getString(KEY_LANGUAGE_MODE, null) != mode) {
                prefs.edit().putString(KEY_LANGUAGE_MODE, mode).apply()
            }
            return mode
        }
        return getSavedMode(context)
    }

    fun applyLanguageMode(context: Context, rawMode: String, activity: Activity? = null) {
        val mode = normalizeMode(rawMode)
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_LANGUAGE_MODE, mode)
            .apply()
        invalidateLocalizedContextCache()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val lm = context.getSystemService(LocaleManager::class.java)
            if (lm != null) {
                lm.applicationLocales = if (mode == MODE_SYSTEM) {
                    LocaleList.getEmptyLocaleList()
                } else {
                    LocaleList.forLanguageTags(mode)
                }
            }
        } else if (activity != null) {
            activity.window?.decorView?.post {
                if (!activity.isFinishing && !activity.isDestroyed) {
                    activity.recreate()
                }
            }
        }
    }

    fun wrapContext(base: Context): Context {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) return base
        val mode = getSavedMode(base)
        if (mode == MODE_SYSTEM) return base
        val locale = Locale.forLanguageTag(mode)
        Locale.setDefault(locale)
        val config = Configuration(base.resources.configuration)
        config.setLocale(locale)
        config.setLocales(LocaleList(locale))
        return base.createConfigurationContext(config)
    }

    fun localizedContext(context: Context): Context {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) return context
        val mode = getSavedMode(context)
        if (mode == MODE_SYSTEM) return context
        val cached = cachedLocalizedPair
        if (cached != null && cached.first == mode) return cached.second
        val wrapped = wrapContext(context.applicationContext)
        cachedLocalizedPair = mode to wrapped
        return wrapped
    }

    fun invalidateLocalizedContextCache() {
        cachedLocalizedPair = null
    }
}
