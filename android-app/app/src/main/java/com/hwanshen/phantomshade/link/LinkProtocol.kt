package com.hwanshen.phantomshade.link

import org.json.JSONObject

object LinkProtocolConstants {
    const val VERSION = 1
    const val SERVICE_TYPE_MDNS = "_phantomshade._tcp."
    const val DEFAULT_PORT = 47826
}

enum class MsgType(val wire: String) {
    HELLO("hello"),
    HELLO_ACK("hello.ack"),
    STATE_SYNC("state.sync"),
    BUBBLE_NOTIFY("bubble.notify"),
    VOICE_COMMAND("voice.command"),
    COMMAND_ACK("command.ack"),
    PET_STATE("pet.state"),
    APPROVAL_REQUEST("approval.request"),
    APPROVAL_RESPONSE("approval.response"),
    PING("ping"),
    PONG("pong"),
    LINK_RTT("link.rtt"),
    ERROR("error"),
    FINDMYPHONE_RING("findmyphone.ring"),
    NOTE_PUSH("note.push"),
    CLIPBOARD_SYNC("clipboard.sync"),
    URL_OPEN("url.open"),
    MACROS_SYNC("macros.sync"),
    MACROS_SYNC("macros.sync"),
    DEVICE_STATUS("device.status"),
    DEVICE_STATUS_REQUEST("device.status.request");

    companion object {
        fun fromWire(wire: String): MsgType? = entries.firstOrNull { it.wire == wire }
    }
}

data class ParsedEnvelope(
    val v: Int,
    val id: String,
    val type: String,
    val ts: Long,
    val src: String,
    val dst: String?,
    val replyTo: String?,
    val data: JSONObject,
)

data class StateSyncPayload(
    val state: String,
    val sessionId: String = "",
    val toolPhase: String = "",
    val message: String = "",
    val title: String = "",
    val isBackground: Boolean = false,
)

data class BubbleNotifyPayload(
    val text: String,
    val level: String = "info",
    val ttlMs: Long = 8000L,
    val intent: String? = null,
)

data class CommandAckPayload(
    val ok: Boolean,
    val error: String = "",
)

data class LinkRttPayload(
    val seq: Int,
    val clientTs: Long,
    val serverTs: Long,
)

object ProtocolParser {

    fun parseEnvelope(raw: String): ParsedEnvelope? {
        val obj = runCatching { JSONObject(raw) }.getOrNull() ?: return null
        val type = obj.optString("type", "").trim()
        if (type.isEmpty()) return null
        return ParsedEnvelope(
            v = obj.optInt("v", LinkProtocolConstants.VERSION),
            id = obj.optString("id", ""),
            type = type,
            ts = obj.optLong("ts", 0L),
            src = obj.optString("src", ""),
            dst = obj.optString("dst", "").takeIf { it.isNotEmpty() },
            replyTo = obj.optString("replyTo", "").takeIf { it.isNotEmpty() },
            data = obj.optJSONObject("data") ?: JSONObject(),
        )
    }

    fun parseStateSync(data: JSONObject): StateSyncPayload? {
        val state = data.optString("state", "").trim()
        if (state.isEmpty()) return null
        return StateSyncPayload(
            state = state,
            sessionId = data.optString("sessionId", ""),
            toolPhase = data.optString("toolPhase", ""),
            message = data.optString("message", ""),
            title = data.optString("title", ""),
            isBackground = data.optBoolean("isBackground", false),
        )
    }

    fun parseBubbleNotify(data: JSONObject): BubbleNotifyPayload? {
        val text = data.optString("text", "")
        if (text.isEmpty()) return null
        return BubbleNotifyPayload(
            text = text,
            level = data.optString("level", "info"),
            ttlMs = data.optLong("ttlMs", 8000L),
            intent = data.optString("intent", "").takeIf { it.isNotEmpty() },
        )
    }

    fun parseCommandAck(data: JSONObject): CommandAckPayload {
        return CommandAckPayload(
            ok = data.optBoolean("ok", false),
            error = data.optString("error", ""),
        )
    }

    fun parseLinkRtt(data: JSONObject): LinkRttPayload {
        return LinkRttPayload(
            seq = data.optInt("seq", 0),
            clientTs = data.optLong("clientTs", 0L),
            serverTs = data.optLong("serverTs", 0L),
        )
    }
}
