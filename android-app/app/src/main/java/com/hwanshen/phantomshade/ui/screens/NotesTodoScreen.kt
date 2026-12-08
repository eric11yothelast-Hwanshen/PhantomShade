package com.hwanshen.phantomshade.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.components.SwipeToRevealRow
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import kotlinx.coroutines.launch

private enum class TodoFilter { ALL, OPEN, DONE }

/**
 * #66 Cross-device Bidirectional Notes & Todos screen:
 * - Room storage + realtime `notes.sync` / `todo.sync` with offline queue
 * - SwipeToRevealRow actions (Pin / Done / Reopen / Delete)
 * - Priority pills and Add / Edit modal dialogs
 */
@Composable
fun NotesTodoScreen(
    state: AppStateHolder,
    notes: List<NoteEntity>,
    todos: List<TodoEntity>,
    offlineQueueCount: Int,
    onRefreshMetrics: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    var subTab by remember { mutableIntStateOf(0) } // 0 = Todos, 1 = Notes
    var todoFilter by remember { mutableStateOf(TodoFilter.ALL) }

    var editingTodo by remember { mutableStateOf<TodoEntity?>(null) }
    var showAddTodo by remember { mutableStateOf(false) }

    var editingNote by remember { mutableStateOf<NoteEntity?>(null) }
    var showAddNote by remember { mutableStateOf(false) }

    var revealedTodoId by remember { mutableStateOf<String?>(null) }
    var revealedNoteId by remember { mutableStateOf<String?>(null) }

    val openTodosCount = remember(todos) { todos.count { !it.done } }
    val filteredTodos = remember(todos, todoFilter) {
        when (todoFilter) {
            TodoFilter.ALL -> todos
            TodoFilter.OPEN -> todos.filter { !it.done }
            TodoFilter.DONE -> todos.filter { it.done }
        }
    }

    Box(modifier = modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                StatusPill(
                    text = if (state.connected) {
                        stringResource(R.string.notes_sync_connected)
                    } else {
                        stringResource(R.string.notes_sync_offline_queued, offlineQueueCount)
                    },
                    tone = if (state.connected) StatusTone.OK else StatusTone.PENDING,
                )
                IconButton(
                    onClick = {
                        state.notesTodoSync.pushSnapshotNow()
                        onRefreshMetrics()
                    },
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Refresh,
                        contentDescription = stringResource(R.string.notes_sync_btn),
                    )
                }
            }

            SegmentedSelector(
                options = listOf(
                    stringResource(R.string.notes_tab_todos, openTodosCount),
                    stringResource(R.string.notes_tab_notes, notes.size),
                ),
                selectedIndex = subTab,
                onSelect = { subTab = it },
            )

            if (subTab == 0) {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    FilterChip(
                        selected = todoFilter == TodoFilter.ALL,
                        onClick = { todoFilter = TodoFilter.ALL },
                        label = { Text(stringResource(R.string.notes_filter_all)) },
                    )
                    FilterChip(
                        selected = todoFilter == TodoFilter.OPEN,
                        onClick = { todoFilter = TodoFilter.OPEN },
                        label = { Text(stringResource(R.string.notes_filter_pending)) },
                    )
                    FilterChip(
                        selected = todoFilter == TodoFilter.DONE,
                        onClick = { todoFilter = TodoFilter.DONE },
                        label = { Text(stringResource(R.string.notes_filter_done)) },
                    )
                }

                if (filteredTodos.isEmpty()) {
                    GlassCard(verticalSpacing = 6.dp) {
                        Text(
                            text = stringResource(R.string.notes_empty_todos_title),
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            text = stringResource(R.string.notes_empty_todos_desc),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(bottom = 148.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        items(filteredTodos, key = { it.id }) { todo ->
                            SwipeToRevealRow(
                                revealed = revealedTodoId == todo.id,
                                onReveal = { revealedTodoId = todo.id },
                                onCollapse = { if (revealedTodoId == todo.id) revealedTodoId = null },
                                revealDistance = 108.dp,
                                actions = {
                                    IconButton(
                                        onClick = {
                                            revealedTodoId = null
                                            scope.launch {
                                                state.notesTodoSync.toggleTodoDone(todo)
                                                onRefreshMetrics()
                                            }
                                        },
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.Check,
                                            tint = semantic.statusOk,
                                            contentDescription = stringResource(
                                                if (todo.done) R.string.notes_action_reopen else R.string.notes_action_done,
                                            ),
                                        )
                                    }
                                    IconButton(
                                        onClick = {
                                            revealedTodoId = null
                                            scope.launch {
                                                state.notesTodoSync.deleteTodo(todo)
                                                onRefreshMetrics()
                                            }
                                        },
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.Delete,
                                            tint = MaterialTheme.colorScheme.error,
                                            contentDescription = stringResource(R.string.notes_action_delete),
                                        )
                                    }
                                },
                            ) {
                                GlassCard(
                                    modifier = Modifier.clickable { editingTodo = todo },
                                    contentPadding = 12.dp,
                                    verticalSpacing = 4.dp,
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Checkbox(
                                            checked = todo.done,
                                            onCheckedChange = {
                                                scope.launch {
                                                    state.notesTodoSync.toggleTodoDone(todo)
                                                    onRefreshMetrics()
                                                }
                                            },
                                        )
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = todo.title,
                                                style = MaterialTheme.typography.bodyLarge,
                                                textDecoration = if (todo.done) TextDecoration.LineThrough else null,
                                                color = if (todo.done) {
                                                    MaterialTheme.colorScheme.onSurfaceVariant
                                                } else {
                                                    MaterialTheme.colorScheme.onSurface
                                                },
                                            )
                                        }
                                        val prioRes = when (todo.priority) {
                                            TodoEntity.PRIORITY_HIGH -> R.string.notes_priority_high
                                            TodoEntity.PRIORITY_LOW -> R.string.notes_priority_low
                                            else -> R.string.notes_priority_normal
                                        }
                                        val prioTone = when (todo.priority) {
                                            TodoEntity.PRIORITY_HIGH -> StatusTone.ERROR
                                            TodoEntity.PRIORITY_LOW -> StatusTone.IDLE
                                            else -> StatusTone.PENDING
                                        }
                                        StatusPill(text = stringResource(prioRes), tone = prioTone)
                                    }
                                }
                            }
                        }
                    }
                }
            } else {
                if (notes.isEmpty()) {
                    GlassCard(verticalSpacing = 6.dp) {
                        Text(
                            text = stringResource(R.string.notes_empty_notes_title),
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            text = stringResource(R.string.notes_empty_notes_desc),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                } else {
                    LazyColumn(
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(bottom = 148.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        items(notes, key = { it.id }) { note ->
                            SwipeToRevealRow(
                                revealed = revealedNoteId == note.id,
                                onReveal = { revealedNoteId = note.id },
                                onCollapse = { if (revealedNoteId == note.id) revealedNoteId = null },
                                revealDistance = 108.dp,
                                actions = {
                                    IconButton(
                                        onClick = {
                                            revealedNoteId = null
                                            scope.launch {
                                                state.notesTodoSync.toggleNotePinned(note)
                                                onRefreshMetrics()
                                            }
                                        },
                                    ) {
                                        Icon(
                                            imageVector = ShadeIcons.Pin,
                                            tint = MaterialTheme.colorScheme.primary,
                                            contentDescription = stringResource(
                                                if (note.pinned) R.string.notes_action_unpin else R.string.notes_action_pin,
                                            ),
                                        )
                                    }
                                    IconButton(
                                        onClick = {
                                            revealedNoteId = null
                                            scope.launch {
                                                state.notesTodoSync.deleteNote(note)
                                                onRefreshMetrics()
                                            }
                                        },
                                    ) {
                                        Icon(
                                            imageVector = Icons.Rounded.Delete,
                                            tint = MaterialTheme.colorScheme.error,
                                            contentDescription = stringResource(R.string.notes_action_delete),
                                        )
                                    }
                                },
                            ) {
                                GlassCard(
                                    modifier = Modifier.clickable { editingNote = note },
                                    contentPadding = 12.dp,
                                    verticalSpacing = 6.dp,
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.Top,
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                    ) {
                                        Text(
                                            text = note.content,
                                            style = MaterialTheme.typography.bodyMedium,
                                            color = MaterialTheme.colorScheme.onSurface,
                                            maxLines = 4,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f),
                                        )
                                        if (note.pinned) {
                                            Spacer(Modifier.width(8.dp))
                                            StatusPill(
                                                text = stringResource(R.string.notes_pinned_badge),
                                                tone = StatusTone.OK,
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        FloatingActionButton(
            onClick = {
                if (subTab == 0) showAddTodo = true else showAddNote = true
            },
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(end = 20.dp, bottom = 104.dp),
        ) {
            Icon(
                imageVector = Icons.Rounded.Add,
                contentDescription = stringResource(
                    if (subTab == 0) R.string.notes_add_todo else R.string.notes_add_note,
                ),
            )
        }
    }

    if (showAddTodo || editingTodo != null) {
        val target = editingTodo
        TodoEditorDialog(
            initialTitle = target?.title.orEmpty(),
            initialPriority = target?.priority ?: TodoEntity.PRIORITY_NORMAL,
            onDismiss = {
                showAddTodo = false
                editingTodo = null
            },
            onSave = { title, priority ->
                scope.launch {
                    state.notesTodoSync.saveTodo(
                        id = target?.id,
                        title = title,
                        priority = priority,
                        dueAt = target?.dueAt,
                        done = target?.done ?: false,
                    )
                    onRefreshMetrics()
                }
                showAddTodo = false
                editingTodo = null
            },
        )
    }

    if (showAddNote || editingNote != null) {
        val target = editingNote
        NoteEditorDialog(
            initialContent = target?.content.orEmpty(),
            initialPinned = target?.pinned ?: false,
            onDismiss = {
                showAddNote = false
                editingNote = null
            },
            onSave = { content, pinned ->
                scope.launch {
                    state.notesTodoSync.saveNote(
                        id = target?.id,
                        content = content,
                        pinned = pinned,
                    )
                    onRefreshMetrics()
                }
                showAddNote = false
                editingNote = null
            },
        )
    }
}

@Composable
private fun TodoEditorDialog(
    initialTitle: String,
    initialPriority: Int,
    onDismiss: () -> Unit,
    onSave: (title: String, priority: Int) -> Unit,
) {
    var title by remember { mutableStateOf(initialTitle) }
    var priority by remember { mutableIntStateOf(initialPriority) }
    val priorityLabels = listOf(
        stringResource(R.string.notes_priority_low),
        stringResource(R.string.notes_priority_normal),
        stringResource(R.string.notes_priority_high),
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.notes_dialog_todo_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    placeholder = { Text(stringResource(R.string.notes_dialog_todo_hint)) },
                    singleLine = false,
                    maxLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    text = stringResource(R.string.notes_priority_label),
                    style = MaterialTheme.typography.labelMedium,
                )
                SegmentedSelector(
                    options = priorityLabels,
                    selectedIndex = priority.coerceIn(0, 2),
                    onSelect = { priority = it },
                )
            }
        },
        confirmButton = {
            Button(
                enabled = title.isNotBlank(),
                onClick = { onSave(title.trim(), priority) },
            ) {
                Text(stringResource(R.string.notes_btn_save))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.common_cancel))
            }
        },
    )
}

@Composable
private fun NoteEditorDialog(
    initialContent: String,
    initialPinned: Boolean,
    onDismiss: () -> Unit,
    onSave: (content: String, pinned: Boolean) -> Unit,
) {
    var content by remember { mutableStateOf(initialContent) }
    var pinned by remember { mutableStateOf(initialPinned) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.notes_dialog_note_title)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = content,
                    onValueChange = { content = it },
                    placeholder = { Text(stringResource(R.string.notes_dialog_note_hint)) },
                    singleLine = false,
                    maxLines = 6,
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.clickable { pinned = !pinned },
                ) {
                    Checkbox(checked = pinned, onCheckedChange = { pinned = it })
                    Text(stringResource(R.string.notes_action_pin))
                }
            }
        },
        confirmButton = {
            Button(
                enabled = content.isNotBlank(),
                onClick = { onSave(content.trim(), pinned) },
            ) {
                Text(stringResource(R.string.notes_btn_save))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.common_cancel))
            }
        },
    )
}
