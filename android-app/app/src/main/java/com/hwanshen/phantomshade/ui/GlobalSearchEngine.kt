package com.hwanshen.phantomshade.ui

import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.link.LinkSecurityStore
import com.hwanshen.phantomshade.link.SyncedMacro

/**
 * Pure-JVM cross-module search engine for #61 Global Search Overlay.
 * Indexes Settings (including folded Advanced settings), Synced Notes, Synced Todos,
 * Recent Commands & Voice History, Paired PCs, and Synced Macros.
 */
object GlobalSearchEngine {

    enum class SearchScope {
        ALL,
        SETTINGS,
        NOTES,
        COMMANDS,
        HOSTS,
    }

    data class SettingHit(
        val id: String,
        val category: SettingsCategory,
        val title: String,
        val subtitle: String,
        val isFolded: Boolean,
    )

    data class NoteHit(
        val id: String,
        val content: String,
        val pinned: Boolean,
    )

    data class TodoHit(
        val id: String,
        val title: String,
        val done: Boolean,
    )

    data class CommandHit(
        val text: String,
        val timestampMs: Long,
        val source: String,
    )

    data class HostOrMacroHit(
        val title: String,
        val subtitle: String,
        val isMacro: Boolean,
        val macroTrigger: String? = null,
    )

    data class SearchInput(
        val settings: List<SettingHit> = emptyList(),
        val notes: List<NoteEntity> = emptyList(),
        val todos: List<TodoEntity> = emptyList(),
        val commands: List<CommandHit> = emptyList(),
        val hosts: List<LinkSecurityStore.PairedHost> = emptyList(),
        val macros: List<SyncedMacro> = emptyList(),
    )

    data class SearchResults(
        val settingHits: List<SettingHit> = emptyList(),
        val noteHits: List<NoteHit> = emptyList(),
        val todoHits: List<TodoHit> = emptyList(),
        val commandHits: List<CommandHit> = emptyList(),
        val hostOrMacroHits: List<HostOrMacroHit> = emptyList(),
    ) {
        val isEmpty: Boolean
            get() = settingHits.isEmpty() &&
                noteHits.isEmpty() &&
                todoHits.isEmpty() &&
                commandHits.isEmpty() &&
                hostOrMacroHits.isEmpty()

        val totalCount: Int
            get() = settingHits.size + noteHits.size + todoHits.size + commandHits.size + hostOrMacroHits.size
    }

    fun search(
        query: String,
        scope: SearchScope,
        input: SearchInput,
        limitPerGroup: Int = 6,
    ): SearchResults {
        val tokens = query.trim().lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (tokens.isEmpty()) return SearchResults()

        val includeSettings = scope == SearchScope.ALL || scope == SearchScope.SETTINGS
        val includeNotes = scope == SearchScope.ALL || scope == SearchScope.NOTES
        val includeCommands = scope == SearchScope.ALL || scope == SearchScope.COMMANDS
        val includeHosts = scope == SearchScope.ALL || scope == SearchScope.HOSTS

        val matchingSettings = if (includeSettings) {
            val matchedIds = SettingsCatalog.filterMatchingIds(
                query = query,
                extraLabels = input.settings.associate { it.id to "${it.title} ${it.subtitle}" },
            )
            input.settings.filter { hit ->
                hit.id in matchedIds || matchesAllTokens("${hit.title} ${hit.subtitle}", tokens)
            }.take(limitPerGroup)
        } else {
            emptyList()
        }

        val matchingNotes = if (includeNotes) {
            input.notes
                .asSequence()
                .filter { !it.deleted && matchesAllTokens(it.content, tokens) }
                .take(limitPerGroup)
                .map { NoteHit(it.id, it.content, it.pinned) }
                .toList()
        } else {
            emptyList()
        }

        val matchingTodos = if (includeNotes) {
            input.todos
                .asSequence()
                .filter { !it.deleted && matchesAllTokens(it.title, tokens) }
                .take(limitPerGroup)
                .map { TodoHit(it.id, it.title, it.done) }
                .toList()
        } else {
            emptyList()
        }

        val matchingCommands = if (includeCommands) {
            input.commands
                .asSequence()
                .filter { matchesAllTokens("${it.text} ${it.source}", tokens) }
                .distinctBy { it.text }
                .take(limitPerGroup)
                .toList()
        } else {
            emptyList()
        }

        val matchingHostsOrMacros = if (includeHosts) {
            val hostHits = input.hosts
                .asSequence()
                .filter { matchesAllTokens("${it.host} ${it.name}", tokens) }
                .map {
                    HostOrMacroHit(
                        title = it.name.ifBlank { it.host },
                        subtitle = it.host,
                        isMacro = false,
                    )
                }
            val macroHits = input.macros
                .asSequence()
                .filter { matchesAllTokens("${it.label} ${it.trigger}", tokens) }
                .map {
                    HostOrMacroHit(
                        title = it.label,
                        subtitle = it.trigger,
                        isMacro = true,
                        macroTrigger = it.trigger,
                    )
                }
            (hostHits + macroHits).take(limitPerGroup).toList()
        } else {
            emptyList()
        }

        return SearchResults(
            settingHits = matchingSettings,
            noteHits = matchingNotes,
            todoHits = matchingTodos,
            commandHits = matchingCommands,
            hostOrMacroHits = matchingHostsOrMacros,
        )
    }

    private fun matchesAllTokens(haystack: String, tokens: List<String>): Boolean {
        val lower = haystack.lowercase()
        return tokens.all { lower.contains(it) }
    }
}
