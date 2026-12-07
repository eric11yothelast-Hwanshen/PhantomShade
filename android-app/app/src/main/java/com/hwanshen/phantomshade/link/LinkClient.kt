// 幻影 PhantomShade — WebSocket 跨端客戶端
// 依 shared-protocol/PROTOCOL.md v1 信封格式收發訊息。
//
// v0.1.1 改進（參考幻控 PhantomControl 的重連策略）：
// - 指數退避自動重連：斷線後 1s → 2s → 4s … 上限 30s，連上後歸零
// - onStateChange 回呼：UI 可即時顯示「連線中 / 已連線 / 已斷線」
// - close() 為「主動斷線」：停止重連，不會再自動連回
package com.hwanshen.phantomshade.link

import android.os.Handler
import android.os.Looper
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class LinkClient(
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
    private var retryCount = 0

    /** 目前是否已連上（CONNECTED；連線中回 false）。 */
    val connected: Boolean
        get() = state == State.CONNECTED

    val currentState: State
        get() = state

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
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            onEvent("收到：$text")
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            clearSocket()
            onEvent("連線失敗：${t.message}")
            scheduleReconnect() // wantConnected 檢查在內
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            clearSocket()
            onEvent("已斷線（$code）")
            scheduleReconnect()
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

    /** 指數退避：1s、2s、4s、8s、16s、30s（上限）。 */
    private fun scheduleReconnect() {
        if (!wantConnected) return
        val delay = (1000L shl retryCount.coerceAtMost(5)).coerceAtMost(30_000L)
        retryCount++
        onEvent("將於 ${delay / 1000}s 後重試連線…")
        mainHandler.postDelayed({ doConnect() }, delay)
    }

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
}
