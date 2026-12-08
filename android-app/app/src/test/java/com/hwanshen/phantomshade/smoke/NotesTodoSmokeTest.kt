package com.hwanshen.phantomshade.smoke

import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.NotesTodoSyncEngine
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.link.RemoteNoteDto
import com.hwanshen.phantomshade.link.RemoteTodoDto
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #66 Notes/Todo bidirectional sync smoke test (pure JVM, CI-safe).
 * Covers last-write-wins conflict resolution, priority clamping and Protocol v2 payload shape.
 */
class NotesTodoSmokeTest {

    @Test
    fun incomingNoteCreatesLocalCopy() {
        val merged = NotesTodoSyncEngine.mergeNote(
            local = null,
            remote = RemoteNoteDto(id = "n1", content = "hello", pinned = true, updatedAt = 50L),
        )
        assertEquals("n1", merged.id)
        assertEquals("hello", merged.content)
        assertTrue(merged.pinned)
        assertEquals(50L, merged.syncedAt)
    }

    @Test
    fun newerRemoteWinsAndOlderRemoteIsDropped() {
        val local = NoteEntity(id = "n1", content = "local", pinned = false, updatedAt = 200L)

        val newerRemote = RemoteNoteDto(id = "n1", content = "remote-new", pinned = true, updatedAt = 300L)
        val overwritten = NotesTodoSyncEngine.mergeNote(local, newerRemote)
        assertEquals("remote-new", overwritten.content)
        assertTrue(overwritten.pinned)
        assertEquals(300L, overwritten.updatedAt)

        val olderRemote = RemoteNoteDto(id = "n1", content = "remote-old", pinned = true, updatedAt = 100L)
        val kept = NotesTodoSyncEngine.mergeNote(local, olderRemote)
        assertSame(local, kept)
        assertEquals("local", kept.content)
    }

    @Test
    fun todoPriorityIsClampedToValidRange() {
        val high = NotesTodoSyncEngine.mergeTodo(
            local = null,
            remote = RemoteTodoDto(
                id = "t1",
                title = "ship",
                done = false,
                dueAt = 99L,
                priority = 9,
                updatedAt = 10L,
            ),
        )
        assertEquals(TodoEntity.PRIORITY_HIGH, high.priority)

        val low = NotesTodoSyncEngine.mergeTodo(
            local = null,
            remote = RemoteTodoDto(
                id = "t2",
                title = "later",
                done = true,
                dueAt = null,
                priority = -4,
                updatedAt = 10L,
            ),
        )
        assertEquals(TodoEntity.PRIORITY_LOW, low.priority)
        assertNull(low.dueAt)
        assertTrue(low.done)
    }

    @Test
    fun serializedPayloadsMatchProtocolV2Shape() {
        val notesJson = NotesTodoSyncEngine.serializeNotesSyncData(
            notes = listOf(NoteEntity(id = "n1", content = "synced", pinned = true, updatedAt = 7L)),
            revision = 3L,
            full = true,
        )
        assertEquals(3L, notesJson.getLong("revision"))
        assertTrue(notesJson.getBoolean("full"))
        val note = notesJson.getJSONArray("notes").getJSONObject(0)
        assertEquals("n1", note.getString("id"))
        assertEquals("synced", note.getString("content"))
        assertTrue(note.getBoolean("pinned"))
        assertFalse(note.getBoolean("deleted"))

        val todosJson = NotesTodoSyncEngine.serializeTodoSyncData(
            todos = listOf(TodoEntity(id = "t1", title = "task", updatedAt = 8L)),
            revision = 4L,
            full = false,
        )
        val todo = todosJson.getJSONArray("todos").getJSONObject(0)
        assertEquals("t1", todo.getString("id"))
        assertEquals(TodoEntity.PRIORITY_NORMAL, todo.getInt("priority"))
        assertEquals(JSONObject.NULL, todo.get("dueAt"))
    }
}
