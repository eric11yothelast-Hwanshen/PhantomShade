// PhantomShade - autostart-on-boot receiver (same as the PhantomCheck BootReceiver)
//
// After a reboot, if the user ever enabled "Autostart floating pet on boot" in the
// console and the overlay permission (SYSTEM_ALERT_WINDOW) is still valid,
// FloatingPetService is started automatically.
// If either condition fails, skip silently (zero friction: never enabled -> never starts).
package com.hwanshen.phantomshade

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.provider.Settings
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.service.HeartbeatWorker
import com.hwanshen.phantomshade.service.KeepAlivePolicy

class BootReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        try {
            val appCtx = context.applicationContext
            if (KeepAlivePolicy.isKeepAliveEnabled(appCtx)) {
                KeepAlivePolicy.ensureWatchdogScheduled(appCtx)
                HeartbeatWorker.schedule(appCtx)
            }
            val prefs = appCtx.getSharedPreferences("phantomshade", Context.MODE_PRIVATE)
            if (!prefs.getBoolean("autostartEnabled", false)) return
            if (!Settings.canDrawOverlays(appCtx)) return
            // Android 8+ only allows starting a foreground service from the background;
            // FloatingPetService calls startForeground in onStartCommand
            // (within the 5-second deadline), which complies.
            if (Build.VERSION.SDK_INT >= 26) {
                appCtx.startForegroundService(Intent(appCtx, FloatingPetService::class.java))
            } else {
                appCtx.startService(Intent(appCtx, FloatingPetService::class.java))
            }
        } catch (t: Throwable) {
            // Silent: a failed autostart never disturbs the user (start it manually next time)
        }
    }
}
