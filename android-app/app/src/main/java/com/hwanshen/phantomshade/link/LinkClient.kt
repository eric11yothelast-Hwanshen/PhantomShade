// PhantomShade - WebSocket cross-device client
// Sends and receives messages in the shared-protocol/PROTOCOL.md v1 envelope format.
//
// v0.2.0 (PhantomCheck v5.0.0 cross-device pack + v0.1.1 reconnect strategy):
// - Exponential-backoff auto-reconnect: 1s -> 2s -> 4s ... capped at 30s, reset on connect
// - onStateChange callback: the UI shows "Connected / Connecting / Disconnected" live
// - Receiving features: findmyphone.ring (ring + vibrate), note.push (notification),
//   clipboard.sync (clipboard, must be enabled), url.open (browser),
//   device.status.request (report battery)
// - Reports device status automatically on connect (device.status)
package com.hwanshen.phantomshade.link

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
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
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.TimeUnit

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

    private val client = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    private val mainHandler = Handler(Looper.getMainLooper())

    @Volatile private var webSocket: WebSocket? = null
    @Volatile private var state = State.DISCONNECTED
    @Volatile private var wantConnected = false
    @Volatile private var targetUrl: String? = null
    @Volatile var clipboardSyncEnabled = false // same as PhantomCheck: default off
    private var retryCount = 0

    val connected: Boolean
        get() = state == State.CONNECTED

    val currentState: State
        get() = state

    init {
        ensureNotificationChannel()
    }

    fun connect(url: String): Boolean {
        targetUrl = url
        wantConnected = true
        retryCount = 0
        return doConnect()
    }

    private fun doConnect(): Boolean = synchronized(this) {
        val url = targetUrl ?: return false
        if (webSocket != null) return true
        return try {
            setState(State.CONNECTING)
            val request = Request.Builder().url(url).build()
            webSocket = client.newWebSocket(request, listener)
            true
        } catch (t: Throwable) {
            webSocket = null
            setState(State.DISCONNECTED)
            onEvent("Invalid address: ${t.message}")
            scheduleReconnect()
            false
        }
    }

    private val listener = object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            retryCount = 0
            setState(State.CONNECTED)
            sendHello()
            onEvent("Connected: $targetUrl")
            sendDeviceStatus() // report battery right after connecting (same as PhantomCheck DEVICE_STATUS)
            startPeriodicStatus() // v0.4.0: keep the desktop's battery bubble fresh
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            handleIncoming(text)
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            clearSocket()
            onEvent("Connection failed: ${t.message}")
            scheduleReconnect()
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            clearSocket()
            onEvent("Disconnected ($code)")
            scheduleReconnect()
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
            "hello.ack" -> onEvent("Handshake complete (desktop replied)")
            "pong" -> Unit
            "state.sync" -> {
                val data = msg.optJSONObject("data") ?: return
                val state = data.optString("state", "")
                val message = data.optString("message", "")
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
                val url = data.optString("url", "")
                if (url.startsWith("http")) {
                    onEvent("🌐 Opening URL: $url")
                    openUrl(url)
                }
            }
            "device.status.request" -> sendDeviceStatus()
            "pet.state" -> {
                val data = msg.optJSONObject("data") ?: return
                onEvent("Pet state: ${data.optString("state", "")}")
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
                val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
                val ringtone: Ringtone? = RingtoneManager.getRingtone(context, uri)
                ringtone?.audioAttributes
                ringtone?.play()
                // stop after 30 seconds (avoid ringing forever)
                mainHandler.postDelayed({ ringtone?.stop() }, 30_000L)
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
            // Android 13+ without notification permission: skip (the Toast already showed)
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
        return send(msg.toString())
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
        val msg = JSONObject().apply {
            put("v", 1)
            put("type", "hello")
            put("ts", System.currentTimeMillis())
            put("src", "android-app")
            put("data", JSONObject().put("device", android.os.Build.MODEL).put("platform", "android"))
        }
        send(msg.toString())
    }

    // ── lifecycle ────────────────────────────────────────────
    /** v0.4.0: report device.status every 5 minutes while connected. */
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

    private fun clearSocket() {
        synchronized(this) { webSocket = null }
        setState(State.DISCONNECTED)
    }

    private fun setState(s: State) {
        val changed = state != s
        state = s
        if (changed) onStateChange(s == State.CONNECTED)
    }

    /** Exponential backoff: 1s, 2s, 4s, 8s, 16s, capped at 30s. */
    private fun scheduleReconnect() {
        if (!wantConnected) return
        val delay = (1000L shl retryCount.coerceAtMost(5)).coerceAtMost(30_000L)
        retryCount++
        onEvent("Retrying connection in ${delay / 1000}s...")
        mainHandler.postDelayed({ doConnect() }, delay)
    }

    /** Explicit disconnect: stops auto-reconnect. */
    fun close() {
        wantConnected = false
        mainHandler.removeCallbacksAndMessages(null)
        synchronized(this) {
            webSocket?.close(1000, "bye")
            webSocket = null
        }
        setState(State.DISCONNECTED)
    }

    companion object {
        private const val CHANNEL_ID = "phantomshade_link"
        private const val STATUS_INTERVAL_MS = 5 * 60 * 1000L
    }
}
