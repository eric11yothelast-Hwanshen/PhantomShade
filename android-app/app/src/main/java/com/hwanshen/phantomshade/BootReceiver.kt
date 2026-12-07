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

class BootReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        try {
            val prefs = context.getSharedPreferences("phantomshade", Context.MODE_PRIVATE)
            if (!prefs.getBoolean("autostartEnabled", false)) return
            if (!Settings.canDrawOverlays(context)) return
            // Android 8+ only allows starting a foreground service from the background;
            // FloatingPetService calls startForeground in onStartCommand
            // (within the 5-second deadline), which complies.
            if (Build.VERSION.SDK_INT >= 26) {
                context.startForegroundService(Intent(context, FloatingPetService::class.java))
            } else {
                context.startService(Intent(context, FloatingPetService::class.java))
            }
        } catch (t: Throwable) {
            // Silent: a failed autostart never disturbs the user (start it manually next time)
        }
    }
}
