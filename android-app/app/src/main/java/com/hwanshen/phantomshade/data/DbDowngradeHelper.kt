package com.hwanshen.phantomshade.data

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.util.Log

/** Pure-JVM downgrade decision & SQL policy (unit-testable). */
object DbDowngradePolicy {
    val CACHE_TABLES_TO_CLEAR = listOf(
        "pending_commands",
        "link_commands",
        "voice_history",
    )

    val PRESERVED_PRIMARY_TABLES = listOf(
        "notes",
        "todos",
        "pushed_items",
    )

    fun needsDowngrade(currentVersion: Int, targetVersion: Int): Boolean =
        currentVersion > targetVersion && targetVersion > 0
}

/**
 * #68 Non-destructive Room downgrade protection (mirrors PhantomCheck's DbDowngradeHelper):
 * Runs synchronously BEFORE Room opens `phantomshade.db`. When `PRAGMA user_version` exceeds
 * [targetVersion], drops volatile cache/log tables while preserving primary user tables
 * (`notes`, `todos`, `pushed_items`), sets `user_version = targetVersion`, and removes
 * `room_master_table` so Room rebuilds its identity cleanly without losing user data.
 * Never uses `fallbackToDestructiveMigrationOnDowngrade()`.
 */
object DbDowngradeHelper {
    private const val TAG = "ShadeDbDowngrade"

    fun ensureRoomSchemaDowngrade(
        context: Context,
        dbName: String = AppDatabase.DB_NAME,
        targetVersion: Int = AppDatabase.SCHEMA_VERSION,
    ) {
        val dbFile = try {
            context.applicationContext.getDatabasePath(dbName)
        } catch (t: Throwable) {
            Log.e(TAG, "Failed to resolve db path", t)
            return
        }
        if (!dbFile.exists() || dbFile.length() == 0L) return

        try {
            SQLiteDatabase.openDatabase(
                dbFile.absolutePath,
                null,
                SQLiteDatabase.OPEN_READWRITE,
            ).use { db ->
                val current = readUserVersion(db)
                if (DbDowngradePolicy.needsDowngrade(current, targetVersion)) {
                    downgradeKeepingPrimaryTables(db, targetVersion)
                    Log.i(TAG, "Downgraded SQLite schema from $current to $targetVersion preserving primary tables")
                }
            }
        } catch (t: Throwable) {
            Log.e(TAG, "Schema downgrade preflight failed (falling back to normal open)", t)
        }
    }

    private fun readUserVersion(db: SQLiteDatabase): Int =
        db.rawQuery("PRAGMA user_version", null).use { c ->
            if (c.moveToFirst()) c.getInt(0) else 0
        }

    private fun downgradeKeepingPrimaryTables(db: SQLiteDatabase, targetVersion: Int) {
        db.beginTransaction()
        try {
            // Clear volatile cache / history tables rather than blowing away notes & todos
            for (table in DbDowngradePolicy.CACHE_TABLES_TO_CLEAR) {
                db.execSQL("DELETE FROM `$table`")
            }
            db.execSQL("PRAGMA user_version = $targetVersion")
            db.execSQL("DROP TABLE IF EXISTS `room_master_table`")
            db.setTransactionSuccessful()
        } catch (_: Throwable) {
            // If a cache table didn't exist in the newer schema, clear only what exists and reset identity
            runCatching {
                for (table in DbDowngradePolicy.CACHE_TABLES_TO_CLEAR) {
                    if (tableExists(db, table)) {
                        db.execSQL("DELETE FROM `$table`")
                    }
                }
                db.execSQL("PRAGMA user_version = $targetVersion")
                db.execSQL("DROP TABLE IF EXISTS `room_master_table`")
                db.setTransactionSuccessful()
            }
        } finally {
            db.endTransaction()
        }
    }

    private fun tableExists(db: SQLiteDatabase, tableName: String): Boolean =
        db.rawQuery(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
            arrayOf(tableName),
        ).use { it.moveToFirst() }
}
