package com.hwanshen.phantomshade.e2e

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.PermissionHubActivity
import org.junit.After
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * #65 Smoke test verifying #51 PermissionHubActivity renders all permission rows.
 */
@RunWith(AndroidJUnit4::class)
class PermissionHubSmokeTest {

    @get:Rule
    val compose = createEmptyComposeRule()

    private var scenario: ActivityScenario<PermissionHubActivity>? = null

    @Before
    fun setUp() {
        TestSupport.seedBaselinePrefs()
        scenario = ActivityScenario.launch(PermissionHubActivity::class.java)
    }

    @After
    fun tearDown() {
        scenario?.close()
    }

    @Test
    fun permissionHubDisplaysCoreRows() {
        TestSupport.waitForText(compose, TestSupport.str(R.string.perm_hub_overlay_title))
        compose.onNodeWithText(TestSupport.str(R.string.perm_hub_overlay_title), useUnmergedTree = true)
            .assertIsDisplayed()
        compose.onNodeWithText(TestSupport.str(R.string.perm_hub_mic_title), useUnmergedTree = true)
            .assertIsDisplayed()
        compose.onNodeWithText(TestSupport.str(R.string.perm_hub_notif_title), useUnmergedTree = true)
            .assertIsDisplayed()
        compose.onNodeWithText(TestSupport.str(R.string.perm_hub_battery_title), useUnmergedTree = true)
            .assertIsDisplayed()
    }
}
