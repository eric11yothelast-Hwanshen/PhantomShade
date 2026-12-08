// PhantomShade - shared protocol v1 (Kotlin reference types)
// Reference definition for the shared protocol; can be moved into the android-app module to compile directly.

object Protocol {
    const val VERSION = 1
    const val SERVICE_TYPE_MDNS = "_phantomshade._tcp."
    const val DEFAULT_PORT = 47826
}

enum class MsgType {
    HELLO, HELLO_ACK,
    STATE_SYNC, BUBBLE_NOTIFY, VOICE_COMMAND, COMMAND_ACK, PET_STATE,
    APPROVAL_REQUEST, APPROVAL_RESPONSE,
    PING, PONG, LINK_RTT, ERROR,
    FINDMYPHONE_RING, NOTE_PUSH, CLIPBOARD_SYNC, URL_OPEN, MACROS_SYNC,
    DEVICE_STATUS, DEVICE_STATUS_REQUEST;

    val wire: String get() = when (this) {
        HELLO -> "hello"; HELLO_ACK -> "hello.ack"
        STATE_SYNC -> "state.sync"; BUBBLE_NOTIFY -> "bubble.notify"
        VOICE_COMMAND -> "voice.command"; COMMAND_ACK -> "command.ack"; PET_STATE -> "pet.state"
        APPROVAL_REQUEST -> "approval.request"; APPROVAL_RESPONSE -> "approval.response"
        PING -> "ping"; PONG -> "pong"; LINK_RTT -> "link.rtt"; ERROR -> "error"
        FINDMYPHONE_RING -> "findmyphone.ring"; NOTE_PUSH -> "note.push"
        CLIPBOARD_SYNC -> "clipboard.sync"; URL_OPEN -> "url.open"; MACROS_SYNC -> "macros.sync"
        DEVICE_STATUS -> "device.status"; DEVICE_STATUS_REQUEST -> "device.status.request"
    }
}

enum class PetState { IDLE, THINKING, CODING, BUILDING, ERROR, DONE;
    val wire: String get() = name.lowercase()
    companion object {
        fun fromWire(s: String): PetState =
            entries.firstOrNull { it.wire == s } ?: IDLE
    }
}

data class Envelope(
    val v: Int = Protocol.VERSION,
    val id: String,
    val type: String,
    val ts: Long,
    val src: String,
    val dst: String? = null,
    val replyTo: String? = null,
    val data: Map<String, *>? = null,
)

data class StateSync(
    val state: PetState,
    val sessionId: String = "",
    val toolPhase: String? = null,
    val message: String = "",
    val title: String = "",
    val isBackground: Boolean = false,
)

data class BubbleNotify(
    val text: String,
    val level: String = "info",
    val ttlMs: Long = 8000,
    val intent: String? = null, // reserved: phantomcheck://notify
)

data class VoiceCommand(
    val text: String,
    val source: String = "manual",
    val confidence: Float? = null,
    val target: String? = null, // reserved: phantomcontrol
)

data class FindMyPhoneRing(val durationSec: Int = 30)
data class NotePush(val text: String)
data class ClipboardSync(val text: String)
data class UrlOpen(val url: String)
data class MacroEntry(val id: String, val trigger: String, val label: String = "")
data class MacroSync(val macros: List<MacroEntry> = emptyList())
data class DeviceStatus(val device: String = "", val battery: Int = -1, val charging: Boolean = false)

data class ApprovalRequest(val requestId: String, val toolName: String, val summary: String)

data class ApprovalResponse(val requestId: String, val decision: String)
data class CommandAck(val ok: Boolean, val error: String = "")
data class LinkRtt(val clientTs: Long, val serverTs: Long = 0L, val seq: Int = 0)
data class ErrorPayload(val code: String, val message: String = "", val forType: String = "")

// ── v2 Frozen Extension Contract (v0.8.0 C6) ──────────────────────────────────
// Backwards-compatible with v1 envelope; JSON Schema validation arrives in Shell 6.

enum class MsgTypeV2 {
    NOTES_SYNC,
    TODO_SYNC,
    MACRO_LIST,
    SKIN_THUMB_SYNC,
    APPROVAL_PUSH,
    CLIPBOARD_HISTORY;

    val wire: String get() = when (this) {
        NOTES_SYNC -> "notes.sync"
        TODO_SYNC -> "todo.sync"
        MACRO_LIST -> "macro.list"
        SKIN_THUMB_SYNC -> "skin.thumb.sync"
        APPROVAL_PUSH -> "approval.push"
        CLIPBOARD_HISTORY -> "clipboard.history"
    }
}

data class NotesSync(val notes: List<Map<String, Any?>> = emptyList(), val revision: Long = 0L, val full: Boolean = false)
data class TodoSync(val todos: List<Map<String, Any?>> = emptyList(), val revision: Long = 0L, val full: Boolean = false)
data class MacroList(val macros: List<MacroEntry> = emptyList(), val updatedAt: Long = 0L)
data class SkinThumbSync(val skinId: String, val name: String, val mimeType: String = "image/png", val thumbBase64: String = "")
data class ApprovalPush(val requestId: String, val toolName: String, val summary: String, val expiresInSec: Int = 45, val source: String = "agent-hook")
data class ClipboardHistory(val items: List<Map<String, Any?>> = emptyList(), val maxItems: Int = 50)

