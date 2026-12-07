// 幻影 PhantomShade — WebSocket 跨端客戶端
// 依 shared-protocol/PROTOCOL.md v1 信封格式收發訊息。
package com.hwanshen.phantomshade.link

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class LinkClient(private val onEvent: (String) -> Unit) {

    private val client = OkHttpClient.Builder()
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    private var webSocket: WebSocket? = null

    val connected: Boolean
        get() = synchronized(this) { webSocket != null }

    fun connect(url: String): Boolean = synchronized(this) {
        if (webSocket != null) return true
        return try {
            val request = Request.Builder().url(url).build()
            webSocket = client.newWebSocket(request, object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    sendHello()
                    onEvent("已連線：$url")
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    onEvent("收到：$text")
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                    onEvent("連線失敗：${t.message}")
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    onEvent("已斷線（$code）")
                }
            })
            true
        } catch (t: Throwable) {
            onEvent("位址無效：${t.message}")
            false
        }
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

    fun close() = synchronized(this) {
        webSocket?.close(1000, "bye")
        webSocket = null
    }
}
