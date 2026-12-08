package com.hwanshen.phantomshade.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Clear
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.data.VoiceHistoryEntity
import com.hwanshen.phantomshade.link.LinkSecurityStore
import com.hwanshen.phantomshade.link.SyncedMacro
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.util.ShadePrefs

/**
 * #61 Full-screen Global Search Overlay across Settings (auto-expands folded items),
 * Notes, Todos, Voice/Link Commands, Paired PCs, and Synced Macros.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun GlobalSearchOverlay(
    state: AppStateHolder,
    notes: List<NoteEntity>,
    todos: List<TodoEntity>,
    voiceHistory: List<VoiceHistoryEntity>,
    shizukuInstalled: Boolean,
    onDismiss: () -> Unit,
    onNavigateToSetting: (entryId: String, category: SettingsCategory, expandAdvanced: Boolean) -> Unit,
    onOpenNotesTab: () -> Unit,
    onOpenSettingsTab: () -> Unit,
    onOpenPermissionHub: () -> Unit,
    onOpenLinkTab: () -> Unit,
    onRunMacro: (SyncedMacro) -> Unit,
) {
    val context = LocalContext.current
    var query by remember { mutableStateOf("") }
    var scope by remember { mutableStateOf(GlobalSearchEngine.SearchScope.ALL) }
    var recentSearches by remember { mutableStateOf(ShadePrefs.getRecentSearches(context)) }
    val focusRequester = remember { FocusRequester() }

    LaunchedEffect(Unit) {
        runCatching { focusRequester.requestFocus() }
    }

    val localizedSettings = SettingsCatalog.entries
        .filter { shizukuInstalled || it.id != SettingsCatalog.ID_SHIZUKU }
        .map { entry ->
            GlobalSearchEngine.SettingHit(
                id = entry.id,
                category = entry.category,
                title = stringResource(entry.titleRes),
                subtitle = stringResource(entry.subtitleRes),
                isFolded = SettingsCategoryRegistry.isFoldedByDefault(entry.id),
            )
        }

    val pairedHosts = remember { LinkSecurityStore.getPairedHosts(context) }
    val commandHits = remember(state.linkEvents.size, voiceHistory) {
        val fromRoom = voiceHistory.map {
            GlobalSearchEngine.CommandHit(
                text = it.transcript,
                timestampMs = it.recognizedAtMs,
                source = it.wakeWord,
            )
        }
        val fromEvents = state.linkEvents.take(40).mapIndexed { i, ev ->
            GlobalSearchEngine.CommandHit(
                text = ev,
                timestampMs = System.currentTimeMillis() - i,
                source = "link",
            )
        }
        fromRoom + fromEvents
    }

    val searchInput = remember(
        localizedSettings,
        notes,
        todos,
        commandHits,
        pairedHosts,
        state.syncedMacros.toList(),
    ) {
        GlobalSearchEngine.SearchInput(
            settings = localizedSettings,
            notes = notes,
            todos = todos,
            commands = commandHits,
            hosts = pairedHosts,
            macros = state.syncedMacros.toList(),
        )
    }

    val results = remember(query, scope, searchInput) {
        GlobalSearchEngine.search(query = query, scope = scope, input = searchInput)
    }

    fun recordCurrentQuery() {
        val trimmed = query.trim()
        if (trimmed.isNotEmpty()) {
            ShadePrefs.recordRecentSearch(context, trimmed)
            recentSearches = ShadePrefs.getRecentSearches(context)
        }
    }

    Surface(
        modifier = Modifier.fillMaxSize(),
        color = MaterialTheme.colorScheme.background.copy(alpha = 0.98f),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    placeholder = { Text(stringResource(R.string.search_global_placeholder)) },
                    leadingIcon = {
                        Icon(imageVector = Icons.Rounded.Search, contentDescription = null)
                    },
                    trailingIcon = {
                        if (query.isNotEmpty()) {
                            IconButton(onClick = { query = "" }) {
                                Icon(
                                    imageVector = Icons.Rounded.Clear,
                                    contentDescription = stringResource(R.string.common_cancel),
                                )
                            }
                        }
                    },
                    singleLine = true,
                    modifier = Modifier
                        .weight(1f)
                        .focusRequester(focusRequester),
                )
                IconButton(onClick = onDismiss) {
                    Icon(
                        imageVector = Icons.Rounded.Close,
                        contentDescription = stringResource(R.string.common_cancel),
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                val scopes = listOf(
                    GlobalSearchEngine.SearchScope.ALL to R.string.search_scope_all,
                    GlobalSearchEngine.SearchScope.SETTINGS to R.string.search_scope_settings,
                    GlobalSearchEngine.SearchScope.NOTES to R.string.search_scope_notes,
                    GlobalSearchEngine.SearchScope.COMMANDS to R.string.search_scope_commands,
                    GlobalSearchEngine.SearchScope.HOSTS to R.string.search_scope_hosts,
                )
                scopes.forEach { (itemScope, labelRes) ->
                    FilterChip(
                        selected = scope == itemScope,
                        onClick = { scope = itemScope },
                        label = { Text(stringResource(labelRes)) },
                    )
                }
            }

            if (query.isBlank()) {
                LazyColumn(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    if (recentSearches.isNotEmpty()) {
                        item {
                            GlassCard(verticalSpacing = 8.dp) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = stringResource(R.string.search_recent_title),
                                        style = MaterialTheme.typography.titleSmall,
                                        fontWeight = FontWeight.SemiBold,
                                    )
                                    TextButton(onClick = {
                                        ShadePrefs.clearRecentSearches(context)
                                        recentSearches = emptyList()
                                    }) {
                                        Text(stringResource(R.string.search_clear_all))
                                    }
                                }
                                FlowRow(
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    recentSearches.forEach { term ->
                                        AssistChip(
                                            onClick = { query = term },
                                            label = { Text(term) },
                                        )
                                    }
                                }
                            }
                        }
                    }

                    item {
                        GlassCard(verticalSpacing = 8.dp) {
                            Text(
                                text = stringResource(R.string.search_quick_actions),
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                            )
                            QuickJumpRow(
                                label = stringResource(R.string.search_quick_open_settings),
                                onClick = {
                                    onDismiss()
                                    onOpenSettingsTab()
                                },
                            )
                            HorizontalDivider()
                            QuickJumpRow(
                                label = stringResource(R.string.search_quick_open_notes),
                                onClick = {
                                    onDismiss()
                                    onOpenNotesTab()
                                },
                            )
                            HorizontalDivider()
                            QuickJumpRow(
                                label = stringResource(R.string.search_quick_open_perm_hub),
                                onClick = {
                                    onDismiss()
                                    onOpenPermissionHub()
                                },
                            )
                        }
                    }
                }
            } else if (results.isEmpty) {
                GlassCard(verticalSpacing = 8.dp) {
                    Text(
                        text = stringResource(R.string.search_empty_title, query.trim()),
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold,
                    )
                    Text(
                        text = stringResource(R.string.search_empty_hint),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            } else {
                LazyColumn(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    if (results.settingHits.isNotEmpty()) {
                        item {
                            SearchGroupHeader(
                                stringResource(R.string.search_group_settings, results.settingHits.size),
                            )
                        }
                        items(results.settingHits, key = { "set_${it.id}" }) { hit ->
                            GlassCard(
                                modifier = Modifier.clickable {
                                    recordCurrentQuery()
                                    onDismiss()
                                    onNavigateToSetting(hit.id, hit.category, hit.isFolded)
                                },
                                contentPadding = 12.dp,
                                verticalSpacing = 4.dp,
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Text(
                                        text = hit.title,
                                        style = MaterialTheme.typography.bodyLarge,
                                        fontWeight = FontWeight.Medium,
                                        modifier = Modifier.weight(1f),
                                    )
                                    if (hit.isFolded) {
                                        StatusPill(
                                            text = stringResource(R.string.search_folded_badge),
                                            tone = StatusTone.PENDING,
                                        )
                                    }
                                }
                                Text(
                                    text = "${stringResource(hit.category.titleRes)} · ${hit.subtitle}",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }

                    if (results.noteHits.isNotEmpty()) {
                        item {
                            SearchGroupHeader(
                                stringResource(R.string.search_group_notes, results.noteHits.size),
                            )
                        }
                        items(results.noteHits, key = { "note_${it.id}" }) { hit ->
                            GlassCard(
                                modifier = Modifier.clickable {
                                    recordCurrentQuery()
                                    onDismiss()
                                    onOpenNotesTab()
                                },
                                contentPadding = 12.dp,
                                verticalSpacing = 4.dp,
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = hit.content,
                                        style = MaterialTheme.typography.bodyMedium,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f),
                                    )
                                    if (hit.pinned) {
                                        Icon(
                                            imageVector = ShadeIcons.Pin,
                                            contentDescription = null,
                                            tint = MaterialTheme.colorScheme.primary,
                                            modifier = Modifier.size(16.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }

                    if (results.todoHits.isNotEmpty()) {
                        item {
                            SearchGroupHeader(
                                stringResource(R.string.search_group_todos, results.todoHits.size),
                            )
                        }
                        items(results.todoHits, key = { "todo_${it.id}" }) { hit ->
                            GlassCard(
                                modifier = Modifier.clickable {
                                    recordCurrentQuery()
                                    onDismiss()
                                    onOpenNotesTab()
                                },
                                contentPadding = 12.dp,
                                verticalSpacing = 4.dp,
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = hit.title,
                                        style = MaterialTheme.typography.bodyMedium,
                                        modifier = Modifier.weight(1f),
                                    )
                                    StatusPill(
                                        text = stringResource(
                                            if (hit.done) R.string.notes_filter_done else R.string.notes_filter_pending,
                                        ),
                                        tone = if (hit.done) StatusTone.OK else StatusTone.PENDING,
                                    )
                                }
                            }
                        }
                    }

                    if (results.commandHits.isNotEmpty()) {
                        item {
                            SearchGroupHeader(
                                stringResource(R.string.search_group_commands, results.commandHits.size),
                            )
                        }
                        items(results.commandHits.indices.toList()) { idx ->
                            val hit = results.commandHits[idx]
                            GlassCard(
                                modifier = Modifier.clickable {
                                    recordCurrentQuery()
                                    onDismiss()
                                    onOpenLinkTab()
                                },
                                contentPadding = 12.dp,
                                verticalSpacing = 2.dp,
                            ) {
                                Text(
                                    text = hit.text,
                                    style = MaterialTheme.typography.bodyMedium,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }

                    if (results.hostOrMacroHits.isNotEmpty()) {
                        item {
                            SearchGroupHeader(
                                stringResource(R.string.search_group_hosts, results.hostOrMacroHits.size),
                            )
                        }
                        items(results.hostOrMacroHits.indices.toList()) { idx ->
                            val hit = results.hostOrMacroHits[idx]
                            GlassCard(
                                modifier = Modifier.clickable {
                                    recordCurrentQuery()
                                    if (hit.isMacro && hit.macroTrigger != null) {
                                        onRunMacro(
                                            SyncedMacro(
                                                id = hit.title,
                                                label = hit.title,
                                                trigger = hit.macroTrigger,
                                            ),
                                        )
                                    } else {
                                        onOpenLinkTab()
                                    }
                                    onDismiss()
                                },
                                contentPadding = 12.dp,
                                verticalSpacing = 2.dp,
                            ) {
                                Text(
                                    text = hit.title,
                                    style = MaterialTheme.typography.bodyLarge,
                                    fontWeight = FontWeight.Medium,
                                )
                                Text(
                                    text = hit.subtitle,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SearchGroupHeader(title: String) {
    Text(
        text = title,
        style = MaterialTheme.typography.labelLarge,
        fontWeight = FontWeight.SemiBold,
        color = MaterialTheme.colorScheme.primary,
        modifier = Modifier.padding(top = 4.dp),
    )
}

@Composable
private fun QuickJumpRow(
    label: String,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp, horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Icon(
            imageVector = Icons.Rounded.KeyboardArrowRight,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}
