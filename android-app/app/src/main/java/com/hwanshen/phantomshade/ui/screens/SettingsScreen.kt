package com.hwanshen.phantomshade.ui.screens

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.os.Build
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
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
import androidx.compose.material.icons.rounded.Clear
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.Version
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.PermissionHubActivity
import com.hwanshen.phantomshade.ui.SettingsCatalog
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.SettingsNavigationRow
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.components.SettingsTagRow
import com.hwanshen.phantomshade.ui.components.ShadeMotion
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.util.AppLocaleHelper

private tailrec fun Context.findActivityOrNull(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivityOrNull()
    else -> null
}

/**
 * Tab 3 (#60): Structured Settings Catalog with real-time search across 6 categories:
 * Appearance / Link / Voice / Keep-alive / Updates / About.
 * Preserves every legacy setting and integrates #51 PermissionHub, #53 Keep-Alive,
 * #57 ThemeMode + Dynamic Color, and #58 Per-App Language.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    state: AppStateHolder,
    themeMode: ThemeMode = ThemeMode.DARK,
    onSelectThemeMode: (ThemeMode) -> Unit = {},
    dynamicColor: Boolean = false,
    onToggleDynamicColor: (Boolean) -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var searchQuery by remember { mutableStateOf("") }
    var showChannelSheet by remember { mutableStateOf(false) }
    var showLanguageSheet by remember { mutableStateOf(false) }
    var releaseNotesExpanded by remember { mutableStateOf(false) }
    var keepAliveEnabled by remember { mutableStateOf(KeepAlivePolicy.isKeepAliveEnabled(context)) }
    var languageMode by remember { mutableStateOf(AppLocaleHelper.getEffectiveMode(context)) }

    val semantic = MaterialTheme.colorScheme.shadeSemantic

    val localizedLabels = mapOf(
        SettingsCatalog.ID_THEME to stringResource(R.string.settings_theme_title),
        SettingsCatalog.ID_DYNAMIC_COLOR to stringResource(R.string.settings_dynamic_color_title),
        SettingsCatalog.ID_LANGUAGE to stringResource(R.string.settings_language_title),
        SettingsCatalog.ID_CLIPBOARD_SYNC to stringResource(R.string.settings_clipboard_title),
        SettingsCatalog.ID_AUTO_CONNECT to stringResource(R.string.settings_autoconnect_title),
        SettingsCatalog.ID_VOICE_WAKE to stringResource(R.string.settings_voice_ready_title),
        SettingsCatalog.ID_AUTOSTART to stringResource(R.string.settings_autostart_title),
        SettingsCatalog.ID_KEEP_ALIVE to stringResource(R.string.settings_keepalive_title),
        SettingsCatalog.ID_PERMISSION_HUB to stringResource(R.string.settings_perm_hub_title),
        SettingsCatalog.ID_UPDATES to stringResource(R.string.settings_updates_title),
        SettingsCatalog.ID_ABOUT to stringResource(R.string.settings_about_title),
    )

    val matchingIds = remember(searchQuery, localizedLabels) {
        SettingsCatalog.filterMatchingIds(searchQuery, localizedLabels)
    }

    val showAppearance = matchingIds.contains(SettingsCatalog.ID_THEME) ||
        matchingIds.contains(SettingsCatalog.ID_DYNAMIC_COLOR) ||
        matchingIds.contains(SettingsCatalog.ID_LANGUAGE)
    val showLink = matchingIds.contains(SettingsCatalog.ID_CLIPBOARD_SYNC) ||
        matchingIds.contains(SettingsCatalog.ID_AUTO_CONNECT)
    val showVoice = matchingIds.contains(SettingsCatalog.ID_VOICE_WAKE)
    val showKeepAlive = matchingIds.contains(SettingsCatalog.ID_AUTOSTART) ||
        matchingIds.contains(SettingsCatalog.ID_KEEP_ALIVE) ||
        matchingIds.contains(SettingsCatalog.ID_PERMISSION_HUB)
    val showUpdates = matchingIds.contains(SettingsCatalog.ID_UPDATES)
    val showAbout = matchingIds.contains(SettingsCatalog.ID_ABOUT)

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // ── #60 Live Search Bar ───────────────────────────────
        OutlinedTextField(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            singleLine = true,
            shape = RoundedCornerShape(ShadeTokens.InputCorner),
            placeholder = {
                Text(
                    text = stringResource(R.string.settings_search_placeholder),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            },
            leadingIcon = {
                Icon(
                    imageVector = Icons.Rounded.Search,
                    contentDescription = null,
                    modifier = Modifier.size(20.dp),
                )
            },
            trailingIcon = {
                if (searchQuery.isNotEmpty()) {
                    IconButton(onClick = { searchQuery = "" }) {
                        Icon(
                            imageVector = Icons.Rounded.Clear,
                            contentDescription = stringResource(R.string.common_clear),
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            },
            modifier = Modifier.fillMaxWidth(),
        )

        if (matchingIds.isEmpty()) {
            GlassCard {
                Text(
                    text = stringResource(R.string.settings_search_empty),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }

        // ── 1. Appearance (#57, #58) ──────────────────────────
        if (showAppearance) {
            GlassCard(verticalSpacing = 6.dp) {
                SectionHeader(title = stringResource(R.string.settings_appearance_category))

                if (matchingIds.contains(SettingsCatalog.ID_THEME)) {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(
                            text = stringResource(R.string.settings_theme_title),
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.onSurface,
                        )
                        Text(
                            text = stringResource(R.string.settings_theme_subtitle),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        val modes = listOf(ThemeMode.SYSTEM, ThemeMode.LIGHT, ThemeMode.DARK)
                        val modeLabels = listOf(
                            stringResource(R.string.settings_theme_system),
                            stringResource(R.string.settings_theme_light),
                            stringResource(R.string.settings_theme_dark),
                        )
                        SegmentedSelector(
                            options = modeLabels,
                            selectedIndex = modes.indexOf(themeMode).coerceAtLeast(0),
                            onSelect = { idx -> onSelectThemeMode(modes[idx]) },
                        )
                    }
                }

                if (matchingIds.contains(SettingsCatalog.ID_DYNAMIC_COLOR)) {
                    if (matchingIds.contains(SettingsCatalog.ID_THEME)) {
                        HorizontalDivider(color = semantic.cardBorder)
                    }
                    val supportsDynamic = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                    SettingsSwitchRow(
                        title = stringResource(R.string.settings_dynamic_color_title),
                        subtitle = stringResource(
                            if (supportsDynamic) R.string.settings_dynamic_color_subtitle
                            else R.string.settings_dynamic_color_unsupported,
                        ),
                        checked = supportsDynamic && dynamicColor,
                        enabled = supportsDynamic,
                        onCheckedChange = onToggleDynamicColor,
                    )
                }

                if (matchingIds.contains(SettingsCatalog.ID_LANGUAGE)) {
                    if (matchingIds.contains(SettingsCatalog.ID_THEME) ||
                        matchingIds.contains(SettingsCatalog.ID_DYNAMIC_COLOR)
                    ) {
                        HorizontalDivider(color = semantic.cardBorder)
                    }
                    val langLabel = when (languageMode) {
                        AppLocaleHelper.MODE_EN -> stringResource(R.string.settings_language_en)
                        AppLocaleHelper.MODE_ZH_TW -> stringResource(R.string.settings_language_zh_tw)
                        else -> stringResource(R.string.settings_language_system)
                    }
                    SettingsNavigationRow(
                        title = stringResource(R.string.settings_language_title),
                        subtitle = stringResource(R.string.settings_language_subtitle),
                        valueText = langLabel,
                        onClick = { showLanguageSheet = true },
                    )
                }
            }
        }

        // ── 2. Link ───────────────────────────────────────────
        if (showLink) {
            GlassCard(verticalSpacing = 4.dp) {
                SectionHeader(
                    title = stringResource(R.string.settings_link_category),
                    modifier = Modifier.padding(bottom = 4.dp),
                )
                if (matchingIds.contains(SettingsCatalog.ID_CLIPBOARD_SYNC)) {
                    SettingsSwitchRow(
                        title = stringResource(R.string.settings_clipboard_title),
                        subtitle = stringResource(R.string.settings_clipboard_subtitle),
                        checked = state.clipboardSync,
                        onCheckedChange = { state.updateClipboardSync(it) },
                    )
                }
                if (matchingIds.contains(SettingsCatalog.ID_CLIPBOARD_SYNC) &&
                    matchingIds.contains(SettingsCatalog.ID_AUTO_CONNECT)
                ) {
                    HorizontalDivider(color = semantic.cardBorder)
                }
                if (matchingIds.contains(SettingsCatalog.ID_AUTO_CONNECT)) {
                    SettingsSwitchRow(
                        title = stringResource(R.string.settings_autoconnect_title),
                        subtitle = stringResource(R.string.settings_autoconnect_subtitle),
                        checked = state.autoConnect,
                        onCheckedChange = { state.updateAutoConnect(it) },
                    )
                }
            }
        }

        // ── 3. Voice ──────────────────────────────────────────
        if (showVoice) {
            GlassCard(verticalSpacing = 4.dp) {
                SectionHeader(
                    title = stringResource(R.string.settings_voice_category),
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
                VoiceModelsEntry(state) // [S3]
            }
        }

        // ── 4. Keep-alive & Permissions (#51, #53) ────────────
        if (showKeepAlive) {
            GlassCard(verticalSpacing = 4.dp) {
                SectionHeader(
                    title = stringResource(R.string.settings_keepalive_category),
                    modifier = Modifier.padding(bottom = 4.dp),
                )
                if (matchingIds.contains(SettingsCatalog.ID_AUTOSTART)) {
                    SettingsSwitchRow(
                        title = stringResource(R.string.settings_autostart_title),
                        subtitle = stringResource(R.string.settings_autostart_subtitle),
                        checked = state.autostartEnabled,
                        onCheckedChange = { state.updateAutostart(it) },
                    )
                }
                if (matchingIds.contains(SettingsCatalog.ID_KEEP_ALIVE)) {
                    if (matchingIds.contains(SettingsCatalog.ID_AUTOSTART)) {
                        HorizontalDivider(color = semantic.cardBorder)
                    }
                    SettingsSwitchRow(
                        title = stringResource(R.string.settings_keepalive_title),
                        subtitle = stringResource(R.string.settings_keepalive_subtitle),
                        checked = keepAliveEnabled,
                        onCheckedChange = { enabled ->
                            keepAliveEnabled = enabled
                            KeepAlivePolicy.setKeepAliveEnabled(context, enabled)
                        },
                    )
                }
                if (matchingIds.contains(SettingsCatalog.ID_PERMISSION_HUB)) {
                    if (matchingIds.contains(SettingsCatalog.ID_AUTOSTART) ||
                        matchingIds.contains(SettingsCatalog.ID_KEEP_ALIVE)
                    ) {
                        HorizontalDivider(color = semantic.cardBorder)
                    }
                    SettingsNavigationRow(
                        title = stringResource(R.string.settings_perm_hub_title),
                        subtitle = stringResource(R.string.settings_perm_hub_subtitle),
                        onClick = { PermissionHubActivity.launch(context) },
                    )
                }
            }
        }

        // ── 5. Updates ────────────────────────────────────────
        if (showUpdates) {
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
                        animationSpec = ShadeMotion.FloatSpring,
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
                        enter = ShadeMotion.ExpandEnter,
                        exit = ShadeMotion.ExpandExit,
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
        }

        // ── 6. About ──────────────────────────────────────────
        if (showAbout) {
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
    }

    // ── Update Channel Bottom Sheet ───────────────────────────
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
                SheetOptionRow(
                    title = stringResource(R.string.settings_channel_stable),
                    subtitle = stringResource(R.string.settings_channel_stable_desc),
                    selected = state.updateChannel == AppStateHolder.CHANNEL_STABLE,
                    onClick = {
                        state.selectUpdateChannel(AppStateHolder.CHANNEL_STABLE)
                        showChannelSheet = false
                    },
                )
                SheetOptionRow(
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

    // ── #58 Language Picker Bottom Sheet ──────────────────────
    if (showLanguageSheet) {
        val sheetState = rememberModalBottomSheetState()
        ModalBottomSheet(
            onDismissRequest = { showLanguageSheet = false },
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
                    text = stringResource(R.string.settings_language_sheet_title),
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Spacer(modifier = Modifier.height(4.dp))
                val langOptions = listOf(
                    AppLocaleHelper.MODE_SYSTEM to stringResource(R.string.settings_language_system),
                    AppLocaleHelper.MODE_EN to stringResource(R.string.settings_language_en),
                    AppLocaleHelper.MODE_ZH_TW to stringResource(R.string.settings_language_zh_tw),
                )
                langOptions.forEach { (mode, label) ->
                    SheetOptionRow(
                        title = label,
                        subtitle = null,
                        selected = languageMode == mode,
                        onClick = {
                            languageMode = mode
                            showLanguageSheet = false
                            AppLocaleHelper.applyLanguageMode(
                                context = context,
                                rawMode = mode,
                                activity = context.findActivityOrNull(),
                            )
                        },
                    )
                }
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
private fun SheetOptionRow(
    title: String,
    subtitle: String?,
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
            if (!subtitle.isNullOrBlank()) {
                Text(
                    text = subtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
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
