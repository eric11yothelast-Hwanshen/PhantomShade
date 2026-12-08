package com.hwanshen.phantomshade.ui

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.blur
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.viewmodel.compose.viewModel
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.service.PetNotificationActionReceiver
import com.hwanshen.phantomshade.service.ScreenStateReceiver
import com.hwanshen.phantomshade.shizuku.ShizukuManager
import com.hwanshen.phantomshade.ui.components.LinkScanSkeleton
import com.hwanshen.phantomshade.ui.components.LiquidGlassTabBar
import com.hwanshen.phantomshade.ui.components.LiquidGlassTabBarItem
import com.hwanshen.phantomshade.ui.components.PhantomMotion
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.ShadeMotion
import com.hwanshen.phantomshade.ui.components.SystemHealthBanner
import com.hwanshen.phantomshade.ui.screens.AiChatSheet
import com.hwanshen.phantomshade.ui.screens.LinkScreen
import com.hwanshen.phantomshade.ui.screens.NotesTodoScreen
import com.hwanshen.phantomshade.ui.screens.OnboardingScreen
import com.hwanshen.phantomshade.ui.screens.PetScreen
import com.hwanshen.phantomshade.ui.screens.SettingsScreen
import com.hwanshen.phantomshade.ui.screens.VoiceModelsModalSheet
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.ui.theme.WallpaperPaletteExtractor
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.update.UpdateInstaller
import com.hwanshen.phantomshade.util.BackgroundImageHelper
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.util.ShadeSettingsBus
import com.hwanshen.phantomshade.widget.MacroLauncherWidgetProvider
import com.hwanshen.phantomshade.widget.VoiceTriggerWidgetProvider
import com.hwanshen.phantomshade.widget.WidgetUpdater
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

private enum class ShadeTab {
    PET,
    NOTES,
    LINK,
    SETTINGS,
}

/**
 * Root composable hosting:
 * - #104 Android ViewModel ([AppStateViewModel]) with ON_START / ON_STOP polling
 * - #65 5-step interactive onboarding
 * - #62 Custom app background image with API 31+ blur & WCAG scrim
 * - #61 TopAppBar Global Search button & full-screen [GlobalSearchOverlay]
 * - #58 Floating 4-tab [LiquidGlassTabBar] (Pet / Notes / Link / Settings)
 * - #69 Standalone Phone AI Chat Sheet ([AiChatSheet])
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
    accentPreset: AccentPreset = AccentPreset.PURPLE,
    onSelectAccentPreset: (AccentPreset) -> Unit = {},
    highContrast: Boolean = false,
    onToggleHighContrast: (Boolean) -> Unit = {},
    launchIntent: Intent? = null,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val vm: AppStateViewModel = viewModel()
    val state = vm.state

    val notes by vm.notes.collectAsState()
    val todos by vm.todos.collectAsState()
    val bentoSummary by vm.bentoSummary.collectAsState()
    val offlineQueueCount by vm.offlineQueueCount.collectAsState()
    val settingsVersion by ShadeSettingsBus.version.collectAsState()

    val recentVoiceHistory by remember {
        AppDatabaseHolder.db(context).voiceHistoryDao().observeRecent(40)
    }.collectAsState(initial = emptyList())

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
        }
    }

    LaunchedEffect(state.serviceRunning) {
        KeepAlivePolicy.markPetUserStarted(context, state.serviceRunning)
        vm.refreshMetricsNow()
        WidgetUpdater.scheduleRefresh(context, immediate = true)
    }

    LaunchedEffect(state.connected) {
        context.getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean("linkConnected", state.connected)
            .apply()
        vm.refreshMetricsNow()
        WidgetUpdater.scheduleRefresh(context, immediate = true)
    }

    if (state.showOnboarding) {
        OnboardingScreen(
            step = state.onboardingStep,
            onNext = { state.nextOnboardingStep() },
            onSkip = { state.skipOnboarding() },
            state = state,
            onPrev = { state.prevOnboardingStep() },
            themeMode = themeMode,
            onSelectThemeMode = onSelectThemeMode,
            accentPreset = accentPreset,
            onSelectAccentPreset = onSelectAccentPreset,
        )
        return
    }

    // ── Lifecycle hooks (active once past onboarding) ───────
    LaunchedEffect(state) {
        state.attachCommandBus()
        state.autoReconnectIfNeeded()
        WidgetUpdater.ensurePeriodicBackupScheduled(context)
    }

    var selectedTab by remember { mutableStateOf(ShadeTab.PET) }
    var showGlobalSearch by remember { mutableStateOf(false) }
    var showAiSheet by remember { mutableStateOf(false) }
    var aiInitialPrompt by remember { mutableStateOf("") }
    var showVoiceModelsSheet by remember { mutableStateOf(false) }

    var pendingSettingsCategory by remember { mutableStateOf<SettingsCategory?>(null) }
    var pendingHighlightId by remember { mutableStateOf<String?>(null) }
    var expandAllSettingsTrigger by remember { mutableIntStateOf(0) }

    DisposableEffect(Unit) {
        CommandBus.openAiChatHandler = { prompt ->
            aiInitialPrompt = prompt
            showAiSheet = true
        }
        onDispose {
            CommandBus.openAiChatHandler = null
        }
    }

    LaunchedEffect(launchIntent) {
        val intent = launchIntent ?: return@LaunchedEffect
        when (intent.getStringExtra("tab")) {
            "notes" -> selectedTab = ShadeTab.NOTES
            "link" -> selectedTab = ShadeTab.LINK
            "settings" -> selectedTab = ShadeTab.SETTINGS
            "pet" -> selectedTab = ShadeTab.PET
        }
        val aiPrompt = intent.getStringExtra("ai_prompt")?.trim()
        if (!aiPrompt.isNullOrEmpty()) {
            aiInitialPrompt = aiPrompt
            showAiSheet = true
        }
        val macroCmd = intent.getStringExtra(MacroLauncherWidgetProvider.EXTRA_MACRO_CMD)?.trim()
        if (!macroCmd.isNullOrEmpty()) {
            CommandBus.handler?.invoke(macroCmd)
        }
        if (intent.getBooleanExtra(VoiceTriggerWidgetProvider.EXTRA_OPEN_VOICE, false) ||
            intent.getStringExtra(PetNotificationActionReceiver.EXTRA_ACTION) == "voice"
        ) {
            CommandBus.handler?.invoke("voice")
        }
    }

    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> vm.onHostStart()
                Lifecycle.Event.ON_STOP -> vm.onHostStop()
                Lifecycle.Event.ON_RESUME -> {
                    state.recheckOverlayPermission()
                    vm.refreshMetricsNow()
                }
                else -> {}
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

    // ── #62 Custom App Background + Adaptive Scrim ──────────
    val bgFile = remember(settingsVersion) { BackgroundImageHelper.resolveBackgroundFile(context) }
    val blurDp = remember(settingsVersion) { ShadePrefs.getBgBlurDp(context) }
    val userScrimAlpha = remember(settingsVersion) { ShadePrefs.getBgScrimAlpha(context) }
    var bgBitmap by remember { mutableStateOf<ImageBitmap?>(null) }

    LaunchedEffect(bgFile?.absolutePath, bgFile?.lastModified()) {
        if (bgFile == null) {
            bgBitmap = null
        } else {
            val dm = context.resources.displayMetrics
            bgBitmap = BackgroundImageHelper.loadBackgroundBitmap(
                file = bgFile,
                targetW = dm.widthPixels,
                targetH = dm.heightPixels,
            )
        }
    }

    val slideOffsetPx = with(LocalDensity.current) { 12.dp.toPx().roundToInt() }
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val shizukuInstalled = remember { ShizukuManager.isShizukuInstalled(context) }
    val openTodoCount = remember(todos) { todos.count { !it.done } }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
    ) {
        val loadedBg = bgBitmap
        if (loadedBg != null && bgFile != null) {
            val scrimInfo = remember(loadedBg, darkTheme, highContrast) {
                WallpaperPaletteExtractor.extract(
                    imageBitmap = loadedBg,
                    isDark = darkTheme,
                    highContrast = highContrast,
                    onSurface = if (darkTheme) Color.White else Color(0xFF0F172A),
                    cacheKey = "${bgFile.absolutePath}:${bgFile.lastModified()}",
                )
            }
            val effectiveAlpha = maxOf(userScrimAlpha, scrimInfo.recommendedAlpha).coerceIn(0.15f, 0.96f)
            Image(
                bitmap = loadedBg,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier
                    .fillMaxSize()
                    .then(
                        if (Build.VERSION.SDK_INT >= 31 && blurDp > 0.5f) {
                            Modifier.blur(blurDp.dp)
                        } else {
                            Modifier
                        },
                    ),
            )
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(scrimInfo.scrimTint.copy(alpha = effectiveAlpha)),
            )
        }

        Scaffold(
            modifier = Modifier.fillMaxSize(),
            containerColor = if (loadedBg != null) Color.Transparent else MaterialTheme.colorScheme.background,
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
                            IconButton(onClick = { showGlobalSearch = true }) {
                                Icon(
                                    imageVector = Icons.Rounded.Search,
                                    contentDescription = stringResource(R.string.search_global_cd),
                                )
                            }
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
                            containerColor = if (loadedBg != null) {
                                MaterialTheme.colorScheme.background.copy(alpha = 0.72f)
                            } else {
                                MaterialTheme.colorScheme.background
                            },
                            titleContentColor = MaterialTheme.colorScheme.onBackground,
                            actionIconContentColor = MaterialTheme.colorScheme.onBackground,
                        ),
                    )
                    HorizontalDivider(color = semantic.cardBorder)
                    SystemHealthBanner()
                }
            },
            bottomBar = {
                LiquidGlassTabBar(
                    tabCount = ShadeTab.entries.size,
                    selectedTabIndex = selectedTab.ordinal,
                    onSelect = { idx ->
                        selectedTab = ShadeTab.entries[idx.coerceIn(0, ShadeTab.entries.lastIndex)]
                    },
                ) {
                    LiquidGlassTabBarItem(
                        selected = selectedTab == ShadeTab.PET,
                        onClick = { selectedTab = ShadeTab.PET },
                        label = stringResource(R.string.nav_pet),
                        painter = painterResource(R.drawable.ic_pet_ghost),
                        modifier = Modifier.weight(1f),
                    )
                    LiquidGlassTabBarItem(
                        selected = selectedTab == ShadeTab.NOTES,
                        onClick = { selectedTab = ShadeTab.NOTES },
                        label = stringResource(R.string.nav_notes),
                        icon = ShadeIcons.Notes,
                        badgeColor = if (openTodoCount > 0) semantic.statusPending else null,
                        modifier = Modifier.weight(1f),
                    )
                    LiquidGlassTabBarItem(
                        selected = selectedTab == ShadeTab.LINK,
                        onClick = { selectedTab = ShadeTab.LINK },
                        label = stringResource(R.string.nav_link),
                        painter = painterResource(R.drawable.ic_tab_link),
                        badgeColor = if (state.connected) semantic.statusOk else null,
                        modifier = Modifier.weight(1f),
                    )
                    LiquidGlassTabBarItem(
                        selected = selectedTab == ShadeTab.SETTINGS,
                        onClick = { selectedTab = ShadeTab.SETTINGS },
                        label = stringResource(R.string.nav_settings),
                        icon = Icons.Rounded.Settings,
                        modifier = Modifier.weight(1f),
                    )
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
                        bentoData = bentoSummary,
                        onRequestAudioPermission = {
                            audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                        },
                        onNavigateLink = { selectedTab = ShadeTab.LINK },
                        onNavigateNotes = { selectedTab = ShadeTab.NOTES },
                        onOpenVoiceModels = {
                            state.refreshInstalledModels()
                            showVoiceModelsSheet = true
                        },
                        onOpenAiChat = {
                            aiInitialPrompt = ""
                            showAiSheet = true
                        },
                    )
                    ShadeTab.NOTES -> NotesTodoScreen(
                        state = state,
                        notes = notes,
                        todos = todos,
                        offlineQueueCount = offlineQueueCount,
                        onRefreshMetrics = { vm.refreshMetricsNow() },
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
                        accentPreset = accentPreset,
                        onSelectAccentPreset = onSelectAccentPreset,
                        highContrast = highContrast,
                        onToggleHighContrast = onToggleHighContrast,
                        initialCategory = pendingSettingsCategory,
                        initialHighlightId = pendingHighlightId,
                        expandAllSettingsTrigger = expandAllSettingsTrigger,
                        onConsumedNavigation = {
                            pendingSettingsCategory = null
                            pendingHighlightId = null
                        },
                        onOpenAiChat = {
                            aiInitialPrompt = ""
                            showAiSheet = true
                        },
                        onRequestAudioPermission = {
                            audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                        },
                    )
                }
            }
        }

        AnimatedVisibility(
            visible = showGlobalSearch,
            enter = PhantomMotion.SearchOverlayEnter,
            exit = PhantomMotion.SearchOverlayExit,
        ) {
            GlobalSearchOverlay(
                state = state,
                notes = notes,
                todos = todos,
                voiceHistory = recentVoiceHistory,
                shizukuInstalled = shizukuInstalled,
                onDismiss = { showGlobalSearch = false },
                onNavigateToSetting = { entryId, category, expandAdvanced ->
                    if (expandAdvanced) {
                        ShadePrefs.setSettingsAdvancedExpanded(context, true)
                        expandAllSettingsTrigger++
                    }
                    pendingSettingsCategory = category
                    pendingHighlightId = entryId
                    selectedTab = ShadeTab.SETTINGS
                },
                onOpenNotesTab = { selectedTab = ShadeTab.NOTES },
                onOpenSettingsTab = { selectedTab = ShadeTab.SETTINGS },
                onOpenPermissionHub = {
                    context.startActivity(Intent(context, PermissionHubActivity::class.java))
                },
                onOpenLinkTab = { selectedTab = ShadeTab.LINK },
                onRunMacro = { macro -> state.triggerMacro(macro) },
            )
        }

        if (showAiSheet) {
            AiChatSheet(
                initialPrompt = aiInitialPrompt,
                onDismiss = { showAiSheet = false },
                onOpenByokSettings = {
                    pendingSettingsCategory = SettingsCategory.VOICE_MODELS
                    pendingHighlightId = SettingsCatalog.ID_BYOK
                    selectedTab = ShadeTab.SETTINGS
                },
                onSaveReplyToNote = { reply ->
                    scope.launch {
                        vm.notesTodoSync.saveNote(content = reply)
                        vm.refreshMetricsNow()
                    }
                },
            )
        }

        if (showVoiceModelsSheet) {
            VoiceModelsModalSheet(
                state = state,
                onDismiss = { showVoiceModelsSheet = false },
            )
        }
    }
}
