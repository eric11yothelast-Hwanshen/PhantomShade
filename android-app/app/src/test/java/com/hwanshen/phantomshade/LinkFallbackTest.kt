package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.FallbackConnector
import com.hwanshen.phantomshade.link.HostCandidate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #08 Historical host candidate ordering and 2s timeout sequential probing tests.
 */
class LinkFallbackTest {

    @Test
    fun ordersMostRecentSuccessFirstAndDeduplicates() {
        val paired = listOf(
            HostCandidate(host = "192.168.1.10", port = 47826, name = "Old-PC", lastSuccessMs = 1000L),
            HostCandidate(host = "192.168.1.20", port = 47826, name = "Main-PC", lastSuccessMs = 9000L),
            HostCandidate(host = "192.168.1.15", port = 47826, name = "Lab-PC", lastSuccessMs = 5000L),
        )
        val ordered = FallbackConnector.orderCandidates(paired, savedHost = "192.168.1.10", savedPort = 47826)
        assertEquals(listOf("192.168.1.20", "192.168.1.15", "192.168.1.10"), ordered.map { it.host })

        val withNewSaved = FallbackConnector.orderCandidates(paired, savedHost = "192.168.1.99", savedPort = 47826)
        assertEquals("192.168.1.99", withNewSaved.last().host)
    }

    @Test
    fun probesSequentiallyWith2sTimeoutAndStopsOnFirstSuccess() {
        val candidates = listOf(
            HostCandidate(host = "192.168.1.1", port = 47826, lastSuccessMs = 3000L),
            HostCandidate(host = "192.168.1.2", port = 47826, lastSuccessMs = 2000L),
            HostCandidate(host = "192.168.1.3", port = 47826, lastSuccessMs = 1000L),
        )
        val seenTimeouts = mutableListOf<Long>()
        val res = FallbackConnector.probeSequentially(candidates) { cand, timeoutMs ->
            seenTimeouts.add(timeoutMs)
            cand.host == "192.168.1.2"
        }
        assertFalse(res.allFailed)
        assertEquals("192.168.1.2", res.succeeded?.host)
        assertEquals(listOf("192.168.1.1", "192.168.1.2"), res.tried.map { it.host })
        assertTrue(seenTimeouts.all { it == 2000L })
    }

    @Test
    fun reportsAllFailedWhenEveryCandidateFails() {
        val candidates = listOf(
            HostCandidate(host = "192.168.1.1", port = 47826),
            HostCandidate(host = "192.168.1.2", port = 47826),
        )
        val res = FallbackConnector.probeSequentially(candidates) { _, _ -> false }
        assertTrue(res.allFailed)
        assertNull(res.succeeded)
        assertEquals(2, res.tried.size)
    }
}
