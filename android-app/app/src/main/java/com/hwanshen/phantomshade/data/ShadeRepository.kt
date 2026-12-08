package com.hwanshen.phantomshade.data

import android.content.Context
import kotlinx.coroutines.flow.Flow

/**
 * Repository contract for PhantomShade local persistence (#54).
 *
 * Shell 1 (link package) and Shell 3 (voice package) can bind against this interface in future
 * integration passes without coupling directly to Room internals.
 */
interface ShadeRepository {
    suspend fun recordLinkCommand(
        direction: String,
        commandType: String,
        payload: String,
        status: String,
        createdAtMs: Long = System.currentTimeMillis(),
    ): Long

    suspend fun recentLinkCommands(limit: Int = 100): List<LinkCommandEntity>
    fun observeLinkCommands(limit: Int = 100): Flow<List<LinkCommandEntity>>

    suspend fun recordVoiceHistory(
        wakeWord: String,
        transcript: String,
        confidence: Float,
        recognizedAtMs: Long = System.currentTimeMillis(),
    ): Long

    suspend fun recentVoiceHistory(limit: Int = 100): List<VoiceHistoryEntity>
    fun observeVoiceHistory(limit: Int = 100): Flow<List<VoiceHistoryEntity>>

    suspend fun savePushedItem(
        kind: String,
        title: String,
        content: String,
        pinned: Boolean = false,
        receivedAtMs: Long = System.currentTimeMillis(),
    ): Long

    suspend fun recentPushedItems(limit: Int = 100): List<PushedItemEntity>
    suspend fun pushedItemsByKind(kind: String, limit: Int = 100): List<PushedItemEntity>
    suspend fun setPushedItemPinned(id: Long, pinned: Boolean)
    suspend fun deletePushedItem(id: Long): Int

    suspend fun enqueuePendingCommand(
        commandType: String,
        payloadJson: String,
        createdAtMs: Long = System.currentTimeMillis(),
    ): Long

    suspend fun peekPendingCommands(limit: Int = 50): List<PendingCommandEntity>
    suspend fun markPendingCommandRetried(id: Long)
    suspend fun removePendingCommand(id: Long): Int

    suspend fun countCommandsAndVoiceSince(sinceMs: Long): Int
    fun observeNotes(): Flow<List<NoteEntity>>
    fun observeTodos(): Flow<List<TodoEntity>>
    fun observeActiveNoteCount(): Flow<Int>
    fun observeOpenTodoCount(): Flow<Int>
}

class RoomShadeRepository(
    private val db: AppDatabase,
) : ShadeRepository {

    override suspend fun recordLinkCommand(
        direction: String,
        commandType: String,
        payload: String,
        status: String,
        createdAtMs: Long,
    ): Long = db.linkCommandDao().insert(
        LinkCommandEntity(
            direction = direction,
            commandType = commandType,
            payload = payload,
            status = status,
            createdAtMs = createdAtMs,
        ),
    )

    override suspend fun recentLinkCommands(limit: Int): List<LinkCommandEntity> =
        db.linkCommandDao().recent(limit)

    override fun observeLinkCommands(limit: Int): Flow<List<LinkCommandEntity>> =
        db.linkCommandDao().observeRecent(limit)

    override suspend fun recordVoiceHistory(
        wakeWord: String,
        transcript: String,
        confidence: Float,
        recognizedAtMs: Long,
    ): Long = db.voiceHistoryDao().insert(
        VoiceHistoryEntity(
            wakeWord = wakeWord,
            transcript = transcript,
            confidence = confidence,
            recognizedAtMs = recognizedAtMs,
        ),
    )

    override suspend fun recentVoiceHistory(limit: Int): List<VoiceHistoryEntity> =
        db.voiceHistoryDao().recent(limit)

    override fun observeVoiceHistory(limit: Int): Flow<List<VoiceHistoryEntity>> =
        db.voiceHistoryDao().observeRecent(limit)

    override suspend fun savePushedItem(
        kind: String,
        title: String,
        content: String,
        pinned: Boolean,
        receivedAtMs: Long,
    ): Long = db.pushedItemDao().insert(
        PushedItemEntity(
            kind = kind,
            title = title,
            content = content,
            pinned = pinned,
            receivedAtMs = receivedAtMs,
        ),
    )

    override suspend fun recentPushedItems(limit: Int): List<PushedItemEntity> =
        db.pushedItemDao().recent(limit)

    override suspend fun pushedItemsByKind(kind: String, limit: Int): List<PushedItemEntity> =
        db.pushedItemDao().byKind(kind, limit)

    override suspend fun setPushedItemPinned(id: Long, pinned: Boolean) =
        db.pushedItemDao().setPinned(id, pinned)

    override suspend fun deletePushedItem(id: Long): Int =
        db.pushedItemDao().deleteById(id)

    override suspend fun enqueuePendingCommand(
        commandType: String,
        payloadJson: String,
        createdAtMs: Long,
    ): Long = db.pendingCommandDao().enqueue(
        PendingCommandEntity(
            commandType = commandType,
            payloadJson = payloadJson,
            createdAtMs = createdAtMs,
        ),
    )

    override suspend fun peekPendingCommands(limit: Int): List<PendingCommandEntity> =
        db.pendingCommandDao().peekBatch(limit)

    override suspend fun markPendingCommandRetried(id: Long) =
        db.pendingCommandDao().incrementRetry(id)

    override suspend fun removePendingCommand(id: Long): Int =
        db.pendingCommandDao().deleteById(id)

    override suspend fun countCommandsAndVoiceSince(sinceMs: Long): Int =
        db.voiceHistoryDao().countSince(sinceMs) + db.linkCommandDao().countSince(sinceMs)

    override fun observeNotes(): Flow<List<NoteEntity>> = db.noteDao().observeActive()

    override fun observeTodos(): Flow<List<TodoEntity>> = db.todoDao().observeActive()

    override fun observeActiveNoteCount(): Flow<Int> = db.noteDao().observeActiveCount()

    override fun observeOpenTodoCount(): Flow<Int> = db.todoDao().observeOpenCount()

    companion object {
        fun from(context: Context): RoomShadeRepository =
            RoomShadeRepository(AppDatabaseHolder.db(context))
    }
}
