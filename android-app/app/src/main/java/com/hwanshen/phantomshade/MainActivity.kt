package com.hwanshen.phantomshade

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.ui.AppRoot
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.PhantomShadeTheme
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.util.ShadeSettingsBus

class MainActivity : ComponentActivity() {

    private val requestNotificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    private var currentIntentState by mutableStateOf<Intent?>(null)

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(AppLocaleHelper.wrapContext(newBase))
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        currentIntentState = intent
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        currentIntentState = intent
        enableEdgeToEdge()
        maybeRequestNotificationPermission()

        setContent {
            val prefs = remember {
                getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
            }
            val busVersion by ShadeSettingsBus.version.collectAsState()

            var themeMode by remember {
                mutableStateOf(
                    ThemeMode.fromPref(
                        raw = prefs.getString(ThemeMode.KEY_THEME_MODE, null),
                        legacyDarkTheme = prefs.getBoolean(AppStateHolder.KEY_DARK_THEME, true),
                    ),
                )
            }
            var dynamicColor by remember {
                mutableStateOf(prefs.getBoolean(ThemeMode.KEY_DYNAMIC_COLOR, false))
            }
            var accentPreset by remember(busVersion) {
                mutableStateOf(AccentPreset.fromId(ShadePrefs.getAccentPresetId(this)))
            }
            var highContrast by remember(busVersion) {
                mutableStateOf(ShadePrefs.isHighContrast(this))
            }

            val effectiveDark = when (themeMode) {
                ThemeMode.SYSTEM -> isSystemInDarkTheme()
                ThemeMode.LIGHT -> false
                ThemeMode.DARK -> true
            }

            PhantomShadeTheme(
                darkTheme = effectiveDark,
                dynamicColor = dynamicColor,
                accentPreset = accentPreset,
                highContrast = highContrast,
            ) {
                AppRoot(
                    darkTheme = effectiveDark,
                    onToggleTheme = {
                        val next = if (effectiveDark) ThemeMode.LIGHT else ThemeMode.DARK
                        themeMode = next
                        prefs.edit()
                            .putString(ThemeMode.KEY_THEME_MODE, next.prefValue)
                            .putBoolean(AppStateHolder.KEY_DARK_THEME, next == ThemeMode.DARK)
                            .apply()
                    },
                    themeMode = themeMode,
                    onSelectThemeMode = { next ->
                        themeMode = next
                        prefs.edit()
                            .putString(ThemeMode.KEY_THEME_MODE, next.prefValue)
                            .putBoolean(AppStateHolder.KEY_DARK_THEME, next != ThemeMode.LIGHT)
                            .apply()
                    },
                    dynamicColor = dynamicColor,
                    onToggleDynamicColor = { enabled ->
                        dynamicColor = enabled
                        prefs.edit().putBoolean(ThemeMode.KEY_DYNAMIC_COLOR, enabled).apply()
                    },
                    accentPreset = accentPreset,
                    onSelectAccentPreset = { preset ->
                        accentPreset = preset
                        ShadePrefs.setAccentPresetId(this@MainActivity, preset.id)
                    },
                    highContrast = highContrast,
                    onToggleHighContrast = { enabled ->
                        highContrast = enabled
                        ShadePrefs.setHighContrast(this@MainActivity, enabled)
                    },
                    launchIntent = currentIntentState,
                )
            }
        }
    }

    /**
     * #88 POST_NOTIFICATIONS rationale branching:
     * - First launch (never prompted): request runtime permission directly.
     * - Denied once (shouldShowRequestPermissionRationale == true): request once more.
     * - Permanently denied (prompted before && rationale == false): stop nagging automatically;
     *   SystemHealthBanner and PermissionHub guide the user to system settings instead.
     */
    private fun maybeRequestNotificationPermission() {
        if (Build.VERSION.SDK_INT < 33) return
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
            == PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val prefs = getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
        val promptedBefore = prefs.getBoolean(KEY_NOTIF_PROMPTED, false)
        val shouldShowRationale = ActivityCompat.shouldShowRequestPermissionRationale(
            this,
            Manifest.permission.POST_NOTIFICATIONS,
        )
        if (!promptedBefore || shouldShowRationale) {
            prefs.edit().putBoolean(KEY_NOTIF_PROMPTED, true).apply()
            requestNotificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    companion object {
        private const val KEY_NOTIF_PROMPTED = "notifPermissionPrompted"
    }
}
