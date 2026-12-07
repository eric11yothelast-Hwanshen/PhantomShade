// 幻影 PhantomShade — WebSocket 跨端客戶端
// 依 shared-protocol/PROTOCOL.md v1 信封格式收發訊息。
//
// v0.2.0（幻訊 v5.0.0 跨端功能包 + v0.1.1 重連策略）：
// - 指數退避自動重連：1s → 2s → 4s … 上限 30s，連上後歸零
// - onStateChange 回呼：UI 即時顯示「已連線 / 連線中 / 已斷線」
// - 收端功能：findmyphone.ring（響鈴震動）、note.push（通知）、
//   clipboard.sync（剪貼簿，需開啟）、url.open（瀏覽器）、
//   device.status.request（回報電量）
// - 連線成功自動回報裝置狀態（device.status）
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

class LinkClient(
    private val context: Context,
    private val onEvent: (String) -> Unit = {},
    private val onStateChange: (Boolean) -> Unit = {},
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
    @Volatile var clipboardSyncEnabled = false // 幻訊同款：預設關閉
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
            onEvent("位址無效：${t.message}")
            scheduleReconnect()
            false
        }
    }

    private val listener = object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            retryCount = 0
            setState(State.CONNECTED)
            sendHello()
            onEvent("已連線：$targetUrl")
            sendDeviceStatus() // 連上即回報電量（幻訊 DEVICE_STATUS 同款）
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            handleIncoming(text)
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            clearSocket()
            onEvent("連線失敗：${t.message}")
            scheduleReconnect()
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            clearSocket()
            onEvent("已斷線（$code）")
            scheduleReconnect()
        }
    }

    // ── 收端功能（跨端功能包）──────────────────────────────
    private fun handleIncoming(text: String) {
        val msg = try {
            JSONObject(text)
        } catch (t: Throwable) {
            onEvent("收到：$text")
            return
        }
        when (msg.optString("type")) {
            "hello.ack" -> onEvent("握手成功（桌面端已回應）")
            "pong" -> Unit
            "state.sync" -> {
                val data = msg.optJSONObject("data") ?: return
                val state = data.optString("state", "")
                val message = data.optString("message", "")
                onEvent("桌面狀態：$state${if (message.isNotEmpty()) " · $message" else ""}")
            }
            "bubble.notify" -> {
                val data = msg.optJSONObject("data") ?: return
                val bubbleText = data.optString("text", "")
                if (bubbleText.isNotEmpty()) {
                    onEvent("桌寵氣泡：$bubbleText")
                    showToast(bubbleText)
                }
            }
            "findmyphone.ring" -> {
                onEvent("📞 桌面端正在找手機！")
                ringAndVibrate()
            }
            "note.push" -> {
                val data = msg.optJSONObject("data") ?: return
                val note = data.optString("text", "")
                if (note.isNotEmpty()) {
                    onEvent("📝 快速筆記：$note")
                    showToast("📝 $note")
                    notify("快速筆記", note, 1002)
                }
            }
            "clipboard.sync" -> {
                if (!clipboardSyncEnabled) {
                    onEvent("收到剪貼簿同步但未開啟（設定 → 剪貼簿同步）")
                    return
                }
                val data = msg.optJSONObject("data") ?: return
                val clipText = data.optString("text", "")
                if (clipText.isNotEmpty()) {
                    setClipboard(clipText)
                    onEvent("📋 已接收桌面剪貼簿（${clipText.length} 字）")
                    showToast("📋 已接收電腦剪貼簿內容")
                }
            }
            "url.open" -> {
                val data = msg.optJSONObject("data") ?: return
                val url = data.optString("url", "")
                if (url.startsWith("http")) {
                    onEvent("🌐 開啟網址：$url")
                    openUrl(url)
                }
            }
            "device.status.request" -> sendDeviceStatus()
            "pet.state" -> {
                val data = msg.optJSONObject("data") ?: return
                onEvent("寵物狀態：${data.optString("state", "")}")
            }
            else -> onEvent("收到：${msg.optString("type")}")
        }
    }

    private fun ringAndVibrate() {
        mainHandler.post {
            try {
                showToast("📞 電腦在找這支手機！")
                val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
                val ringtone: Ringtone? = RingtoneManager.getRingtone(context, uri)
                ringtone?.audioAttributes
                ringtone?.play()
                // 30 秒後停止（避免無限響）
                mainHandler.postDelayed({ ringtone?.stop() }, 30_000L)
            } catch (t: Throwable) {
                // 靜音模式或無鈴聲：至少震動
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
            notify("尋找手機", "桌面端正在尋找這支手機 🔔", 1001)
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
                showToast("無法開啟網址：$url")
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
                    CHANNEL_ID, "幻影跨端通知", android.app.NotificationManager.IMPORTANCE_DEFAULT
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
            // Android 13+ 未授權通知：略過（Toast 已顯示）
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

    // ── 送端功能 ─────────────────────────────────────────
    fun send(text: String): Boolean = synchronized(this) {
        webSocket?.send(text) ?: false
    }

    /** voice.command：把語音/手動指令轉發到 Windows 桌面端執行。 */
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

    /** device.status：回報電量與充電狀態（幻訊 DEVICE_STATUS 同款）。 */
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

    // ── 生命週期 ─────────────────────────────────────────
    private fun clearSocket() {
        synchronized(this) { webSocket = null }
        setState(State.DISCONNECTED)
    }

    private fun setState(s: State) {
        val changed = state != s
        state = s
        if (changed) onStateChange(s == State.CONNECTED)
    }

    /** 指數退避：1s、2s、4s、8s、16s、30s（上限）。 */
    private fun scheduleReconnect() {
        if (!wantConnected) return
        val delay = (1000L shl retryCount.coerceAtMost(5)).coerceAtMost(30_000L)
        retryCount++
        onEvent("將於 ${delay / 1000}s 後重試連線…")
        mainHandler.postDelayed({ doConnect() }, delay)
    }

    /** 主動斷線：停止自動重連。 */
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
    }
}
