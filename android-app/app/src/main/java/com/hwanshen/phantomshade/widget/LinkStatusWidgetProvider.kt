package com.hwanshen.phantomshade.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.util.Log
import android.widget.RemoteViews
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.util.AppLocaleHelper

/**
 * #61 Home-screen widget #3: Desktop link status indicator + 2 recent macro shortcuts.
 * Reads cached macros synced into SharedPreferences by Shell 1 (`cachedMacros`, newline/pipe-separated);
 * gracefully displays "Connect to desktop" when offline or uncached.
 */
class LinkStatusWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val localized = AppLocaleHelper.localizedContext(context)
        val prefs = context.getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
        val connected = prefs.getBoolean(KEY_LINK_CONNECTED, false)
        val host = prefs.getString(AppStateHolder.KEY_HOST, "").orEmpty()
        val macros = parseCachedMacros(prefs.getString(KEY_CACHED_MACROS, null))

        val dotColor = ContextCompat.getColor(
            localized,
            if (connected) R.color.shade_status_ok else R.color.shade_status_idle,
        )
        val statusLabel = when {
            connected && host.isNotBlank() -> "${localized.getString(R.string.widget_link_connected)} ($host)"
            connected -> localized.getString(R.string.widget_link_connected)
            else -> localized.getString(R.string.widget_link_connect_desktop)
        }

        val openAppPi = PendingIntent.getActivity(
            context,
            REQ_OPEN_APP,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        for (widgetId in appWidgetIds) {
            val views = RemoteViews(context.packageName, R.layout.widget_link_status)
            views.setTextColor(R.id.widget_link_dot, dotColor)
            views.setTextViewText(R.id.widget_link_status, statusLabel)
            views.setOnClickPendingIntent(R.id.widget_link_root, openAppPi)

            val m1 = macros.getOrNull(0)
            val m2 = macros.getOrNull(1)
            bindMacroButton(context, localized, views, R.id.widget_link_macro1, m1, REQ_MACRO_1, openAppPi)
            bindMacroButton(context, localized, views, R.id.widget_link_macro2, m2, REQ_MACRO_2, openAppPi)

            appWidgetManager.updateAppWidget(widgetId, views)
        }
    }

    private fun bindMacroButton(
        context: Context,
        localized: Context,
        views: RemoteViews,
        viewId: Int,
        macro: String?,
        requestCode: Int,
        fallbackPi: PendingIntent,
    ) {
        if (macro.isNullOrBlank()) {
            views.setTextViewText(viewId, localized.getString(R.string.widget_link_macro_empty))
            views.setOnClickPendingIntent(viewId, fallbackPi)
        } else {
            views.setTextViewText(viewId, macro)
            val intent = Intent(context, LinkStatusWidgetProvider::class.java).apply {
                action = ACTION_RUN_MACRO
                putExtra(EXTRA_MACRO_NAME, macro)
            }
            val pi = PendingIntent.getBroadcast(
                context,
                requestCode,
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            views.setOnClickPendingIntent(viewId, pi)
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_RUN_MACRO) {
            val macro = intent.getStringExtra(EXTRA_MACRO_NAME).orEmpty()
            Log.i(TAG, "Received ACTION_RUN_MACRO widget broadcast: $macro")
            if (macro.isNotBlank()) {
                val handler = CommandBus.handler
                if (handler != null) {
                    handler.invoke(macro)
                } else {
                    context.startActivity(
                        Intent(context, MainActivity::class.java)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                    )
                }
            }
        }
    }

    companion object {
        private const val TAG = "LinkStatusWidget"
        const val ACTION_RUN_MACRO = "com.hwanshen.phantomshade.widget.ACTION_RUN_MACRO"
        const val EXTRA_MACRO_NAME = "macro_name"
        const val KEY_LINK_CONNECTED = "linkConnected"
        const val KEY_CACHED_MACROS = "cachedMacros"

        private const val REQ_OPEN_APP = 6103
        private const val REQ_MACRO_1 = 6104
        private const val REQ_MACRO_2 = 6105

        fun parseCachedMacros(raw: String?): List<String> {
            if (raw.isNullOrBlank()) return emptyList()
            return raw.split('\n', '|')
                .map { it.trim() }
                .filter { it.isNotEmpty() }
                .take(2)
        }
    }
}
