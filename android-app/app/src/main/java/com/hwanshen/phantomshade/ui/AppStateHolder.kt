package com.hwanshen.phantomshade.ui

import android.Manifest
import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.UpdateChecker
import com.hwanshen.phantomshade.Version
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.data.NotesTodoSyncManager
import com.hwanshen.phantomshade.data.RoomShadeRepository
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.link.MdnsDiscovery
import com.hwanshen.phantomshade.link.SyncedMacro
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.security.EncryptedByokStore
import com.hwanshen.phantomshade.tts.TtsSpeaker
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.update.UpdateInstaller
import com.hwanshen.phantomshade.voice.AsrMode
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.voice.DownloadCancelledException
import com.hwanshen.phantomshade.voice.InstalledModelRecord
import com.hwanshen.phantomshade.voice.ModelDownloader
import com.hwanshen.phantomshade.voice.ModelSpec
import com.hwanshen.phantomshade.voice.VoiceWakeManager
import com.hwanshen.phantomshade.widget.WidgetUpdater
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicBoolean

/** Pure-JVM helpers for #38/#89/#90/#93 state invariants (covered by JUnit). */
object AppStateLogic {
    const val MAX_LINK_EVENTS = 200

    /** Prepend an event and trim the tail so the list never exceeds [cap] (#89). */
    fun prependCapped(list: MutableList<String>, event: String, cap: Int = MAX_LINK_EVENTS) {
        list.add(0, event)
        while (list.size > cap) {
            list.removeAt(list.lastIndex)
        }
    }

    /** Check whether [targetClassName] appears among running service class names (#38). */
    fun isServiceRunning(runningServiceClassNames: Collection<String>, targetClassName: String): Boolean {
        return runningServiceClassNames.any { it == targetClassName }
    }
}

/**
 * Process-wide singleton holding long-lived cross-device & voice runtime objects (#90, #93).
 * Survives Activity configuration changes (screen rotation) and backgrounding so LinkClient
 * is never recreated and CommandBus.handler remains active for FloatingPetService.
 */
internal class AppSessionRuntime private constructor(
    val appContext: Context,
) {
    val mainHandler = Handler(Looper.getMainLooper())
    val sessionScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    val linkEvents: SnapshotStateList<String> = mutableStateListOf()
    val syncedMacros: SnapshotStateList<SyncedMacro> = mutableStateListOf()
    var connected by mutableStateOf(false)
    var connecting by mutableStateOf(false)
    val ttsSpeaker: TtsSpeaker = TtsSpeaker(appContext)
    val modelDownloader: ModelDownloader = ModelDownloader(VoiceWakeManager.modelsDir(appContext))
    private val repository = RoomShadeRepository(AppDatabaseHolder.db(appContext))

    val linkClient: LinkClient = LinkClient(
        context = appContext,
        onEvent = { e ->
            runOnMain {
                AppStateLogic.prependCapped(linkEvents, e)
            }
        },
        onStateChange = { ok ->
            runOnMain {
                connected = ok
                if (ok) connecting = false
                appContext.getSharedPreferences(AppStateHolder.PREFS_NAME, Context.MODE_PRIVATE)
                    .edit()
                    .putBoolean("linkConnected", ok)
                    .apply()
                FloatingPetService.refreshNotificationIfRunning()
                WidgetUpdater.scheduleRefresh(appContext, immediate = true)
            }
        },
        onMacrosSync = { macros ->
            runOnMain {
                syncedMacros.clear()
                syncedMacros.addAll(macros)
            }
        },
    )

    val notesTodoSync: NotesTodoSyncManager = NotesTodoSyncManager(appContext, linkClient)

    init {
        notesTodoSync.attachHandlers()
        linkClient.setOnReconnected {
            notesTodoSync.flushOfflineQueue()
        }
        registerAppScopedCommandBus()
    }

    fun runOnMain(block: () -> Unit) {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            block()
        } else {
            mainHandler.post(block)
        }
    }

    fun appendEvent(event: String) {
        runOnMain {
            AppStateLogic.prependCapped(linkEvents, event)
        }
    }

    /** #93/#66/#69/#71: CommandBus handlers stay bound at app-scope across rotation. */
    fun registerAppScopedCommandBus() {
        CommandBus.disconnectHandler = {
            runOnMain {
                linkClient.close()
                connecting = false
            }
        }
        CommandBus.quickNoteHandler = { text ->
            sessionScope.launch {
                notesTodoSync.saveNote(content = text)
            }
        }
        CommandBus.handler = { cmd ->
            val clean = cmd.trim()
            if (clean == "disconnect") {
                runOnMain {
                    linkClient.close()
                    connecting = false
                }
            } else if (clean.isNotEmpty()) {
                sessionScope.launch {
                    runCatching {
                        repository.recordVoiceHistory(
                            wakeWord = "manual",
                            transcript = clean,
                            confidence = 1f,
                        )
                    }
                }
                runOnMain {
                    if (linkClient.connected) {
                        linkClient.sendVoiceCommand(clean)
                        AppStateLogic.prependCapped(
                            linkEvents,
                            appContext.getString(R.string.event_command_sent, clean),
                        )
                    } else if (EncryptedByokStore.load(appContext).isConfigured &&
                        CommandBus.openAiChatHandler != null
                    ) {
                        CommandBus.openAiChatHandler?.invoke(clean)
                    } else {
                        AppStateLogic.prependCapped(
                            linkEvents,
                            appContext.getString(R.string.event_command_not_connected, clean),
                        )
                    }
                }
            }
        }
    }

    companion object {
        @Volatile
        private var instance: AppSessionRuntime? = null

        fun get(context: Context): AppSessionRuntime {
            val appCtx = context.applicationContext
            return instance ?: synchronized(this) {
                instance ?: AppSessionRuntime(appCtx).also { instance = it }
            }
        }
    }
}

/**
 * Shared UI state container hoisted above all three tabs.
 * Delegates LinkClient, CommandBus, syncedMacros, and linkEvents to [AppSessionRuntime]
 * so rotation does not tear down the WebSocket connection or floating pet command bus (#90, #93).
 */
class AppStateHolder(
    private val context: Context,
) {
    private val appContext: Context = context.applicationContext
    private val session: AppSessionRuntime = AppSessionRuntime.get(appContext)
    private val prefs: SharedPreferences =
        appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    private val mainHandler: Handler = session.mainHandler

    // ── Onboarding ──────────────────────────────────────────
    var showOnboarding by mutableStateOf(!prefs.getBoolean(KEY_ONBOARDED, false))
        private set
    var onboardingStep by mutableIntStateOf(0)
        private set

    // ── Floating Pet (#38 / #78) ────────────────────────────
    var overlayGranted by mutableStateOf(Settings.canDrawOverlays(appContext))
        private set
    var serviceRunning by mutableStateOf(queryFloatingPetRunning())
        private set
    var petScale by mutableFloatStateOf(prefs.getFloat(KEY_PET_SCALE, 1.0f))
        private set

    // ── Offline Voice Wake, ASR & TTS (#32, #33, #34) ───────
    val voiceNativeAvailable: Boolean
        get() = VoiceWakeManager.nativeAvailable
    var voiceRunning by mutableStateOf(false)
        private set
    var asrMode by mutableStateOf(
        if (prefs.getString(KEY_ASR_MODE, AsrMode.FORWARD_DESKTOP.name) == AsrMode.LOCAL.name) {
            AsrMode.LOCAL
        } else {
            AsrMode.FORWARD_DESKTOP
        },
    )
        private set
    var ttsEnabled by mutableStateOf(prefs.getBoolean(KEY_TTS_ENABLED, false))
        private set
    var ttsDnd by mutableStateOf(prefs.getBoolean(KEY_TTS_DND, false))
        private set

    val installedModels = mutableStateMapOf<String, InstalledModelRecord>()
    var downloadingModelId by mutableStateOf<String?>(null)
        private set
    var modelDownloadProgress by mutableIntStateOf(-1)
        private set
    var modelStatusMessage by mutableStateOf<String?>(null)
        private set
    private var modelCancelFlag: AtomicBoolean? = null

    // ── Cross-Device Link (backed by app-scope session #90) ─
    var host by mutableStateOf(prefs.getString(KEY_HOST, "") ?: "")
    var port by mutableStateOf(prefs.getString(KEY_PORT, DEFAULT_PORT) ?: DEFAULT_PORT)
    var autoConnect by mutableStateOf(prefs.getBoolean(KEY_AUTO_CONNECT, true))
        private set
    val connected: Boolean
        get() = session.connected
    val connecting: Boolean
        get() = session.connecting
    var scanning by mutableStateOf(false)
        private set
    val linkEvents: SnapshotStateList<String>
        get() = session.linkEvents
    val syncedMacros: SnapshotStateList<SyncedMacro>
        get() = session.syncedMacros

    // ── Settings ────────────────────────────────────────────
    var autostartEnabled by mutableStateOf(prefs.getBoolean(KEY_AUTOSTART, false))
        private set
    var clipboardSync by mutableStateOf(prefs.getBoolean(KEY_CLIPBOARD_SYNC, false))
        private set
    // #22: connect/disconnect vibration + toast feedback
    var connectionFeedback by mutableStateOf(prefs.getBoolean(KEY_CONNECTION_FEEDBACK, true))
        private set

    // ── Updates & In-App APK Installer ──────────────────────
    var updateChannel by mutableStateOf(prefs.getString(KEY_UPDATE_CHANNEL, CHANNEL_STABLE) ?: CHANNEL_STABLE)
        private set
    var checkingUpdate by mutableStateOf(false)
        private set
    var updateInfo by mutableStateOf<UpdateChecker.UpdateInfo?>(null)
        private set
    var updateResult by mutableStateOf<String?>(null)
        private set
    var updateResultTone by mutableStateOf(StatusTone.IDLE)
        private set
    var apkDownloadId by mutableLongStateOf(-1L)
        private set
    var apkDownloading by mutableStateOf(false)
        private set
    var apkProgress by mutableIntStateOf(-1)
        private set
    var apkVerifying by mutableStateOf(false)
        private set
    var updateSha256Status by mutableStateOf<UpdateInstaller.VerifyStatus?>(null)
        private set

    val notesTodoSync: NotesTodoSyncManager
        get() = session.notesTodoSync

    internal val linkClient: LinkClient
        get() = session.linkClient

    init {
        session.linkClient.clipboardSyncEnabled = clipboardSync
        session.ttsSpeaker.enabled = ttsEnabled
        session.ttsSpeaker.dnd = ttsDnd
        refreshInstalledModels()
    }

    private val mdnsScanTimeout = Runnable {
        if (scanning) {
            scanning = false
            session.appendEvent(appContext.getString(R.string.event_mdns_timeout))
        }
    }

    private val mdns: MdnsDiscovery = MdnsDiscovery(
        context = appContext,
        onResolved = { h, p, name ->
            session.runOnMain {
                mainHandler.removeCallbacks(mdnsScanTimeout)
                host = h
                port = p.toString()
                scanning = false
                prefs.edit().putString(KEY_HOST, h).putString(KEY_PORT, p.toString()).apply()
                session.appendEvent(appContext.getString(R.string.event_mdns_found, name, h, p))
                session.linkClient.connect("ws://$h:$p")
                session.connecting = true
            }
        },
        onError = { e ->
            session.runOnMain {
                mainHandler.removeCallbacks(mdnsScanTimeout)
                scanning = false
                session.appendEvent(appContext.getString(R.string.event_mdns_error, e))
            }
        },
    )

    // ── Onboarding Actions (#65 5-Step Tour) ────────────────

    fun nextOnboardingStep() {
        if (onboardingStep < 4) {
            onboardingStep++
        } else {
            finishOnboarding()
        }
    }

    fun prevOnboardingStep() {
        if (onboardingStep > 0) {
            onboardingStep--
        }
    }

    fun replayOnboarding() {
        onboardingStep = 0
        showOnboarding = true
    }

    fun skipOnboarding() {
        finishOnboarding()
    }

    private fun finishOnboarding() {
        prefs.edit().putBoolean(KEY_ONBOARDED, true).apply()
        showOnboarding = false
    }

    // ── Lifecycle Hooks (#90, #93) ──────────────────────────

    fun attachCommandBus() {
        session.registerAppScopedCommandBus()
    }

    fun autoReconnectIfNeeded() {
        if (autoConnect && host.isNotBlank() && !session.connected && !session.connecting) {
            session.linkClient.connect("ws://$host:$port")
            session.connecting = true
        }
    }

    /**
     * Called when Activity composition disposes (e.g. rotation or backgrounding).
     * Stops only transient mDNS discovery UI state; LinkClient and CommandBus.handler
     * intentionally stay alive in [AppSessionRuntime] (#90, #93).
     */
    fun dispose() {
        mainHandler.removeCallbacks(mdnsScanTimeout)
        mdns.stop()
    }

    // ── Floating Pet Actions (#38 / #78) ────────────────────

    @Suppress("DEPRECATION")
    private fun queryFloatingPetRunning(): Boolean {
        return try {
            val am = appContext.getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
                ?: return false
            val names = am.getRunningServices(Int.MAX_VALUE)
                ?.mapNotNull { it.service?.className }
                ?: emptyList()
            AppStateLogic.isServiceRunning(names, FloatingPetService::class.java.name)
        } catch (_: Throwable) {
            false
        }
    }

    fun refreshServiceRunning() {
        serviceRunning = queryFloatingPetRunning()
    }

    fun recheckOverlayPermission() {
        overlayGranted = Settings.canDrawOverlays(appContext)
        refreshServiceRunning()
    }

    fun openOverlayPermissionSettings() {
        context.startActivity(
            Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:${context.packageName}"),
            ).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            },
        )
    }

    fun startFloatingPet(requestAudioPermission: () -> Unit) {
        if (ContextCompat.checkSelfPermission(
                appContext,
                Manifest.permission.RECORD_AUDIO,
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            requestAudioPermission()
        }
        val intent = Intent(appContext, FloatingPetService::class.java)
        try {
            ContextCompat.startForegroundService(appContext, intent)
        } catch (_: Throwable) {
            appContext.startService(intent)
        }
        serviceRunning = queryFloatingPetRunning() || overlayGranted
        mainHandler.postDelayed({ refreshServiceRunning() }, 350L)
    }

    fun stopFloatingPet() {
        appContext.stopService(Intent(appContext, FloatingPetService::class.java))
        serviceRunning = false
        mainHandler.postDelayed({ refreshServiceRunning() }, 250L)
    }

    fun updatePetScale(scale: Float) {
        petScale = scale
        prefs.edit().putFloat(KEY_PET_SCALE, scale).apply()
    }

    // ── Voice Wake, ASR & TTS Actions (#32, #33, #34) ───────

    fun setVoiceWakeEnabled(enabled: Boolean) {
        if (enabled) {
            if (!VoiceWakeManager.nativeAvailable) return
            voiceRunning = VoiceWakeManager.start(
                context = appContext,
                onKeyword = { kw ->
                    session.appendEvent(appContext.getString(R.string.event_wake_detected, kw))
                },
                onError = { e ->
                    session.appendEvent(e)
                },
                onAsrResult = { text, mode ->
                    session.appendEvent(appContext.getString(R.string.s3_event_asr_recognized, mode.name, text))
                    if (mode == AsrMode.FORWARD_DESKTOP && session.linkClient.connected) {
                        session.linkClient.sendVoiceCommand(text, source = "asr")
                    }
                    session.ttsSpeaker.speak(text)
                },
                asrModeProvider = { asrMode },
            )
        } else {
            VoiceWakeManager.stop()
            voiceRunning = false
        }
    }

    fun updateAsrMode(mode: AsrMode) {
        asrMode = mode
        prefs.edit().putString(KEY_ASR_MODE, mode.name).apply()
    }

    fun updateTtsEnabled(enabled: Boolean) {
        ttsEnabled = enabled
        session.ttsSpeaker.enabled = enabled
        if (enabled) session.ttsSpeaker.ensureInitialized()
        prefs.edit().putBoolean(KEY_TTS_ENABLED, enabled).apply()
    }

    fun updateTtsDnd(dnd: Boolean) {
        ttsDnd = dnd
        session.ttsSpeaker.dnd = dnd
        prefs.edit().putBoolean(KEY_TTS_DND, dnd).apply()
    }

    fun refreshInstalledModels() {
        installedModels.clear()
        for (spec in ModelDownloader.CATALOG) {
            val rec = session.modelDownloader.getInstalled(spec.id)
            if (rec != null) {
                installedModels[spec.id] = rec
            }
        }
    }

    fun downloadVoiceModel(spec: ModelSpec) {
        if (downloadingModelId != null) return
        val cancel = AtomicBoolean(false)
        modelCancelFlag = cancel
        downloadingModelId = spec.id
        modelDownloadProgress = 0
        modelStatusMessage = null
        Thread({
            try {
                val rec = session.modelDownloader.download(
                    spec = spec,
                    cancelFlag = cancel,
                    onProgress = { done, total ->
                        val pct = if (total > 0L) ((done * 100L) / total).toInt().coerceIn(0, 100) else 0
                        session.runOnMain { modelDownloadProgress = pct }
                    },
                )
                session.runOnMain {
                    installedModels[spec.id] = rec
                    downloadingModelId = null
                    modelDownloadProgress = -1
                    modelStatusMessage = "${spec.displayName}: installed"
                }
            } catch (_: DownloadCancelledException) {
                session.runOnMain {
                    downloadingModelId = null
                    modelDownloadProgress = -1
                    modelStatusMessage = "Download cancelled"
                }
            } catch (t: Throwable) {
                session.runOnMain {
                    downloadingModelId = null
                    modelDownloadProgress = -1
                    modelStatusMessage = "Download failed: ${t.message ?: "error"}"
                }
            }
        }, "phantom-model-dl-${spec.id}").start()
    }

    fun cancelVoiceModelDownload() {
        modelCancelFlag?.set(true)
    }

    fun deleteVoiceModel(id: String) {
        session.modelDownloader.deleteModel(id)
        installedModels.remove(id)
    }

    // ── Synced Macros Quick Trigger (#36) ───────────────────

    fun triggerMacro(macro: SyncedMacro): Boolean {
        if (!session.linkClient.connected) {
            session.appendEvent(appContext.getString(R.string.event_command_not_connected, macro.trigger))
            return false
        }
        val sent = session.linkClient.sendVoiceCommand(macro.trigger, source = "manual")
        if (sent) {
            session.appendEvent(appContext.getString(R.string.s3_event_macro_triggered, macro.label))
        }
        return sent
    }

    // ── Link Actions ────────────────────────────────────────

    fun connectManual() {
        if (host.isBlank()) {
            session.appendEvent(appContext.getString(R.string.event_enter_host_first))
        } else {
            prefs.edit().putString(KEY_HOST, host).putString(KEY_PORT, port).apply()
            session.linkClient.connect("ws://$host:$port")
            session.connecting = true
        }
    }

    fun startMdnsScan() {
        scanning = true
        session.appendEvent(appContext.getString(R.string.event_mdns_scanning))
        mdns.start()
        mainHandler.removeCallbacks(mdnsScanTimeout)
        mainHandler.postDelayed(mdnsScanTimeout, MDNS_TIMEOUT_MS)
    }

    fun disconnect() {
        session.linkClient.close()
        session.connecting = false
    }

    fun clearEvents() {
        session.linkEvents.clear()
    }

    fun reportBattery() {
        if (session.linkClient.connected) {
            session.linkClient.sendDeviceStatus()
            session.appendEvent(appContext.getString(R.string.event_battery_sent))
        } else {
            session.appendEvent(appContext.getString(R.string.event_battery_not_connected))
        }
    }

    // ── Settings Actions ────────────────────────────────────

    fun updateAutostart(enabled: Boolean) {
        autostartEnabled = enabled
        prefs.edit().putBoolean(KEY_AUTOSTART, enabled).apply()
    }

    fun updateClipboardSync(enabled: Boolean) {
        clipboardSync = enabled
        session.linkClient.clipboardSyncEnabled = enabled
        prefs.edit().putBoolean(KEY_CLIPBOARD_SYNC, enabled).apply()
    }

    fun updateAutoConnect(enabled: Boolean) {
        autoConnect = enabled
        prefs.edit().putBoolean(KEY_AUTO_CONNECT, enabled).apply()
    }

    fun updateConnectionFeedback(enabled: Boolean) {
        connectionFeedback = enabled
        prefs.edit().putBoolean(KEY_CONNECTION_FEEDBACK, enabled).apply()
        ShadePrefs.setConnectionFeedbackEnabled(context, enabled)
    }

    fun selectUpdateChannel(channel: String) {
        updateChannel = channel
        prefs.edit().putString(KEY_UPDATE_CHANNEL, channel).apply()
    }

    // ── Update & Installer Actions ──────────────────────────

    fun checkForUpdates() {
        if (checkingUpdate) return
        checkingUpdate = true
        updateResult = null
        updateSha256Status = null
        val channel = updateChannel
        Thread {
            val info = UpdateChecker.check(channel)
            if (info != null) {
                UpdateInstaller.cacheVersionSha256Url(appContext, info.latest, info.sha256Url)
            }
            mainHandler.post {
                updateInfo = info
                when {
                    info == null -> {
                        updateResult = appContext.getString(R.string.update_check_failed)
                        updateResultTone = StatusTone.ERROR
                    }
                    info.isNewer -> {
                        updateResult = appContext.getString(R.string.update_new_version, info.latest)
                        updateResultTone = StatusTone.OK
                    }
                    else -> {
                        updateResult = appContext.getString(R.string.update_up_to_date, Version.APP_VERSION)
                        updateResultTone = StatusTone.OK
                    }
                }
                checkingUpdate = false
            }
        }.start()
    }

    fun startApkDownload() {
        val info = updateInfo ?: return
        val apkUrl = info.apkUrl ?: return
        if (!UpdateInstaller.canInstall(context)) {
            updateResult = appContext.getString(R.string.update_perm_needed)
            updateResultTone = StatusTone.PENDING
            UpdateInstaller.requestInstallPermission(context)
            return
        }
        try {
            updateSha256Status = null
            apkDownloadId = UpdateInstaller.downloadApk(context, apkUrl, info.latest)
            apkDownloading = true
            apkProgress = 0
            updateResult = appContext.getString(R.string.update_downloading, info.latest)
            updateResultTone = StatusTone.PENDING
        } catch (t: Throwable) {
            updateResult = appContext.getString(R.string.update_download_start_failed, t.message ?: "-")
            updateResultTone = StatusTone.ERROR
        }
    }

    fun cancelApkDownload() {
        UpdateInstaller.cancelDownload(context, apkDownloadId)
        apkDownloading = false
        apkProgress = -1
        updateResult = appContext.getString(R.string.update_download_cancelled)
        updateResultTone = StatusTone.IDLE
    }

    fun onDownloadComplete(downloadId: Long) {
        apkDownloading = false
        val prog = UpdateInstaller.progress(context, downloadId)
        apkProgress = if (prog.percent >= 0) prog.percent else 100
        when (prog.status) {
            UpdateInstaller.Status.FAILED -> {
                updateResult = appContext.getString(R.string.update_download_failed, prog.reason)
                updateResultTone = StatusTone.ERROR
            }
            UpdateInstaller.Status.RUNNING, UpdateInstaller.Status.PAUSED -> {
                // Completion broadcast arrived early; the poller keeps going.
            }
            else -> {
                apkVerifying = true
                updateResult = appContext.getString(R.string.update_verifying_sha256)
                updateResultTone = StatusTone.PENDING
                val versionTag = updateInfo?.latest
                session.sessionScope.launch {
                    val verifyStatus = UpdateInstaller.verifyDownloadedApkSuspend(
                        context = appContext,
                        downloadId = downloadId,
                        versionTag = versionTag,
                    )
                    session.runOnMain {
                        apkVerifying = false
                        updateSha256Status = verifyStatus
                        when (verifyStatus) {
                            UpdateInstaller.VerifyStatus.MISMATCH_DELETED -> {
                                updateResult = appContext.getString(R.string.update_sha256_mismatch)
                                updateResultTone = StatusTone.ERROR
                            }
                            else -> {
                                if (UpdateInstaller.launchInstallerForVerifiedDownload(appContext, downloadId)) {
                                    updateResult = appContext.getString(R.string.update_download_ready)
                                    updateResultTone = StatusTone.OK
                                } else {
                                    updateResult = appContext.getString(R.string.update_perm_needed)
                                    updateResultTone = StatusTone.PENDING
                                    UpdateInstaller.requestInstallPermission(appContext)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    fun onDownloadListenerError(error: Throwable) {
        updateResult = appContext.getString(R.string.update_download_listener_failed, error.message ?: "-")
        updateResultTone = StatusTone.ERROR
        apkDownloading = false
    }

    suspend fun pollDownloadProgress() {
        var unknownTries = 0
        while (apkDownloading) {
            val prog = UpdateInstaller.progress(context, apkDownloadId)
            if (prog.percent >= 0) apkProgress = prog.percent
            when (prog.status) {
                UpdateInstaller.Status.RUNNING, UpdateInstaller.Status.PAUSED -> unknownTries = 0
                UpdateInstaller.Status.SUCCESSFUL -> { /* receiver opens the installer */ }
                UpdateInstaller.Status.FAILED -> {
                    apkDownloading = false
                    updateResult = appContext.getString(R.string.update_download_failed, prog.reason)
                    updateResultTone = StatusTone.ERROR
                }
                UpdateInstaller.Status.IDLE, UpdateInstaller.Status.UNKNOWN -> {
                    unknownTries++
                    if (unknownTries > 15) {
                        apkDownloading = false
                        updateResult = appContext.getString(R.string.update_download_stalled)
                        updateResultTone = StatusTone.ERROR
                    }
                }
            }
            if (!apkDownloading) break
            delay(1000)
        }
    }

    fun openReleasesPage() {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(Version.RELEASES_URL)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            },
        )
    }

    fun openRepoPage() {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(Version.REPO_URL)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            },
        )
    }

    companion object {
        const val PREFS_NAME = "phantomshade"
        const val KEY_ONBOARDED = "onboarded"
        const val KEY_DARK_THEME = "darkTheme"
        const val KEY_HOST = "host"
        const val KEY_PORT = "port"
        const val KEY_AUTO_CONNECT = "autoConnect"
        const val KEY_UPDATE_CHANNEL = "updateChannel"
        const val KEY_AUTOSTART = "autostartEnabled"
        const val KEY_CLIPBOARD_SYNC = "clipboardSync"
        const val KEY_CONNECTION_FEEDBACK = "connectionFeedback"
        const val KEY_PET_SCALE = "petScale"
        const val KEY_ASR_MODE = "asrMode"
        const val KEY_TTS_ENABLED = "ttsEnabled"
        const val KEY_TTS_DND = "ttsDnd"

        const val DEFAULT_PORT = "47826"
        const val CHANNEL_STABLE = "stable"
        const val CHANNEL_BETA = "beta"
        private const val MDNS_TIMEOUT_MS = 8000L
    }
}
