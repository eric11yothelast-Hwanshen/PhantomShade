package com.hwanshen.phantomshade.service

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService

/**
 * #71 Persistent foreground notification quick-action receiver.
 * Handles Show/Hide Pet, Trigger Voice Command, and Disconnect PC without opening UI.
 */
class PetNotificationActionReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        val appCtx = context.applicationContext
        when (action) {
            ACTION_TOGGLE_HIDE -> {
                if (!FloatingPetService.toggleVisibilityIfRunning()) {
                    val svcIntent = Intent(appCtx, FloatingPetService::class.java).apply {
                        this.action = FloatingPetService.ACTION_TOGGLE_VISIBILITY
                    }
                    runCatching { appCtx.startService(svcIntent) }
                }
            }

            ACTION_TRIGGER_VOICE -> {
                val handler = CommandBus.handler
                if (handler != null) {
                    handler.invoke("voice")
                } else {
                    val launch = Intent(appCtx, MainActivity::class.java).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        putExtra(EXTRA_ACTION, "voice")
                    }
                    runCatching { appCtx.startActivity(launch) }
                }
            }

            ACTION_DISCONNECT_PC -> {
                val disconnect = CommandBus.disconnectHandler
                if (disconnect != null) {
                    disconnect.invoke()
                } else {
                    CommandBus.handler?.invoke("disconnect")
                }
                FloatingPetService.refreshNotificationIfRunning()
            }
        }
    }

    companion object {
        const val ACTION_TOGGLE_HIDE = "com.hwanshen.phantomshade.action.PET_TOGGLE_HIDE"
        const val ACTION_TRIGGER_VOICE = "com.hwanshen.phantomshade.action.PET_TRIGGER_VOICE"
        const val ACTION_DISCONNECT_PC = "com.hwanshen.phantomshade.action.PET_DISCONNECT_PC"
        const val EXTRA_ACTION = "phantomshade_shortcut_action"
    }
}
