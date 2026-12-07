// 幻影 PhantomShade — shared protocol v1 (Kotlin 參考型別)
// 此檔為 shared-protocol 的參考定義；未來可移入 android-app 模組直接編譯。

object Protocol {
    const val VERSION = 1
    const val SERVICE_TYPE_MDNS = "_phantomshade._tcp."
    const val DEFAULT_PORT = 47825
}

enum class MsgType {
    HELLO, HELLO_ACK,
    STATE_SYNC, BUBBLE_NOTIFY, VOICE_COMMAND, PET_STATE,
    APPROVAL_REQUEST, APPROVAL_RESPONSE,
    PING, PONG;

    val wire: String get() = when (this) {
        HELLO -> "hello"; HELLO_ACK -> "hello.ack"
        STATE_SYNC -> "state.sync"; BUBBLE_NOTIFY -> "bubble.notify"
        VOICE_COMMAND -> "voice.command"; PET_STATE -> "pet.state"
        APPROVAL_REQUEST -> "approval.request"; APPROVAL_RESPONSE -> "approval.response"
        PING -> "ping"; PONG -> "pong"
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
    val intent: String? = null, // 預留：phantomcheck://notify
)

data class VoiceCommand(
    val text: String,
    val source: String = "manual",
    val confidence: Float? = null,
    val target: String? = null, // 預留：phantomcontrol
)

data class ApprovalRequest(val requestId: String, val toolName: String, val summary: String)

data class ApprovalResponse(val requestId: String, val decision: String)
