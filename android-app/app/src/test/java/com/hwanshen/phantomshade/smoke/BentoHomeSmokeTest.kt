package com.hwanshen.phantomshade.smoke

import com.hwanshen.phantomshade.ui.home.BentoSummaryFormatter
import com.hwanshen.phantomshade.ui.home.BentoSummaryFormatter.PetBadgeKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * #60 Bento dashboard smoke test (pure JVM, CI-safe).
 * Validates the summary tile state mapping without inflating Compose UI.
 */
class BentoHomeSmokeTest {

    @Test
    fun petBadgeReflectsStoppedLockedAndActiveStates() {
        assertEquals(PetBadgeKind.STOPPED, BentoSummaryFormatter.petBadgeKind(petRunning = false, petLocked = true))
        assertEquals(PetBadgeKind.LOCKED, BentoSummaryFormatter.petBadgeKind(petRunning = true, petLocked = true))
        assertEquals(PetBadgeKind.ACTIVE, BentoSummaryFormatter.petBadgeKind(petRunning = true, petLocked = false))
    }

    @Test
    fun latencyIsHiddenWhenDisconnectedOrInvalid() {
        assertNull(BentoSummaryFormatter.sanitizedLatencyMs(linkConnected = false, latencyMs = 24))
        assertNull(BentoSummaryFormatter.sanitizedLatencyMs(linkConnected = true, latencyMs = null))
        assertNull(BentoSummaryFormatter.sanitizedLatencyMs(linkConnected = true, latencyMs = -1))
        assertEquals(24, BentoSummaryFormatter.sanitizedLatencyMs(linkConnected = true, latencyMs = 24))
    }

    @Test
    fun countersNeverRenderNegativeValues() {
        assertEquals(0, BentoSummaryFormatter.nonNegativeCount(-7))
        assertEquals(0, BentoSummaryFormatter.nonNegativeCount(0))
        assertEquals(42, BentoSummaryFormatter.nonNegativeCount(42))
    }
}
