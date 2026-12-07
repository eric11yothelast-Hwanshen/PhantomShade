package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.MsgType
import com.hwanshen.phantomshade.link.ProtocolParser
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #64 / #74 Protocol envelope & payload parsing unit tests.
 */
class ProtocolTest {

    @Test
    fun msgTypeWireStringsMatchProtocolV1() {
        assertEquals("hello", MsgType.HELLO.wire)
        assertEquals("hello.ack", MsgType.HELLO_ACK.wire)
        assertEquals("state.sync", MsgType.STATE_SYNC.wire)
        assertEquals("bubble.notify", MsgType.BUBBLE_NOTIFY.wire)
        assertEquals("voice.command", MsgType.VOICE_COMMAND.wire)
        assertEquals("command.ack", MsgType.COMMAND_ACK.wire)
        assertEquals("link.rtt", MsgType.LINK_RTT.wire)
        assertEquals("error", MsgType.ERROR.wire)
        assertEquals(MsgType.COMMAND_ACK, MsgType.fromWire("command.ack"))
        assertEquals(MsgType.LINK_RTT, MsgType.fromWire("link.rtt"))
        assertNull(MsgType.fromWire("unknown.type"))
    }

    @Test
    fun parseStateSyncEnvelope() {
        val raw = """
            {"v":1,"id":"abc","type":"state.sync","ts":1765080000123,"src":"desktop-win",
             "data":{"sessionId":"s1","state":"coding","toolPhase":"start","message":"Editing LinkClient.kt","title":"Shell1","isBackground":false}}
        """.trimIndent()
        val env = ProtocolParser.parseEnvelope(raw)
        assertNotNull(env)
        assertEquals("state.sync", env!!.type)
        val payload = ProtocolParser.parseStateSync(env.data)
        assertNotNull(payload)
        assertEquals("coding", payload!!.state)
        assertEquals("Editing LinkClient.kt", payload.message)
        assertFalse(payload.isBackground)
    }

    @Test
    fun parseBubbleNotifyEnvelope() {
        val raw = """
            {"v":1,"id":"b1","type":"bubble.notify","ts":1000,"src":"desktop-win",
             "data":{"text":"All tests passed","level":"success","ttlMs":6000}}
        """.trimIndent()
        val env = ProtocolParser.parseEnvelope(raw)
        assertNotNull(env)
        val bubble = ProtocolParser.parseBubbleNotify(env!!.data)
        assertNotNull(bubble)
        assertEquals("All tests passed", bubble!!.text)
        assertEquals("success", bubble.level)
        assertEquals(6000L, bubble.ttlMs)
    }

    @Test
    fun parseCommandAckAndLinkRtt() {
        val ackOk = ProtocolParser.parseEnvelope(
            """{"v":1,"id":"a1","type":"command.ack","ts":10,"src":"desktop-win","data":{"ok":true}}"""
        )
        assertNotNull(ackOk)
        assertTrue(ProtocolParser.parseCommandAck(ackOk!!.data).ok)

        val ackFail = ProtocolParser.parseEnvelope(
            """{"v":1,"id":"a2","type":"command.ack","ts":11,"src":"desktop-win","data":{"ok":false,"error":"permission_denied"}}"""
        )
        val parsedFail = ProtocolParser.parseCommandAck(ackFail!!.data)
        assertFalse(parsedFail.ok)
        assertEquals("permission_denied", parsedFail.error)

        val rttEnv = ProtocolParser.parseEnvelope(
            """{"v":1,"id":"r1","type":"link.rtt","ts":20,"src":"desktop-win","data":{"seq":3,"clientTs":1000,"serverTs":1012}}"""
        )
        val rtt = ProtocolParser.parseLinkRtt(rttEnv!!.data)
        assertEquals(3, rtt.seq)
        assertEquals(1000L, rtt.clientTs)
        assertEquals(1012L, rtt.serverTs)
    }
}
