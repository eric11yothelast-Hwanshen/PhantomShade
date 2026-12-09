package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.QrPairingParser
import com.hwanshen.phantomshade.link.QrParseResult
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #64 / #05 / #06 QR pairing payload parser tests & v1 contract pinning.
 */
class LinkQrParserTest {

    private val validFp = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
    private val validToken = "0123456789abcdef0123456789abcdef0123456789abcdef"

    @Test
    fun validV1PayloadContractPasses() {
        val raw = """{"v":1,"name":"Dev-PC","ip":"192.168.1.42","port":47826,"fp":"$validFp","token":"$validToken"}"""
        val res = QrPairingParser.parse(raw)
        assertTrue(res is QrParseResult.Valid)
        val payload = (res as QrParseResult.Valid).payload
        assertEquals(1, payload.v)
        assertEquals("Dev-PC", payload.name)
        assertEquals("192.168.1.42", payload.ip)
        assertEquals(47826, payload.port)
        assertEquals(validFp, payload.fp)
        assertEquals(validToken, payload.token)
    }

    @Test
    fun badPayload1_notJsonOrMalformed() {
        val r1 = QrPairingParser.parse("hello world")
        assertTrue(r1 is QrParseResult.Invalid)
        assertEquals("not_json", (r1 as QrParseResult.Invalid).reason)

        val r2 = QrPairingParser.parse("{bad json")
        assertTrue(r2 is QrParseResult.Invalid)
        assertEquals("malformed_json", (r2 as QrParseResult.Invalid).reason)
    }

    @Test
    fun badPayload2_versionMismatch() {
        val raw = """{"v":2,"name":"PC","ip":"192.168.1.10","port":47826,"fp":"$validFp","token":"$validToken"}"""
        val res = QrPairingParser.parse(raw)
        assertTrue(res is QrParseResult.VersionMismatch)
        val mm = res as QrParseResult.VersionMismatch
        assertEquals(2, mm.foundVersion)
        assertEquals(1, mm.expectedVersion)
    }

    @Test
    fun badPayload3_invalidIp() {
        val raw = """{"v":1,"name":"PC","ip":"999.168.1.10","port":47826,"fp":"$validFp","token":"$validToken"}"""
        val res = QrPairingParser.parse(raw)
        assertTrue(res is QrParseResult.Invalid)
        assertEquals("invalid_ip", (res as QrParseResult.Invalid).reason)
    }

    @Test
    fun badPayload4_invalidPortRange() {
        val low = """{"v":1,"name":"PC","ip":"192.168.1.10","port":80,"fp":"$validFp","token":"$validToken"}"""
        val resLow = QrPairingParser.parse(low)
        assertTrue(resLow is QrParseResult.Invalid)
        assertEquals("invalid_port", (resLow as QrParseResult.Invalid).reason)

        val high = """{"v":1,"name":"PC","ip":"192.168.1.10","port":70000,"fp":"$validFp","token":"$validToken"}"""
        val resHigh = QrPairingParser.parse(high)
        assertTrue(resHigh is QrParseResult.Invalid)
        assertEquals("invalid_port", (resHigh as QrParseResult.Invalid).reason)
    }

    @Test
    fun badPayload5_invalidFingerprintAndToken() {
        val badFp = """{"v":1,"name":"PC","ip":"192.168.1.10","port":47826,"fp":"not64hex","token":"$validToken"}"""
        val resFp = QrPairingParser.parse(badFp)
        assertTrue(resFp is QrParseResult.Invalid)
        assertEquals("invalid_fingerprint", (resFp as QrParseResult.Invalid).reason)

        val badTok = """{"v":1,"name":"PC","ip":"192.168.1.10","port":47826,"fp":"$validFp","token":"short"}"""
        val resTok = QrPairingParser.parse(badTok)
        assertTrue(resTok is QrParseResult.Invalid)
        assertEquals("invalid_token", (resTok as QrParseResult.Invalid).reason)
    }

    // #22: pairing codes may carry an optional expiry so stale QR screenshots are rejected
    @Test
    fun expiryField_isOptionalAndEnforced() {
        val base = """{"v":1,"name":"PC","ip":"192.168.1.10","port":47826,"fp":"$validFp","token":"$validToken""""

        val noExp = QrPairingParser.parse(base + "}", nowMs = 9_999_999_999_999L)
        assertTrue(noExp is QrParseResult.Valid)
        assertEquals(0L, (noExp as QrParseResult.Valid).payload.expiresAtMs)

        val future = QrPairingParser.parse(base + ""","exp":2000000000000}""", nowMs = 1_000_000_000_000L)
        assertTrue(future is QrParseResult.Valid)
        assertEquals(2000000000000L, (future as QrParseResult.Valid).payload.expiresAtMs)

        val stale = QrPairingParser.parse(base + ""","exp":1000}""", nowMs = 5000L)
        assertTrue(stale is QrParseResult.Expired)
        assertEquals("PC", (stale as QrParseResult.Expired).payload.name)
    }
}
