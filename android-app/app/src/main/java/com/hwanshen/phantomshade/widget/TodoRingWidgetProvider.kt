package com.hwanshen.phantomshade.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.ui.AppStateHolder
import kotlinx.coroutines.runBlocking
import java.util.concurrent.Executors

/**
 * #70 Today's Tasks & Cross-Device Link Circular Ring Widget (uses Canvas ring Bitmap).
 */
class TodoRingWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        val pendingResult = goAsync()
        val appCtx = context.applicationContext
        executor.execute {
            try {
                val todos = runBlocking {
                    AppDatabaseHolder.db(appCtx).todoDao().getAllActive()
                }
                val total = todos.size
                val done = todos.count { it.done }
                val linked = appCtx.getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
                    .getBoolean("linkConnected", false)

                val trackColor = 0x3394A3B8
                val progColor = ContextCompat.getColor(appCtx, R.color.shade_primary)
                val ringBmp = WidgetRingRenderer.renderProgressRing(
                    sizePx = 112,
                    done = done,
                    total = total,
                    trackColor = trackColor,
                    progressColor = progColor,
                )

                val summary = if (total == 0) {
                    appCtx.getString(R.string.widget_todo_ring_empty)
                } else {
                    appCtx.getString(R.string.widget_todo_ring_summary, done, total)
                }
                val linkLabel = appCtx.getString(
                    if (linked) R.string.bento_link_online_pending else R.string.bento_link_offline,
                )
                val linkColor = ContextCompat.getColor(
                    appCtx,
                    if (linked) R.color.shade_status_ok else R.color.shade_status_idle,
                )
                val piFlags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                val openNotesIntent = Intent(appCtx, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                    putExtra("tab", "notes")
                }

                appWidgetIds.forEach { widgetId ->
                    val views = RemoteViews(appCtx.packageName, R.layout.widget_todo_ring)
                    views.setImageViewBitmap(R.id.widget_todo_ring_img, ringBmp)
                    views.setTextViewText(R.id.widget_todo_ring_summary, summary)
                    views.setTextViewText(R.id.widget_todo_ring_link, linkLabel)
                    views.setTextColor(R.id.widget_todo_ring_link, linkColor)
                    views.setOnClickPendingIntent(
                        R.id.widget_todo_ring_root,
                        PendingIntent.getActivity(appCtx, 5000 + widgetId, openNotesIntent, piFlags),
                    )
                    appWidgetManager.updateAppWidget(widgetId, views)
                }
            } catch (_: Throwable) {
            } finally {
                pendingResult.finish()
            }
        }
    }

    companion object {
        private val executor = Executors.newSingleThreadExecutor()
    }
}
