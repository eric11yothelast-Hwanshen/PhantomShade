package com.hwanshen.phantomshade.widget

import android.app.Activity
import android.appwidget.AppWidgetManager
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.AppSessionRuntime
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.PhantomShadeTheme
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.ShadePrefs

/**
 * #70 Configuration activity launched on placing or long-pressing the Macro Launcher Widget.
 */
class MacroWidgetConfigActivity : ComponentActivity() {

    override fun attachBaseContext(newBase: android.content.Context) {
        super.attachBaseContext(AppLocaleHelper.wrapContext(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setResult(Activity.RESULT_CANCELED)

        val appWidgetId = intent?.getIntExtra(
            AppWidgetManager.EXTRA_APPWIDGET_ID,
            AppWidgetManager.INVALID_APPWIDGET_ID,
        ) ?: AppWidgetManager.INVALID_APPWIDGET_ID
        if (appWidgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish()
            return
        }

        val initialSlots = MacroWidgetPrefs.getSlots(this, appWidgetId)
        val synced = AppSessionRuntime.get(this).syncedMacros.map { it.label.ifBlank { it.trigger } }

        setContent {
            val highContrast = ShadePrefs.isHighContrast(this)
            val accent = AccentPreset.fromId(ShadePrefs.getAccentPresetId(this))
            PhantomShadeTheme(
                themeMode = ThemeMode.SYSTEM,
                accentPreset = accent,
                highContrast = highContrast,
            ) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    MacroWidgetConfigScreen(
                        initialSlots = initialSlots,
                        syncedMacros = synced,
                        onSave = { chosen ->
                            MacroWidgetPrefs.setSlots(this, appWidgetId, chosen)
                            MacroLauncherWidgetProvider.updateWidget(
                                this,
                                AppWidgetManager.getInstance(this),
                                appWidgetId,
                            )
                            setResult(
                                Activity.RESULT_OK,
                                Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId),
                            )
                            finish()
                        },
                        onCancel = { finish() },
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MacroWidgetConfigScreen(
    initialSlots: List<String>,
    syncedMacros: List<String>,
    onSave: (List<String>) -> Unit,
    onCancel: () -> Unit,
) {
    val selectedSlots = remember {
        mutableStateListOf<String>().apply { addAll(initialSlots.take(MacroWidgetPrefs.MAX_SLOTS)) }
    }
    var customInput by remember { mutableStateOf("") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            text = stringResource(R.string.widget_macro_config_title),
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.Bold,
        )

        GlassCard(verticalSpacing = 8.dp) {
            repeat(MacroWidgetPrefs.MAX_SLOTS) { idx ->
                val value = selectedSlots.getOrNull(idx)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = stringResource(R.string.widget_macro_slot_label, idx + 1),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        text = value ?: stringResource(R.string.widget_macro_slot_unassigned),
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.weight(1f),
                    )
                    if (value != null) {
                        IconButton(onClick = { selectedSlots.removeAt(idx) }) {
                            Icon(
                                imageVector = Icons.Rounded.Close,
                                contentDescription = stringResource(R.string.widget_macro_clear_slot),
                            )
                        }
                    }
                }
            }
        }

        if (syncedMacros.isEmpty()) {
            Text(
                text = stringResource(R.string.widget_macro_config_empty),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                syncedMacros.forEach { macro ->
                    val chosen = selectedSlots.contains(macro)
                    FilterChip(
                        selected = chosen,
                        onClick = {
                            if (chosen) {
                                selectedSlots.remove(macro)
                            } else if (selectedSlots.size < MacroWidgetPrefs.MAX_SLOTS) {
                                selectedSlots.add(macro)
                            }
                        },
                        label = { Text(macro) },
                    )
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinedTextField(
                value = customInput,
                onValueChange = { customInput = it },
                placeholder = { Text(stringResource(R.string.widget_macro_custom_hint)) },
                singleLine = true,
                modifier = Modifier.weight(1f),
            )
            Button(
                enabled = customInput.isNotBlank() && selectedSlots.size < MacroWidgetPrefs.MAX_SLOTS,
                onClick = {
                    val trimmed = customInput.trim()
                    if (trimmed.isNotEmpty() && !selectedSlots.contains(trimmed)) {
                        selectedSlots.add(trimmed)
                        customInput = ""
                    }
                },
            ) {
                Text(stringResource(R.string.widget_macro_add))
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            TextButton(
                onClick = onCancel,
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.common_cancel))
            }
            Button(
                onClick = { onSave(selectedSlots.toList()) },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.widget_macro_config_save))
            }
        }
    }
}
