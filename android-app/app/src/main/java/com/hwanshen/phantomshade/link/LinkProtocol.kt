package com.hwanshen.phantomshade.link

import org.json.JSONArray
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
    DEVICE_STATUS("device.status"),
    DEVICE_STATUS_REQUEST("device.status.request");

    companion object {
        fun fromWire(wire: String): MsgType? = entries.firstOrNull { it.wire == wire }
    }
}

/**
 * Frozen v2 extension types matching `shared-protocol/types/Protocol.kt` (C6).
 */
enum class MsgTypeV2(val wire: String) {
    NOTES_SYNC("notes.sync"),
    TODO_SYNC("todo.sync"),
    MACRO_LIST("macro.list"),
    SKIN_THUMB_SYNC("skin.thumb.sync"),
    APPROVAL_PUSH("approval.push"),
    CLIPBOARD_HISTORY("clipboard.history");

    companion object {
        fun fromWire(wire: String): MsgTypeV2? = entries.firstOrNull { it.wire == wire }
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

data class RemoteNoteDto(
    val id: String,
    val content: String,
    val pinned: Boolean,
    val updatedAt: Long,
    val deleted: Boolean = false,
)

data class NotesSyncPayload(
    val notes: List<RemoteNoteDto>,
    val revision: Long,
    val full: Boolean,
)

data class RemoteTodoDto(
    val id: String,
    val title: String,
    val done: Boolean,
    val dueAt: Long?,
    val priority: Int,
    val updatedAt: Long,
    val deleted: Boolean = false,
)

data class TodoSyncPayload(
    val todos: List<RemoteTodoDto>,
    val revision: Long,
    val full: Boolean,
)

data class ApprovalPushPayload(
    val requestId: String,
    val toolName: String,
    val summary: String,
    val expiresInSec: Int = 45,
    val source: String = "agent-hook",
)

data class SkinThumbSyncPayload(
    val skinId: String,
    val name: String,
    val mimeType: String = "image/png",
    val thumbBase64: String = "",
)

data class ClipboardHistoryItem(
    val id: String,
    val text: String,
    val ts: Long,
    val src: String,
)

data class ClipboardHistoryPayload(
    val items: List<ClipboardHistoryItem>,
    val maxItems: Int = 50,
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

    fun parseNotesSync(data: JSONObject?): NotesSyncPayload {
        if (data == null) return NotesSyncPayload(emptyList(), 0L, false)
        val arr = data.optJSONArray("notes") ?: JSONArray()
        val list = ArrayList<RemoteNoteDto>(arr.length())
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i) ?: continue
            val id = item.optString("id", "").trim()
            if (id.isEmpty()) continue
            list.add(
                RemoteNoteDto(
                    id = id,
                    content = item.optString("content", ""),
                    pinned = item.optBoolean("pinned", false),
                    updatedAt = item.optLong("updatedAt", 0L),
                    deleted = item.optBoolean("deleted", false),
                ),
            )
        }
        return NotesSyncPayload(
            notes = list,
            revision = data.optLong("revision", 0L),
            full = data.optBoolean("full", false),
        )
    }

    fun parseTodoSync(data: JSONObject?): TodoSyncPayload {
        if (data == null) return TodoSyncPayload(emptyList(), 0L, false)
        val arr = data.optJSONArray("todos") ?: JSONArray()
        val list = ArrayList<RemoteTodoDto>(arr.length())
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i) ?: continue
            val id = item.optString("id", "").trim()
            if (id.isEmpty()) continue
            val rawDue = item.optLong("dueAt", -1L)
            list.add(
                RemoteTodoDto(
                    id = id,
                    title = item.optString("title", ""),
                    done = item.optBoolean("done", false),
                    dueAt = if (item.has("dueAt") && !item.isNull("dueAt") && rawDue > 0L) rawDue else null,
                    priority = item.optInt("priority", 1).coerceIn(0, 2),
                    updatedAt = item.optLong("updatedAt", 0L),
                    deleted = item.optBoolean("deleted", false),
                ),
            )
        }
        return TodoSyncPayload(
            todos = list,
            revision = data.optLong("revision", 0L),
            full = data.optBoolean("full", false),
        )
    }

    fun parseApprovalPush(data: JSONObject?): ApprovalPushPayload? {
        if (data == null) return null
        val requestId = data.optString("requestId", "").trim()
        if (requestId.isEmpty()) return null
        return ApprovalPushPayload(
            requestId = requestId,
            toolName = data.optString("toolName", "command").ifBlank { "command" },
            summary = data.optString("summary", ""),
            expiresInSec = data.optInt("expiresInSec", 45).coerceIn(5, 300),
            source = data.optString("source", "agent-hook").ifBlank { "agent-hook" },
        )
    }

    fun parseSkinThumbSync(data: JSONObject?): SkinThumbSyncPayload? {
        if (data == null) return null
        val skinId = data.optString("skinId", "").trim()
        val name = data.optString("name", "").trim()
        if (skinId.isEmpty() && name.isEmpty()) return null
        return SkinThumbSyncPayload(
            skinId = skinId,
            name = name.ifEmpty { skinId },
            mimeType = data.optString("mimeType", "image/png"),
            thumbBase64 = data.optString("thumbBase64", ""),
        )
    }

    fun parseClipboardHistory(data: JSONObject?): ClipboardHistoryPayload {
        if (data == null) return ClipboardHistoryPayload(emptyList(), 50)
        val arr = data.optJSONArray("items") ?: JSONArray()
        val list = ArrayList<ClipboardHistoryItem>(arr.length())
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val text = o.optString("text", "")
            if (text.isEmpty()) continue
            list.add(
                ClipboardHistoryItem(
                    id = o.optString("id", i.toString()),
                    text = text,
                    ts = o.optLong("ts", 0L),
                    src = o.optString("src", ""),
                ),
            )
        }
        return ClipboardHistoryPayload(
            items = list,
            maxItems = data.optInt("maxItems", 50).coerceIn(1, 200),
        )
    }
}
