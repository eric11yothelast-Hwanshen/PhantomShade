package com.hwanshen.phantomshade.data

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * Cross-device command log sent between Android and Windows desktop.
 */
@Entity(
    tableName = "link_commands",
    indices = [
        Index(value = ["createdAtMs"]),
        Index(value = ["direction", "createdAtMs"]),
    ],
)
data class LinkCommandEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val direction: String, // "outbound" | "inbound"
    val commandType: String,
    val payload: String,
    val status: String, // "sent" | "acked" | "failed"
    val createdAtMs: Long,
)

/**
 * Local offline voice wake-word & command recognition history.
 */
@Entity(
    tableName = "voice_history",
    indices = [
        Index(value = ["recognizedAtMs"]),
    ],
)
data class VoiceHistoryEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val wakeWord: String,
    val transcript: String,
    val confidence: Float,
    val recognizedAtMs: Long,
)

/**
 * Notes, URLs, or clipboard snippets pushed from the Windows desktop.
 */
@Entity(
    tableName = "pushed_items",
    indices = [
        Index(value = ["kind", "receivedAtMs"]),
        Index(value = ["receivedAtMs"]),
    ],
)
data class PushedItemEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val kind: String, // "note" | "clipboard" | "url"
    val title: String,
    val content: String,
    val pinned: Boolean = false,
    val receivedAtMs: Long,
)

/**
 * Offline outbound command queue waiting to be flushed when desktop link reconnects.
 */
@Entity(
    tableName = "pending_commands",
    indices = [
        Index(value = ["createdAtMs"]),
    ],
)
data class PendingCommandEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val commandType: String,
    val payloadJson: String,
    val retryCount: Int = 0,
    val createdAtMs: Long,
)

/**
 * Bidirectional synced quick note (#66, Protocol v2 `notes.sync`).
 */
@Entity(
    tableName = "notes",
    indices = [
        Index(value = ["updatedAt"]),
        Index(value = ["pinned", "updatedAt"]),
    ],
)
data class NoteEntity(
    @PrimaryKey val id: String,
    val content: String,
    val pinned: Boolean = false,
    val deleted: Boolean = false,
    val updatedAt: Long,
    val createdAt: Long = updatedAt,
    val syncedAt: Long = 0L,
)

/**
 * Bidirectional synced todo task (#66, Protocol v2 `todo.sync`).
 */
@Entity(
    tableName = "todos",
    indices = [
        Index(value = ["done", "updatedAt"]),
        Index(value = ["updatedAt"]),
    ],
)
data class TodoEntity(
    @PrimaryKey val id: String,
    val title: String,
    val done: Boolean = false,
    val dueAt: Long? = null,
    val priority: Int = PRIORITY_NORMAL,
    val deleted: Boolean = false,
    val updatedAt: Long,
    val createdAt: Long = updatedAt,
    val syncedAt: Long = 0L,
) {
    companion object {
        const val PRIORITY_LOW = 0
        const val PRIORITY_NORMAL = 1
        const val PRIORITY_HIGH = 2
    }
}

