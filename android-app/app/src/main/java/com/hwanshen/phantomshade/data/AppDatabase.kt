package com.hwanshen.phantomshade.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

/**
 * #54 / #66 / #68 PhantomShade Room local database (Schema v2).
 * exportSchema = true emits versioned JSON schemas to app/schemas/.
 */
@Database(
    entities = [
        LinkCommandEntity::class,
        VoiceHistoryEntity::class,
        PushedItemEntity::class,
        PendingCommandEntity::class,
        NoteEntity::class,
        TodoEntity::class,
    ],
    version = AppDatabase.SCHEMA_VERSION,
    exportSchema = true,
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun linkCommandDao(): LinkCommandDao
    abstract fun voiceHistoryDao(): VoiceHistoryDao
    abstract fun pushedItemDao(): PushedItemDao
    abstract fun pendingCommandDao(): PendingCommandDao
    abstract fun noteDao(): NoteDao
    abstract fun todoDao(): TodoDao

    companion object {
        const val DB_NAME = "phantomshade.db"
        const val SCHEMA_VERSION = 2

        val MIGRATION_1_2: Migration = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `notes` (
                        `id` TEXT NOT NULL,
                        `content` TEXT NOT NULL,
                        `pinned` INTEGER NOT NULL,
                        `deleted` INTEGER NOT NULL,
                        `updatedAt` INTEGER NOT NULL,
                        `createdAt` INTEGER NOT NULL,
                        `syncedAt` INTEGER NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent(),
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_notes_updatedAt` ON `notes` (`updatedAt`)")
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_notes_pinned_updatedAt` ON `notes` (`pinned`, `updatedAt`)")

                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `todos` (
                        `id` TEXT NOT NULL,
                        `title` TEXT NOT NULL,
                        `done` INTEGER NOT NULL,
                        `dueAt` INTEGER,
                        `priority` INTEGER NOT NULL,
                        `deleted` INTEGER NOT NULL,
                        `updatedAt` INTEGER NOT NULL,
                        `createdAt` INTEGER NOT NULL,
                        `syncedAt` INTEGER NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent(),
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_todos_done_updatedAt` ON `todos` (`done`, `updatedAt`)")
                db.execSQL("CREATE INDEX IF NOT EXISTS `index_todos_updatedAt` ON `todos` (`updatedAt`)")
            }
        }

        val ALL_MIGRATIONS: Array<Migration> = arrayOf(MIGRATION_1_2)
    }
}

/**
 * Process-wide singleton holder for [AppDatabase] with pre-open downgrade safety (#68).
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
            DbDowngradeHelper.ensureRoomSchemaDowngrade(appCtx)
            return Room.databaseBuilder(appCtx, AppDatabase::class.java, AppDatabase.DB_NAME)
                .addMigrations(*AppDatabase.ALL_MIGRATIONS)
                .build()
                .also { instance = it }
        }
    }

    /** Safely closes the singleton before replacing `.db` during backup restore (#68). */
    fun closeForRestore() {
        synchronized(lock) {
            runCatching { instance?.close() }
            instance = null
        }
    }
}
