package com.hwanshen.phantomshade.ui

import android.Manifest
import android.content.BroadcastReceiver
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.service.ScreenStateReceiver
import com.hwanshen.phantomshade.ui.components.LinkScanSkeleton
import com.hwanshen.phantomshade.ui.components.ShadeMotion
import com.hwanshen.phantomshade.ui.components.SystemHealthBanner
import com.hwanshen.phantomshade.ui.screens.LinkScreen
import com.hwanshen.phantomshade.ui.screens.OnboardingScreen
import com.hwanshen.phantomshade.ui.screens.PetScreen
import com.hwanshen.phantomshade.ui.screens.SettingsScreen
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.update.UpdateInstaller
import com.hwanshen.phantomshade.widget.WidgetUpdater
import kotlin.math.roundToInt

private enum class ShadeTab {
    PET,
    LINK,
    SETTINGS,
}

/**
 * Root composable hosting the onboarding gate, hoisted [AppStateHolder], lifecycle hooks,
 * TopAppBar, #52 SystemHealthBanner, 3-tab AnimatedContent switcher, and bottom NavigationBar.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppRoot(
    darkTheme: Boolean,
    onToggleTheme: () -> Unit,
    themeMode: ThemeMode = if (darkTheme) ThemeMode.DARK else ThemeMode.LIGHT,
    onSelectThemeMode: (ThemeMode) -> Unit = {},
    dynamicColor: Boolean = false,
    onToggleDynamicColor: (Boolean) -> Unit = {},
) {
    val context = LocalContext.current
    val state = remember { AppStateHolder(context) }

    val audioPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { }

    DisposableEffect(Unit) {
        val screenReceiver = try {
            ScreenStateReceiver.register(context)
        } catch (_: Throwable) {
            null
        }
        onDispose {
            ScreenStateReceiver.unregisterQuietly(context, screenReceiver)
            state.dispose()
        }
    }

    // Keep-alive & widget state sync without modifying AppStateHolder
    LaunchedEffect(state.serviceRunning) {
        KeepAlivePolicy.markPetUserStarted(context, state.serviceRunning)
        WidgetUpdater.scheduleRefresh(context, immediate = true)
    }

    LaunchedEffect(state.connected) {
        context.getSharedPreferences(AppStateHolder.PREFS_NAME, android.content.Context.MODE_PRIVATE)
            .edit()
            .putBoolean("linkConnected", state.connected)
            .apply()
        WidgetUpdater.scheduleRefresh(context, immediate = true)
    }

    if (state.showOnboarding) {
        OnboardingScreen(
            step = state.onboardingStep,
            onNext = { state.nextOnboardingStep() },
            onSkip = { state.skipOnboarding() },
        )
        return
    }

    // ── Lifecycle hooks (active once past onboarding) ───────
    LaunchedEffect(state) {
        state.attachCommandBus()
        state.autoReconnectIfNeeded()
        WidgetUpdater.ensurePeriodicBackupScheduled(context)
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                state.recheckOverlayPermission()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val currentDownloadId = state.apkDownloadId
    DisposableEffect(currentDownloadId) {
        if (currentDownloadId < 0) return@DisposableEffect onDispose { }
        var receiver: BroadcastReceiver? = null
        try {
            receiver = UpdateInstaller.registerDownloadComplete(context, currentDownloadId) {
                state.onDownloadComplete(currentDownloadId)
            }
        } catch (t: Throwable) {
            state.onDownloadListenerError(t)
        }
        onDispose { UpdateInstaller.unregisterQuietly(context, receiver) }
    }

    LaunchedEffect(state.apkDownloading, state.apkDownloadId) {
        if (state.apkDownloading) {
            state.pollDownloadProgress()
        }
    }

    var selectedTab by remember { mutableStateOf(ShadeTab.PET) }
    val slideOffsetPx = with(LocalDensity.current) { 12.dp.toPx().roundToInt() }
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        contentWindowInsets = WindowInsets.safeDrawing,
        topBar = {
            Column {
                TopAppBar(
                    title = {
                        Text(
                            text = stringResource(R.string.app_name),
                            style = MaterialTheme.typography.titleLarge,
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    actions = {
                        IconButton(onClick = onToggleTheme) {
                            Icon(
                                painter = painterResource(
                                    if (darkTheme) R.drawable.ic_light_mode else R.drawable.ic_dark_mode,
                                ),
                                contentDescription = stringResource(
                                    if (darkTheme) R.string.common_switch_to_light
                                    else R.string.common_switch_to_dark,
                                ),
                                modifier = Modifier.size(22.dp),
                            )
                        }
                    },
                    colors = TopAppBarDefaults.topAppBarColors(
                        containerColor = MaterialTheme.colorScheme.background,
                        titleContentColor = MaterialTheme.colorScheme.onBackground,
                        actionIconContentColor = MaterialTheme.colorScheme.onBackground,
                    ),
                )
                HorizontalDivider(color = semantic.cardBorder)
                // #52 System Health Banner directly below TopAppBar
                SystemHealthBanner()
            }
        },
        bottomBar = {
            Column {
                HorizontalDivider(color = semantic.cardBorder)
                NavigationBar(
                    containerColor = MaterialTheme.colorScheme.surface,
                    tonalElevation = 0.dp,
                ) {
                    val itemColors = NavigationBarItemDefaults.colors(
                        selectedIconColor = MaterialTheme.colorScheme.primary,
                        selectedTextColor = MaterialTheme.colorScheme.primary,
                        indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                        unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant,
                        unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    )

                    NavigationBarItem(
                        selected = selectedTab == ShadeTab.PET,
                        onClick = { selectedTab = ShadeTab.PET },
                        colors = itemColors,
                        icon = {
                            Icon(
                                painter = painterResource(R.drawable.ic_pet_ghost),
                                contentDescription = null,
                                modifier = Modifier.size(22.dp),
                            )
                        },
                        label = {
                            Text(
                                text = stringResource(R.string.nav_pet),
                                maxLines = 1,
                                softWrap = false,
                                overflow = TextOverflow.Ellipsis,
                            )
                        },
                    )

                    NavigationBarItem(
                        selected = selectedTab == ShadeTab.LINK,
                        onClick = { selectedTab = ShadeTab.LINK },
                        colors = itemColors,
                        icon = {
                            Box {
                                Icon(
                                    painter = painterResource(R.drawable.ic_tab_link),
                                    contentDescription = null,
                                    modifier = Modifier.size(22.dp),
                                )
                                if (state.connected) {
                                    Box(
                                        modifier = Modifier
                                            .align(Alignment.TopEnd)
                                            .offset(x = 3.dp, y = (-2).dp)
                                            .size(8.dp)
                                            .clip(CircleShape)
                                            .background(semantic.statusOk),
                                    )
                                }
                            }
                        },
                        label = {
                            Text(
                                text = stringResource(R.string.nav_link),
                                maxLines = 1,
                                softWrap = false,
                                overflow = TextOverflow.Ellipsis,
                            )
                        },
                    )

                    NavigationBarItem(
                        selected = selectedTab == ShadeTab.SETTINGS,
                        onClick = { selectedTab = ShadeTab.SETTINGS },
                        colors = itemColors,
                        icon = {
                            Icon(
                                imageVector = Icons.Rounded.Settings,
                                contentDescription = null,
                                modifier = Modifier.size(22.dp),
                            )
                        },
                        label = {
                            Text(
                                text = stringResource(R.string.nav_settings),
                                maxLines = 1,
                                softWrap = false,
                                overflow = TextOverflow.Ellipsis,
                            )
                        },
                    )
                }
            }
        },
    ) { innerPadding ->
        AnimatedContent(
            targetState = selectedTab,
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            transitionSpec = {
                val direction = if (targetState.ordinal >= initialState.ordinal) 1 else -1
                ShadeMotion.tabTransitionSpec(direction = direction, slideOffsetPx = slideOffsetPx)
            },
            label = "mainTabContent",
        ) { tab ->
            when (tab) {
                ShadeTab.PET -> PetScreen(
                    state = state,
                    onRequestAudioPermission = {
                        audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                    },
                )
                ShadeTab.LINK -> Column(modifier = Modifier.fillMaxSize()) {
                    if (state.scanning) {
                        LinkScanSkeleton(
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                        )
                    }
                    LinkScreen(state = state, modifier = Modifier.weight(1f))
                }
                ShadeTab.SETTINGS -> SettingsScreen(
                    state = state,
                    themeMode = themeMode,
                    onSelectThemeMode = onSelectThemeMode,
                    dynamicColor = dynamicColor,
                    onToggleDynamicColor = onToggleDynamicColor,
                )
            }
        }
    }
}
