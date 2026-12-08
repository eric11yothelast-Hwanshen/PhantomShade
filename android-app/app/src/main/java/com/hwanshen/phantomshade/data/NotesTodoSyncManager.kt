package com.hwanshen.phantomshade.data

import android.content.Context
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.link.MsgTypeV2
import com.hwanshen.phantomshade.link.ProtocolParser
import com.hwanshen.phantomshade.link.RemoteNoteDto
import com.hwanshen.phantomshade.link.RemoteTodoDto
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.widget.WidgetUpdater
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * Pure-JVM LWW (last-write-wins by updatedAt) merge & Protocol v2 payload builders for #66.
 */
object NotesTodoSyncEngine {

    fun mergeNote(local: NoteEntity?, remote: RemoteNoteDto): NoteEntity {
        if (local == null) {
            return NoteEntity(
                id = remote.id,
                content = remote.content,
                pinned = remote.pinned,
                deleted = remote.deleted,
                updatedAt = remote.updatedAt,
                createdAt = remote.updatedAt,
                syncedAt = remote.updatedAt,
            )
        }
        return if (remote.updatedAt > local.updatedAt) {
            local.copy(
                content = remote.content,
                pinned = remote.pinned,
                deleted = remote.deleted,
                updatedAt = remote.updatedAt,
                syncedAt = remote.updatedAt,
            )
        } else {
            local
        }
    }

    fun mergeTodo(local: TodoEntity?, remote: RemoteTodoDto): TodoEntity {
        if (local == null) {
            return TodoEntity(
                id = remote.id,
                title = remote.title,
                done = remote.done,
                dueAt = remote.dueAt,
                priority = remote.priority.coerceIn(0, 2),
                deleted = remote.deleted,
                updatedAt = remote.updatedAt,
                createdAt = remote.updatedAt,
                syncedAt = remote.updatedAt,
            )
        }
        return if (remote.updatedAt > local.updatedAt) {
            local.copy(
                title = remote.title,
                done = remote.done,
                dueAt = remote.dueAt,
                priority = remote.priority.coerceIn(0, 2),
                deleted = remote.deleted,
                updatedAt = remote.updatedAt,
                syncedAt = remote.updatedAt,
            )
        } else {
            local
        }
    }

    /** Serializes to `notes.sync` data schema matching `shared-protocol/PROTOCOL.md` Section 4. */
    fun serializeNotesSyncData(
        notes: List<NoteEntity>,
        revision: Long,
        full: Boolean,
    ): JSONObject {
        val arr = JSONArray()
        for (n in notes) {
            arr.put(
                JSONObject().apply {
                    put("id", n.id)
                    put("content", n.content)
                    put("pinned", n.pinned)
                    put("deleted", n.deleted)
                    put("updatedAt", n.updatedAt)
                },
            )
        }
        return JSONObject()
            .put("notes", arr)
            .put("revision", revision)
            .put("full", full)
    }

    /** Serializes to `todo.sync` data schema matching `shared-protocol/PROTOCOL.md` Section 4. */
    fun serializeTodoSyncData(
        todos: List<TodoEntity>,
        revision: Long,
        full: Boolean,
    ): JSONObject {
        val arr = JSONArray()
        for (t in todos) {
            arr.put(
                JSONObject().apply {
                    put("id", t.id)
                    put("title", t.title)
                    put("done", t.done)
                    if (t.dueAt != null) put("dueAt", t.dueAt) else put("dueAt", JSONObject.NULL)
                    put("priority", t.priority)
                    put("deleted", t.deleted)
                    put("updatedAt", t.updatedAt)
                },
            )
        }
        return JSONObject()
            .put("todos", arr)
            .put("revision", revision)
            .put("full", full)
    }
}

/**
 * #66 Room-backed Notes & Todo bidirectional sync manager with offline queue in `pending_commands`.
 */
class NotesTodoSyncManager(
    context: Context,
    private val linkClient: LinkClient,
) {
    private val appCtx = context.applicationContext
    private val db: AppDatabase = AppDatabaseHolder.db(appCtx)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    fun attachHandlers() {
        linkClient.registerHandler(MsgTypeV2.NOTES_SYNC.wire) { env ->
            onIncomingNotesSync(env.data)
        }
        linkClient.registerHandler(MsgTypeV2.TODO_SYNC.wire) { env ->
            onIncomingTodoSync(env.data)
        }
        linkClient.setOnReconnected {
            flushOfflineQueue()
            pushSnapshotNow()
        }
    }

    suspend fun saveNote(
        id: String? = null,
        content: String,
        pinned: Boolean = false,
    ): NoteEntity {
        val clean = content.trim()
        val now = System.currentTimeMillis()
        val existing = id?.let { db.noteDao().findById(it) }
        val entity = NoteEntity(
            id = existing?.id ?: (id ?: UUID.randomUUID().toString()),
            content = clean,
            pinned = pinned,
            deleted = false,
            updatedAt = now,
            createdAt = existing?.createdAt ?: now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.noteDao().upsert(entity)
        enqueueOrSendNotes(listOf(entity), full = false)
        return entity
    }

    suspend fun toggleNotePinned(note: NoteEntity) {
        val now = System.currentTimeMillis()
        val updated = note.copy(
            pinned = !note.pinned,
            updatedAt = now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.noteDao().upsert(updated)
        enqueueOrSendNotes(listOf(updated), full = false)
    }

    suspend fun deleteNote(note: NoteEntity) {
        val now = System.currentTimeMillis()
        val tombstone = note.copy(
            deleted = true,
            updatedAt = now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.noteDao().upsert(tombstone)
        enqueueOrSendNotes(listOf(tombstone), full = false)
    }

    suspend fun saveTodo(
        id: String? = null,
        title: String,
        priority: Int = TodoEntity.PRIORITY_NORMAL,
        dueAt: Long? = null,
        done: Boolean = false,
    ): TodoEntity {
        val clean = title.trim()
        val now = System.currentTimeMillis()
        val existing = id?.let { db.todoDao().findById(it) }
        val entity = TodoEntity(
            id = existing?.id ?: (id ?: UUID.randomUUID().toString()),
            title = clean,
            done = done,
            dueAt = dueAt,
            priority = priority.coerceIn(0, 2),
            deleted = false,
            updatedAt = now,
            createdAt = existing?.createdAt ?: now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.todoDao().upsert(entity)
        WidgetUpdater.scheduleRefresh(appCtx)
        enqueueOrSendTodos(listOf(entity), full = false)
        return entity
    }

    suspend fun toggleTodoDone(todo: TodoEntity) {
        val now = System.currentTimeMillis()
        val updated = todo.copy(
            done = !todo.done,
            updatedAt = now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.todoDao().upsert(updated)
        WidgetUpdater.scheduleRefresh(appCtx)
        enqueueOrSendTodos(listOf(updated), full = false)
    }

    suspend fun deleteTodo(todo: TodoEntity) {
        val now = System.currentTimeMillis()
        val tombstone = todo.copy(
            deleted = true,
            updatedAt = now,
            syncedAt = if (linkClient.connected) now else 0L,
        )
        db.todoDao().upsert(tombstone)
        WidgetUpdater.scheduleRefresh(appCtx)
        enqueueOrSendTodos(listOf(tombstone), full = false)
    }

    fun pushSnapshotNow() {
        scope.launch {
            val notes = db.noteDao().getAllIncludingDeleted()
            val todos = db.todoDao().getAllIncludingDeleted()
            enqueueOrSendNotes(notes, full = true)
            enqueueOrSendTodos(todos, full = true)
        }
    }

    suspend fun pendingQueueCount(): Int = db.pendingCommandDao().count()

    private suspend fun enqueueOrSendNotes(notes: List<NoteEntity>, full: Boolean) {
        val rev = ShadePrefs.getNotesRevision(appCtx) + 1L
        ShadePrefs.setNotesRevision(appCtx, rev)
        val data = NotesTodoSyncEngine.serializeNotesSyncData(notes, rev, full)
        val sent = if (linkClient.connected) {
            linkClient.sendEnvelope(MsgTypeV2.NOTES_SYNC.wire, data)
        } else {
            false
        }
        if (!sent) {
            db.pendingCommandDao().enqueue(
                PendingCommandEntity(
                    commandType = MsgTypeV2.NOTES_SYNC.wire,
                    payloadJson = data.toString(),
                    createdAtMs = System.currentTimeMillis(),
                ),
            )
        }
    }

    private suspend fun enqueueOrSendTodos(todos: List<TodoEntity>, full: Boolean) {
        val rev = ShadePrefs.getTodoRevision(appCtx) + 1L
        ShadePrefs.setTodoRevision(appCtx, rev)
        val data = NotesTodoSyncEngine.serializeTodoSyncData(todos, rev, full)
        val sent = if (linkClient.connected) {
            linkClient.sendEnvelope(MsgTypeV2.TODO_SYNC.wire, data)
        } else {
            false
        }
        if (!sent) {
            db.pendingCommandDao().enqueue(
                PendingCommandEntity(
                    commandType = MsgTypeV2.TODO_SYNC.wire,
                    payloadJson = data.toString(),
                    createdAtMs = System.currentTimeMillis(),
                ),
            )
        }
    }

    fun onIncomingNotesSync(data: JSONObject) {
        scope.launch {
            val payload = ProtocolParser.parseNotesSync(data)
            val merged = mutableListOf<NoteEntity>()
            for (remote in payload.notes) {
                val local = db.noteDao().findById(remote.id)
                val next = NotesTodoSyncEngine.mergeNote(local, remote)
                if (next != local) {
                    merged.add(next)
                }
            }
            if (merged.isNotEmpty()) {
                db.noteDao().upsertAll(merged)
            }
            if (payload.revision > ShadePrefs.getNotesRevision(appCtx)) {
                ShadePrefs.setNotesRevision(appCtx, payload.revision)
            }
        }
    }

    fun onIncomingTodoSync(data: JSONObject) {
        scope.launch {
            val payload = ProtocolParser.parseTodoSync(data)
            val merged = mutableListOf<TodoEntity>()
            for (remote in payload.todos) {
                val local = db.todoDao().findById(remote.id)
                val next = NotesTodoSyncEngine.mergeTodo(local, remote)
                if (next != local) {
                    merged.add(next)
                }
            }
            if (merged.isNotEmpty()) {
                db.todoDao().upsertAll(merged)
                WidgetUpdater.scheduleRefresh(appCtx)
            }
            if (payload.revision > ShadePrefs.getTodoRevision(appCtx)) {
                ShadePrefs.setTodoRevision(appCtx, payload.revision)
            }
        }
    }

    fun flushOfflineQueue() {
        scope.launch {
            if (!linkClient.connected) return@launch
            val batch = db.pendingCommandDao().peekBatch(50)
            for (item in batch) {
                val data = runCatching { JSONObject(item.payloadJson) }.getOrNull()
                if (data == null) {
                    db.pendingCommandDao().deleteById(item.id)
                    continue
                }
                val ok = linkClient.sendEnvelope(item.commandType, data)
                if (ok) {
                    db.pendingCommandDao().deleteById(item.id)
                } else {
                    db.pendingCommandDao().incrementRetry(item.id)
                    break
                }
            }
        }
    }
}
