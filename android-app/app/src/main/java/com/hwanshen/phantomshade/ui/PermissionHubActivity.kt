package com.hwanshen.phantomshade.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.shizuku.ShizukuDiagItem
import com.hwanshen.phantomshade.shizuku.ShizukuKeepAlive
import com.hwanshen.phantomshade.shizuku.ShizukuManager
import com.hwanshen.phantomshade.shizuku.ShizukuSafetyValidator
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.PhantomShadeTheme
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.update.UpdateInstaller
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.launch

enum class PermissionStatus {
    GRANTED,
    DENIED,
    UNKNOWN,
}

data class PermissionHubSnapshot(
    val overlay: PermissionStatus,
    val microphone: PermissionStatus,
    val notifications: PermissionStatus,
    val batteryUnrestricted: PermissionStatus,
    val installUnknownApps: PermissionStatus,
    val appLocale: PermissionStatus,
) {
    val pendingCount: Int
        get() = listOf(
            overlay,
            microphone,
            notifications,
            batteryUnrestricted,
            installUnknownApps,
        ).count { it == PermissionStatus.DENIED }
}

/**
 * Pure, unit-testable evaluation & Intent helpers for #51 PermissionHub.
 */
object PermissionHubLogic {
    fun evaluateSnapshot(
        canDrawOverlays: Boolean,
        hasRecordAudio: Boolean,
        hasPostNotifications: Boolean,
        sdkInt: Int,
        isIgnoringBatteryOptimizations: Boolean?,
        canInstallPackages: Boolean,
        hasLocaleSupport: Boolean = true,
    ): PermissionHubSnapshot {
        val notifStatus = if (sdkInt >= 33) {
            if (hasPostNotifications) PermissionStatus.GRANTED else PermissionStatus.DENIED
        } else {
            PermissionStatus.GRANTED
        }
        val batteryStatus = when (isIgnoringBatteryOptimizations) {
            true -> PermissionStatus.GRANTED
            false -> PermissionStatus.DENIED
            null -> PermissionStatus.UNKNOWN
        }
        return PermissionHubSnapshot(
            overlay = if (canDrawOverlays) PermissionStatus.GRANTED else PermissionStatus.DENIED,
            microphone = if (hasRecordAudio) PermissionStatus.GRANTED else PermissionStatus.DENIED,
            notifications = notifStatus,
            batteryUnrestricted = batteryStatus,
            installUnknownApps = if (canInstallPackages) PermissionStatus.GRANTED else PermissionStatus.DENIED,
            appLocale = if (hasLocaleSupport) PermissionStatus.GRANTED else PermissionStatus.UNKNOWN,
        )
    }

    /** Detects Xiaomi / Redmi / POCO (MIUI / HyperOS) devices. */
    fun isXiaomiDevice(manufacturer: String?, brand: String?): Boolean {
        val m = manufacturer?.lowercase().orEmpty()
        val b = brand?.lowercase().orEmpty()
        return m.contains("xiaomi") || m.contains("redmi") || m.contains("poco") ||
            b.contains("xiaomi") || b.contains("redmi") || b.contains("poco")
    }

    /** Every settings jump Intent carries the app's package URI. */
    fun buildPackageUri(packageName: String): String = "package:$packageName"

    fun buildSettingsIntent(action: String, packageName: String): Intent =
        Intent(action, Uri.parse(buildPackageUri(packageName))).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
}

/**
 * #51 & #67 Centralized Permission Hub Activity (mirrors PhantomCheck's PermissionHubActivity).
 */
class PermissionHubActivity : ComponentActivity() {

    override fun attachBaseContext(newBase: Context) {
        super.attachBaseContext(AppLocaleHelper.wrapContext(newBase))
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        ShizukuManager.init(this)
        setContent {
            val prefs = remember {
                getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
            }
            val themeMode = remember {
                ThemeMode.fromPref(
                    prefs.getString(ThemeMode.KEY_THEME_MODE, null),
                    prefs.getBoolean(AppStateHolder.KEY_DARK_THEME, true),
                )
            }
            val dynamicColor = remember {
                prefs.getBoolean(ThemeMode.KEY_DYNAMIC_COLOR, false)
            }
            val accentPreset = remember { AccentPreset.fromId(ShadePrefs.getAccentPresetId(this)) }
            val highContrast = remember { ShadePrefs.isHighContrast(this) }
            PhantomShadeTheme(
                themeMode = themeMode,
                dynamicColor = dynamicColor,
                accentPreset = accentPreset,
                highContrast = highContrast,
            ) {
                PermissionHubScreen(onBack = { finish() })
            }
        }
    }

    companion object {
        fun launch(context: Context) {
            val intent = Intent(context, PermissionHubActivity::class.java)
            if (context !is android.app.Activity) {
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        }
    }
}

private fun querySnapshot(context: Context): PermissionHubSnapshot {
    val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
    val batteryOk: Boolean? = try {
        pm?.isIgnoringBatteryOptimizations(context.packageName)
    } catch (_: Throwable) {
        null
    }
    val hasMic = ContextCompat.checkSelfPermission(
        context,
        Manifest.permission.RECORD_AUDIO,
    ) == PackageManager.PERMISSION_GRANTED
    val hasNotif = if (Build.VERSION.SDK_INT >= 33) {
        ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
    } else {
        true
    }
    return PermissionHubLogic.evaluateSnapshot(
        canDrawOverlays = Settings.canDrawOverlays(context),
        hasRecordAudio = hasMic,
        hasPostNotifications = hasNotif,
        sdkInt = Build.VERSION.SDK_INT,
        isIgnoringBatteryOptimizations = batteryOk,
        canInstallPackages = UpdateInstaller.canInstall(context),
    )
}

private fun launchWithAppDetailsFallback(context: Context, intent: Intent) {
    try {
        context.startActivity(intent)
        return
    } catch (_: Throwable) {
        // Fallback to app details screen on restricted OEM ROMs
    }
    try {
        context.startActivity(
            PermissionHubLogic.buildSettingsIntent(
                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                context.packageName,
            ),
        )
        return
    } catch (_: Throwable) {
        Toast.makeText(context, R.string.perm_hub_open_failed, Toast.LENGTH_SHORT).show()
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PermissionHubScreen(
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var resumeTick by remember { mutableIntStateOf(0) }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                resumeTick++
                ShizukuManager.refreshState(context)
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val runtimePermLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) {
        resumeTick++
    }

    val snapshot = remember(resumeTick) { querySnapshot(context) }
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val isXiaomi = remember {
        PermissionHubLogic.isXiaomiDevice(Build.MANUFACTURER, Build.BRAND)
    }
    val shizukuState by ShizukuManager.state.collectAsState()
    val scope = rememberCoroutineScope()
    var shizukuWatchdog by remember { mutableStateOf(ShadePrefs.isShizukuWatchdogEnabled(context)) }
    var shizukuDiag by remember { mutableStateOf<List<ShizukuDiagItem>>(emptyList()) }
    var shizukuBusy by remember { mutableStateOf(false) }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        contentWindowInsets = WindowInsets.safeDrawing,
        topBar = {
            Column {
                TopAppBar(
                    title = {
                        Text(
                            text = stringResource(R.string.perm_hub_title),
                            style = MaterialTheme.typography.titleLarge,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    navigationIcon = {
                        IconButton(onClick = onBack) {
                            Icon(
                                imageVector = Icons.AutoMirrored.Rounded.ArrowBack,
                                contentDescription = stringResource(R.string.common_cancel),
                            )
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.background,
                    ),
                )
                HorizontalDivider(color = semantic.cardBorder)
            }
        },
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            // Summary banner
            val allGood = snapshot.pendingCount == 0
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(ShadeTokens.CardCorner))
                    .background(if (allGood) semantic.statusOkContainer else semantic.statusPendingContainer)
                    .padding(14.dp),
            ) {
                Text(
                    text = if (allGood) {
                        stringResource(R.string.perm_hub_summary_all_ok)
                    } else {
                        stringResource(R.string.perm_hub_summary_pending, snapshot.pendingCount)
                    },
                    style = MaterialTheme.typography.titleSmall,
                    color = if (allGood) semantic.onStatusOkContainer else semantic.onStatusPendingContainer,
                )
            }

            // Core permissions list
            GlassCard(verticalSpacing = 4.dp) {
                SectionHeader(title = stringResource(R.string.perm_hub_title))

                PermissionRow(
                    title = stringResource(R.string.perm_hub_overlay_title),
                    description = stringResource(R.string.perm_hub_overlay_desc),
                    status = snapshot.overlay,
                    onAction = {
                        launchWithAppDetailsFallback(
                            context,
                            PermissionHubLogic.buildSettingsIntent(
                                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                context.packageName,
                            ),
                        )
                    },
                )
                HorizontalDivider(color = semantic.cardBorder)

                PermissionRow(
                    title = stringResource(R.string.perm_hub_mic_title),
                    description = stringResource(R.string.perm_hub_mic_desc),
                    status = snapshot.microphone,
                    onAction = {
                        if (snapshot.microphone == PermissionStatus.GRANTED) {
                            launchWithAppDetailsFallback(
                                context,
                                PermissionHubLogic.buildSettingsIntent(
                                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                    context.packageName,
                                ),
                            )
                        } else {
                            runtimePermLauncher.launch(Manifest.permission.RECORD_AUDIO)
                        }
                    },
                )
                HorizontalDivider(color = semantic.cardBorder)

                PermissionRow(
                    title = stringResource(R.string.perm_hub_notif_title),
                    description = stringResource(R.string.perm_hub_notif_desc),
                    status = snapshot.notifications,
                    onAction = {
                        if (Build.VERSION.SDK_INT >= 33 && snapshot.notifications == PermissionStatus.DENIED) {
                            runtimePermLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                        } else {
                            launchWithAppDetailsFallback(
                                context,
                                PermissionHubLogic.buildSettingsIntent(
                                    Settings.ACTION_APP_NOTIFICATION_SETTINGS,
                                    context.packageName,
                                ).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName),
                            )
                        }
                    },
                )
                HorizontalDivider(color = semantic.cardBorder)

                PermissionRow(
                    title = stringResource(R.string.perm_hub_battery_title),
                    description = stringResource(R.string.perm_hub_battery_desc),
                    status = snapshot.batteryUnrestricted,
                    onAction = {
                        launchWithAppDetailsFallback(
                            context,
                            PermissionHubLogic.buildSettingsIntent(
                                Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                                context.packageName,
                            ),
                        )
                    },
                )
                HorizontalDivider(color = semantic.cardBorder)

                PermissionRow(
                    title = stringResource(R.string.perm_hub_install_title),
                    description = stringResource(R.string.perm_hub_install_desc),
                    status = snapshot.installUnknownApps,
                    onAction = {
                        val action = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES
                        } else {
                            Settings.ACTION_APPLICATION_DETAILS_SETTINGS
                        }
                        launchWithAppDetailsFallback(
                            context,
                            PermissionHubLogic.buildSettingsIntent(action, context.packageName),
                        )
                    },
                )
                HorizontalDivider(color = semantic.cardBorder)

                PermissionRow(
                    title = stringResource(R.string.perm_hub_locale_title),
                    description = stringResource(R.string.perm_hub_locale_desc),
                    status = snapshot.appLocale,
                    onAction = {
                        val action = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            Settings.ACTION_APP_LOCALE_SETTINGS
                        } else {
                            Settings.ACTION_APPLICATION_DETAILS_SETTINGS
                        }
                        launchWithAppDetailsFallback(
                            context,
                            PermissionHubLogic.buildSettingsIntent(action, context.packageName),
                        )
                    },
                )
            }

            // #67 Optional Advanced Keep-Alive (Shizuku): strictly hidden unless Shizuku is installed
            if (ShizukuSafetyValidator.shouldShowShizukuUi(shizukuState)) {
                GlassCard(verticalSpacing = 8.dp) {
                    SectionHeader(title = stringResource(R.string.shizuku_section_title))
                    val statusTone = when {
                        shizukuState.isReady -> StatusTone.OK
                        shizukuState.isBinderAlive -> StatusTone.PENDING
                        else -> StatusTone.IDLE
                    }
                    val statusLabel = when {
                        shizukuState.isReady -> stringResource(R.string.shizuku_status_ready, shizukuState.uid)
                        shizukuState.isBinderAlive -> stringResource(R.string.shizuku_status_perm_needed)
                        else -> stringResource(R.string.shizuku_status_stopped)
                    }
                    StatusPill(text = statusLabel, tone = statusTone)

                    if (!shizukuState.isPermissionGranted && shizukuState.isBinderAlive) {
                        Button(
                            onClick = { ShizukuManager.requestPermission(context) },
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(text = stringResource(R.string.shizuku_btn_grant))
                        }
                    }

                    if (shizukuState.isReady) {
                        SettingsSwitchRow(
                            title = stringResource(R.string.shizuku_watchdog_title),
                            subtitle = stringResource(R.string.shizuku_watchdog_subtitle),
                            checked = shizukuWatchdog,
                            onCheckedChange = { enabled ->
                                shizukuWatchdog = enabled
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
                                enabled = !shizukuBusy,
                                onClick = {
                                    scope.launch {
                                        shizukuBusy = true
                                        shizukuDiag = ShizukuKeepAlive.applyKeepAliveEnhancements(context)
                                        shizukuBusy = false
                                    }
                                },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(text = stringResource(R.string.shizuku_btn_apply), maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            OutlinedButton(
                                enabled = !shizukuBusy,
                                onClick = {
                                    scope.launch {
                                        shizukuBusy = true
                                        shizukuDiag = ShizukuKeepAlive.runDiagnostics(context)
                                        shizukuBusy = false
                                    }
                                },
                                modifier = Modifier.weight(1f),
                            ) {
                                Text(text = stringResource(R.string.shizuku_btn_diag), maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                        if (shizukuDiag.isNotEmpty()) {
                            HorizontalDivider(color = semantic.cardBorder)
                            shizukuDiag.forEach { item ->
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        text = "${item.label}: ${item.detail}",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                        modifier = Modifier.weight(1f),
                                    )
                                    StatusPill(
                                        text = stringResource(if (item.ok) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail),
                                        tone = if (item.ok) StatusTone.OK else StatusTone.ERROR,
                                    )
                                }
                            }
                        }
                    }
                }
            }

            // Xiaomi / MIUI / HyperOS guidance
            if (isXiaomi) {
                GlassCard(verticalSpacing = 8.dp) {
                    SectionHeader(title = stringResource(R.string.perm_hub_miui_title))
                    Text(
                        text = stringResource(R.string.perm_hub_miui_autostart),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Text(
                        text = stringResource(R.string.perm_hub_miui_bg_popup),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    OutlinedButton(
                        onClick = {
                            launchWithAppDetailsFallback(
                                context,
                                PermissionHubLogic.buildSettingsIntent(
                                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                    context.packageName,
                                ),
                            )
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(text = stringResource(R.string.perm_hub_open_app_info))
                    }
                }
            }
        }
    }
}

@Composable
private fun PermissionRow(
    title: String,
    description: String,
    status: PermissionStatus,
    onAction: () -> Unit,
) {
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val (badgeBg, badgeFg, icon) = when (status) {
        PermissionStatus.GRANTED -> Triple(semantic.statusOkContainer, semantic.statusOk, Icons.Rounded.Check)
        PermissionStatus.DENIED -> Triple(semantic.statusErrorContainer, semantic.statusError, Icons.Rounded.Close)
        PermissionStatus.UNKNOWN -> Triple(semantic.statusIdleContainer, semantic.statusIdle, Icons.Rounded.Info)
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(
            modifier = Modifier
                .size(32.dp)
                .clip(CircleShape)
                .background(badgeBg),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = stringResource(
                    when (status) {
                        PermissionStatus.GRANTED -> R.string.perm_hub_status_granted
                        PermissionStatus.DENIED -> R.string.perm_hub_status_denied
                        PermissionStatus.UNKNOWN -> R.string.perm_hub_status_unknown
                    },
                ),
                tint = badgeFg,
                modifier = Modifier.size(18.dp),
            )
        }
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = title,
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = description,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        if (status == PermissionStatus.GRANTED) {
            OutlinedButton(onClick = onAction) {
                Text(
                    text = stringResource(R.string.perm_hub_btn_manage),
                    maxLines = 1,
                )
            }
        } else {
            Button(onClick = onAction) {
                Text(
                    text = stringResource(R.string.perm_hub_btn_fix),
                    maxLines = 1,
                )
            }
        }
    }
}
