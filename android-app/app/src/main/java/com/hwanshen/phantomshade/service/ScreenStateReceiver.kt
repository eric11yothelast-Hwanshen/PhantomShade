package com.hwanshen.phantomshade.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.SystemClock
import androidx.core.content.ContextCompat

/**
 * #53 Opportunistic screen-wake keep-alive receiver (ACTION_SCREEN_ON / ACTION_USER_PRESENT).
 * Dynamically registered while the app process is alive; debounced to avoid redundant checks.
 */
class ScreenStateReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        if (action == Intent.ACTION_CONFIGURATION_CHANGED) {
            com.hwanshen.phantomshade.overlay.FloatingPetService.onConfigurationChangedIfRunning()
            return
        }
        if (action != Intent.ACTION_SCREEN_ON && action != Intent.ACTION_USER_PRESENT) return
        val now = SystemClock.elapsedRealtime()
        if (now - lastCheckElapsedMs < DEBOUNCE_MS) return
        lastCheckElapsedMs = now

        val appCtx = context.applicationContext
        KeepAlivePolicy.checkAndReviveIfNeeded(appCtx)
        KeepAlivePolicy.ensureWatchdogScheduled(appCtx)
    }

    companion object {
        private const val DEBOUNCE_MS = 3_000L

        @Volatile
        private var lastCheckElapsedMs = 0L

        fun register(context: Context): ScreenStateReceiver {
            val receiver = ScreenStateReceiver()
            val filter = IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_USER_PRESENT)
                addAction(Intent.ACTION_CONFIGURATION_CHANGED)
            }
            ContextCompat.registerReceiver(
                context.applicationContext,
                receiver,
                filter,
                ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            return receiver
        }

        fun unregisterQuietly(context: Context, receiver: ScreenStateReceiver?) {
            if (receiver == null) return
            try {
                context.applicationContext.unregisterReceiver(receiver)
            } catch (_: Throwable) {
                // Already unregistered
            }
        }
    }
}
