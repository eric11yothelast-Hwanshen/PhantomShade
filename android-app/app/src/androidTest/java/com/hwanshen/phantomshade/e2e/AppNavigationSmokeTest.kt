package com.hwanshen.phantomshade.e2e

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import org.junit.After
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * #65 Smoke test verifying three-tab bottom navigation (Pet -> Link -> Settings -> Pet).
 */
@RunWith(AndroidJUnit4::class)
class AppNavigationSmokeTest {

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
    fun switchAcrossAllThreeTabs() {
        TestSupport.waitForText(compose, TestSupport.str(R.string.pet_hero_title))

        compose.onNodeWithText(TestSupport.str(R.string.nav_link), useUnmergedTree = true).performClick()
        TestSupport.waitForText(compose, TestSupport.str(R.string.link_manual_title))
        compose.onNodeWithText(TestSupport.str(R.string.link_manual_title), useUnmergedTree = true)
            .assertIsDisplayed()

        compose.onNodeWithText(TestSupport.str(R.string.nav_settings), useUnmergedTree = true).performClick()
        TestSupport.waitForText(compose, TestSupport.str(R.string.settings_appearance_category))
        compose.onNodeWithText(TestSupport.str(R.string.settings_appearance_category), useUnmergedTree = true)
            .assertIsDisplayed()

        compose.onNodeWithText(TestSupport.str(R.string.nav_pet), useUnmergedTree = true).performClick()
        TestSupport.waitForText(compose, TestSupport.str(R.string.pet_hero_title))
    }
}
