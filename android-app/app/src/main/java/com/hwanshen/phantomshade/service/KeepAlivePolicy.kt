package com.hwanshen.phantomshade.service

import android.app.AlarmManager
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import com.hwanshen.phantomshade.overlay.FloatingPetService

/**
 * Three-state keep-alive decision for unit-testable watchdog logic (#53).
 */
enum class KeepAliveDecision {
    /** User wants the pet running, overlay permission is valid, and service is dead -> revive. */
    SHOULD_START,

    /** Service is already running -> no action needed. */
    ALREADY_ALIVE,

    /** User never enabled/started the pet, keep-alive is off, or overlay permission is missing. */
    DO_NOT_START,
}

/**
 * #53 Multi-layer keep-alive policy & AlarmManager watchdog scheduler
 * (mirrors PhantomCheck's KeepAlivePolicy).
 *
 * Shizuku evaluation note (deferred; not implemented in this shell):
 *   On aggressive OEM ROMs (MIUI/HyperOS, ColorOS), a future milestone could evaluate
 *   optional Shizuku UserService integration (mirroring PhantomControl's agentService)
 *   to keep the process whitelisted via `cmd deviceidle whitelist +com.hwanshen.phantomshade`
 *   and inspect process liveness without requiring root. Keeping it out of this release
 *   preserves zero external-tool dependencies for standard users.
 */
object KeepAlivePolicy {
    const val PREFS_NAME = "phantomshade"
    const val KEY_KEEP_ALIVE_ENABLED = "keepAliveEnabled"
    const val KEY_PET_USER_STARTED = "petUserStarted"
    const val KEY_AUTOSTART_ENABLED = "autostartEnabled"

    const val ACTION_WATCHDOG_TICK = "com.hwanshen.phantomshade.ACTION_WATCHDOG_TICK"
    private const val REQ_WATCHDOG_TICK = 4701
    const val WATCHDOG_INTERVAL_MS = 10L * 60L * 1000L // 10 minutes
    private const val FLOATING_PET_NOTIF_ID = 1000

    /**
     * Pure decision function for unit tests:
     * Respects user opt-in strictly — if the floating pet was never explicitly started
     * (and boot autostart is not requested), NEVER revive the service.
     */
    fun evaluateKeepAliveDecision(
        keepAliveEnabled: Boolean,
        petShouldBeRunning: Boolean,
        isServiceAlive: Boolean,
        hasOverlayPermission: Boolean,
    ): KeepAliveDecision {
        if (isServiceAlive) return KeepAliveDecision.ALREADY_ALIVE
        if (!keepAliveEnabled || !petShouldBeRunning || !hasOverlayPermission) {
            return KeepAliveDecision.DO_NOT_START
        }
        return KeepAliveDecision.SHOULD_START
    }

    fun isKeepAliveEnabled(context: Context): Boolean {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return prefs.getBoolean(KEY_KEEP_ALIVE_ENABLED, false)
    }

    fun setKeepAliveEnabled(context: Context, enabled: Boolean) {
        val appCtx = context.applicationContext
        appCtx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_KEEP_ALIVE_ENABLED, enabled)
            .apply()
        if (enabled) {
            ensureWatchdogScheduled(appCtx)
            HeartbeatWorker.schedule(appCtx)
        } else {
            cancelWatchdog(appCtx)
            HeartbeatWorker.cancel(appCtx)
        }
    }

    fun isPetUserStarted(context: Context): Boolean {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return prefs.getBoolean(KEY_PET_USER_STARTED, false) ||
            prefs.getBoolean(KEY_AUTOSTART_ENABLED, false)
    }

    fun markPetUserStarted(context: Context, started: Boolean) {
        context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_PET_USER_STARTED, started)
            .apply()
    }

    /** Checks whether FloatingPetService's foreground notification is currently active. */
    fun isFloatingPetAlive(context: Context): Boolean {
        return try {
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
                ?: return false
            nm.activeNotifications.any { it.id == FLOATING_PET_NOTIF_ID }
        } catch (_: Throwable) {
            false
        }
    }

    /** Evaluates current state and revives FloatingPetService if required. */
    fun checkAndReviveIfNeeded(context: Context): KeepAliveDecision {
        val appCtx = context.applicationContext
        val decision = evaluateKeepAliveDecision(
            keepAliveEnabled = isKeepAliveEnabled(appCtx),
            petShouldBeRunning = isPetUserStarted(appCtx),
            isServiceAlive = isFloatingPetAlive(appCtx),
            hasOverlayPermission = Settings.canDrawOverlays(appCtx),
        )
        if (decision == KeepAliveDecision.SHOULD_START) {
            startFloatingPetForeground(appCtx)
        }
        return decision
    }

    fun startFloatingPetForeground(context: Context) {
        try {
            val intent = Intent(context, FloatingPetService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        } catch (_: Throwable) {
            // Silent: background FGS start restriction on OEM ROMs must never crash
        }
    }

    fun ensureWatchdogScheduled(context: Context) {
        val appCtx = context.applicationContext
        if (!isKeepAliveEnabled(appCtx)) return
        val existing = PendingIntent.getBroadcast(
            appCtx,
            REQ_WATCHDOG_TICK,
            Intent(appCtx, WatchdogReceiver::class.java).setAction(ACTION_WATCHDOG_TICK),
            PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE,
        )
        if (existing == null) {
            scheduleNextWatchdog(appCtx)
        }
    }

    fun scheduleNextWatchdog(context: Context) {
        val appCtx = context.applicationContext
        if (!isKeepAliveEnabled(appCtx)) return
        val am = appCtx.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val pi = PendingIntent.getBroadcast(
            appCtx,
            REQ_WATCHDOG_TICK,
            Intent(appCtx, WatchdogReceiver::class.java).setAction(ACTION_WATCHDOG_TICK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val triggerAt = SystemClock.elapsedRealtime() + WATCHDOG_INTERVAL_MS
        try {
            val canExact = Build.VERSION.SDK_INT < Build.VERSION_CODES.S || am.canScheduleExactAlarms()
            if (canExact) {
                am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt, pi)
            } else {
                am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt, pi)
            }
        } catch (_: SecurityException) {
            try {
                am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, triggerAt, pi)
            } catch (_: Throwable) {
                // Best effort
            }
        }
    }

    fun cancelWatchdog(context: Context) {
        val appCtx = context.applicationContext
        val am = appCtx.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val pi = PendingIntent.getBroadcast(
            appCtx,
            REQ_WATCHDOG_TICK,
            Intent(appCtx, WatchdogReceiver::class.java).setAction(ACTION_WATCHDOG_TICK),
            PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE,
        ) ?: return
        am.cancel(pi)
        pi.cancel()
    }
}
