package com.hwanshen.phantomshade.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * #53 Watchdog receiver handling app updates (MY_PACKAGE_REPLACED) and
 * 10-minute AlarmManager ticks (ACTION_WATCHDOG_TICK).
 */
class WatchdogReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        if (action != Intent.ACTION_MY_PACKAGE_REPLACED &&
            action != KeepAlivePolicy.ACTION_WATCHDOG_TICK
        ) {
            return
        }
        val appCtx = context.applicationContext
        KeepAlivePolicy.checkAndReviveIfNeeded(appCtx)
        if (KeepAlivePolicy.isKeepAliveEnabled(appCtx)) {
            KeepAlivePolicy.scheduleNextWatchdog(appCtx)
            HeartbeatWorker.schedule(appCtx)
        }
    }
}
