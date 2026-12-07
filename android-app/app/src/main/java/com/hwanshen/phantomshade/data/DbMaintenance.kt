package com.hwanshen.phantomshade.data

import android.content.Context
import android.os.StatFs
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * #54 Database maintenance utilities (mirrors PhantomCheck's DbMaintenance):
 * - 90-day retention pruning
 * - JSON export for local backup/diagnostics
 * - Safe WAL checkpoint + VACUUM guarded by free disk space
 */
object DbMaintenance {
    const val RETENTION_DAYS = 90L
    const val RETENTION_MS = RETENTION_DAYS * 24L * 60L * 60L * 1000L
    const val VACUUM_FREE_SPACE_MULTIPLIER = 2.5
    const val UNIQUE_VACUUM_WORK = "phantomshade_db_vacuum"

    data class PruneResult(
        val linkCommandsRemoved: Int,
        val voiceHistoryRemoved: Int,
        val pushedItemsRemoved: Int,
        val pendingCommandsRemoved: Int,
    ) {
        val totalRemoved: Int
            get() = linkCommandsRemoved + voiceHistoryRemoved + pushedItemsRemoved + pendingCommandsRemoved
    }

    /** Computes the retention cutoff timestamp for a given [nowMs]. Pure function for tests. */
    fun retentionCutoffMs(nowMs: Long, retentionDays: Long = RETENTION_DAYS): Long =
        (nowMs - retentionDays * 24L * 60L * 60L * 1000L).coerceAtLeast(0L)

    suspend fun pruneOldRecords(
        db: AppDatabase,
        nowMs: Long = System.currentTimeMillis(),
        retentionDays: Long = RETENTION_DAYS,
    ): PruneResult {
        val cutoff = retentionCutoffMs(nowMs, retentionDays)
        return PruneResult(
            linkCommandsRemoved = db.linkCommandDao().deleteOlderThan(cutoff),
            voiceHistoryRemoved = db.voiceHistoryDao().deleteOlderThan(cutoff),
            pushedItemsRemoved = db.pushedItemDao().deleteUnpinnedOlderThan(cutoff),
            pendingCommandsRemoved = db.pendingCommandDao().deleteOlderThan(cutoff),
        )
    }

    /** Exports recent records across all tables as a formatted JSON string (local only). */
    suspend fun exportToJson(db: AppDatabase, limitPerTable: Int = 500): String {
        val root = JSONObject()
        root.put("schemaVersion", AppDatabase.SCHEMA_VERSION)
        root.put("exportedAtMs", System.currentTimeMillis())

        val linkArr = JSONArray()
        for (row in db.linkCommandDao().recent(limitPerTable)) {
            linkArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("direction", row.direction)
                    put("commandType", row.commandType)
                    put("payload", row.payload)
                    put("status", row.status)
                    put("createdAtMs", row.createdAtMs)
                },
            )
        }
        root.put("linkCommands", linkArr)

        val voiceArr = JSONArray()
        for (row in db.voiceHistoryDao().recent(limitPerTable)) {
            voiceArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("wakeWord", row.wakeWord)
                    put("transcript", row.transcript)
                    put("confidence", row.confidence.toDouble())
                    put("recognizedAtMs", row.recognizedAtMs)
                },
            )
        }
        root.put("voiceHistory", voiceArr)

        val pushedArr = JSONArray()
        for (row in db.pushedItemDao().recent(limitPerTable)) {
            pushedArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("kind", row.kind)
                    put("title", row.title)
                    put("content", row.content)
                    put("pinned", row.pinned)
                    put("receivedAtMs", row.receivedAtMs)
                },
            )
        }
        root.put("pushedItems", pushedArr)

        val pendingArr = JSONArray()
        for (row in db.pendingCommandDao().peekBatch(limitPerTable)) {
            pendingArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("commandType", row.commandType)
                    put("payloadJson", row.payloadJson)
                    put("retryCount", row.retryCount)
                    put("createdAtMs", row.createdAtMs)
                },
            )
        }
        root.put("pendingCommands", pendingArr)
        return root.toString(2)
    }

    fun measureDatabaseBytes(context: Context): Long {
        val dbFile = context.getDatabasePath(AppDatabase.DB_NAME)
        val wal = File("${dbFile.path}-wal")
        val shm = File("${dbFile.path}-shm")
        return (if (dbFile.isFile) dbFile.length() else 0L) +
            (if (wal.isFile) wal.length() else 0L) +
            (if (shm.isFile) shm.length() else 0L)
    }

    fun runCheckpointAndVacuum(context: Context): Boolean {
        val appCtx = context.applicationContext
        val dbFile = appCtx.getDatabasePath(AppDatabase.DB_NAME)
        val parent = dbFile.parentFile ?: return false
        val dbBytes = measureDatabaseBytes(appCtx)
        val availableBytes = try {
            StatFs(parent.path).availableBytes
        } catch (_: Throwable) {
            return false
        }
        if (availableBytes <= (dbBytes * VACUUM_FREE_SPACE_MULTIPLIER).toLong()) {
            return false
        }
        return try {
            val sqlDb = AppDatabaseHolder.db(appCtx).openHelper.writableDatabase
            sqlDb.query("PRAGMA wal_checkpoint(TRUNCATE)").use { c ->
                while (c.moveToNext()) { /* drain */ }
            }
            sqlDb.execSQL("VACUUM")
            true
        } catch (ce: CancellationException) {
            throw ce
        } catch (_: Throwable) {
            false
        }
    }

    fun enqueueMaintenanceWork(context: Context) {
        val constraints = Constraints.Builder()
            .setRequiresDeviceIdle(true)
            .setRequiresBatteryNotLow(true)
            .build()
        val req = OneTimeWorkRequestBuilder<DbMaintenanceWorker>()
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(context.applicationContext).enqueueUniqueWork(
            UNIQUE_VACUUM_WORK,
            ExistingWorkPolicy.KEEP,
            req,
        )
    }
}

class DbMaintenanceWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        val db = AppDatabaseHolder.db(applicationContext)
        val pruned = DbMaintenance.pruneOldRecords(db)
        if (pruned.totalRemoved > 0) {
            DbMaintenance.runCheckpointAndVacuum(applicationContext)
        }
        return Result.success()
    }
}
