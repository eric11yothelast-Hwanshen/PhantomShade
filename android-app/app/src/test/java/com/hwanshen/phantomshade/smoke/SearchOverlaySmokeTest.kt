package com.hwanshen.phantomshade.smoke

import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.link.HostCandidate
import com.hwanshen.phantomshade.link.SyncedMacro
import com.hwanshen.phantomshade.ui.GlobalSearchEngine
import com.hwanshen.phantomshade.ui.GlobalSearchEngine.SearchInput
import com.hwanshen.phantomshade.ui.GlobalSearchEngine.SearchScope
import com.hwanshen.phantomshade.ui.SettingsCategory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #61 Global search overlay smoke test (pure JVM, CI-safe).
 * Covers cross-module grouping, scope filtering and the empty-query state.
 */
class SearchOverlaySmokeTest {

    private val input = SearchInput(
        settings = listOf(
            GlobalSearchEngine.SettingHit(
                id = "smoke_setting",
                category = SettingsCategory.NOTIF_DND,
                title = "Voice Do Not Disturb",
                subtitle = "Silence spoken replies",
                isFolded = true,
            ),
        ),
        notes = listOf(
            NoteEntity(id = "note-1", content = "Weekly voice memo draft", updatedAt = 100L),
            NoteEntity(id = "note-2", content = "Grocery list", updatedAt = 100L),
        ),
        todos = listOf(
            TodoEntity(id = "todo-1", title = "Record voice intro", updatedAt = 100L),
        ),
        commands = listOf(
            GlobalSearchEngine.CommandHit(text = "open voice settings", timestampMs = 123L, source = "voice"),
        ),
        hosts = listOf(
            HostCandidate(host = "192.168.1.20", port = 8765, name = "Studio PC"),
        ),
        macros = listOf(
            SyncedMacro(id = "macro-1", label = "Build and Test", trigger = "/build"),
        ),
    )

    @Test
    fun blankQueryReturnsEmptyResults() {
        val results = GlobalSearchEngine.search(query = "   ", scope = SearchScope.ALL, input = input)
        assertTrue(results.isEmpty)
        assertEquals(0, results.totalCount)
    }

    @Test
    fun voiceQueryGroupsSettingsNotesTodosAndCommands() {
        val results = GlobalSearchEngine.search(query = "voice", scope = SearchScope.ALL, input = input)
        assertEquals(1, results.settingHits.size)
        assertEquals(1, results.noteHits.size)
        assertEquals("note-1", results.noteHits.first().id)
        assertEquals(1, results.todoHits.size)
        assertEquals(1, results.commandHits.size)
    }

    @Test
    fun hostAndMacroResultsAreGroupedTogether() {
        val hostResults = GlobalSearchEngine.search(query = "studio", scope = SearchScope.HOSTS, input = input)
        assertEquals(1, hostResults.hostOrMacroHits.size)
        assertEquals(false, hostResults.hostOrMacroHits.first().isMacro)
        assertEquals("Studio PC", hostResults.hostOrMacroHits.first().title)

        val macroResults = GlobalSearchEngine.search(query = "build", scope = SearchScope.HOSTS, input = input)
        assertEquals(1, macroResults.hostOrMacroHits.size)
        assertTrue(macroResults.hostOrMacroHits.first().isMacro)
        assertEquals("/build", macroResults.hostOrMacroHits.first().macroTrigger)
    }

    @Test
    fun scopeFilterExcludesOtherModules() {
        val results = GlobalSearchEngine.search(query = "voice", scope = SearchScope.NOTES, input = input)
        assertEquals(0, results.settingHits.size)
        assertEquals(0, results.commandHits.size)
        assertEquals(1, results.noteHits.size)
    }
}
