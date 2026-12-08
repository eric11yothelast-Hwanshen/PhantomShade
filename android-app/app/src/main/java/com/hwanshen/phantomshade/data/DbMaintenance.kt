package com.hwanshen.phantomshade.data

import android.content.Context
import android.net.Uri
import android.os.StatFs
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * #54 & #68 Database maintenance utilities (mirrors PhantomCheck's DbMaintenance):
 * - Configurable retention pruning (default 90 days)
 * - Periodic daily maintenance worker
 * - Safe WAL checkpoint + VACUUM guarded by free disk space
 * - `.db` file export & validated restore via Storage Access Framework (SAF)
 */
object DbMaintenance {
    const val RETENTION_DAYS = 90L
    const val RETENTION_MS = RETENTION_DAYS * 24L * 60L * 60L * 1000L
    const val VACUUM_FREE_SPACE_MULTIPLIER = 2.5
    const val UNIQUE_VACUUM_WORK = "phantomshade_db_vacuum"
    const val UNIQUE_PERIODIC_WORK = "phantomshade_db_periodic_maintenance"

    private val SQLITE_MAGIC = "SQLite format 3\u0000".toByteArray(Charsets.US_ASCII)

    data class PruneResult(
        val linkCommandsRemoved: Int,
        val voiceHistoryRemoved: Int,
        val pushedItemsRemoved: Int,
        val pendingCommandsRemoved: Int,
        val deletedNotesTodosRemoved: Int = 0,
    ) {
        val totalRemoved: Int
            get() = linkCommandsRemoved + voiceHistoryRemoved + pushedItemsRemoved +
                pendingCommandsRemoved + deletedNotesTodosRemoved
    }

    /** Computes the retention cutoff timestamp for a given [nowMs]. Pure function for tests. */
    fun retentionCutoffMs(nowMs: Long, retentionDays: Long = RETENTION_DAYS): Long =
        (nowMs - retentionDays.coerceAtLeast(1L) * 24L * 60L * 60L * 1000L).coerceAtLeast(0L)

    /** Pure-JVM human-readable byte formatter. */
    fun formatBytes(bytes: Long): String {
        val safe = bytes.coerceAtLeast(0L)
        return when {
            safe < 1024L -> "$safe B"
            safe < 1024L * 1024L -> String.format(Locale.US, "%.1f KB", safe / 1024.0)
            else -> String.format(Locale.US, "%.2f MB", safe / (1024.0 * 1024.0))
        }
    }

    /** Pure-JVM SQLite header magic check (`SQLite format 3\0`). */
    fun isValidSqliteHeader(headerBytes: ByteArray): Boolean {
        if (headerBytes.size < SQLITE_MAGIC.size) return false
        for (i in SQLITE_MAGIC.indices) {
            if (headerBytes[i] != SQLITE_MAGIC[i]) return false
        }
        return true
    }

    suspend fun pruneOldRecords(
        db: AppDatabase,
        nowMs: Long = System.currentTimeMillis(),
        retentionDays: Long = RETENTION_DAYS,
    ): PruneResult {
        val cutoff = retentionCutoffMs(nowMs, retentionDays)
        val notesRemoved = db.noteDao().pruneDeletedOlderThan(cutoff)
        val todosRemoved = db.todoDao().pruneDeletedOlderThan(cutoff)
        return PruneResult(
            linkCommandsRemoved = db.linkCommandDao().deleteOlderThan(cutoff),
            voiceHistoryRemoved = db.voiceHistoryDao().deleteOlderThan(cutoff),
            pushedItemsRemoved = db.pushedItemDao().deleteUnpinnedOlderThan(cutoff),
            pendingCommandsRemoved = db.pendingCommandDao().deleteOlderThan(cutoff),
            deletedNotesTodosRemoved = notesRemoved + todosRemoved,
        )
    }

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

        val notesArr = JSONArray()
        for (row in db.noteDao().getAllActive().take(limitPerTable)) {
            notesArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("content", row.content)
                    put("pinned", row.pinned)
                    put("updatedAt", row.updatedAt)
                },
            )
        }
        root.put("notes", notesArr)

        val todosArr = JSONArray()
        for (row in db.todoDao().getAllActive().take(limitPerTable)) {
            todosArr.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("title", row.title)
                    put("done", row.done)
                    put("priority", row.priority)
                    put("updatedAt", row.updatedAt)
                },
            )
        }
        root.put("todos", todosArr)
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

    /** Export complete SQLite `.db` snapshot after truncating WAL to the destination SAF URI (#68). */
    suspend fun exportDatabaseToUri(context: Context, destUri: Uri): Result<Unit> = withContext(Dispatchers.IO) {
        val appCtx = context.applicationContext
        try {
            val db = AppDatabaseHolder.db(appCtx)
            val sqlDb = db.openHelper.writableDatabase
            sqlDb.query("PRAGMA wal_checkpoint(TRUNCATE)").use { c ->
                while (c.moveToNext()) { /* drain */ }
            }
            val dbFile = appCtx.getDatabasePath(AppDatabase.DB_NAME)
            if (!dbFile.isFile || dbFile.length() == 0L) {
                return@withContext Result.failure(IllegalStateException("Database file not found"))
            }
            val out = appCtx.contentResolver.openOutputStream(destUri)
                ?: return@withContext Result.failure(IllegalStateException("Cannot open destination URI"))
            out.use { output ->
                dbFile.inputStream().use { input -> input.copyTo(output) }
                output.flush()
            }
            Result.success(Unit)
        } catch (ce: CancellationException) {
            throw ce
        } catch (t: Throwable) {
            Result.failure(t)
        }
    }

    /** Restore a `.db` snapshot from SAF URI after verifying SQLite magic bytes (#68). */
    suspend fun importDatabaseFromUri(context: Context, srcUri: Uri): Result<Unit> = withContext(Dispatchers.IO) {
        val appCtx = context.applicationContext
        val dbFile = appCtx.getDatabasePath(AppDatabase.DB_NAME)
        val tmpFile = File(dbFile.parentFile ?: appCtx.filesDir, "${AppDatabase.DB_NAME}.restore.tmp")
        try {
            dbFile.parentFile?.mkdirs()
            val input = appCtx.contentResolver.openInputStream(srcUri)
                ?: return@withContext Result.failure(IllegalStateException("Cannot read backup file"))
            input.use { src ->
                FileOutputStream(tmpFile).use { dst ->
                    src.copyTo(dst)
                    dst.flush()
                }
            }
            val header = ByteArray(SQLITE_MAGIC.size)
            val readLen = tmpFile.inputStream().use { it.read(header) }
            if (readLen < SQLITE_MAGIC.size || !isValidSqliteHeader(header)) {
                runCatching { tmpFile.delete() }
                return@withContext Result.failure(IllegalArgumentException("Invalid SQLite database file"))
            }

            AppDatabaseHolder.closeForRestore()
            File("${dbFile.path}-wal").delete()
            File("${dbFile.path}-shm").delete()
            if (!tmpFile.renameTo(dbFile)) {
                tmpFile.copyTo(dbFile, overwrite = true)
                runCatching { tmpFile.delete() }
            }
            DbDowngradeHelper.ensureRoomSchemaDowngrade(appCtx)
            // Re-open eagerly so Room validates/migrates immediately
            AppDatabaseHolder.db(appCtx).openHelper.writableDatabase
            Result.success(Unit)
        } catch (ce: CancellationException) {
            runCatching { tmpFile.delete() }
            throw ce
        } catch (t: Throwable) {
            runCatching { tmpFile.delete() }
            Result.failure(t)
        }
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

    fun ensurePeriodicMaintenanceScheduled(context: Context) {
        val constraints = Constraints.Builder()
            .setRequiresBatteryNotLow(true)
            .build()
        val req = PeriodicWorkRequestBuilder<DbMaintenanceWorker>(24L, TimeUnit.HOURS)
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
            UNIQUE_PERIODIC_WORK,
            ExistingPeriodicWorkPolicy.KEEP,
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
        val retentionDays = ShadePrefs.getDbRetentionDays(applicationContext)
        val pruned = DbMaintenance.pruneOldRecords(db, retentionDays = retentionDays)
        if (pruned.totalRemoved > 0) {
            DbMaintenance.runCheckpointAndVacuum(applicationContext)
        }
        return Result.success()
    }
}
