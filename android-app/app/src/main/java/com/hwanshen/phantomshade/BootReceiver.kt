// 幻影 PhantomShade — 開機自啟精靈（幻訊 BootReceiver 同款制度）
//
// 開機後若使用者曾在主控台開啟「開機自動啟動懸浮精靈」，
// 且懸浮窗權限（SYSTEM_ALERT_WINDOW）仍有效，則自動啟動 FloatingPetService。
// 任一條件不成立都靜默略過（外行人零困擾：沒開過就不會自啟）。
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
            // Android 8+ 背景只能啟動前哨服務；FloatingPetService 已於 onStartCommand
            // 內 startForeground（5 秒時限內），符合規範。
            if (Build.VERSION.SDK_INT >= 26) {
                context.startForegroundService(Intent(context, FloatingPetService::class.java))
            } else {
                context.startService(Intent(context, FloatingPetService::class.java))
            }
        } catch (t: Throwable) {
            // 靜默：開機自啟失敗不打擾使用者（下次手動啟動即可）
        }
    }
}
