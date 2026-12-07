package com.hwanshen.phantomshade.ui

import android.Manifest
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
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.UpdateChecker
import com.hwanshen.phantomshade.Version
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.link.MdnsDiscovery
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.update.UpdateInstaller
import com.hwanshen.phantomshade.voice.VoiceWakeManager
import kotlinx.coroutines.delay

/**
 * Shared UI state container hoisted above all three tabs.
 * Preserves all SharedPreferences keys/defaults and business logic unchanged.
 */
class AppStateHolder(
    private val context: Context,
) {
    private val prefs: SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    private val mainHandler = Handler(Looper.getMainLooper())

    // ── Onboarding ──────────────────────────────────────────
    var showOnboarding by mutableStateOf(!prefs.getBoolean(KEY_ONBOARDED, false))
        private set
    var onboardingStep by mutableIntStateOf(0)
        private set

    // ── Floating Pet ────────────────────────────────────────
    var overlayGranted by mutableStateOf(Settings.canDrawOverlays(context))
        private set
    var serviceRunning by mutableStateOf(false)
        private set
    var petScale by mutableFloatStateOf(prefs.getFloat(KEY_PET_SCALE, 1.0f))
        private set

    // ── Offline Voice Wake ──────────────────────────────────
    val voiceNativeAvailable: Boolean
        get() = VoiceWakeManager.nativeAvailable
    var voiceRunning by mutableStateOf(false)
        private set

    // ── Cross-Device Link ───────────────────────────────────
    var host by mutableStateOf(prefs.getString(KEY_HOST, "") ?: "")
    var port by mutableStateOf(prefs.getString(KEY_PORT, DEFAULT_PORT) ?: DEFAULT_PORT)
    var autoConnect by mutableStateOf(prefs.getBoolean(KEY_AUTO_CONNECT, true))
        private set
    var connected by mutableStateOf(false)
        private set
    var connecting by mutableStateOf(false)
        private set
    var scanning by mutableStateOf(false)
        private set
    val linkEvents = mutableStateListOf<String>()

    // ── Settings ────────────────────────────────────────────
    var autostartEnabled by mutableStateOf(prefs.getBoolean(KEY_AUTOSTART, false))
        private set
    var clipboardSync by mutableStateOf(prefs.getBoolean(KEY_CLIPBOARD_SYNC, false))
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

    private val linkClient: LinkClient = LinkClient(
        context = context,
        onEvent = { e -> runOnMain { linkEvents.add(0, e) } },
        onStateChange = { ok ->
            runOnMain {
                connected = ok
                if (ok) connecting = false
            }
        },
    ).apply { clipboardSyncEnabled = clipboardSync }

    private val mdnsScanTimeout = Runnable {
        if (scanning) {
            scanning = false
            linkEvents.add(0, context.getString(R.string.event_mdns_timeout))
        }
    }

    private val mdns: MdnsDiscovery = MdnsDiscovery(
        context = context,
        onResolved = { h, p, name ->
            runOnMain {
                mainHandler.removeCallbacks(mdnsScanTimeout)
                host = h
                port = p.toString()
                scanning = false
                prefs.edit().putString(KEY_HOST, h).putString(KEY_PORT, p.toString()).apply()
                linkEvents.add(0, context.getString(R.string.event_mdns_found, name, h, p))
                linkClient.connect("ws://$h:$p")
                connecting = true
            }
        },
        onError = { e ->
            runOnMain {
                mainHandler.removeCallbacks(mdnsScanTimeout)
                scanning = false
                linkEvents.add(0, context.getString(R.string.event_mdns_error, e))
            }
        },
    )

    private fun runOnMain(block: () -> Unit) {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            block()
        } else {
            mainHandler.post(block)
        }
    }

    // ── Onboarding Actions ──────────────────────────────────

    fun nextOnboardingStep() {
        if (onboardingStep < 2) {
            onboardingStep++
        } else {
            finishOnboarding()
        }
    }

    fun skipOnboarding() {
        finishOnboarding()
    }

    private fun finishOnboarding() {
        prefs.edit().putBoolean(KEY_ONBOARDED, true).apply()
        showOnboarding = false
    }

    // ── Lifecycle Hooks ─────────────────────────────────────

    fun attachCommandBus() {
        CommandBus.handler = { cmd ->
            runOnMain {
                if (linkClient.connected) {
                    linkClient.sendVoiceCommand(cmd)
                    linkEvents.add(0, context.getString(R.string.event_command_sent, cmd))
                } else {
                    linkEvents.add(0, context.getString(R.string.event_command_not_connected, cmd))
                }
            }
        }
    }

    fun autoReconnectIfNeeded() {
        if (autoConnect && host.isNotBlank()) {
            linkClient.connect("ws://$host:$port")
            connecting = true
        }
    }

    fun dispose() {
        mainHandler.removeCallbacks(mdnsScanTimeout)
        mdns.stop()
        linkClient.close()
        CommandBus.handler = null
    }

    // ── Floating Pet Actions ────────────────────────────────

    fun recheckOverlayPermission() {
        overlayGranted = Settings.canDrawOverlays(context)
    }

    fun openOverlayPermissionSettings() {
        context.startActivity(
            Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:${context.packageName}"),
            ),
        )
    }

    fun startFloatingPet(requestAudioPermission: () -> Unit) {
        if (ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.RECORD_AUDIO,
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            requestAudioPermission()
        }
        context.startService(Intent(context, FloatingPetService::class.java))
        serviceRunning = true
    }

    fun stopFloatingPet() {
        context.stopService(Intent(context, FloatingPetService::class.java))
        serviceRunning = false
    }

    fun updatePetScale(scale: Float) {
        petScale = scale
        prefs.edit().putFloat(KEY_PET_SCALE, scale).apply()
    }

    // ── Voice Wake Actions (logic preserved for future AAR) ─

    fun setVoiceWakeEnabled(enabled: Boolean) {
        if (enabled) {
            if (!VoiceWakeManager.nativeAvailable) return
            voiceRunning = VoiceWakeManager.start(
                context,
                onKeyword = { kw ->
                    runOnMain {
                        linkEvents.add(0, context.getString(R.string.event_wake_detected, kw))
                    }
                },
                onError = { e ->
                    runOnMain { linkEvents.add(0, e) }
                },
            )
        } else {
            VoiceWakeManager.stop()
            voiceRunning = false
        }
    }

    // ── Link Actions ────────────────────────────────────────

    fun connectManual() {
        if (host.isBlank()) {
            linkEvents.add(0, context.getString(R.string.event_enter_host_first))
        } else {
            prefs.edit().putString(KEY_HOST, host).putString(KEY_PORT, port).apply()
            linkClient.connect("ws://$host:$port")
            connecting = true
        }
    }

    fun startMdnsScan() {
        scanning = true
        linkEvents.add(0, context.getString(R.string.event_mdns_scanning))
        mdns.start()
        mainHandler.removeCallbacks(mdnsScanTimeout)
        mainHandler.postDelayed(mdnsScanTimeout, MDNS_TIMEOUT_MS)
    }

    fun disconnect() {
        linkClient.close()
        connecting = false
    }

    fun clearEvents() {
        linkEvents.clear()
    }

    fun reportBattery() {
        if (linkClient.connected) {
            linkClient.sendDeviceStatus()
            linkEvents.add(0, context.getString(R.string.event_battery_sent))
        } else {
            linkEvents.add(0, context.getString(R.string.event_battery_not_connected))
        }
    }

    // ── Settings Actions ────────────────────────────────────

    fun updateAutostart(enabled: Boolean) {
        autostartEnabled = enabled
        prefs.edit().putBoolean(KEY_AUTOSTART, enabled).apply()
    }

    fun updateClipboardSync(enabled: Boolean) {
        clipboardSync = enabled
        linkClient.clipboardSyncEnabled = enabled
        prefs.edit().putBoolean(KEY_CLIPBOARD_SYNC, enabled).apply()
    }

    fun updateAutoConnect(enabled: Boolean) {
        autoConnect = enabled
        prefs.edit().putBoolean(KEY_AUTO_CONNECT, enabled).apply()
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
        val channel = updateChannel
        Thread {
            val info = UpdateChecker.check(channel)
            mainHandler.post {
                updateInfo = info
                when {
                    info == null -> {
                        updateResult = context.getString(R.string.update_check_failed)
                        updateResultTone = StatusTone.ERROR
                    }
                    info.isNewer -> {
                        updateResult = context.getString(R.string.update_new_version, info.latest)
                        updateResultTone = StatusTone.OK
                    }
                    else -> {
                        updateResult = context.getString(R.string.update_up_to_date, Version.APP_VERSION)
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
            updateResult = context.getString(R.string.update_perm_needed)
            updateResultTone = StatusTone.PENDING
            UpdateInstaller.requestInstallPermission(context)
            return
        }
        try {
            apkDownloadId = UpdateInstaller.downloadApk(context, apkUrl, info.latest)
            apkDownloading = true
            apkProgress = 0
            updateResult = context.getString(R.string.update_downloading, info.latest)
            updateResultTone = StatusTone.PENDING
        } catch (t: Throwable) {
            updateResult = context.getString(R.string.update_download_start_failed, t.message ?: "-")
            updateResultTone = StatusTone.ERROR
        }
    }

    fun cancelApkDownload() {
        UpdateInstaller.cancelDownload(context, apkDownloadId)
        apkDownloading = false
        apkProgress = -1
        updateResult = context.getString(R.string.update_download_cancelled)
        updateResultTone = StatusTone.IDLE
    }

    fun onDownloadComplete(downloadId: Long) {
        apkDownloading = false
        val prog = UpdateInstaller.progress(context, downloadId)
        apkProgress = if (prog.percent >= 0) prog.percent else 100
        when (prog.status) {
            UpdateInstaller.Status.FAILED -> {
                updateResult = context.getString(R.string.update_download_failed, prog.reason)
                updateResultTone = StatusTone.ERROR
            }
            UpdateInstaller.Status.RUNNING, UpdateInstaller.Status.PAUSED -> {
                // Completion broadcast arrived early; the poller keeps going.
            }
            else -> {
                if (UpdateInstaller.installDownloadedApk(context, downloadId)) {
                    updateResult = context.getString(R.string.update_download_ready)
                    updateResultTone = StatusTone.OK
                } else {
                    updateResult = context.getString(R.string.update_perm_needed)
                    updateResultTone = StatusTone.PENDING
                    UpdateInstaller.requestInstallPermission(context)
                }
            }
        }
    }

    fun onDownloadListenerError(error: Throwable) {
        updateResult = context.getString(R.string.update_download_listener_failed, error.message ?: "-")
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
                    updateResult = context.getString(R.string.update_download_failed, prog.reason)
                    updateResultTone = StatusTone.ERROR
                }
                UpdateInstaller.Status.IDLE, UpdateInstaller.Status.UNKNOWN -> {
                    unknownTries++
                    if (unknownTries > 15) {
                        apkDownloading = false
                        updateResult = context.getString(R.string.update_download_stalled)
                        updateResultTone = StatusTone.ERROR
                    }
                }
            }
            if (!apkDownloading) break
            delay(1000)
        }
    }

    fun openReleasesPage() {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Version.RELEASES_URL)))
    }

    fun openRepoPage() {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Version.REPO_URL)))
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
        const val KEY_PET_SCALE = "petScale"

        const val DEFAULT_PORT = "47826"
        const val CHANNEL_STABLE = "stable"
        const val CHANNEL_BETA = "beta"
        private const val MDNS_TIMEOUT_MS = 8000L
    }
}
