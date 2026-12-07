package com.hwanshen.phantomshade.service

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/**
 * #53 Periodic 15-minute WorkManager heartbeat worker.
 * Checks if FloatingPetService should be alive and revives it when killed,
 * while also ensuring the AlarmManager watchdog chain remains scheduled.
 */
class HeartbeatWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        KeepAlivePolicy.checkAndReviveIfNeeded(applicationContext)
        KeepAlivePolicy.ensureWatchdogScheduled(applicationContext)
        return Result.success()
    }

    companion object {
        const val UNIQUE_WORK_NAME = "phantomshade_keepalive_heartbeat"
        const val INTERVAL_MINUTES = 15L

        fun schedule(context: Context) {
            val req = PeriodicWorkRequestBuilder<HeartbeatWorker>(
                INTERVAL_MINUTES,
                TimeUnit.MINUTES,
            ).build()
            WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
                UNIQUE_WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                req,
            )
        }

        fun cancel(context: Context) {
            WorkManager.getInstance(context.applicationContext)
                .cancelUniqueWork(UNIQUE_WORK_NAME)
        }
    }
}
