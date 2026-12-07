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
