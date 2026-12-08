package com.hwanshen.phantomshade.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.CommandBus

/**
 * Pure-JVM storage & parser for 4-slot Macro Launcher widget (#70).
 */
object MacroWidgetPrefs {
    private const val PREFS_NAME = "phantomshade_macro_widget"
    private const val KEY_PREFIX = "slots_"
    const val MAX_SLOTS = 4

    fun serializeSlots(slots: List<String>): String =
        slots.asSequence()
            .map { it.trim().replace("\n", " ").replace("|", "/") }
            .filter { it.isNotEmpty() }
            .take(MAX_SLOTS)
            .joinToString("\n")

    fun parseSlots(raw: String?): List<String> {
        if (raw.isNullOrBlank()) return emptyList()
        return raw.split('\n', '|')
            .asSequence()
            .map { it.trim() }
            .filter { it.isNotEmpty() }
            .take(MAX_SLOTS)
            .toList()
    }

    fun getSlots(context: Context, appWidgetId: Int): List<String> {
        val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return parseSlots(prefs.getString("$KEY_PREFIX$appWidgetId", null))
    }

    fun setSlots(context: Context, appWidgetId: Int, slots: List<String>) {
        val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit().putString("$KEY_PREFIX$appWidgetId", serializeSlots(slots)).apply()
    }

    fun deleteSlots(context: Context, appWidgetId: Int) {
        val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit().remove("$KEY_PREFIX$appWidgetId").apply()
    }
}

/**
 * #70 Quick Custom Macro Launcher Widget (reconfigurable via [MacroWidgetConfigActivity]).
 */
class MacroLauncherWidgetProvider : AppWidgetProvider() {

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray,
    ) {
        appWidgetIds.forEach { id ->
            updateWidget(context, appWidgetManager, id)
        }
    }

    override fun onDeleted(context: Context, appWidgetIds: IntArray) {
        appWidgetIds.forEach { MacroWidgetPrefs.deleteSlots(context, it) }
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == ACTION_RUN_SLOT) {
            val macro = intent.getStringExtra(EXTRA_MACRO_CMD)?.trim().orEmpty()
            val widgetId = intent.getIntExtra(
                AppWidgetManager.EXTRA_APPWIDGET_ID,
                AppWidgetManager.INVALID_APPWIDGET_ID,
            )
            if (macro.isNotEmpty()) {
                val handler = CommandBus.handler
                if (handler != null) {
                    handler.invoke(macro)
                } else {
                    val launch = Intent(context, MainActivity::class.java).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        putExtra(EXTRA_MACRO_CMD, macro)
                    }
                    runCatching { context.startActivity(launch) }
                }
            } else if (widgetId != AppWidgetManager.INVALID_APPWIDGET_ID) {
                val cfg = Intent(context, MacroWidgetConfigActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId)
                }
                runCatching { context.startActivity(cfg) }
            }
        }
    }

    companion object {
        const val ACTION_RUN_SLOT = "com.hwanshen.phantomshade.widget.ACTION_RUN_MACRO_SLOT"
        const val EXTRA_MACRO_CMD = "macro_cmd"

        private val SLOT_VIEW_IDS = intArrayOf(
            R.id.widget_macro_slot_0,
            R.id.widget_macro_slot_1,
            R.id.widget_macro_slot_2,
            R.id.widget_macro_slot_3,
        )

        fun updateWidget(
            context: Context,
            appWidgetManager: AppWidgetManager,
            appWidgetId: Int,
        ) {
            val appCtx = context.applicationContext
            val slots = MacroWidgetPrefs.getSlots(appCtx, appWidgetId)
            val views = RemoteViews(appCtx.packageName, R.layout.widget_macro_launcher)
            val piFlags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE

            val cfgIntent = Intent(appCtx, MacroWidgetConfigActivity::class.java).apply {
                putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId)
            }
            views.setOnClickPendingIntent(
                R.id.widget_macro_config_btn,
                PendingIntent.getActivity(appCtx, 4000 + appWidgetId, cfgIntent, piFlags),
            )

            SLOT_VIEW_IDS.forEachIndexed { idx, viewId ->
                val cmd = slots.getOrNull(idx).orEmpty()
                views.setTextViewText(
                    viewId,
                    cmd.ifEmpty { appCtx.getString(R.string.widget_macro_slot_unassigned) },
                )
                val clickIntent = Intent(appCtx, MacroLauncherWidgetProvider::class.java).apply {
                    action = ACTION_RUN_SLOT
                    putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId)
                    putExtra(EXTRA_MACRO_CMD, cmd)
                }
                views.setOnClickPendingIntent(
                    viewId,
                    PendingIntent.getBroadcast(appCtx, appWidgetId * 10 + idx, clickIntent, piFlags),
                )
            }
            appWidgetManager.updateAppWidget(appWidgetId, views)
        }
    }
}
