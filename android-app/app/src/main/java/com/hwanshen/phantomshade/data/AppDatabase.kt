package com.hwanshen.phantomshade.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration

/**
 * #54 PhantomShade Room local database.
 * exportSchema = true emits versioned JSON schemas to app/schemas/.
 */
@Database(
    entities = [
        LinkCommandEntity::class,
        VoiceHistoryEntity::class,
        PushedItemEntity::class,
        PendingCommandEntity::class,
    ],
    version = AppDatabase.SCHEMA_VERSION,
    exportSchema = true,
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun linkCommandDao(): LinkCommandDao
    abstract fun voiceHistoryDao(): VoiceHistoryDao
    abstract fun pushedItemDao(): PushedItemDao
    abstract fun pendingCommandDao(): PendingCommandDao

    companion object {
        const val DB_NAME = "phantomshade.db"
        const val SCHEMA_VERSION = 1

        /** Register explicit non-destructive migrations here as schema versions evolve. */
        val ALL_MIGRATIONS: Array<Migration> = emptyArray()
    }
}

/**
 * Process-wide singleton holder for [AppDatabase] (mirrors PhantomCheck's AppDatabaseHolder).
 */
object AppDatabaseHolder {
    @Volatile
    private var instance: AppDatabase? = null
    private val lock = Any()

    fun db(context: Context): AppDatabase {
        instance?.let { return it }
        synchronized(lock) {
            instance?.let { return it }
            val appCtx = context.applicationContext
            return Room.databaseBuilder(appCtx, AppDatabase::class.java, AppDatabase.DB_NAME)
                .addMigrations(*AppDatabase.ALL_MIGRATIONS)
                .build()
                .also { instance = it }
        }
    }
}
