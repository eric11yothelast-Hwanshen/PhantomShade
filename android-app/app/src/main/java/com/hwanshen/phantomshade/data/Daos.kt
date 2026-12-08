package com.hwanshen.phantomshade.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface LinkCommandDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: LinkCommandEntity): Long

    @Query("SELECT * FROM link_commands ORDER BY createdAtMs DESC LIMIT :limit")
    suspend fun recent(limit: Int = 100): List<LinkCommandEntity>

    @Query("SELECT * FROM link_commands ORDER BY createdAtMs DESC LIMIT :limit")
    fun observeRecent(limit: Int = 100): Flow<List<LinkCommandEntity>>

    @Query("DELETE FROM link_commands WHERE createdAtMs < :cutoffMs")
    suspend fun deleteOlderThan(cutoffMs: Long): Int

    @Query("SELECT COUNT(*) FROM link_commands")
    suspend fun count(): Int

    @Query("SELECT COUNT(*) FROM link_commands WHERE createdAtMs >= :sinceMs")
    suspend fun countSince(sinceMs: Long): Int
}

@Dao
interface VoiceHistoryDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: VoiceHistoryEntity): Long

    @Query("SELECT * FROM voice_history ORDER BY recognizedAtMs DESC LIMIT :limit")
    suspend fun recent(limit: Int = 100): List<VoiceHistoryEntity>

    @Query("SELECT * FROM voice_history ORDER BY recognizedAtMs DESC LIMIT :limit")
    fun observeRecent(limit: Int = 100): Flow<List<VoiceHistoryEntity>>

    @Query("DELETE FROM voice_history WHERE recognizedAtMs < :cutoffMs")
    suspend fun deleteOlderThan(cutoffMs: Long): Int

    @Query("SELECT COUNT(*) FROM voice_history")
    suspend fun count(): Int

    @Query("SELECT COUNT(*) FROM voice_history WHERE recognizedAtMs >= :sinceMs")
    suspend fun countSince(sinceMs: Long): Int
}

@Dao
interface PushedItemDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(item: PushedItemEntity): Long

    @Query("SELECT * FROM pushed_items ORDER BY pinned DESC, receivedAtMs DESC LIMIT :limit")
    suspend fun recent(limit: Int = 100): List<PushedItemEntity>

    @Query("SELECT * FROM pushed_items WHERE kind = :kind ORDER BY pinned DESC, receivedAtMs DESC LIMIT :limit")
    suspend fun byKind(kind: String, limit: Int = 100): List<PushedItemEntity>

    @Query("UPDATE pushed_items SET pinned = :pinned WHERE id = :id")
    suspend fun setPinned(id: Long, pinned: Boolean)

    @Query("DELETE FROM pushed_items WHERE id = :id")
    suspend fun deleteById(id: Long): Int

    @Query("DELETE FROM pushed_items WHERE pinned = 0 AND receivedAtMs < :cutoffMs")
    suspend fun deleteUnpinnedOlderThan(cutoffMs: Long): Int

    @Query("SELECT COUNT(*) FROM pushed_items")
    suspend fun count(): Int
}

@Dao
interface PendingCommandDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun enqueue(item: PendingCommandEntity): Long

    @Query("SELECT * FROM pending_commands ORDER BY createdAtMs ASC LIMIT :limit")
    suspend fun peekBatch(limit: Int = 50): List<PendingCommandEntity>

    @Query("UPDATE pending_commands SET retryCount = retryCount + 1 WHERE id = :id")
    suspend fun incrementRetry(id: Long)

    @Query("DELETE FROM pending_commands WHERE id = :id")
    suspend fun deleteById(id: Long): Int

    @Query("DELETE FROM pending_commands WHERE createdAtMs < :cutoffMs")
    suspend fun deleteOlderThan(cutoffMs: Long): Int

    @Query("SELECT COUNT(*) FROM pending_commands")
    suspend fun count(): Int
}

@Dao
interface NoteDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(note: NoteEntity)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(notes: List<NoteEntity>)

    @Query("SELECT * FROM notes WHERE id = :id LIMIT 1")
    suspend fun findById(id: String): NoteEntity?

    @Query("SELECT * FROM notes WHERE deleted = 0 ORDER BY pinned DESC, updatedAt DESC")
    fun observeActive(): Flow<List<NoteEntity>>

    @Query("SELECT * FROM notes WHERE deleted = 0 ORDER BY pinned DESC, updatedAt DESC")
    suspend fun getAllActive(): List<NoteEntity>

    @Query("SELECT * FROM notes ORDER BY updatedAt DESC")
    suspend fun getAllIncludingDeleted(): List<NoteEntity>

    @Query("SELECT * FROM notes WHERE deleted = 0 AND content LIKE '%' || :query || '%' ORDER BY pinned DESC, updatedAt DESC LIMIT :limit")
    suspend fun search(query: String, limit: Int = 50): List<NoteEntity>

    @Query("SELECT COUNT(*) FROM notes WHERE deleted = 0")
    suspend fun countActive(): Int

    @Query("SELECT COUNT(*) FROM notes WHERE deleted = 0")
    fun observeActiveCount(): Flow<Int>

    @Query("DELETE FROM notes WHERE deleted = 1 AND updatedAt < :cutoffMs")
    suspend fun pruneDeletedOlderThan(cutoffMs: Long): Int
}

@Dao
interface TodoDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(todo: TodoEntity)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(todos: List<TodoEntity>)

    @Query("SELECT * FROM todos WHERE id = :id LIMIT 1")
    suspend fun findById(id: String): TodoEntity?

    @Query("SELECT * FROM todos WHERE deleted = 0 ORDER BY done ASC, priority DESC, updatedAt DESC")
    fun observeActive(): Flow<List<TodoEntity>>

    @Query("SELECT * FROM todos WHERE deleted = 0 ORDER BY done ASC, priority DESC, updatedAt DESC")
    suspend fun getAllActive(): List<TodoEntity>

    @Query("SELECT * FROM todos ORDER BY updatedAt DESC")
    suspend fun getAllIncludingDeleted(): List<TodoEntity>

    @Query("SELECT * FROM todos WHERE deleted = 0 AND title LIKE '%' || :query || '%' ORDER BY done ASC, updatedAt DESC LIMIT :limit")
    suspend fun search(query: String, limit: Int = 50): List<TodoEntity>

    @Query("SELECT COUNT(*) FROM todos WHERE deleted = 0 AND done = 0")
    suspend fun countOpen(): Int

    @Query("SELECT COUNT(*) FROM todos WHERE deleted = 0")
    suspend fun countTotal(): Int

    @Query("SELECT COUNT(*) FROM todos WHERE deleted = 0 AND done = 0")
    fun observeOpenCount(): Flow<Int>

    @Query("DELETE FROM todos WHERE deleted = 1 AND updatedAt < :cutoffMs")
    suspend fun pruneDeletedOlderThan(cutoffMs: Long): Int
}

