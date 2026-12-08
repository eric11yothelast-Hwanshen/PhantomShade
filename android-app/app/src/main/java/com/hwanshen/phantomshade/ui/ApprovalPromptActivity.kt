package com.hwanshen.phantomshade.ui

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.link.ApprovalManager
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.GlassTier
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.PhantomShadeTheme
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.delay

/**
 * #72 Urgent approval prompt shown from high-priority approval notification or lock screen.
 */
class ApprovalPromptActivity : ComponentActivity() {

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(AppLocaleHelper.wrapContext(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val requestId = intent.getStringExtra(ApprovalManager.EXTRA_REQUEST_ID).orEmpty()
        val toolName = intent.getStringExtra(ApprovalManager.EXTRA_TOOL_NAME).orEmpty()
        val summary = intent.getStringExtra(ApprovalManager.EXTRA_SUMMARY).orEmpty()
        val source = intent.getStringExtra(ApprovalManager.EXTRA_SOURCE).orEmpty()
        val expiresAtMs = intent.getLongExtra(
            ApprovalManager.EXTRA_EXPIRES_AT_MS,
            System.currentTimeMillis() + 45_000L,
        )

        if (requestId.isBlank()) {
            finish()
            return
        }

        val prefs = getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
        val themeMode = ThemeMode.fromPref(
            prefs.getString(ThemeMode.KEY_THEME_MODE, null),
            prefs.getBoolean(AppStateHolder.KEY_DARK_THEME, true),
        )
        val dynamicColor = prefs.getBoolean(ThemeMode.KEY_DYNAMIC_COLOR, false)
        val accentPreset = AccentPreset.fromId(ShadePrefs.getAccentPresetId(this))
        val highContrast = ShadePrefs.isHighContrast(this)

        setContent {
            PhantomShadeTheme(
                themeMode = themeMode,
                dynamicColor = dynamicColor,
                accentPreset = accentPreset,
                highContrast = highContrast,
            ) {
                var remainingSec by remember {
                    mutableIntStateOf(((expiresAtMs - System.currentTimeMillis()) / 1000L).toInt().coerceAtLeast(1))
                }
                LaunchedEffect(requestId) {
                    while (remainingSec > 0 && ApprovalManager.isPending(requestId)) {
                        delay(1_000L)
                        remainingSec = ((expiresAtMs - System.currentTimeMillis()) / 1000L).toInt().coerceAtLeast(0)
                    }
                    if (!ApprovalManager.isPending(requestId)) {
                        finish()
                    }
                }

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(MaterialTheme.colorScheme.scrim.copy(alpha = 0.68f))
                        .padding(20.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    GlassCard(
                        tier = GlassTier.FLOATING,
                        cornerRadius = 24.dp,
                        contentPadding = 20.dp,
                        verticalSpacing = 14.dp,
                    ) {
                        Text(
                            text = stringResource(R.string.approval_notif_title, toolName),
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        if (source.isNotBlank()) {
                            Text(
                                text = stringResource(R.string.approval_prompt_source, source),
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary,
                            )
                        }
                        if (summary.isNotBlank()) {
                            Text(
                                text = summary,
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(
                                        MaterialTheme.colorScheme.surfaceVariant,
                                        RoundedCornerShape(12.dp),
                                    )
                                    .padding(12.dp),
                            )
                        }
                        Text(
                            text = stringResource(R.string.approval_prompt_expires, remainingSec),
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            OutlinedButton(
                                onClick = {
                                    ApprovalManager.resolve(applicationContext, requestId, "deny")
                                    finish()
                                },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(text = stringResource(R.string.approval_btn_deny))
                            }
                            Button(
                                onClick = {
                                    ApprovalManager.resolve(applicationContext, requestId, "allow")
                                    finish()
                                },
                                colors = ButtonDefaults.buttonColors(),
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(text = stringResource(R.string.approval_btn_allow))
                            }
                        }
                    }
                }
            }
        }
    }
}
