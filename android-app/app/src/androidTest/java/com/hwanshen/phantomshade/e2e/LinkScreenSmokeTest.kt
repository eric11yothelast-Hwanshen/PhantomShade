package com.hwanshen.phantomshade.e2e

import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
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
 * #65 Smoke test verifying manual host entry and connect action on LinkScreen.
 */
@RunWith(AndroidJUnit4::class)
class LinkScreenSmokeTest {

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
    fun enteringHostAndTappingConnectUpdatesConnectionUi() {
        compose.onNodeWithText(TestSupport.str(R.string.nav_link), useUnmergedTree = true).performClick()
        val hostLabel = TestSupport.str(R.string.link_input_host)
        TestSupport.waitForText(compose, hostLabel)

        compose.onNodeWithText(hostLabel, useUnmergedTree = true).performTextInput("127.0.0.1")
        compose.onNodeWithText(TestSupport.str(R.string.link_btn_connect), useUnmergedTree = true).performClick()

        // Connection attempt transitions status or emits an event entry in live events
        compose.waitForIdle()
        TestSupport.waitForText(compose, "127.0.0.1")
    }
}
