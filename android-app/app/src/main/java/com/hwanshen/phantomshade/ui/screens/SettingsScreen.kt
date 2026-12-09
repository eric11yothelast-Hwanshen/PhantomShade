package com.hwanshen.phantomshade.ui.screens

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.os.Build
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.Version
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.data.DbMaintenance
import com.hwanshen.phantomshade.overlay.PetOverlayPrefs
import com.hwanshen.phantomshade.security.ByokConfig
import com.hwanshen.phantomshade.security.EncryptedByokStore
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.shizuku.ShizukuDiagItem
import com.hwanshen.phantomshade.shizuku.ShizukuKeepAlive
import com.hwanshen.phantomshade.shizuku.ShizukuManager
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.PermissionHubActivity
import com.hwanshen.phantomshade.ui.SettingsCatalog
import com.hwanshen.phantomshade.ui.SettingsCategory
import com.hwanshen.phantomshade.ui.SettingsCategoryRegistry
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.PhantomMotion
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.SettingsNavigationRow
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.components.SettingsTagRow
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.BackgroundImageHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.roundToInt

private tailrec fun Context.findActivityOrNull(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivityOrNull()
    else -> null
}

/**
 * Tab 4 (#59/#62/#67/#68/#69/#72/#73): 8-Category Searchable Settings Center.
 * - Default view renders [SettingsHomeScreen] with 4 Core + collapsible 4 Advanced categories
 * - Supports deep linking & highlight glow from GlobalSearchOverlay or in-page search
 * - Strictly hides Shizuku section when Shizuku is not installed (#67)
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    state: AppStateHolder,
    themeMode: ThemeMode = ThemeMode.DARK,
    onSelectThemeMode: (ThemeMode) -> Unit = {},
    dynamicColor: Boolean = false,
    onToggleDynamicColor: (Boolean) -> Unit = {},
    accentPreset: AccentPreset = AccentPreset.PURPLE,
    onSelectAccentPreset: (AccentPreset) -> Unit = {},
    highContrast: Boolean = false,
    onToggleHighContrast: (Boolean) -> Unit = {},
    initialCategory: SettingsCategory? = null,
    initialHighlightId: String? = null,
    expandAllSettingsTrigger: Int = 0,
    onConsumedNavigation: () -> Unit = {},
    onOpenAiChat: () -> Unit = {},
    onRequestAudioPermission: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var selectedCategory by remember { mutableStateOf<SettingsCategory?>(initialCategory) }
    var searchQuery by remember { mutableStateOf("") }
    var highlightedId by remember { mutableStateOf<String?>(initialHighlightId) }
    var advancedExpanded by remember {
        mutableStateOf(ShadePrefs.isSettingsAdvancedExpanded(context))
    }

    val shizukuInstalled = remember { ShizukuManager.isShizukuInstalled(context) }

    LaunchedEffect(initialCategory, initialHighlightId, expandAllSettingsTrigger) {
        if (expandAllSettingsTrigger > 0) {
            advancedExpanded = true
            ShadePrefs.setSettingsAdvancedExpanded(context, true)
        }
        if (initialCategory != null) {
            selectedCategory = initialCategory
            if (SettingsCategoryRegistry.isAdvancedCategory(initialCategory)) {
                advancedExpanded = true
                ShadePrefs.setSettingsAdvancedExpanded(context, true)
            }
        }
        if (initialHighlightId != null) {
            highlightedId = initialHighlightId
        }
        if (initialCategory != null || initialHighlightId != null || expandAllSettingsTrigger > 0) {
            onConsumedNavigation()
        }
    }

    LaunchedEffect(highlightedId) {
        if (highlightedId != null) {
            delay(3_000L)
            highlightedId = null
        }
    }

    var showLanguageSheet by remember { mutableStateOf(false) }
    var languageMode by remember { mutableStateOf(AppLocaleHelper.getEffectiveMode(context)) }

    AnimatedContent(
        targetState = selectedCategory,
        modifier = modifier.fillMaxSize(),
        transitionSpec = {
            if (targetState != null) {
                PhantomMotion.PageEnter togetherWith PhantomMotion.PageExit
            } else {
                PhantomMotion.PagePopEnter togetherWith PhantomMotion.PagePopExit
            }
        },
        label = "settingsNavTransition",
    ) { activeCat ->
        if (activeCat == null) {
            SettingsHomeScreen(
                searchQuery = searchQuery,
                onSearchQueryChange = { searchQuery = it },
                advancedExpanded = advancedExpanded,
                onToggleAdvancedExpanded = {
                    val next = !advancedExpanded
                    advancedExpanded = next
                    ShadePrefs.setSettingsAdvancedExpanded(context, next)
                },
                shizukuInstalled = shizukuInstalled,
                onSelectCategory = { selectedCategory = it },
                onSelectSearchHit = { entry ->
                    if (SettingsCategoryRegistry.isFoldedByDefault(entry.id)) {
                        advancedExpanded = true
                        ShadePrefs.setSettingsAdvancedExpanded(context, true)
                    }
                    selectedCategory = entry.category
                    highlightedId = entry.id
                },
            )
        } else {
            SettingsCategoryDetailScreen(
                category = activeCat,
                state = state,
                highlightedId = highlightedId,
                themeMode = themeMode,
                onSelectThemeMode = onSelectThemeMode,
                dynamicColor = dynamicColor,
                onToggleDynamicColor = onToggleDynamicColor,
                accentPreset = accentPreset,
                onSelectAccentPreset = onSelectAccentPreset,
                highContrast = highContrast,
                onToggleHighContrast = onToggleHighContrast,
                languageMode = languageMode,
                shizukuInstalled = shizukuInstalled,
                onBack = {
                    selectedCategory = null
                    highlightedId = null
                },
                onOpenLanguageSheet = { showLanguageSheet = true },
                onOpenAiChat = onOpenAiChat,
                onRequestAudioPermission = onRequestAudioPermission,
            )
        }
    }

    if (showLanguageSheet) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { showLanguageSheet = false },
            sheetState = sheetState,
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
                )
                listOf(
                    AppLocaleHelper.MODE_SYSTEM to R.string.settings_language_system,
                    AppLocaleHelper.MODE_EN to R.string.settings_language_en,
                    AppLocaleHelper.MODE_ZH_TW to R.string.settings_language_zh_tw,
                ).forEach { (mode, labelRes) ->
                    SheetOptionRow(
                        title = stringResource(labelRes),
                        subtitle = null,
                        selected = languageMode == mode,
                        onClick = {
                            languageMode = mode
                            AppLocaleHelper.applyLanguageMode(context, mode)
                            showLanguageSheet = false
                            context.findActivityOrNull()?.recreate()
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun Modifier.highlightBorder(matchId: String, highlightedId: String?): Modifier {
    if (highlightedId != matchId) return this
    return this.border(
        width = 2.dp,
        color = MaterialTheme.colorScheme.primary,
        shape = RoundedCornerShape(ShadeTokens.CardCorner),
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SettingsCategoryDetailScreen(
    category: SettingsCategory,
    state: AppStateHolder,
    highlightedId: String?,
    themeMode: ThemeMode,
    onSelectThemeMode: (ThemeMode) -> Unit,
    dynamicColor: Boolean,
    onToggleDynamicColor: (Boolean) -> Unit,
    accentPreset: AccentPreset,
    onSelectAccentPreset: (AccentPreset) -> Unit,
    highContrast: Boolean,
    onToggleHighContrast: (Boolean) -> Unit,
    languageMode: String,
    shizukuInstalled: Boolean,
    onBack: () -> Unit,
    onOpenLanguageSheet: () -> Unit,
    onOpenAiChat: () -> Unit,
    onRequestAudioPermission: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val isDark = MaterialTheme.colorScheme.background.luminance() < 0.5f

    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(
                    imageVector = Icons.AutoMirrored.Rounded.ArrowBack,
                    contentDescription = stringResource(R.string.settings_back_cd),
                )
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = stringResource(category.titleRes),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                )
                if (highlightedId != null) {
                    Text(
                        text = stringResource(R.string.settings_highlighted_hint),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }
        }

        HorizontalDivider(color = semantic.cardBorder)

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 112.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            when (category) {
                SettingsCategory.QUICK -> {
                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_QUICK_PET, highlightedId),
                    ) {
                        SettingsSwitchRow(
                            title = stringResource(R.string.bento_pet_title),
                            subtitle = if (state.serviceRunning) {
                                stringResource(R.string.pet_status_running)
                            } else {
                                stringResource(R.string.pet_status_stopped)
                            },
                            checked = state.serviceRunning,
                            onCheckedChange = { want ->
                                if (want) state.startFloatingPet(onRequestAudioPermission)
                                else state.stopFloatingPet()
                            },
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_autoconnect_title),
                            subtitle = stringResource(R.string.settings_autoconnect_subtitle),
                            checked = state.autoConnect,
                            onCheckedChange = { state.updateAutoConnect(it) },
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
                            title = stringResource(R.string.s3_tts_dnd_title),
                            subtitle = stringResource(R.string.s3_tts_dnd_subtitle),
                            checked = state.ttsDnd,
                            onCheckedChange = { state.updateTtsDnd(it) },
                        )
                    }
                    GlassCard {
                        SettingsNavigationRow(
                            title = stringResource(R.string.byok_open_chat_btn),
                            subtitle = stringResource(R.string.byok_chat_title),
                            onClick = onOpenAiChat,
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsNavigationRow(
                            title = stringResource(R.string.settings_perm_hub_title),
                            subtitle = stringResource(R.string.settings_perm_hub_subtitle),
                            onClick = {
                                context.startActivity(Intent(context, PermissionHubActivity::class.java))
                            },
                        )
                    }
                }

                SettingsCategory.PET_APPEARANCE -> {
                    // Theme & Dynamic Color
                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_THEME, highlightedId),
                        verticalSpacing = 10.dp,
                    ) {
                        Text(
                            text = stringResource(R.string.settings_theme_title),
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        val modeLabels = listOf(
                            stringResource(R.string.settings_theme_system),
                            stringResource(R.string.settings_theme_light),
                            stringResource(R.string.settings_theme_dark),
                        )
                        val modeIndex = when (themeMode) {
                            ThemeMode.SYSTEM -> 0
                            ThemeMode.LIGHT -> 1
                            ThemeMode.DARK -> 2
                        }
                        SegmentedSelector(
                            options = modeLabels,
                            selectedIndex = modeIndex,
                            onSelect = { idx ->
                                onSelectThemeMode(
                                    when (idx) {
                                        0 -> ThemeMode.SYSTEM
                                        1 -> ThemeMode.LIGHT
                                        else -> ThemeMode.DARK
                                    },
                                )
                            },
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        val dynSupported = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_dynamic_color_title),
                            subtitle = if (dynSupported) {
                                stringResource(R.string.settings_dynamic_color_subtitle)
                            } else {
                                stringResource(R.string.settings_dynamic_color_unsupported)
                            },
                            checked = dynamicColor && dynSupported,
                            enabled = dynSupported,
                            onCheckedChange = onToggleDynamicColor,
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_DYNAMIC_COLOR, highlightedId),
                        )
                    }

                    // #62 Accent Palette + High Contrast + Motion Profile
                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_ACCENT, highlightedId),
                        verticalSpacing = 10.dp,
                    ) {
                        Text(
                            text = stringResource(R.string.settings_accent_title),
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            text = stringResource(R.string.settings_accent_subtitle),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            AccentPreset.entries.forEach { preset ->
                                val selected = preset == accentPreset
                                val swatchColor = if (isDark) preset.darkPrimary else preset.lightPrimary
                                Column(
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(10.dp))
                                        .clickable {
                                            ShadePrefs.setAccentPresetId(context, preset.id)
                                            onSelectAccentPreset(preset)
                                        }
                                        .padding(4.dp),
                                ) {
                                    Box(
                                        modifier = Modifier
                                            .size(34.dp)
                                            .clip(CircleShape)
                                            .background(swatchColor)
                                            .then(
                                                if (selected) {
                                                    Modifier.border(2.5.dp, MaterialTheme.colorScheme.onSurface, CircleShape)
                                                } else {
                                                    Modifier
                                                },
                                            ),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        if (selected) {
                                            Icon(
                                                imageVector = Icons.Rounded.Check,
                                                contentDescription = null,
                                                tint = if (isDark) preset.darkOnPrimary else preset.lightOnPrimary,
                                                modifier = Modifier.size(18.dp),
                                            )
                                        }
                                    }
                                    Spacer(Modifier.height(2.dp))
                                    val labelRes = when (preset) {
                                        AccentPreset.PURPLE -> R.string.accent_purple
                                        AccentPreset.BLUE -> R.string.accent_blue
                                        AccentPreset.GREEN -> R.string.accent_green
                                        AccentPreset.ORANGE -> R.string.accent_orange
                                        AccentPreset.PINK -> R.string.accent_pink
                                        AccentPreset.CYAN -> R.string.accent_cyan
                                    }
                                    Text(
                                        text = stringResource(labelRes),
                                        style = MaterialTheme.typography.labelSmall,
                                        color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                                    )
                                }
                            }
                        }

                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_high_contrast_title),
                            subtitle = stringResource(R.string.settings_high_contrast_subtitle),
                            checked = highContrast,
                            onCheckedChange = { enabled ->
                                ShadePrefs.setHighContrast(context, enabled)
                                onToggleHighContrast(enabled)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_HIGH_CONTRAST, highlightedId),
                        )

                        HorizontalDivider(color = semantic.cardBorder)
                        var motionMode by remember { mutableStateOf(ShadePrefs.getMotionMode(context)) }
                        Column(
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_MOTION_MODE, highlightedId),
                            verticalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Text(
                                text = stringResource(R.string.settings_motion_mode_title),
                                style = MaterialTheme.typography.labelLarge,
                            )
                            SegmentedSelector(
                                options = listOf(
                                    stringResource(R.string.settings_motion_balanced),
                                    stringResource(R.string.settings_motion_power_saver),
                                ),
                                selectedIndex = if (motionMode == ShadePrefs.MOTION_POWER_SAVER) 1 else 0,
                                onSelect = { idx ->
                                    val next = if (idx == 1) ShadePrefs.MOTION_POWER_SAVER else ShadePrefs.MOTION_BALANCED
                                    motionMode = next
                                    ShadePrefs.setMotionMode(context, next)
                                },
                            )
                        }
                    }

                    // #62 Custom Background Image + Blur/Scrim sliders
                    var hasBg by remember { mutableStateOf(ShadePrefs.hasCustomBackground(context)) }
                    var blurDp by remember { mutableFloatStateOf(ShadePrefs.getBgBlurDp(context)) }
                    var scrimAlpha by remember { mutableFloatStateOf(ShadePrefs.getBgScrimAlpha(context)) }
                    val bgPicker = rememberLauncherForActivityResult(
                        contract = ActivityResultContracts.OpenDocument(),
                    ) { uri ->
                        if (uri != null) {
                            scope.launch {
                                val res = BackgroundImageHelper.saveBackgroundFromUri(context, uri)
                                res.onSuccess {
                                    hasBg = true
                                    Toast.makeText(context, R.string.settings_custom_bg_saved, Toast.LENGTH_SHORT).show()
                                }.onFailure { err ->
                                    Toast.makeText(
                                        context,
                                        context.getString(R.string.settings_custom_bg_failed, err.message ?: ""),
                                        Toast.LENGTH_SHORT,
                                    ).show()
                                }
                            }
                        }
                    }

                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_CUSTOM_BG, highlightedId),
                        verticalSpacing = 10.dp,
                    ) {
                        Text(
                            text = stringResource(R.string.settings_custom_bg_title),
                            style = MaterialTheme.typography.titleSmall,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Text(
                            text = stringResource(R.string.settings_custom_bg_subtitle),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Button(
                                onClick = { bgPicker.launch(arrayOf("image/*")) },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(stringResource(R.string.settings_custom_bg_pick))
                            }
                            if (hasBg) {
                                OutlinedButton(
                                    onClick = {
                                        BackgroundImageHelper.removeBackground(context)
                                        hasBg = false
                                        Toast.makeText(context, R.string.settings_custom_bg_cleared, Toast.LENGTH_SHORT).show()
                                    },
                                    modifier = Modifier.weight(1f),
                                ) {
                                    Text(stringResource(R.string.settings_custom_bg_clear))
                                }
                            }
                        }
                        if (hasBg) {
                            Text(
                                text = stringResource(R.string.settings_bg_blur_label, blurDp.roundToInt()),
                                style = MaterialTheme.typography.labelMedium,
                            )
                            Slider(
                                value = blurDp,
                                onValueChange = { blurDp = it },
                                onValueChangeFinished = { ShadePrefs.setBgBlurDp(context, blurDp) },
                                valueRange = 0f..24f,
                            )
                            Text(
                                text = stringResource(R.string.settings_bg_scrim_label, (scrimAlpha * 100).roundToInt()),
                                style = MaterialTheme.typography.labelMedium,
                            )
                            Slider(
                                value = scrimAlpha,
                                onValueChange = { scrimAlpha = it },
                                onValueChangeFinished = { ShadePrefs.setBgScrimAlpha(context, scrimAlpha) },
                                valueRange = 0.15f..0.85f,
                            )
                        }
                    }

                    // #74 Lock + Fullscreen Hide + Language
                    var lockPos by remember { mutableStateOf(PetOverlayPrefs.isPositionLocked(context)) }
                    var autoHideFs by remember { mutableStateOf(PetOverlayPrefs.isAutoHideFullscreen(context)) }
                    val langValue = when (languageMode) {
                        AppLocaleHelper.MODE_EN -> stringResource(R.string.settings_language_en)
                        AppLocaleHelper.MODE_ZH_TW -> stringResource(R.string.settings_language_zh_tw)
                        else -> stringResource(R.string.settings_language_system)
                    }
                    GlassCard {
                        SettingsSwitchRow(
                            title = stringResource(R.string.pet_lock_position_title),
                            subtitle = stringResource(R.string.pet_lock_position_subtitle),
                            checked = lockPos,
                            onCheckedChange = {
                                lockPos = it
                                PetOverlayPrefs.setPositionLocked(context, it)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_PET_LOCK, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.pet_fullscreen_hide_title),
                            subtitle = stringResource(R.string.pet_fullscreen_hide_subtitle),
                            checked = autoHideFs,
                            onCheckedChange = {
                                autoHideFs = it
                                PetOverlayPrefs.setAutoHideFullscreen(context, it)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_FULLSCREEN_HIDE, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsNavigationRow(
                            title = stringResource(R.string.settings_language_title),
                            subtitle = stringResource(R.string.settings_language_subtitle),
                            valueText = langValue,
                            onClick = onOpenLanguageSheet,
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_LANGUAGE, highlightedId),
                        )
                    }
                }

                SettingsCategory.VOICE_MODELS -> {
                    GlassCard(modifier = Modifier.highlightBorder(SettingsCatalog.ID_VOICE_WAKE, highlightedId)) {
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
                    VoiceModelsEntry(state = state)

                    // #69 BYOK Encrypted Phone AI Configuration (Zero Defaults)
                    ByokSettingsCard(
                        highlighted = highlightedId == SettingsCatalog.ID_BYOK,
                        onOpenAiChat = onOpenAiChat,
                    )
                }

                SettingsCategory.LINK -> {
                    var celebrationEnabled by remember {
                        mutableStateOf(ShadePrefs.isPairingCelebrationEnabled(context))
                    }
                    GlassCard {
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_autoconnect_title),
                            subtitle = stringResource(R.string.settings_autoconnect_subtitle),
                            checked = state.autoConnect,
                            onCheckedChange = { state.updateAutoConnect(it) },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_AUTO_CONNECT, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_clipboard_title),
                            subtitle = stringResource(R.string.settings_clipboard_subtitle),
                            checked = state.clipboardSync,
                            onCheckedChange = { state.updateClipboardSync(it) },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_CLIPBOARD_SYNC, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_pairing_celebration_title),
                            subtitle = stringResource(R.string.settings_pairing_celebration_subtitle),
                            checked = celebrationEnabled,
                            onCheckedChange = { enabled ->
                                celebrationEnabled = enabled
                                ShadePrefs.setPairingCelebrationEnabled(context, enabled)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_PAIRING_CELEBRATION, highlightedId),
                        )
                    }
                }

                SettingsCategory.KEEP_ALIVE -> {
                    var keepAliveEnabled by remember { mutableStateOf(KeepAlivePolicy.isKeepAliveEnabled(context)) }
                    GlassCard {
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_autostart_title),
                            subtitle = stringResource(R.string.settings_autostart_subtitle),
                            checked = state.autostartEnabled,
                            onCheckedChange = { state.updateAutostart(it) },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_AUTOSTART, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.settings_keepalive_title),
                            subtitle = stringResource(R.string.settings_keepalive_subtitle),
                            checked = keepAliveEnabled,
                            onCheckedChange = { enabled ->
                                keepAliveEnabled = enabled
                                KeepAlivePolicy.setKeepAliveEnabled(context, enabled)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_KEEP_ALIVE, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsNavigationRow(
                            title = stringResource(R.string.settings_perm_hub_title),
                            subtitle = stringResource(R.string.settings_perm_hub_subtitle),
                            onClick = {
                                context.startActivity(Intent(context, PermissionHubActivity::class.java))
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_PERMISSION_HUB, highlightedId),
                        )
                    }

                    // #67 Strictly shown ONLY when Shizuku package is installed!
                    if (shizukuInstalled) {
                        ShizukuSettingsCard(
                            highlighted = highlightedId == SettingsCatalog.ID_SHIZUKU,
                        )
                    }
                }

                SettingsCategory.NOTIF_DND -> {
                    var approvalLockScreen by remember {
                        mutableStateOf(ShadePrefs.isApprovalLockScreenEnabled(context))
                    }
                    GlassCard {
                        SettingsSwitchRow(
                            title = stringResource(R.string.s3_tts_dnd_title),
                            subtitle = stringResource(R.string.s3_tts_dnd_subtitle),
                            checked = state.ttsDnd,
                            onCheckedChange = { state.updateTtsDnd(it) },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_TTS_DND, highlightedId),
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsSwitchRow(
                            title = stringResource(R.string.approval_lockscreen_title),
                            subtitle = stringResource(R.string.approval_lockscreen_subtitle),
                            checked = approvalLockScreen,
                            onCheckedChange = { enabled ->
                                approvalLockScreen = enabled
                                ShadePrefs.setApprovalLockScreenEnabled(context, enabled)
                            },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_APPROVAL_LOCKSCREEN, highlightedId),
                        )
                    }
                }

                SettingsCategory.DATA_BACKUP -> {
                    var dbBytes by remember { mutableLongStateOf(DbMaintenance.measureDatabaseBytes(context)) }
                    var retentionDays by remember { mutableStateOf(ShadePrefs.getDbRetentionDays(context)) }
                    var statusText by remember { mutableStateOf<String?>(null) }

                    val exportLauncher = rememberLauncherForActivityResult(
                        contract = ActivityResultContracts.CreateDocument("application/octet-stream"),
                    ) { uri ->
                        if (uri != null) {
                            scope.launch {
                                val res = DbMaintenance.exportDatabaseToUri(context, uri)
                                statusText = if (res.isSuccess) {
                                    context.getString(R.string.db_export_ok)
                                } else {
                                    context.getString(R.string.db_backup_failed, res.exceptionOrNull()?.message ?: "-")
                                }
                            }
                        }
                    }

                    val restoreLauncher = rememberLauncherForActivityResult(
                        contract = ActivityResultContracts.OpenDocument(),
                    ) { uri ->
                        if (uri != null) {
                            scope.launch {
                                val res = DbMaintenance.importDatabaseFromUri(context, uri)
                                dbBytes = DbMaintenance.measureDatabaseBytes(context)
                                statusText = if (res.isSuccess) {
                                    context.getString(R.string.db_restore_ok)
                                } else {
                                    context.getString(R.string.db_backup_failed, res.exceptionOrNull()?.message ?: "-")
                                }
                            }
                        }
                    }

                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_DB_MAINTENANCE, highlightedId),
                        verticalSpacing = 10.dp,
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = stringResource(R.string.db_size_title),
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                            )
                            StatusPill(text = DbMaintenance.formatBytes(dbBytes), tone = StatusTone.OK)
                        }

                        Text(
                            text = stringResource(R.string.db_retention_title),
                            style = MaterialTheme.typography.labelLarge,
                        )
                        val dayChoices = listOf(30L, 60L, 90L, 180L)
                        val dayLabels = dayChoices.map { stringResource(R.string.db_retention_value, it.toInt()) }
                        val selIdx = dayChoices.indexOf(retentionDays).let { if (it >= 0) it else 2 }
                        SegmentedSelector(
                            options = dayLabels,
                            selectedIndex = selIdx,
                            onSelect = { idx ->
                                val d = dayChoices[idx]
                                retentionDays = d
                                ShadePrefs.setDbRetentionDays(context, d)
                            },
                        )

                        Button(
                            onClick = {
                                scope.launch {
                                    val pruned = DbMaintenance.pruneOldRecords(
                                        db = AppDatabaseHolder.db(context),
                                        retentionDays = retentionDays,
                                    )
                                    DbMaintenance.runCheckpointAndVacuum(context)
                                    dbBytes = DbMaintenance.measureDatabaseBytes(context)
                                    statusText = context.getString(R.string.db_prune_done, pruned.totalRemoved)
                                }
                            },
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(stringResource(R.string.db_prune_now_title))
                        }
                    }

                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_DB_BACKUP, highlightedId),
                        verticalSpacing = 10.dp,
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Button(
                                onClick = {
                                    val stamp = SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(Date())
                                    exportLauncher.launch("phantomshade-$stamp.db")
                                },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(stringResource(R.string.db_export_btn))
                            }
                            OutlinedButton(
                                onClick = { restoreLauncher.launch(arrayOf("*/*")) },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(stringResource(R.string.db_restore_btn))
                            }
                        }
                        statusText?.let { msg ->
                            Text(
                                text = msg,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.primary,
                            )
                        }
                    }
                }

                SettingsCategory.ABOUT_UPDATES -> {
                    UpdateCenterSection(
                        state = state,
                        highlighted = highlightedId == SettingsCatalog.ID_UPDATES,
                    )
                    GlassCard {
                        SettingsNavigationRow(
                            title = stringResource(R.string.onboarding_replay_title),
                            subtitle = stringResource(R.string.onboarding_replay_subtitle),
                            onClick = { state.replayOnboarding() },
                            modifier = Modifier.highlightBorder(SettingsCatalog.ID_REPLAY_ONBOARDING, highlightedId),
                        )
                    }
                    GlassCard(
                        modifier = Modifier.highlightBorder(SettingsCatalog.ID_ABOUT, highlightedId),
                    ) {
                        SettingsNavigationRow(
                            title = stringResource(R.string.settings_about_version, Version.APP_VERSION),
                            subtitle = stringResource(R.string.settings_about_tagline),
                            onClick = { state.openReleasesPage() },
                        )
                        HorizontalDivider(color = semantic.cardBorder)
                        SettingsNavigationRow(
                            title = stringResource(R.string.settings_about_repo_title),
                            subtitle = stringResource(R.string.settings_about_repo_subtitle),
                            onClick = { state.openRepoPage() },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ByokSettingsCard(
    highlighted: Boolean,
    onOpenAiChat: () -> Unit,
) {
    val context = LocalContext.current
    val initial = remember { EncryptedByokStore.load(context) }
    val recoveredFlag = remember { EncryptedByokStore.consumeRecoveryFlag() }

    var baseUrl by remember { mutableStateOf(initial.baseUrl) }
    var model by remember { mutableStateOf(initial.model) }
    var apiKey by remember { mutableStateOf(initial.apiKey) }
    var streamEnabled by remember { mutableStateOf(initial.streamEnabled) }
    var configured by remember { mutableStateOf(initial.isConfigured) }

    val cardMod = if (highlighted) {
        Modifier.border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(ShadeTokens.CardCorner))
    } else {
        Modifier
    }

    GlassCard(modifier = cardMod, verticalSpacing = 10.dp) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(
                    imageVector = ShadeIcons.Sparkles,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(20.dp),
                )
                Text(
                    text = stringResource(R.string.byok_section_title),
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            StatusPill(
                text = if (configured) {
                    stringResource(R.string.byok_status_ready, model)
                } else {
                    stringResource(R.string.byok_status_empty)
                },
                tone = if (configured) StatusTone.OK else StatusTone.IDLE,
            )
        }

        if (recoveredFlag) {
            StatusPill(
                text = stringResource(R.string.byok_keystore_recovered),
                tone = StatusTone.PENDING,
            )
        }

        OutlinedTextField(
            value = baseUrl,
            onValueChange = { baseUrl = it },
            label = { Text(stringResource(R.string.byok_base_url_label)) },
            placeholder = { Text(stringResource(R.string.byok_base_url_placeholder)) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = model,
            onValueChange = { model = it },
            label = { Text(stringResource(R.string.byok_model_label)) },
            placeholder = { Text(stringResource(R.string.byok_model_placeholder)) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = apiKey,
            onValueChange = { apiKey = it },
            label = { Text(stringResource(R.string.byok_api_key_label)) },
            visualTransformation = PasswordVisualTransformation(),
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                onClick = {
                    val cfg = ByokConfig(
                        baseUrl = baseUrl.trim(),
                        apiKey = apiKey.trim(),
                        model = model.trim(),
                        streamEnabled = streamEnabled,
                    )
                    if (!cfg.isConfigured) {
                        Toast.makeText(context, R.string.byok_fields_required, Toast.LENGTH_SHORT).show()
                        return@Button
                    }
                    EncryptedByokStore.save(context, cfg)
                    configured = true
                    Toast.makeText(context, R.string.byok_saved_toast, Toast.LENGTH_SHORT).show()
                },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.byok_save_btn))
            }
            OutlinedButton(
                onClick = {
                    EncryptedByokStore.clear(context)
                    baseUrl = ""
                    model = ""
                    apiKey = ""
                    configured = false
                    Toast.makeText(context, R.string.byok_cleared_toast, Toast.LENGTH_SHORT).show()
                },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.byok_clear_btn))
            }
        }
        OutlinedButton(
            onClick = onOpenAiChat,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(stringResource(R.string.byok_open_chat_btn))
        }
    }
}

@Composable
private fun ShizukuSettingsCard(highlighted: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val shizukuState by ShizukuManager.state.collectAsState()
    var watchdogEnabled by remember { mutableStateOf(ShadePrefs.isShizukuWatchdogEnabled(context)) }
    var diagItems by remember { mutableStateOf<List<ShizukuDiagItem>>(emptyList()) }
    var busy by remember { mutableStateOf(false) }

    DisposableEffect(Unit) {
        ShizukuManager.init(context)
        onDispose { }
    }

    val cardMod = if (highlighted) {
        Modifier.border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(ShadeTokens.CardCorner))
    } else {
        Modifier
    }

    GlassCard(modifier = cardMod, verticalSpacing = 10.dp) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = stringResource(R.string.shizuku_section_title),
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f),
            )
            val (statusStr, tone) = when {
                shizukuState.isReady -> stringResource(R.string.shizuku_status_ready, shizukuState.uid) to StatusTone.OK
                shizukuState.isBinderAlive -> stringResource(R.string.shizuku_status_perm_needed) to StatusTone.PENDING
                else -> stringResource(R.string.shizuku_status_stopped) to StatusTone.IDLE
            }
            StatusPill(text = statusStr, tone = tone)
        }

        if (shizukuState.isBinderAlive && !shizukuState.isPermissionGranted) {
            Button(
                onClick = { ShizukuManager.requestPermission(context) },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(stringResource(R.string.shizuku_btn_grant))
            }
        }

        SettingsSwitchRow(
            title = stringResource(R.string.shizuku_watchdog_title),
            subtitle = stringResource(R.string.shizuku_watchdog_subtitle),
            checked = watchdogEnabled,
            enabled = shizukuState.isReady,
            onCheckedChange = { enabled ->
                watchdogEnabled = enabled
                ShadePrefs.setShizukuWatchdogEnabled(context, enabled)
                scope.launch {
                    if (enabled) ShizukuManager.startWatchdog(context)
                    else ShizukuManager.stopWatchdog(context)
                }
            },
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Button(
                enabled = shizukuState.isReady && !busy,
                onClick = {
                    busy = true
                    scope.launch {
                        diagItems = ShizukuKeepAlive.applyKeepAliveEnhancements(context)
                        busy = false
                    }
                },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.shizuku_btn_apply))
            }
            OutlinedButton(
                enabled = shizukuState.isReady && !busy,
                onClick = {
                    busy = true
                    scope.launch {
                        diagItems = ShizukuKeepAlive.runDiagnostics(context)
                        busy = false
                    }
                },
                modifier = Modifier.weight(1f),
            ) {
                Text(stringResource(R.string.shizuku_btn_diag))
            }
        }

        diagItems.forEach { item ->
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = item.label,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.weight(1f),
                )
                StatusPill(
                    text = item.detail,
                    tone = if (item.ok) StatusTone.OK else StatusTone.ERROR,
                )
            }
        }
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
