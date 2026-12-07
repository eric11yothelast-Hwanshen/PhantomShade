// PhantomShade - WebSocket cross-device client
// Sends and receives messages in the shared-protocol/PROTOCOL.md v1 envelope format.
//
// v0.7.0 Security Shell (Shell 1):
// - #03 WSS TLS + SHA-256 TOFU fingerprint pinning via custom OkHttp SSLSocketFactory/TrustManager
// - #11 Live RTT measurement via link.rtt (every 5s), reconnect countdown, and explicit disconnect reason
// - #13 Receives granted permissions in hello.ack and exposes them to LinkScreen
// - #74 Handles command.ack (updates event log + recent 20 sent commands audit)
// - #75 sendHello includes stable deviceId + per-device token
// - #83 Fixes ringAndVibrate: proper AudioAttributes + strong member ref + stop previous ringtone
// - #84 url.open validates startsWith("http://") || startsWith("https://")
// - #91 Distinguishes URL format errors (no reconnect backoff) from transient network failures
package com.hwanshen.phantomshade.link

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLHandshakeException
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

class FingerprintMismatchException(
    val expected: String,
    val actual: String,
) : SSLHandshakeException("TLS certificate fingerprint mismatch: expected=${expected.take(12)}…, actual=${actual.take(12)}…")

data class LinkLiveSnapshot(
    val rttMs: Long = -1L,
    val reconnectInSec: Int = 0,
    val disconnectReason: DisconnectReason = DisconnectReason.NONE,
    val tlsPinned: Boolean = false,
    val permissions: GrantedPermissions = GrantedPermissions(),
    val recentSent: List<SentCommandAudit> = emptyList(),
)

data class SyncedMacro(
    val id: String,
    val label: String,
    val trigger: String,
)

/**
 * Pure-JVM parser for the shared-protocol `macros.sync` payload (#36, #64).
 * Contract: {"macros": [{"id": "...", "label": "...", "trigger": "..."}]}
 * Safely skips malformed entries or invalid types without throwing.
 */
object MacroSyncParser {
    fun parseData(data: JSONObject?): List<SyncedMacro> {
        if (data == null) return emptyList()
        val arr = data.optJSONArray("macros") ?: return emptyList()
        val out = mutableListOf<SyncedMacro>()
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i) ?: continue
            val rawId = item.opt("id")
            val rawTrigger = item.opt("trigger")
            val rawLabel = item.opt("label")
            if (rawId !is String || rawTrigger !is String) continue
            val id = rawId.trim()
            val trigger = rawTrigger.trim()
            if (id.isEmpty() || trigger.isEmpty()) continue
            val label = if (rawLabel is String && rawLabel.isNotBlank()) rawLabel.trim() else trigger
            out.add(SyncedMacro(id = id, label = label, trigger = trigger))
        }
        return out
    }

    fun parseJson(jsonText: String): List<SyncedMacro> {
        val obj = try {
            JSONObject(jsonText)
        } catch (_: Throwable) {
            return emptyList()
        }
        // Accept either full envelope {"type":"macros.sync","data":{"macros":[...]}} or bare data {"macros":[...]}
        val data = obj.optJSONObject("data") ?: obj
        return parseData(data)
    }
}

class LinkClient(
    private val context: Context,
    private val onEvent: (String) -> Unit = {},
    private val onStateChange: (Boolean) -> Unit = {},
    private val onMacrosSync: (List<SyncedMacro>) -> Unit = {},
) {

    enum class State { DISCONNECTED, CONNECTING, CONNECTED }

    private val plainClient = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .connectTimeout(5, TimeUnit.SECONDS)
        .build()

    private val mainHandler = Handler(Looper.getMainLooper())

    @Volatile private var webSocket: WebSocket? = null
    @Volatile private var state = State.DISCONNECTED
    @Volatile private var wantConnected = false
    @Volatile private var targetUrl: String? = null
    @Volatile private var targetHost: String = ""
    @Volatile private var targetPort: Int = LinkProtocolConstants.DEFAULT_PORT
    @Volatile private var activeToken: String = ""
    @Volatile private var activeFingerprint: String = ""
    @Volatile var clipboardSyncEnabled = false // same as PhantomCheck: default off
    @Volatile private var activeRingtone: Ringtone? = null
    private var retryCount = 0
    private var rttSeq = 0
    private var reconnectRemainingSec = 0

    val connected: Boolean
        get() = state == State.CONNECTED

    val currentState: State
        get() = state

    init {
        ensureNotificationChannel()
        updateSnapshot { it.copy(recentSent = LinkSecurityStore.getSentAudit(context)) }
    }

    fun connect(url: String): Boolean {
        val validation = ReconnectPolicy.validateWebSocketUrl(url)
        if (validation is UrlValidationResult.Invalid) {
            // #91: URL format error -> do NOT enter exponential backoff
            wantConnected = false
            mainHandler.removeCallbacks(reconnectTickRunnable)
            setState(State.DISCONNECTED)
            updateSnapshot {
                it.copy(
                    disconnectReason = DisconnectReason.INVALID_URL,
                    reconnectInSec = 0,
                    rttMs = -1L,
                )
            }
            onEvent("Invalid address: ${validation.reason}")
            return false
        }

        val valid = validation as UrlValidationResult.Valid
        val paired = LinkSecurityStore.findHost(context, valid.host)
        val fp = paired?.fingerprint.orEmpty()
        val tok = paired?.token.orEmpty()

        // #03: Upgrade to wss:// whenever a pinned fingerprint exists; ws:// only in compatible mode
        val effectiveScheme = if (fp.length == 64) "wss" else valid.scheme
        targetHost = valid.host
        targetPort = valid.port
        activeFingerprint = fp
        activeToken = tok
        targetUrl = "$effectiveScheme://${valid.host}:${valid.port}"
        wantConnected = true
        retryCount = 0
        updateSnapshot {
            it.copy(
                disconnectReason = DisconnectReason.NONE,
                reconnectInSec = 0,
                tlsPinned = fp.length == 64,
            )
        }
        return doConnect()
    }

    private fun buildClientForCurrentTarget(): OkHttpClient {
        val fp = activeFingerprint
        if (fp.length != 64) return plainClient
        return buildPinnedTlsClient(fp)
    }

    private fun doConnect(): Boolean = synchronized(this) {
        val url = targetUrl ?: return false
        if (webSocket != null) return true
        return try {
            setState(State.CONNECTING)
            val request = Request.Builder().url(url).build()
            val httpClient = buildClientForCurrentTarget()
            webSocket = httpClient.newWebSocket(request, listener)
            true
        } catch (t: Throwable) {
            webSocket = null
            setState(State.DISCONNECTED)
            val reason = ReconnectPolicy.classifyFailure(t)
            updateSnapshot { it.copy(disconnectReason = reason, rttMs = -1L) }
            onEvent("Invalid address: ${t.message}")
            if (ReconnectPolicy.shouldReconnect(reason)) {
                scheduleReconnect()
            }
            false
        }
    }

    private val listener = object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            retryCount = 0
            mainHandler.removeCallbacks(reconnectTickRunnable)
            setState(State.CONNECTED)
            updateSnapshot {
                it.copy(
                    disconnectReason = DisconnectReason.NONE,
                    reconnectInSec = 0,
                )
            }
            sendHello()
            onEvent("Connected: $targetUrl")
            sendDeviceStatus()
            startPeriodicStatus()
            startRttProbe()
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            handleIncoming(text)
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            clearSocket()
            val reason = ReconnectPolicy.classifyFailure(t)
            updateSnapshot { it.copy(disconnectReason = reason, rttMs = -1L) }
            when (reason) {
                DisconnectReason.FINGERPRINT_MISMATCH -> {
                    wantConnected = false
                    onEvent("TLS fingerprint mismatch: ${t.message}")
                }
                else -> {
                    onEvent("Connection failed (${reason.wireKey}): ${t.message}")
                    if (ReconnectPolicy.shouldReconnect(reason)) {
                        scheduleReconnect()
                    }
                }
            }
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            clearSocket()
            val discReason = ReconnectPolicy.classifyCloseCode(code)
            updateSnapshot { it.copy(disconnectReason = discReason, rttMs = -1L) }
            onEvent("Disconnected ($code: ${discReason.wireKey})")
            if (ReconnectPolicy.shouldReconnect(discReason)) {
                scheduleReconnect()
            } else {
                wantConnected = false
            }
        }
    }

    // ── receiving features (cross-device pack) ───────────────
    private fun handleIncoming(text: String) {
        val msg = try {
            JSONObject(text)
        } catch (t: Throwable) {
            onEvent("Received: $text")
            return
        }
        when (msg.optString("type")) {
            "hello.ack" -> {
                val data = msg.optJSONObject("data")
                val ok = data?.optBoolean("ok", true) ?: true
                if (!ok) {
                    val err = data?.optString("error", "unauthorized") ?: "unauthorized"
                    wantConnected = false
                    updateSnapshot { it.copy(disconnectReason = DisconnectReason.AUTH_REJECTED) }
                    onEvent("Auth rejected: $err")
                    return
                }
                if (targetHost.isNotBlank()) {
                    LinkSecurityStore.markHostSuccess(context, targetHost, targetPort)
                }
                val permsObj = data?.optJSONObject("permissions")
                if (permsObj != null) {
                    val granted = GrantedPermissions(
                        allowUrlOpen = permsObj.optBoolean("allowUrlOpen", true),
                        allowClipboardSync = permsObj.optBoolean("allowClipboardSync", true),
                        allowVoiceCommand = permsObj.optBoolean("allowVoiceCommand", true),
                        allowApproval = permsObj.optBoolean("allowApproval", true),
                    )
                    updateSnapshot { it.copy(permissions = granted) }
                }
                onEvent("Handshake complete (desktop replied)")
            }
            "pong" -> Unit
            "link.rtt" -> {
                val data = msg.optJSONObject("data") ?: return
                val payload = ProtocolParser.parseLinkRtt(data)
                if (payload.clientTs > 0L) {
                    val rtt = (System.currentTimeMillis() - payload.clientTs).coerceAtLeast(0L)
                    updateSnapshot { it.copy(rttMs = rtt) }
                }
            }
            "command.ack" -> {
                val data = msg.optJSONObject("data") ?: return
                val ack = ProtocolParser.parseCommandAck(data)
                val statusStr = if (ack.ok) "ok" else "failed"
                LinkSecurityStore.updateLatestSentResult(context, statusStr)
                updateSnapshot { it.copy(recentSent = LinkSecurityStore.getSentAudit(context)) }
                val detail = if (ack.error.isNotEmpty()) " (${ack.error})" else ""
                onEvent("Command ack: $statusStr$detail")
            }
            "error" -> {
                val data = msg.optJSONObject("data") ?: return
                val code = data.optString("code", "error")
                val message = data.optString("message", "")
                if (code == "permission_denied") {
                    LinkSecurityStore.updateLatestSentResult(context, "permission_denied")
                    updateSnapshot { it.copy(recentSent = LinkSecurityStore.getSentAudit(context)) }
                }
                onEvent("Server error [$code]: $message")
            }
            "state.sync" -> {
                val data = msg.optJSONObject("data") ?: return
                val state = data.optString("state", "")
                val message = data.optString("message", "")
                com.hwanshen.phantomshade.overlay.PetSyncBus.updateDesktopState(state, message)
                onEvent("Desktop state: $state${if (message.isNotEmpty()) " · $message" else ""}")
            }
            "bubble.notify" -> {
                val data = msg.optJSONObject("data") ?: return
                val bubbleText = data.optString("text", "")
                if (bubbleText.isNotEmpty()) {
                    onEvent("Pet bubble: $bubbleText")
                    showToast(bubbleText)
                }
            }
            "findmyphone.ring" -> {
                onEvent("📞 The desktop is looking for this phone!")
                ringAndVibrate()
            }
            "note.push" -> {
                val data = msg.optJSONObject("data") ?: return
                val note = data.optString("text", "")
                if (note.isNotEmpty()) {
                    onEvent("📝 Quick note: $note")
                    showToast("📝 $note")
                    notify("Quick note", note, 1002)
                }
            }
            "clipboard.sync" -> {
                if (!clipboardSyncEnabled) {
                    onEvent("Clipboard sync received but disabled (Settings -> Clipboard sync)")
                    return
                }
                val data = msg.optJSONObject("data") ?: return
                val clipText = data.optString("text", "")
                if (clipText.isNotEmpty()) {
                    setClipboard(clipText)
                    onEvent("📋 Desktop clipboard received (${clipText.length} chars)")
                    showToast("📋 Desktop clipboard received")
                }
            }
            "url.open" -> {
                val data = msg.optJSONObject("data") ?: return
                val url = data.optString("url", "").trim()
                // #84: Strict http:// or https:// scheme check (consistent with desktop)
                if (url.startsWith("http://") || url.startsWith("https://")) {
                    onEvent("🌐 Opening URL: $url")
                    openUrl(url)
                }
            }
            "device.status.request" -> sendDeviceStatus()
            "pet.state" -> {
                val data = msg.optJSONObject("data") ?: return
                val st = data.optString("state", "")
                val message = data.optString("message", "")
                com.hwanshen.phantomshade.overlay.PetSyncBus.updateDesktopState(st, message)
                onEvent("Pet state: $st")
            }
            "macros.sync" -> {
                val macros = MacroSyncParser.parseData(msg.optJSONObject("data"))
                onMacrosSync(macros)
                onEvent("Synced ${macros.size} macros from desktop")
            }
            else -> onEvent("Received: ${msg.optString("type")}")
        }
    }

    private fun ringAndVibrate() {
        mainHandler.post {
            try {
                showToast("📞 Your PC is looking for this phone!")
                // #83: Stop any previous active ringtone and keep strong member reference
                runCatching { activeRingtone?.stop() }
                val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
                val ringtone: Ringtone? = RingtoneManager.getRingtone(context, uri)
                if (ringtone != null && Build.VERSION.SDK_INT >= 28) {
                    ringtone.audioAttributes = AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build()
                }
                activeRingtone = ringtone
                ringtone?.play()
                mainHandler.postDelayed({
                    if (activeRingtone === ringtone) {
                        runCatching { ringtone?.stop() }
                        activeRingtone = null
                    }
                }, 30_000L)
            } catch (t: Throwable) {
                // silent mode or no ringtone: at least vibrate
            }
            try {
                val vibrator = if (Build.VERSION.SDK_INT >= 31) {
                    (context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager).defaultVibrator
                } else {
                    @Suppress("DEPRECATION")
                    context.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
                }
                val pattern = longArrayOf(0, 600, 400, 600, 400, 600)
                if (Build.VERSION.SDK_INT >= 26) {
                    vibrator.vibrate(VibrationEffect.createWaveform(pattern, -1))
                } else {
                    @Suppress("DEPRECATION")
                    vibrator.vibrate(pattern, -1)
                }
            } catch (t: Throwable) {
            }
            notify("Find my phone", "The desktop is looking for this phone 🔔", 1001)
        }
    }

    private fun openUrl(url: String) {
        mainHandler.post {
            try {
                context.startActivity(
                    Intent(Intent.ACTION_VIEW, android.net.Uri.parse(url)).apply {
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                )
            } catch (t: Throwable) {
                showToast("Cannot open URL: $url")
            }
        }
    }

    private fun setClipboard(text: String) {
        mainHandler.post {
            try {
                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("PhantomShade", text))
            } catch (t: Throwable) {
            }
        }
    }

    private fun ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as android.app.NotificationManager
            nm.createNotificationChannel(
                android.app.NotificationChannel(
                    CHANNEL_ID, "PhantomShade cross-device notifications", android.app.NotificationManager.IMPORTANCE_DEFAULT
                )
            )
        }
    }

    private fun notify(title: String, text: String, id: Int) {
        try {
            val n = NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(NotificationCompat.BigTextStyle().bigText(text))
                .setAutoCancel(true)
                .build()
            NotificationManagerCompat.from(context).notify(id, n)
        } catch (t: Throwable) {
        }
    }

    private fun showToast(text: String) {
        mainHandler.post {
            try {
                Toast.makeText(context, text, Toast.LENGTH_LONG).show()
            } catch (t: Throwable) {
            }
        }
    }

    // ── sending features ─────────────────────────────────────
    fun send(text: String): Boolean = synchronized(this) {
        webSocket?.send(text) ?: false
    }

    /** voice.command: forwards a voice/manual command to the Windows desktop for execution. */
    fun sendVoiceCommand(text: String, source: String = "manual"): Boolean {
        val msg = JSONObject().apply {
            put("v", 1)
            put("type", "voice.command")
            put("ts", System.currentTimeMillis())
            put("src", "android-app")
            put("dst", "desktop-win")
            put("data", JSONObject().put("text", text).put("source", source))
        }
        val sent = send(msg.toString())
        LinkSecurityStore.recordSentCommand(
            context,
            type = "voice.command",
            summary = text,
            result = if (sent) "sent" else "failed",
        )
        updateSnapshot { it.copy(recentSent = LinkSecurityStore.getSentAudit(context)) }
        return sent
    }

    /** device.status: reports battery level and charging state (same as PhantomCheck DEVICE_STATUS). */
    fun sendDeviceStatus(): Boolean {
        val battery: Int
        val charging: Boolean
        try {
            val intent = context.registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
            val level = intent?.getIntExtra("level", -1) ?: -1
            val scale = intent?.getIntExtra("scale", 100) ?: 100
            val plugged = intent?.getIntExtra("plugged", 0) ?: 0
            battery = if (level >= 0 && scale > 0) level * 100 / scale else -1
            charging = plugged != 0
        } catch (t: Throwable) {
            return false
        }
        val msg = JSONObject().apply {
            put("v", 1)
            put("type", "device.status")
            put("ts", System.currentTimeMillis())
            put("src", "android-app")
            put("dst", "desktop-win")
            put("data", JSONObject()
                .put("device", android.os.Build.MODEL)
                .put("battery", battery)
                .put("charging", charging))
        }
        return send(msg.toString())
    }

    private fun sendHello() {
        // #75: Include stable deviceId + per-device token
        val deviceId = LinkSecurityStore.getOrCreateDeviceId(context)
        val msg = JSONObject().apply {
            put("v", 1)
            put("type", "hello")
            put("ts", System.currentTimeMillis())
            put("src", "android-app")
            put("data", JSONObject()
                .put("deviceId", deviceId)
                .put("device", android.os.Build.MODEL)
                .put("platform", "android")
                .put("token", activeToken))
        }
        send(msg.toString())
    }

    private fun sendRttPing() {
        rttSeq++
        val msg = JSONObject().apply {
            put("v", 1)
            put("type", "link.rtt")
            put("ts", System.currentTimeMillis())
            put("src", "android-app")
            put("dst", "desktop-win")
            put("data", JSONObject()
                .put("seq", rttSeq)
                .put("clientTs", System.currentTimeMillis()))
        }
        send(msg.toString())
    }

    // ── lifecycle ────────────────────────────────────────────
    private fun startPeriodicStatus() {
        mainHandler.removeCallbacks(periodicStatusRunnable)
        mainHandler.postDelayed(periodicStatusRunnable, STATUS_INTERVAL_MS)
    }

    private val periodicStatusRunnable = object : Runnable {
        override fun run() {
            if (state == State.CONNECTED) {
                sendDeviceStatus()
                mainHandler.postDelayed(this, STATUS_INTERVAL_MS)
            }
        }
    }

    private fun startRttProbe() {
        mainHandler.removeCallbacks(rttProbeRunnable)
        mainHandler.postDelayed(rttProbeRunnable, RTT_INTERVAL_MS)
    }

    private val rttProbeRunnable = object : Runnable {
        override fun run() {
            if (state == State.CONNECTED) {
                sendRttPing()
                mainHandler.postDelayed(this, RTT_INTERVAL_MS)
            }
        }
    }

    private fun clearSocket() {
        mainHandler.removeCallbacks(rttProbeRunnable)
        mainHandler.removeCallbacks(periodicStatusRunnable)
        synchronized(this) { webSocket = null }
        setState(State.DISCONNECTED)
    }

    private fun setState(s: State) {
        val changed = state != s
        state = s
        if (changed) onStateChange(s == State.CONNECTED)
    }

    private val reconnectTickRunnable = object : Runnable {
        override fun run() {
            if (!wantConnected || state == State.CONNECTED) {
                updateSnapshot { it.copy(reconnectInSec = 0) }
                return
            }
            if (reconnectRemainingSec > 1) {
                reconnectRemainingSec--
                updateSnapshot { it.copy(reconnectInSec = reconnectRemainingSec) }
                mainHandler.postDelayed(this, 1000L)
            } else {
                reconnectRemainingSec = 0
                updateSnapshot { it.copy(reconnectInSec = 0) }
                doConnect()
            }
        }
    }

    /** Exponential backoff: 1s, 2s, 4s, 8s, 16s, capped at 30s. */
    private fun scheduleReconnect() {
        if (!wantConnected) return
        val delay = ReconnectPolicy.nextBackoffMs(retryCount)
        retryCount++
        val sec = (delay / 1000L).toInt().coerceAtLeast(1)
        reconnectRemainingSec = sec
        updateSnapshot { it.copy(reconnectInSec = sec) }
        onEvent("Retrying connection in ${sec}s...")
        mainHandler.removeCallbacks(reconnectTickRunnable)
        mainHandler.postDelayed(reconnectTickRunnable, 1000L)
    }

    /** Explicit disconnect: stops auto-reconnect. */
    fun close() {
        wantConnected = false
        mainHandler.removeCallbacksAndMessages(null)
        runCatching { activeRingtone?.stop() }
        activeRingtone = null
        synchronized(this) {
            webSocket?.close(1000, "bye")
            webSocket = null
        }
        setState(State.DISCONNECTED)
        updateSnapshot { it.copy(reconnectInSec = 0, rttMs = -1L) }
    }

    companion object {
        private const val CHANNEL_ID = "phantomshade_link"
        private const val STATUS_INTERVAL_MS = 5 * 60 * 1000L
        private const val RTT_INTERVAL_MS = 5_000L

        private val _liveState = MutableStateFlow(LinkLiveSnapshot())
        val liveState: StateFlow<LinkLiveSnapshot> = _liveState.asStateFlow()

        private fun updateSnapshot(transform: (LinkLiveSnapshot) -> LinkLiveSnapshot) {
            _liveState.value = transform(_liveState.value)
        }

        fun sha256Hex(bytes: ByteArray): String {
            val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
            return digest.joinToString("") { "%02x".format(it) }
        }

        /**
         * #03 Build an OkHttpClient pinned to the desktop's self-signed X.509 SHA-256 fingerprint.
         */
        fun buildPinnedTlsClient(expectedFingerprintHex: String): OkHttpClient {
            val expected = expectedFingerprintHex.trim().lowercase()
            val trustManager = object : X509TrustManager {
                override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {}
                override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                    val cert = chain?.firstOrNull()
                        ?: throw FingerprintMismatchException(expected, "none")
                    val actual = sha256Hex(cert.encoded)
                    if (actual != expected) {
                        throw FingerprintMismatchException(expected, actual)
                    }
                }
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            }
            val sslCtx = SSLContext.getInstance("TLS")
            sslCtx.init(null, arrayOf<TrustManager>(trustManager), SecureRandom())
            return OkHttpClient.Builder()
                .sslSocketFactory(sslCtx.socketFactory, trustManager)
                .hostnameVerifier(HostnameVerifier { _, _ -> true })
                .pingInterval(20, TimeUnit.SECONDS)
                .connectTimeout(5, TimeUnit.SECONDS)
                .build()
        }
    }
}
