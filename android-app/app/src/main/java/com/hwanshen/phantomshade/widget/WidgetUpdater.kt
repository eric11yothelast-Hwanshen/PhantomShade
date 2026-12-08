package com.hwanshen.phantomshade.widget

import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.concurrent.TimeUnit

/**
 * #61 Unified widget refresh coordinator (mirrors PhantomCheck's WidgetUpdater).
 * - Coalesces rapid bursts with 1.5s debounce
 * - Skips widgets with zero placed instances
 * - Schedules a 30-minute WorkManager backup refresh
 */
object WidgetUpdater {
    private const val DEBOUNCE_MS = 1_500L
    private const val UNIQUE_BACKUP_WORK = "phantomshade_widget_backup"

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Any()
    private var debounceJob: Job? = null

    private val providers = listOf(
        PetToggleWidgetProvider::class.java,
        VoiceTriggerWidgetProvider::class.java,
        LinkStatusWidgetProvider::class.java,
        MacroLauncherWidgetProvider::class.java,
        TodoRingWidgetProvider::class.java,
    )

    fun scheduleRefresh(context: Context, immediate: Boolean = false) {
        val appCtx = context.applicationContext
        synchronized(lock) {
            debounceJob?.cancel()
            debounceJob = scope.launch {
                if (!immediate) delay(DEBOUNCE_MS)
                refreshAllPlacedWidgets(appCtx)
            }
        }
    }

    fun refreshAllPlacedWidgets(context: Context) {
        val appCtx = context.applicationContext
        val mgr = AppWidgetManager.getInstance(appCtx) ?: return
        for (cls in providers) {
            val ids = mgr.getAppWidgetIds(ComponentName(appCtx, cls))
            if (ids.isEmpty()) continue
            val updateIntent = Intent(appCtx, cls).apply {
                action = AppWidgetManager.ACTION_APPWIDGET_UPDATE
                putExtra(AppWidgetManager.EXTRA_APPWIDGET_IDS, ids)
            }
            appCtx.sendBroadcast(updateIntent)
        }
    }

    fun ensurePeriodicBackupScheduled(context: Context) {
        val req = PeriodicWorkRequestBuilder<WidgetPeriodicRefreshWorker>(
            30L,
            TimeUnit.MINUTES,
        ).build()
        WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
            UNIQUE_BACKUP_WORK,
            ExistingPeriodicWorkPolicy.KEEP,
            req,
        )
    }
}

class WidgetPeriodicRefreshWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {
    override suspend fun doWork(): Result {
        WidgetUpdater.refreshAllPlacedWidgets(applicationContext)
        return Result.success()
    }
}
