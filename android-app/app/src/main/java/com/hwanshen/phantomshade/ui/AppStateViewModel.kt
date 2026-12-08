package com.hwanshen.phantomshade.ui

import android.app.Application
import android.provider.Settings
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.data.DbMaintenance
import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.data.NotesTodoSyncManager
import com.hwanshen.phantomshade.data.TodoEntity
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.overlay.PetOverlayPrefs
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.util.Calendar

/**
 * Pure-JVM lifecycle-aware polling controller (#104).
 * Cancels active polling immediately on `ON_STOP` and restarts on `ON_START`.
 */
class LifecyclePollingController(
    private val scope: CoroutineScope,
    private val intervalMs: Long = 5_000L,
    private val onTick: suspend () -> Unit,
) {
    private var pollingJob: Job? = null

    @Volatile
    var isActive: Boolean = false
        private set

    var startCount: Int = 0
        private set

    var stopCount: Int = 0
        private set

    fun onStart() {
        startCount++
        if (pollingJob?.isActive == true) {
            isActive = true
            return
        }
        isActive = true
        pollingJob = scope.launch {
            while (coroutineContext.isActive) {
                runCatching { onTick() }
                delay(intervalMs)
            }
        }
    }

    fun onStop() {
        stopCount++
        isActive = false
        pollingJob?.cancel()
        pollingJob = null
    }
}

/**
 * Live 2x2 Bento dashboard metrics (#60).
 */
data class BentoSummaryData(
    val petRunning: Boolean = false,
    val petLocked: Boolean = false,
    val linkConnected: Boolean = false,
    val latencyMs: Int? = null,
    val todayVoiceCount: Int = 0,
    val pendingTodosCount: Int = 0,
    val notesCount: Int = 0,
)

/**
 * #104 Lifecycle ViewModel owning [AppStateHolder], Room observation flows, [BentoSummaryData],
 * and lifecycle-bounded polling (cancelled on ON_STOP, resumed on ON_START).
 */
class AppStateViewModel(application: Application) : AndroidViewModel(application) {

    private val appCtx = application.applicationContext
    private val db = AppDatabaseHolder.db(appCtx)

    val state: AppStateHolder = AppStateHolder(appCtx)
    val notesTodoSync: NotesTodoSyncManager
        get() = state.notesTodoSync

    val notes: StateFlow<List<NoteEntity>> = db.noteDao()
        .observeActive()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000L), emptyList())

    val todos: StateFlow<List<TodoEntity>> = db.todoDao()
        .observeActive()
        .stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000L), emptyList())

    private val _todayVoiceCount = MutableStateFlow(0)
    private val _petStatus = MutableStateFlow(
        state.serviceRunning to PetOverlayPrefs.isPositionLocked(appCtx),
    )

    val bentoSummary: StateFlow<BentoSummaryData> = combine(
        _petStatus,
        LinkClient.liveState,
        _todayVoiceCount,
        todos,
        notes,
    ) { petPair, liveLink, voiceCount, todoList, noteList ->
        val (petRunning, petLocked) = petPair
        val isLinked = state.connected
        BentoSummaryData(
            petRunning = petRunning,
            petLocked = petLocked,
            linkConnected = isLinked,
            latencyMs = if (isLinked && liveLink.rttMs >= 0L) liveLink.rttMs.toInt() else null,
            todayVoiceCount = voiceCount,
            pendingTodosCount = todoList.count { !it.done },
            notesCount = noteList.size,
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000L), BentoSummaryData())

    private val _offlineQueueCount = MutableStateFlow(0)
    val offlineQueueCount: StateFlow<Int> = _offlineQueueCount.asStateFlow()

    val pollingController: LifecyclePollingController = LifecyclePollingController(
        scope = viewModelScope,
        intervalMs = 5_000L,
    ) {
        refreshMetricsNow()
    }

    init {
        DbMaintenance.schedulePeriodicMaintenance(appCtx, ShadePrefs.getDbRetentionDays(appCtx))
        viewModelScope.launch(Dispatchers.IO) {
            refreshMetricsNow()
        }
    }

    fun onHostStart() {
        pollingController.onStart()
    }

    fun onHostStop() {
        pollingController.onStop()
    }

    fun refreshMetricsNow() {
        viewModelScope.launch(Dispatchers.IO) {
            val todayStart = startOfTodayMillis()
            val voiceAndCmds = runCatching {
                db.voiceHistoryDao().countSince(todayStart) +
                    db.linkCommandDao().countSince(todayStart)
            }.getOrDefault(0)
            val queued = runCatching { db.pendingCommandDao().count() }.getOrDefault(0)
            val locked = PetOverlayPrefs.isPositionLocked(appCtx)
            _todayVoiceCount.value = voiceAndCmds
            _offlineQueueCount.value = queued
            viewModelScope.launch(Dispatchers.Main.immediate) {
                state.recheckOverlayPermission()
                _petStatus.value = (state.serviceRunning || Settings.canDrawOverlays(appCtx) && state.serviceRunning) to locked
            }
        }
    }

    private fun startOfTodayMillis(): Long {
        val cal = Calendar.getInstance()
        cal.set(Calendar.HOUR_OF_DAY, 0)
        cal.set(Calendar.MINUTE, 0)
        cal.set(Calendar.SECOND, 0)
        cal.set(Calendar.MILLISECOND, 0)
        return cal.timeInMillis
    }

    override fun onCleared() {
        pollingController.onStop()
        state.dispose()
        super.onCleared()
    }
}
