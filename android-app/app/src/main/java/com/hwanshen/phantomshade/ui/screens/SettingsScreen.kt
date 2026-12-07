package com.hwanshen.phantomshade.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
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
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.Version
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SettingsNavigationRow
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.components.SettingsTagRow
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic

/**
 * Tab 3: General settings, Updates (with bottom sheet channel picker, in-app APK download/install,
 * collapsible release notes), Experimental features (Offline Voice Wake), and About.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    state: AppStateHolder,
    modifier: Modifier = Modifier,
) {
    var showChannelSheet by remember { mutableStateOf(false) }
    var releaseNotesExpanded by remember { mutableStateOf(false) }
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // ── General ─────────────────────────────────────────
        GlassCard(verticalSpacing = 4.dp) {
            SectionHeader(
                title = stringResource(R.string.settings_general_title),
                modifier = Modifier.padding(bottom = 4.dp),
            )
            SettingsSwitchRow(
                title = stringResource(R.string.settings_autostart_title),
                subtitle = stringResource(R.string.settings_autostart_subtitle),
                checked = state.autostartEnabled,
                onCheckedChange = { state.updateAutostart(it) },
            )
            HorizontalDivider(color = semantic.cardBorder)
            SettingsSwitchRow(
                title = stringResource(R.string.settings_clipboard_title),
                subtitle = stringResource(R.string.settings_clipboard_subtitle),
                checked = state.clipboardSync,
                onCheckedChange = { state.updateClipboardSync(it) },
            )
            HorizontalDivider(color = semantic.cardBorder)
            SettingsSwitchRow(
                title = stringResource(R.string.settings_autoconnect_title),
                subtitle = stringResource(R.string.settings_autoconnect_subtitle),
                checked = state.autoConnect,
                onCheckedChange = { state.updateAutoConnect(it) },
            )
        }

        // ── Updates ─────────────────────────────────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.settings_updates_title))

            val channelLabel = if (state.updateChannel == AppStateHolder.CHANNEL_BETA) {
                stringResource(R.string.settings_channel_beta)
            } else {
                stringResource(R.string.settings_channel_stable)
            }
            SettingsNavigationRow(
                title = stringResource(R.string.settings_channel_title),
                subtitle = stringResource(R.string.settings_channel_subtitle),
                valueText = channelLabel,
                onClick = { showChannelSheet = true },
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Button(
                    onClick = { state.checkForUpdates() },
                    enabled = !state.checkingUpdate,
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(
                            if (state.checkingUpdate) R.string.settings_btn_checking
                            else R.string.settings_btn_check_updates,
                        ),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                OutlinedButton(
                    onClick = { state.openReleasesPage() },
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.settings_btn_downloads_page),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            // Semantic status banner (zero emoji)
            state.updateResult?.let { resultText ->
                UpdateResultBanner(
                    text = resultText,
                    tone = state.updateResultTone,
                )
            }

            val info = state.updateInfo
            if (info != null && info.isNewer && info.apkUrl != null) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = { state.startApkDownload() },
                        enabled = !state.apkDownloading,
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                    ) {
                        Text(
                            text = if (state.apkDownloading) {
                                stringResource(
                                    R.string.settings_btn_downloading,
                                    state.apkProgress.coerceAtLeast(0),
                                )
                            } else {
                                stringResource(R.string.settings_btn_download_install, info.latest)
                            },
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if (state.apkDownloading) {
                        OutlinedButton(
                            onClick = { state.cancelApkDownload() },
                            modifier = Modifier.weight(1f),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                        ) {
                            Text(
                                text = stringResource(R.string.common_cancel),
                                maxLines = 1,
                                softWrap = false,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                }

                if (state.apkDownloading) {
                    LinearProgressIndicator(
                        progress = { state.apkProgress.coerceAtLeast(0) / 100f },
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(4.dp)),
                    )
                }
            }

            if (info != null && info.isNewer && info.notes.isNotBlank()) {
                val chevronRotation by animateFloatAsState(
                    targetValue = if (releaseNotesExpanded) 180f else 0f,
                    animationSpec = spring(dampingRatio = 0.75f, stiffness = 400f),
                    label = "releaseNotesChevron",
                )
                HorizontalDivider(color = semantic.cardBorder)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(ShadeTokens.InputCorner))
                        .clickable(role = Role.Button) {
                            releaseNotesExpanded = !releaseNotesExpanded
                        }
                        .padding(vertical = 6.dp, horizontal = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = stringResource(R.string.settings_release_notes_title),
                        style = MaterialTheme.typography.titleSmall,
                        color = MaterialTheme.colorScheme.primary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Icon(
                        imageVector = Icons.Rounded.KeyboardArrowDown,
                        contentDescription = stringResource(
                            if (releaseNotesExpanded) R.string.settings_release_notes_collapse
                            else R.string.settings_release_notes_expand,
                        ),
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier
                            .size(20.dp)
                            .graphicsLayer { rotationZ = chevronRotation },
                    )
                }
                AnimatedVisibility(
                    visible = releaseNotesExpanded,
                    enter = expandVertically() + fadeIn(),
                    exit = shrinkVertically() + fadeOut(),
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(max = 220.dp)
                            .clip(RoundedCornerShape(ShadeTokens.InputCorner))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .verticalScroll(rememberScrollState())
                            .padding(12.dp),
                    ) {
                        Text(
                            text = info.notes,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }

        // ── Experimental (Coming Soon) ──────────────────────
        GlassCard(verticalSpacing = 4.dp) {
            SectionHeader(
                title = stringResource(R.string.settings_experimental_title),
                modifier = Modifier.padding(bottom = 4.dp),
            )
            if (state.voiceNativeAvailable) {
                SettingsSwitchRow(
                    title = stringResource(R.string.settings_voice_ready_title),
                    subtitle = stringResource(R.string.settings_voice_ready_subtitle),
                    checked = state.voiceRunning,
                    onCheckedChange = { state.setVoiceWakeEnabled(it) },
                )
            } else {
                SettingsTagRow(
                    title = stringResource(R.string.settings_voice_pending_title),
                    subtitle = stringResource(R.string.settings_voice_pending_subtitle),
                    tagText = stringResource(R.string.settings_voice_coming_soon),
                )
            }
        }
        VoiceModelsEntry(state) // [S3]

        // ── About ───────────────────────────────────────────
        GlassCard(verticalSpacing = 8.dp) {
            SectionHeader(title = stringResource(R.string.settings_about_title))
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(R.string.settings_about_version, Version.APP_VERSION),
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    text = stringResource(R.string.settings_about_tagline),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            HorizontalDivider(color = semantic.cardBorder)
            SettingsNavigationRow(
                title = stringResource(R.string.settings_about_repo_title),
                subtitle = stringResource(R.string.settings_about_repo_subtitle),
                onClick = { state.openRepoPage() },
            )
        }
    }

    // ── Update Channel Bottom Sheet ─────────────────────────
    if (showChannelSheet) {
        val sheetState = rememberModalBottomSheetState()
        ModalBottomSheet(
            onDismissRequest = { showChannelSheet = false },
            sheetState = sheetState,
            shape = RoundedCornerShape(
                topStart = ShadeTokens.SheetCorner,
                topEnd = ShadeTokens.SheetCorner,
            ),
            containerColor = MaterialTheme.colorScheme.surface,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp)
                    .padding(bottom = 28.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = stringResource(R.string.settings_channel_sheet_title),
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(modifier = Modifier.height(4.dp))
                ChannelOptionRow(
                    title = stringResource(R.string.settings_channel_stable),
                    subtitle = stringResource(R.string.settings_channel_stable_desc),
                    selected = state.updateChannel == AppStateHolder.CHANNEL_STABLE,
                    onClick = {
                        state.selectUpdateChannel(AppStateHolder.CHANNEL_STABLE)
                        showChannelSheet = false
                    },
                )
                ChannelOptionRow(
                    title = stringResource(R.string.settings_channel_beta),
                    subtitle = stringResource(R.string.settings_channel_beta_desc),
                    selected = state.updateChannel == AppStateHolder.CHANNEL_BETA,
                    onClick = {
                        state.selectUpdateChannel(AppStateHolder.CHANNEL_BETA)
                        showChannelSheet = false
                    },
                )
            }
        }
    }
}

@Composable
private fun UpdateResultBanner(
    text: String,
    tone: StatusTone,
) {
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val dotColor = when (tone) {
        StatusTone.OK -> semantic.statusOk
        StatusTone.PENDING -> semantic.statusPending
        StatusTone.IDLE -> semantic.statusIdle
        StatusTone.ERROR -> semantic.statusError
    }
    val containerColor = when (tone) {
        StatusTone.OK -> semantic.statusOkContainer
        StatusTone.PENDING -> semantic.statusPendingContainer
        StatusTone.IDLE -> semantic.statusIdleContainer
        StatusTone.ERROR -> semantic.statusErrorContainer
    }
    val textColor = when (tone) {
        StatusTone.OK -> semantic.onStatusOkContainer
        StatusTone.PENDING -> semantic.onStatusPendingContainer
        StatusTone.IDLE -> semantic.onStatusIdleContainer
        StatusTone.ERROR -> semantic.onStatusErrorContainer
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(ShadeTokens.InputCorner))
            .background(containerColor)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(
            modifier = Modifier
                .size(8.dp)
                .clip(CircleShape)
                .background(dotColor),
        )
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = textColor,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
    }
}

@Composable
private fun ChannelOptionRow(
    title: String,
    subtitle: String,
    selected: Boolean,
    onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(ShadeTokens.InputCorner)
    val bgColor = if (selected) {
        MaterialTheme.colorScheme.primaryContainer
    } else {
        MaterialTheme.colorScheme.surfaceVariant
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(bgColor)
            .clickable(role = Role.RadioButton, onClick = onClick)
            .heightIn(min = ShadeTokens.MinRowHeight)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = subtitle,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (selected) {
            Icon(
                imageVector = Icons.Rounded.Check,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(20.dp),
            )
        }
    }
}
