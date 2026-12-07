package com.hwanshen.phantomshade.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.util.Log
import android.widget.RemoteViews
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.util.AppLocaleHelper

/**
 * #61 Home-screen widget #2: Quick voice command trigger / open voice entry.
 */
class VoiceTriggerWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val localized = AppLocaleHelper.localizedContext(context)
        for (widgetId in appWidgetIds) {
            val views = RemoteViews(context.packageName, R.layout.widget_voice_trigger)
            views.setTextViewText(
                R.id.widget_voice_title,
                localized.getString(R.string.widget_voice_trigger_label),
            )
            views.setTextViewText(
                R.id.widget_voice_subtitle,
                localized.getString(R.string.widget_voice_trigger_hint),
            )
            views.setTextViewText(
                R.id.widget_voice_btn,
                localized.getString(R.string.widget_voice_trigger_btn),
            )

            val triggerIntent = Intent(context, VoiceTriggerWidgetProvider::class.java).apply {
                action = ACTION_TRIGGER_VOICE
            }
            val pi = PendingIntent.getBroadcast(
                context,
                REQ_TRIGGER_VOICE,
                triggerIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            views.setOnClickPendingIntent(R.id.widget_voice_btn, pi)
            views.setOnClickPendingIntent(R.id.widget_voice_root, pi)

            appWidgetManager.updateAppWidget(widgetId, views)
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_TRIGGER_VOICE) {
            Log.i(TAG, "Received ACTION_TRIGGER_VOICE widget broadcast")
            val handler = CommandBus.handler
            if (handler != null) {
                handler.invoke("voice_trigger")
            } else {
                val launch = Intent(context, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    putExtra(EXTRA_OPEN_VOICE, true)
                }
                context.startActivity(launch)
            }
        }
    }

    companion object {
        private const val TAG = "VoiceTriggerWidget"
        const val ACTION_TRIGGER_VOICE = "com.hwanshen.phantomshade.widget.ACTION_TRIGGER_VOICE"
        const val EXTRA_OPEN_VOICE = "open_voice_trigger"
        private const val REQ_TRIGGER_VOICE = 6102
    }
}
