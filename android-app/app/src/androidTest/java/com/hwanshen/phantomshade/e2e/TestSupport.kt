package com.hwanshen.phantomshade.e2e

import android.content.Context
import androidx.annotation.StringRes
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.test.platform.app.InstrumentationRegistry
import com.hwanshen.phantomshade.ui.AppStateHolder

/**
 * #65 Shared helpers for PhantomShade Android Compose UI / E2E smoke tests
 * (mirrors PhantomCheck's e2e/TestSupport.kt).
 */
object TestSupport {
    val targetContext: Context
        get() = InstrumentationRegistry.getInstrumentation().targetContext

    fun str(@StringRes resId: Int, vararg args: Any): String =
        if (args.isEmpty()) targetContext.getString(resId) else targetContext.getString(resId, *args)

    /**
     * Seeds deterministic baseline SharedPreferences before each test so onboarding
     * is skipped and previous test state never leaks.
     */
    fun seedBaselinePrefs(onboarded: Boolean = true) {
        val prefs = targetContext.getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit()
            .clear()
            .putBoolean(AppStateHolder.KEY_ONBOARDED, onboarded)
            .putBoolean(AppStateHolder.KEY_AUTO_CONNECT, false)
            .putBoolean(AppStateHolder.KEY_CLIPBOARD_SYNC, false)
            .putBoolean(AppStateHolder.KEY_AUTOSTART, false)
            .putBoolean("notifPermissionPrompted", true)
            .commit()
    }

    fun waitForText(
        compose: ComposeTestRule,
        text: String,
        timeoutMs: Long = 8_000L,
    ) {
        compose.waitUntil(timeoutMillis = timeoutMs) {
            compose.onAllNodesWithText(text, substring = true, useUnmergedTree = true)
                .fetchSemanticsNodes().isNotEmpty()
        }
    }
}
