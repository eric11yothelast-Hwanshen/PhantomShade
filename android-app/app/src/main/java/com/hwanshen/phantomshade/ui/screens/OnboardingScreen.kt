package com.hwanshen.phantomshade.ui.screens

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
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
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.link.LinkSecurityStore
import com.hwanshen.phantomshade.link.QrParseResult
import com.hwanshen.phantomshade.link.QrPairingParser
import com.hwanshen.phantomshade.link.QrScanActivity
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.PermissionHubActivity
import com.hwanshen.phantomshade.ui.PermissionHubLogic
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.GlassTier
import com.hwanshen.phantomshade.ui.components.PhantomMotion
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.voice.ModelDownloader

/**
 * #65 5-step interactive onboarding flow (ported from PhantomCheck OnboardingStep).
 */
enum class OnboardingStep {
    WELCOME,
    APPEARANCE,
    PERMISSIONS,
    PAIR_DESKTOP,
    VOICE_MODELS,
    ;

    companion object {
        fun fromIndex(idx: Int): OnboardingStep =
            entries[idx.coerceIn(0, entries.lastIndex)]
    }
}

private tailrec fun Context.findActivityForOnboarding(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivityForOnboarding()
    else -> null
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun OnboardingScreen(
    step: Int,
    onNext: () -> Unit,
    onSkip: () -> Unit,
    state: AppStateHolder? = null,
    onPrev: () -> Unit = {},
    themeMode: ThemeMode = ThemeMode.DARK,
    onSelectThemeMode: (ThemeMode) -> Unit = {},
    accentPreset: AccentPreset = AccentPreset.PURPLE,
    onSelectAccentPreset: (AccentPreset) -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val totalSteps = OnboardingStep.entries.size
    val safeStep = step.coerceIn(0, totalSteps - 1)
    val activeStep = OnboardingStep.fromIndex(safeStep)
    val isDark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    var permRefreshTick by remember { mutableIntStateOf(0) }
    var pairingFeedback by remember { mutableStateOf<String?>(null) }
    var showVoiceSheet by remember { mutableStateOf(false) }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                permRefreshTick++
                state?.recheckOverlayPermission()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val micPermLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { permRefreshTick++ }

    val notifPermLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { permRefreshTick++ }

    val qrLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult(),
    ) { res ->
        if (res.resultCode == Activity.RESULT_OK) {
            val raw = res.data?.getStringExtra(QrScanActivity.EXTRA_QR_RESULT)
            when (val parsed = QrPairingParser.parse(raw)) {
                is QrParseResult.Valid -> {
                    val p = parsed.payload
                    LinkSecurityStore.savePairing(context, p)
                    if (state != null) {
                        state.host = p.ip
                        state.port = p.port.toString()
                        state.connectManual()
                    }
                    pairingFeedback = context.getString(R.string.link_qr_paired, p.name, p.ip, p.port)
                }
                is QrParseResult.VersionMismatch -> {
                    pairingFeedback = context.getString(
                        R.string.link_qr_invalid,
                        "v${parsed.foundVersion} != v${parsed.expectedVersion}",
                    )
                }
                is QrParseResult.Expired -> {
                    pairingFeedback = context.getString(R.string.link_qr_expired, parsed.payload.name)
                }
                is QrParseResult.Invalid -> {
                    pairingFeedback = context.getString(R.string.link_qr_invalid, parsed.reason)
                }
            }
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .verticalScroll(rememberScrollState())
            .padding(20.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(72.dp)
                .clip(RoundedCornerShape(22.dp))
                .background(MaterialTheme.colorScheme.primaryContainer),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                painter = painterResource(R.drawable.ic_pet_ghost),
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(40.dp),
            )
        }

        Spacer(modifier = Modifier.height(18.dp))

        GlassCard(
            tier = GlassTier.FLOATING,
            contentPadding = 20.dp,
            verticalSpacing = 14.dp,
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = stringResource(R.string.onboarding_5step_indicator, safeStep + 1, totalSteps),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.primary,
                    maxLines = 1,
                    softWrap = false,
                    overflow = TextOverflow.Ellipsis,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    repeat(totalSteps) { idx ->
                        val active = idx == safeStep
                        Box(
                            modifier = Modifier
                                .size(width = if (active) 20.dp else 7.dp, height = 7.dp)
                                .clip(CircleShape)
                                .background(
                                    if (active) MaterialTheme.colorScheme.primary
                                    else MaterialTheme.colorScheme.surfaceVariant,
                                ),
                        )
                    }
                }
            }

            AnimatedContent(
                targetState = activeStep,
                transitionSpec = {
                    fadeIn(tween(ShadeTokens.TabTransitionEnterMs)) togetherWith
                        fadeOut(tween(ShadeTokens.TabTransitionExitMs))
                },
                label = "onboardingStepContent",
            ) { stepKind ->
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    when (stepKind) {
                        OnboardingStep.WELCOME -> {
                            Text(
                                text = stringResource(R.string.onboarding_welcome_title),
                                style = MaterialTheme.typography.headlineSmall,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = stringResource(R.string.onboarding_welcome_body),
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }

                        OnboardingStep.APPEARANCE -> {
                            var currentLocale by remember { mutableStateOf(AppLocaleHelper.getEffectiveMode(context)) }
                            Text(
                                text = stringResource(R.string.onboarding_appearance_title),
                                style = MaterialTheme.typography.headlineSmall,
                            )
                            Text(
                                text = stringResource(R.string.onboarding_appearance_body),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                listOf(
                                    AppLocaleHelper.MODE_SYSTEM to R.string.settings_language_system,
                                    AppLocaleHelper.MODE_EN to R.string.settings_language_en,
                                    AppLocaleHelper.MODE_ZH_TW to R.string.settings_language_zh_tw,
                                ).forEach { (mode, labelRes) ->
                                    FilterChip(
                                        selected = currentLocale == mode,
                                        onClick = {
                                            currentLocale = mode
                                            AppLocaleHelper.applyLanguageMode(context, mode)
                                            context.findActivityForOnboarding()?.recreate()
                                        },
                                        label = { Text(stringResource(labelRes)) },
                                    )
                                }
                            }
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
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                AccentPreset.entries.forEach { preset ->
                                    val selected = preset == accentPreset
                                    val swatchColor = if (isDark) preset.darkPrimary else preset.lightPrimary
                                    Box(
                                        modifier = Modifier
                                            .size(32.dp)
                                            .clip(CircleShape)
                                            .background(swatchColor)
                                            .then(
                                                if (selected) {
                                                    Modifier.border(2.5.dp, MaterialTheme.colorScheme.onSurface, CircleShape)
                                                } else {
                                                    Modifier
                                                },
                                            )
                                            .clickable {
                                                ShadePrefs.setAccentPresetId(context, preset.id)
                                                onSelectAccentPreset(preset)
                                            },
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        if (selected) {
                                            Icon(
                                                imageVector = Icons.Rounded.Check,
                                                contentDescription = null,
                                                tint = if (isDark) preset.darkOnPrimary else preset.lightOnPrimary,
                                                modifier = Modifier.size(16.dp),
                                            )
                                        }
                                    }
                                }
                            }
                        }

                        OnboardingStep.PERMISSIONS -> {
                            val overlayOk = remember(permRefreshTick) { Settings.canDrawOverlays(context) }
                            val micOk = remember(permRefreshTick) {
                                ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
                                    PackageManager.PERMISSION_GRANTED
                            }
                            val notifOk = remember(permRefreshTick) {
                                Build.VERSION.SDK_INT < 33 ||
                                    ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
                                    PackageManager.PERMISSION_GRANTED
                            }
                            val batteryOk = remember(permRefreshTick) {
                                val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
                                pm?.isIgnoringBatteryOptimizations(context.packageName) == true
                            }
                            var oemExpanded by remember { mutableStateOf(false) }

                            Text(
                                text = stringResource(R.string.onboarding_permissions_title),
                                style = MaterialTheme.typography.headlineSmall,
                            )
                            Text(
                                text = stringResource(R.string.onboarding_permissions_body),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )

                            OnboardingPermRow(
                                label = stringResource(R.string.perm_hub_overlay_title),
                                granted = overlayOk,
                                onGrant = {
                                    runCatching {
                                        context.startActivity(
                                            PermissionHubLogic.buildSettingsIntent(
                                                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                                context.packageName,
                                            ),
                                        )
                                    }
                                },
                            )
                            OnboardingPermRow(
                                label = stringResource(R.string.perm_hub_notif_title),
                                granted = notifOk,
                                onGrant = {
                                    if (Build.VERSION.SDK_INT >= 33) {
                                        notifPermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                                    }
                                },
                            )
                            OnboardingPermRow(
                                label = stringResource(R.string.perm_hub_mic_title),
                                granted = micOk,
                                onGrant = { micPermLauncher.launch(Manifest.permission.RECORD_AUDIO) },
                            )
                            OnboardingPermRow(
                                label = stringResource(R.string.perm_hub_battery_title),
                                granted = batteryOk,
                                onGrant = {
                                    runCatching {
                                        context.startActivity(
                                            PermissionHubLogic.buildSettingsIntent(
                                                Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                                context.packageName,
                                            ),
                                        )
                                    }
                                },
                            )

                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                TextButton(onClick = { oemExpanded = !oemExpanded }) {
                                    Text(
                                        stringResource(
                                            if (oemExpanded) R.string.onboarding_restricted_collapse
                                            else R.string.onboarding_restricted_expand,
                                        ),
                                    )
                                }
                                TextButton(onClick = {
                                    context.startActivity(Intent(context, PermissionHubActivity::class.java))
                                }) {
                                    Text(stringResource(R.string.settings_perm_hub_title))
                                }
                            }

                            AnimatedVisibility(
                                visible = oemExpanded,
                                enter = PhantomMotion.ExpandEnter,
                                exit = PhantomMotion.ExpandExit,
                            ) {
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(12.dp))
                                        .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f))
                                        .padding(10.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    Text(
                                        text = stringResource(R.string.onboarding_restricted_steps),
                                        style = MaterialTheme.typography.bodySmall,
                                    )
                                    HorizontalDivider(color = semantic.cardBorder)
                                    Text(stringResource(R.string.onboarding_oem_xiaomi), style = MaterialTheme.typography.labelSmall)
                                    Text(stringResource(R.string.onboarding_oem_samsung), style = MaterialTheme.typography.labelSmall)
                                    Text(stringResource(R.string.onboarding_oem_oppo), style = MaterialTheme.typography.labelSmall)
                                    Text(stringResource(R.string.onboarding_oem_vivo), style = MaterialTheme.typography.labelSmall)
                                    Text(stringResource(R.string.onboarding_oem_huawei), style = MaterialTheme.typography.labelSmall)
                                }
                            }
                        }

                        OnboardingStep.PAIR_DESKTOP -> {
                            Text(
                                text = stringResource(R.string.onboarding_pair_title),
                                style = MaterialTheme.typography.headlineSmall,
                            )
                            Text(
                                text = stringResource(R.string.onboarding_pair_body),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            val configuredHost = state?.host.orEmpty()
                            if (configuredHost.isNotBlank()) {
                                StatusPill(
                                    text = stringResource(R.string.onboarding_pair_status_done, configuredHost),
                                    tone = StatusTone.OK,
                                )
                            }
                            pairingFeedback?.let { fb ->
                                Text(
                                    text = fb,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                            Button(
                                onClick = {
                                    qrLauncher.launch(Intent(context, QrScanActivity::class.java))
                                },
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Icon(
                                    imageVector = ShadeIcons.QrCode,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp),
                                )
                                Spacer(Modifier.width(8.dp))
                                Text(stringResource(R.string.link_btn_scan_qr))
                            }
                        }

                        OnboardingStep.VOICE_MODELS -> {
                            val installed = state?.installedModels?.size ?: 0
                            val catalogSize = ModelDownloader.CATALOG.size
                            Text(
                                text = stringResource(R.string.onboarding_voice_title),
                                style = MaterialTheme.typography.headlineSmall,
                            )
                            Text(
                                text = stringResource(R.string.onboarding_voice_body),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            StatusPill(
                                text = stringResource(R.string.onboarding_voice_models_count, installed, catalogSize),
                                tone = if (installed > 0) StatusTone.OK else StatusTone.IDLE,
                            )
                            if (state != null) {
                                Button(
                                    onClick = { showVoiceSheet = true },
                                    modifier = Modifier.fillMaxWidth(),
                                ) {
                                    Icon(
                                        imageVector = ShadeIcons.Download,
                                        contentDescription = null,
                                        modifier = Modifier.size(18.dp),
                                    )
                                    Spacer(Modifier.width(8.dp))
                                    Text(stringResource(R.string.onboarding_voice_open_sheet))
                                }
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(4.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (safeStep > 0) {
                    OutlinedButton(
                        onClick = onPrev,
                        modifier = Modifier.weight(1f),
                    ) {
                        Text(
                            text = stringResource(R.string.onboarding_btn_prev),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                } else {
                    OutlinedButton(
                        onClick = onSkip,
                        modifier = Modifier.weight(1f),
                    ) {
                        Text(
                            text = stringResource(R.string.onboarding_btn_skip),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }

                Button(
                    onClick = onNext,
                    modifier = Modifier.weight(1f),
                ) {
                    Text(
                        text = stringResource(
                            if (safeStep < totalSteps - 1) R.string.onboarding_btn_next else R.string.onboarding_btn_start,
                        ),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            if (safeStep > 0) {
                TextButton(
                    onClick = onSkip,
                    modifier = Modifier.align(Alignment.End),
                ) {
                    Text(stringResource(R.string.onboarding_btn_skip))
                }
            }
        }
    }

    if (showVoiceSheet && state != null) {
        VoiceModelsModalSheet(
            state = state,
            onDismiss = { showVoiceSheet = false },
        )
    }
}

@Composable
private fun OnboardingPermRow(
    label: String,
    granted: Boolean,
    onGrant: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.weight(1f),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (granted) {
            StatusPill(
                text = stringResource(R.string.onboarding_perm_granted_badge),
                tone = StatusTone.OK,
            )
        } else {
            OutlinedButton(onClick = onGrant) {
                Text(stringResource(R.string.onboarding_perm_needed_badge))
            }
        }
    }
}
