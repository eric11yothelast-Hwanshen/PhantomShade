package com.hwanshen.phantomshade.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.KeyboardArrowUp
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.PhantomMarkdownText
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.update.UpdateInstaller

/**
 * #73 Upgraded in-app Update Center card:
 * - Stable / Beta release channel selector
 * - Live download percentage progress & cancel control
 * - SHA-256 verification status badge + async verification spinner
 * - Bilingual release notes rendered via [PhantomMarkdownText]
 */
@Composable
fun UpdateCenterSection(
    state: AppStateHolder,
    highlighted: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    var notesExpanded by remember(state.updateInfo?.latest) { mutableStateOf(true) }

    val channelOptions = listOf(
        stringResource(R.string.settings_channel_stable),
        stringResource(R.string.settings_channel_beta),
    )
    val channelIdx = if (state.updateChannel == AppStateHolder.CHANNEL_BETA) 1 else 0

    val cardMod = if (highlighted) {
        modifier.border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(ShadeTokens.CardCorner))
    } else {
        modifier
    }

    GlassCard(modifier = cardMod, verticalSpacing = 12.dp) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Icon(
                imageVector = ShadeIcons.Update,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(20.dp),
            )
            Text(
                text = stringResource(R.string.settings_updates_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f),
            )
            state.updateInfo?.let { info ->
                StatusPill(
                    text = if (info.sha256Url != null) {
                        stringResource(R.string.update_sha256_badge_ok)
                    } else {
                        stringResource(R.string.update_sha256_badge_none)
                    },
                    tone = if (info.sha256Url != null) StatusTone.OK else StatusTone.IDLE,
                )
            }
        }

        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                text = stringResource(R.string.settings_channel_title),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            SegmentedSelector(
                options = channelOptions,
                selectedIndex = channelIdx,
                onSelect = { idx ->
                    state.selectUpdateChannel(
                        if (idx == 1) AppStateHolder.CHANNEL_BETA else AppStateHolder.CHANNEL_STABLE,
                    )
                },
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                onClick = { state.checkForUpdates() },
                enabled = !state.checkingUpdate && !state.apkDownloading && !state.apkVerifying,
                modifier = Modifier.weight(1f),
            ) {
                Text(
                    stringResource(
                        if (state.checkingUpdate) R.string.settings_btn_checking else R.string.settings_btn_check_updates,
                    ),
                )
            }
            val latestInfo = state.updateInfo
            if (latestInfo?.apkUrl != null && !state.apkDownloading && !state.apkVerifying) {
                OutlinedButton(
                    onClick = { state.startApkDownload() },
                    modifier = Modifier.weight(1f),
                ) {
                    Icon(
                        imageVector = ShadeIcons.Download,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(stringResource(R.string.settings_btn_download_install, latestInfo.latest))
                }
            }
        }

        if (state.apkDownloading) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                val pct = state.apkProgress.coerceIn(0, 100)
                if (state.apkProgress >= 0) {
                    LinearProgressIndicator(
                        progress = { pct / 100f },
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else {
                    LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = if (state.apkProgress >= 0) {
                            stringResource(R.string.update_progress_label, pct)
                        } else {
                            stringResource(R.string.update_downloading, state.updateInfo?.latest.orEmpty())
                        },
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    TextButton(onClick = { state.cancelApkDownload() }) {
                        Text(stringResource(R.string.common_cancel))
                    }
                }
            }
        }

        if (state.apkVerifying) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                Text(
                    text = stringResource(R.string.update_verifying_sha256),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }
        }

        state.updateSha256Status?.let { vStatus ->
            val (msgRes, tone) = when (vStatus) {
                UpdateInstaller.VerifyStatus.VERIFIED -> R.string.update_sha256_verified to StatusTone.OK
                UpdateInstaller.VerifyStatus.MISMATCH_DELETED -> R.string.update_sha256_mismatch to StatusTone.ERROR
                UpdateInstaller.VerifyStatus.SKIPPED_NO_SIDECAR -> R.string.update_sha256_skipped to StatusTone.PENDING
                UpdateInstaller.VerifyStatus.ERROR -> R.string.update_sha256_skipped to StatusTone.ERROR
            }
            StatusPill(text = stringResource(msgRes), tone = tone)
        }

        state.updateResult?.let { res ->
            Text(
                text = res,
                style = MaterialTheme.typography.bodySmall,
                color = when (state.updateResultTone) {
                    StatusTone.OK -> semantic.statusOk
                    StatusTone.ERROR -> semantic.statusError
                    StatusTone.PENDING -> semantic.statusPending
                    StatusTone.IDLE -> MaterialTheme.colorScheme.onSurfaceVariant
                },
            )
        }

        val info = state.updateInfo
        if (info != null && info.notes.isNotBlank()) {
            HorizontalDivider(color = semantic.cardBorder)
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .clickable { notesExpanded = !notesExpanded }
                    .padding(vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = stringResource(R.string.settings_release_notes_title),
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Medium,
                )
                Icon(
                    imageVector = if (notesExpanded) {
                        Icons.Rounded.KeyboardArrowUp
                    } else {
                        Icons.Rounded.KeyboardArrowDown
                    },
                    contentDescription = null,
                )
            }
            AnimatedVisibility(visible = notesExpanded) {
                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(max = 260.dp)
                            .verticalScroll(rememberScrollState())
                            .padding(12.dp),
                    ) {
                        PhantomMarkdownText(
                            markdown = info.notes,
                            color = MaterialTheme.colorScheme.onSurface,
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                }
            }
        }
    }
}
