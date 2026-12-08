package com.hwanshen.phantomshade.ai

import com.hwanshen.phantomshade.security.ByokConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import okhttp3.Call
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.URI
import java.util.concurrent.TimeUnit
import kotlin.coroutines.coroutineContext
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

data class AiChatMessage(
    val role: String, // "system" | "user" | "assistant"
    val content: String,
    val timestampMs: Long = System.currentTimeMillis(),
)

/**
 * Pure-JVM OpenAI-compatible wire formatter and SSE parser for #69 Phone AI.
 */
object ByokAiProtocol {

    fun normalizeChatCompletionsUrl(rawBaseUrl: String): String? {
        val trimmed = rawBaseUrl.trim().trimEnd('/')
        if (trimmed.isBlank()) return null
        val uri = runCatching { URI(trimmed) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase().orEmpty()
        if (scheme != "https" && scheme != "http") return null
        if (uri.host.isNullOrBlank()) return null

        val lower = trimmed.lowercase()
        return when {
            lower.endsWith("/chat/completions") -> trimmed
            uri.path.isNullOrBlank() || uri.path == "/" -> "$trimmed/v1/chat/completions"
            else -> "$trimmed/chat/completions"
        }
    }

    fun buildRequestJson(
        model: String,
        messages: List<AiChatMessage>,
        stream: Boolean,
        systemPrompt: String? = DEFAULT_SYSTEM_PROMPT,
    ): String {
        val arr = JSONArray()
        if (!systemPrompt.isNullOrBlank()) {
            arr.put(JSONObject().apply {
                put("role", "system")
                put("content", systemPrompt)
            })
        }
        messages.forEach { msg ->
            if (msg.content.isNotBlank()) {
                arr.put(JSONObject().apply {
                    put("role", msg.role)
                    put("content", msg.content)
                })
            }
        }
        return JSONObject().apply {
            put("model", model.trim())
            put("messages", arr)
            put("stream", stream)
        }.toString()
    }

    fun parseNonStreamingReply(responseBody: String): Result<String> {
        return runCatching {
            val root = JSONObject(responseBody)
            if (root.has("error")) {
                val err = root.optJSONObject("error")?.optString("message")
                    ?: root.optString("error")
                throw IllegalStateException(err.ifBlank { "AI API returned error" })
            }
            val choices = root.optJSONArray("choices")
                ?: throw IllegalStateException("Missing choices in AI response")
            if (choices.length() == 0) {
                throw IllegalStateException("Empty choices in AI response")
            }
            val first = choices.getJSONObject(0)
            val msg = first.optJSONObject("message")
            val contentAny = msg?.opt("content") ?: first.optString("text", "")
            val text = extractTextContent(contentAny)
            text.ifBlank { throw IllegalStateException("Empty response text") }
        }
    }

    /**
     * Parses a single SSE `data:` line.
     * Returns `Pair(deltaText, isDone)`.
     */
    fun parseSseLine(line: String): Pair<String, Boolean> {
        val trimmed = line.trim()
        if (!trimmed.startsWith("data:")) return "" to false
        val payload = trimmed.removePrefix("data:").trim()
        if (payload == "[DONE]") return "" to true
        if (payload.isEmpty()) return "" to false

        return runCatching {
            val obj = JSONObject(payload)
            if (obj.has("error")) {
                val errMsg = obj.optJSONObject("error")?.optString("message") ?: obj.optString("error")
                throw IllegalStateException(errMsg.ifBlank { "Stream error" })
            }
            val choices = obj.optJSONArray("choices") ?: return "" to false
            if (choices.length() == 0) return "" to false
            val first = choices.getJSONObject(0)
            val delta = first.optJSONObject("delta")
            val deltaContent = delta?.opt("content")
            val text = if (deltaContent != null && deltaContent != JSONObject.NULL) {
                extractTextContent(deltaContent)
            } else {
                val msg = first.optJSONObject("message")
                extractTextContent(msg?.opt("content"))
            }
            text to false
        }.getOrElse { ex ->
            if (ex is IllegalStateException) throw ex
            "" to false
        }
    }

    private fun extractTextContent(raw: Any?): String {
        if (raw == null || raw == JSONObject.NULL) return ""
        if (raw is String) return raw
        if (raw is JSONArray) {
            val sb = StringBuilder()
            for (i in 0 until raw.length()) {
                val item = raw.opt(i)
                when (item) {
                    is String -> sb.append(item)
                    is JSONObject -> {
                        val txt = item.optString("text", "")
                        if (txt.isNotEmpty()) sb.append(txt)
                    }
                }
            }
            return sb.toString()
        }
        return raw.toString()
    }

    const val DEFAULT_SYSTEM_PROMPT =
        "You are PhantomShade mobile assistant. Answer concisely and clearly. When markdown helps, keep formatting clean."
}

/**
 * #69 OpenAI-compatible BYOK client for standalone Phone AI when PC is offline.
 */
object ByokAiClient {

    private val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(25, TimeUnit.SECONDS)
            .readTimeout(90, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()
    }

    private val JSON_MEDIA = "application/json; charset=utf-8".toMediaType()

    suspend fun chat(
        config: ByokConfig,
        messages: List<AiChatMessage>,
        onDelta: ((String) -> Unit)? = null,
    ): Result<String> = withContext(Dispatchers.IO) {
        runCatching {
            require(config.isConfigured) { "BYOK AI credentials are not configured" }
            val endpoint = ByokAiProtocol.normalizeChatCompletionsUrl(config.baseUrl)
                ?: throw IllegalArgumentException("Invalid API Base URL")

            val useStream = config.streamEnabled && onDelta != null
            val payload = ByokAiProtocol.buildRequestJson(
                model = config.model,
                messages = messages,
                stream = useStream,
            )
            val request = Request.Builder()
                .url(endpoint)
                .addHeader("Authorization", "Bearer ${config.apiKey.trim()}")
                .addHeader("Content-Type", "application/json")
                .post(payload.toRequestBody(JSON_MEDIA))
                .build()

            val call = client.newCall(request)
            executeCancellable(call) { response ->
                if (!response.isSuccessful) {
                    val errBody = response.body?.string().orEmpty().take(320)
                    val parsedMsg = runCatching {
                        JSONObject(errBody).optJSONObject("error")?.optString("message")
                    }.getOrNull()
                    throw IllegalStateException(
                        parsedMsg?.takeIf { it.isNotBlank() }
                            ?: "HTTP ${response.code}: ${errBody.ifBlank { response.message }}"
                    )
                }

                val body = response.body ?: throw IllegalStateException("Empty HTTP response body")
                val contentType = response.header("Content-Type").orEmpty().lowercase()
                if (useStream && contentType.contains("text/event-stream")) {
                    val acc = StringBuilder()
                    BufferedReader(InputStreamReader(body.byteStream(), Charsets.UTF_8)).use { reader ->
                        while (true) {
                            coroutineContext.ensureActive()
                            val line = reader.readLine() ?: break
                            val (delta, done) = ByokAiProtocol.parseSseLine(line)
                            if (delta.isNotEmpty()) {
                                acc.append(delta)
                                onDelta?.invoke(delta)
                            }
                            if (done) break
                        }
                    }
                    acc.toString().ifBlank { throw IllegalStateException("Empty streamed response") }
                } else {
                    val raw = body.string()
                    val text = ByokAiProtocol.parseNonStreamingReply(raw).getOrThrow()
                    onDelta?.invoke(text)
                    text
                }
            }
        }
    }

    private suspend fun <T> executeCancellable(
        call: Call,
        block: suspend (okhttp3.Response) -> T,
    ): T {
        val response = suspendCancellableCoroutine { cont ->
            cont.invokeOnCancellation { runCatching { call.cancel() } }
            try {
                val resp = call.execute()
                if (cont.isActive) cont.resume(resp) else resp.close()
            } catch (t: Throwable) {
                if (cont.isActive) cont.resumeWithException(t)
            }
        }
        return response.use { block(it) }
    }
}
