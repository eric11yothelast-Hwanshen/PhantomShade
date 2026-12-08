package com.hwanshen.phantomshade.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SettingsNavigationRow
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.voice.AsrMode
import com.hwanshen.phantomshade.voice.ModelDownloader
import com.hwanshen.phantomshade.voice.ModelSpec

/**
 * SettingsScreen integration entry point (Rule 5: `VoiceModelsEntry(state) // [S3]`).
 * Hosts the offline KWS/ASR/VAD model manager BottomSheet (#33), ASR routing mode,
 * Android TTS settings (#34), and quick-trigger synced macros (#36).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VoiceModelsEntry(
    state: AppStateHolder,
    modifier: Modifier = Modifier,
) {
    var showSheet by remember { mutableStateOf(false) }
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    GlassCard(modifier = modifier, verticalSpacing = 6.dp) {
        val installedCount = state.installedModels.size
        SettingsNavigationRow(
            title = stringResource(R.string.s3_voice_models_entry_title),
            subtitle = stringResource(R.string.s3_voice_models_entry_subtitle),
            valueText = "$installedCount/${ModelDownloader.CATALOG.size}",
            onClick = {
                state.refreshInstalledModels()
                showSheet = true
            },
        )
        if (state.syncedMacros.isNotEmpty()) {
            HorizontalDivider(color = semantic.cardBorder)
            MacroQuickBar(state = state)
        }
    }

    if (showSheet) {
        VoiceModelsModalSheet(
            state = state,
            onDismiss = { showSheet = false },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VoiceModelsModalSheet(
    state: AppStateHolder,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        shape = RoundedCornerShape(
            topStart = ShadeTokens.SheetCorner,
            topEnd = ShadeTokens.SheetCorner,
        ),
        containerColor = MaterialTheme.colorScheme.surface,
    ) {
        VoiceModelsSheetContent(state = state)
    }
}

@Composable
private fun VoiceModelsSheetContent(state: AppStateHolder) {
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp)
            .padding(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            text = stringResource(R.string.s3_voice_models_sheet_title),
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
        )

        if (state.installedModels.isEmpty()) {
            Text(
                text = stringResource(R.string.s3_voice_models_missing_hint),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        // ── Model Download & Management (#33) ───────────────
        for (spec in ModelDownloader.CATALOG) {
            ModelSpecCard(state = state, spec = spec)
        }

        state.modelStatusMessage?.let { msg ->
            Text(
                text = msg,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
            )
        }

        HorizontalDivider(color = semantic.cardBorder)

        // ── ASR Execution Mode (#33) ────────────────────────
        Text(
            text = stringResource(R.string.s3_asr_mode_title),
            style = MaterialTheme.typography.titleSmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            FilterChip(
                selected = state.asrMode == AsrMode.FORWARD_DESKTOP,
                onClick = { state.updateAsrMode(AsrMode.FORWARD_DESKTOP) },
                label = { Text(stringResource(R.string.s3_asr_mode_forward)) },
            )
            FilterChip(
                selected = state.asrMode == AsrMode.LOCAL,
                onClick = { state.updateAsrMode(AsrMode.LOCAL) },
                label = { Text(stringResource(R.string.s3_asr_mode_local)) },
            )
        }

        HorizontalDivider(color = semantic.cardBorder)

        // ── Android TTS Feedback (#34) ──────────────────────
        SettingsSwitchRow(
            title = stringResource(R.string.s3_tts_title),
            subtitle = stringResource(R.string.s3_tts_subtitle),
            checked = state.ttsEnabled,
            onCheckedChange = { state.updateTtsEnabled(it) },
        )
        SettingsSwitchRow(
            title = stringResource(R.string.s3_tts_dnd_title),
            subtitle = stringResource(R.string.s3_tts_dnd_subtitle),
            checked = state.ttsDnd,
            onCheckedChange = { state.updateTtsDnd(it) },
        )

        Spacer(modifier = Modifier.height(4.dp))
    }
}

@Composable
private fun ModelSpecCard(
    state: AppStateHolder,
    spec: ModelSpec,
) {
    val installed = state.installedModels[spec.id]
    val isDownloading = state.downloadingModelId == spec.id
    val anyDownloading = state.downloadingModelId != null

    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(
            text = spec.displayName,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface,
        )
        if (installed != null) {
            Text(
                text = "${stringResource(R.string.s3_model_installed)} · ${installed.version}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (installed.sha256.isNotBlank()) {
                Text(
                    text = stringResource(R.string.s3_model_sha_label, installed.sha256.take(16)),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            Text(
                text = stringResource(R.string.s3_model_not_installed),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        if (isDownloading) {
            val pct = state.modelDownloadProgress.coerceIn(0, 100)
            LinearProgressIndicator(
                progress = { pct / 100f },
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(4.dp)),
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (isDownloading) {
                OutlinedButton(
                    onClick = { state.cancelVoiceModelDownload() },
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Text(
                        text = "${stringResource(R.string.s3_model_downloading, state.modelDownloadProgress.coerceAtLeast(0))} · ${stringResource(R.string.s3_model_btn_cancel)}",
                    )
                }
            } else {
                Button(
                    onClick = { state.downloadVoiceModel(spec) },
                    enabled = !anyDownloading,
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Text(text = stringResource(R.string.s3_model_btn_download))
                }
                if (installed != null) {
                    OutlinedButton(
                        onClick = { state.deleteVoiceModel(spec.id) },
                        enabled = !anyDownloading,
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Text(text = stringResource(R.string.s3_model_btn_delete))
                    }
                }
            }
        }
    }
}

/**
 * One-tap synced macro button bar (#36).
 * Reusable in LinkScreen (by Shell 5) and surfaced inside VoiceModelsEntry.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MacroQuickBar(
    state: AppStateHolder,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        SectionHeader(title = stringResource(R.string.s3_macros_title))
        if (state.syncedMacros.isEmpty()) {
            Text(
                text = stringResource(R.string.s3_macros_empty),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                for (macro in state.syncedMacros) {
                    OutlinedButton(
                        onClick = { state.triggerMacro(macro) },
                        enabled = state.connected,
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    ) {
                        Text(
                            text = macro.label,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
        }
    }
}
