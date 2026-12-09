package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.DisconnectReason
import com.hwanshen.phantomshade.link.FingerprintMismatchException
import com.hwanshen.phantomshade.link.ReconnectPolicy
import com.hwanshen.phantomshade.link.UrlValidationResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

/**
 * #64 / #91 / #11 Exponential backoff, URL format guard, and disconnect reason classification tests.
 */
class LinkReconnectTest {

    @Test
    fun exponentialBackoffSequenceAndCap() {
        val expected = listOf(1000L, 2000L, 4000L, 8000L, 16000L, 30000L, 30000L)
        val actual = (0..6).map { ReconnectPolicy.nextBackoffMs(it) }
        assertEquals(expected, actual)
    }

    @Test
    fun formatErrorDoesNotEnterBackoff() {
        val badUrl = ReconnectPolicy.validateWebSocketUrl("http://192.168.1.1:47826")
        assertTrue(badUrl is UrlValidationResult.Invalid)
        val badPort = ReconnectPolicy.validateWebSocketUrl("ws://192.168.1.1:99999")
        assertTrue(badPort is UrlValidationResult.Invalid)
        val empty = ReconnectPolicy.validateWebSocketUrl("")
        assertTrue(empty is UrlValidationResult.Invalid)

        assertFalse(ReconnectPolicy.shouldReconnect(DisconnectReason.INVALID_URL))
        assertFalse(ReconnectPolicy.shouldReconnect(DisconnectReason.AUTH_REJECTED))
        assertFalse(ReconnectPolicy.shouldReconnect(DisconnectReason.FINGERPRINT_MISMATCH))
        assertTrue(ReconnectPolicy.shouldReconnect(DisconnectReason.NETWORK_ERROR))
        assertTrue(ReconnectPolicy.shouldReconnect(DisconnectReason.SERVER_CLOSED))
    }

    @Test
    fun validWebSocketUrlsParsed() {
        val res = ReconnectPolicy.validateWebSocketUrl("wss://192.168.1.10:47826")
        assertTrue(res is UrlValidationResult.Valid)
        val v = res as UrlValidationResult.Valid
        assertEquals("wss", v.scheme)
        assertEquals("192.168.1.10", v.host)
        assertEquals(47826, v.port)
    }

    @Test
    fun disconnectReasonAndRttTiers() {
        assertEquals(DisconnectReason.AUTH_REJECTED, ReconnectPolicy.classifyCloseCode(4001))
        assertEquals(DisconnectReason.AUTH_REJECTED, ReconnectPolicy.classifyCloseCode(4003))
        assertEquals(DisconnectReason.SERVER_CLOSED, ReconnectPolicy.classifyCloseCode(1000))

        assertEquals(
            DisconnectReason.FINGERPRINT_MISMATCH,
            ReconnectPolicy.classifyFailure(FingerprintMismatchException("aa", "bb")),
        )
        assertEquals(
            DisconnectReason.NETWORK_ERROR,
            ReconnectPolicy.classifyFailure(IOException("Connection reset")),
        )

        assertEquals("green", ReconnectPolicy.rttTier(25L))
        assertEquals("yellow", ReconnectPolicy.rttTier(90L))
        assertEquals("red", ReconnectPolicy.rttTier(220L))
        assertEquals("unknown", ReconnectPolicy.rttTier(-1L))
    }

    // #22: specific failure reasons so the Link page can explain *why* it keeps retrying
    @Test
    fun specificFailureReasonsForConnectionUx() {
        assertEquals(
            DisconnectReason.SERVER_UNREACHABLE,
            ReconnectPolicy.classifyFailure(java.net.SocketTimeoutException("connect timed out")),
        )
        assertEquals(
            DisconnectReason.SERVER_UNREACHABLE,
            ReconnectPolicy.classifyFailure(java.net.ConnectException("Connection refused")),
        )
        assertEquals(
            DisconnectReason.TLS_ERROR,
            ReconnectPolicy.classifyFailure(javax.net.ssl.SSLHandshakeException("handshake failed")),
        )
        // transient reasons still auto-reconnect after the fix
        assertTrue(ReconnectPolicy.shouldReconnect(DisconnectReason.SERVER_UNREACHABLE))
        assertTrue(ReconnectPolicy.shouldReconnect(DisconnectReason.TLS_ERROR))
    }
}
