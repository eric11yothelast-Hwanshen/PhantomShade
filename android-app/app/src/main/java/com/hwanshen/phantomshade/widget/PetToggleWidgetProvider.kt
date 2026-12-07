package com.hwanshen.phantomshade.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import android.util.Log
import android.widget.RemoteViews
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.util.AppLocaleHelper

/**
 * #61 Home-screen widget #1: One-tap Floating Pet toggle.
 */
class PetToggleWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val localized = AppLocaleHelper.localizedContext(context)
        val isRunning = KeepAlivePolicy.isFloatingPetAlive(context) ||
            KeepAlivePolicy.isPetUserStarted(context)

        for (widgetId in appWidgetIds) {
            val views = RemoteViews(context.packageName, R.layout.widget_pet_toggle)
            views.setTextViewText(
                R.id.widget_pet_status,
                localized.getString(
                    if (isRunning) R.string.pet_status_running else R.string.pet_status_stopped,
                ),
            )
            views.setTextViewText(
                R.id.widget_pet_action,
                localized.getString(
                    if (isRunning) R.string.pet_btn_stop else R.string.pet_btn_start,
                ),
            )

            val toggleIntent = Intent(context, PetToggleWidgetProvider::class.java).apply {
                action = ACTION_TOGGLE_PET
            }
            val togglePi = PendingIntent.getBroadcast(
                context,
                REQ_TOGGLE_PET,
                toggleIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            views.setOnClickPendingIntent(R.id.widget_pet_action, togglePi)
            views.setOnClickPendingIntent(R.id.widget_pet_root, togglePi)

            appWidgetManager.updateAppWidget(widgetId, views)
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_TOGGLE_PET) {
            Log.i(TAG, "Received ACTION_TOGGLE_PET widget broadcast")
            val appCtx = context.applicationContext
            val currentlyAlive = KeepAlivePolicy.isFloatingPetAlive(appCtx)
            if (currentlyAlive) {
                appCtx.stopService(Intent(appCtx, FloatingPetService::class.java))
                KeepAlivePolicy.markPetUserStarted(appCtx, false)
            } else if (Settings.canDrawOverlays(appCtx)) {
                KeepAlivePolicy.markPetUserStarted(appCtx, true)
                KeepAlivePolicy.startFloatingPetForeground(appCtx)
            } else {
                // Missing overlay permission -> launch app to guide user
                appCtx.startActivity(
                    Intent(appCtx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                )
            }
            val mgr = AppWidgetManager.getInstance(appCtx)
            val ids = mgr.getAppWidgetIds(ComponentName(appCtx, PetToggleWidgetProvider::class.java))
            if (ids.isNotEmpty()) {
                onUpdate(appCtx, mgr, ids)
            }
        }
    }

    companion object {
        private const val TAG = "PetToggleWidget"
        const val ACTION_TOGGLE_PET = "com.hwanshen.phantomshade.widget.ACTION_TOGGLE_PET"
        private const val REQ_TOGGLE_PET = 6101
    }
}
