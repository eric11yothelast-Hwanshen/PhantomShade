package com.hwanshen.phantomshade.e2e

import android.content.Context
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.AppStateHolder
import org.junit.After
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * #65 Smoke test verifying a toggled setting persists across Activity recreation.
 */
@RunWith(AndroidJUnit4::class)
class SettingsPersistenceSmokeTest {

    @get:Rule
    val compose = createEmptyComposeRule()

    private var scenario: ActivityScenario<MainActivity>? = null

    @Before
    fun setUp() {
        TestSupport.seedBaselinePrefs()
        scenario = ActivityScenario.launch(MainActivity::class.java)
    }

    @After
    fun tearDown() {
        scenario?.close()
        TestSupport.seedBaselinePrefs()
    }

    @Test
    fun clipboardSyncTogglePersistsAcrossRecreate() {
        compose.onNodeWithText(TestSupport.str(R.string.nav_settings), useUnmergedTree = true).performClick()
        val clipboardTitle = TestSupport.str(R.string.settings_clipboard_title)
        TestSupport.waitForText(compose, clipboardTitle)

        compose.onNodeWithText(clipboardTitle, useUnmergedTree = true)
            .performScrollTo()
            .performClick()

        compose.waitForIdle()
        scenario?.recreate()

        val prefs = TestSupport.targetContext
            .getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
        assertTrue(prefs.getBoolean(AppStateHolder.KEY_CLIPBOARD_SYNC, false))
    }
}
