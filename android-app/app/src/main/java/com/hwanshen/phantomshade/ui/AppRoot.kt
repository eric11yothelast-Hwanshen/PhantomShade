package com.hwanshen.phantomshade.ui

import android.Manifest
import android.content.BroadcastReceiver
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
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
import com.hwanshen.phantomshade.ui.screens.LinkScreen
import com.hwanshen.phantomshade.ui.screens.OnboardingScreen
import com.hwanshen.phantomshade.ui.screens.PetScreen
import com.hwanshen.phantomshade.ui.screens.SettingsScreen
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.update.UpdateInstaller
import kotlin.math.roundToInt

private enum class ShadeTab {
    PET,
    LINK,
    SETTINGS,
}

/**
 * Root composable hosting the onboarding gate, hoisted [AppStateHolder], lifecycle hooks,
 * TopAppBar, 3-tab AnimatedContent switcher, and bottom NavigationBar.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppRoot(
    darkTheme: Boolean,
    onToggleTheme: () -> Unit,
) {
    val context = LocalContext.current
    val state = remember { AppStateHolder(context) }

    val audioPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { }

    DisposableEffect(Unit) {
        onDispose { state.dispose() }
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
    val slideOffsetPx = with(LocalDensity.current) { 8.dp.toPx().roundToInt() }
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
                (fadeIn(tween(ShadeTokens.TabTransitionEnterMs)) +
                    slideInHorizontally(tween(ShadeTokens.TabTransitionEnterMs)) {
                        direction * slideOffsetPx
                    }) togetherWith fadeOut(tween(ShadeTokens.TabTransitionExitMs))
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
                ShadeTab.LINK -> LinkScreen(state = state)
                ShadeTab.SETTINGS -> SettingsScreen(state = state)
            }
        }
    }
}
