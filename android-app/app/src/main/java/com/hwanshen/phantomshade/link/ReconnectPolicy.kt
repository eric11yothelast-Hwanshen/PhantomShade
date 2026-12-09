package com.hwanshen.phantomshade.link

import java.net.URI

enum class DisconnectReason(val wireKey: String) {
    NONE("none"),
    NETWORK_ERROR("network error"),
    AUTH_REJECTED("auth rejected"),
    FINGERPRINT_MISMATCH("fingerprint mismatch"),
    SERVER_CLOSED("server closed"),
    INVALID_URL("invalid address"),

    // #22: finer-grained reasons surfaced on the Link page
    SERVER_UNREACHABLE("server unreachable"),
    TLS_ERROR("tls failure"),
}

sealed interface UrlValidationResult {
    data class Valid(val scheme: String, val host: String, val port: Int, val normalizedUrl: String) : UrlValidationResult
    data class Invalid(val reason: String) : UrlValidationResult
}

/**
 * Pure, testable reconnection & URL validation policy (#11, #64, #91).
 */
object ReconnectPolicy {

    const val BASE_DELAY_MS = 1000L
    const val MAX_DELAY_MS = 30_000L
    const val CLOSE_CODE_UNAUTHORIZED = 4001
    const val CLOSE_CODE_REVOKED = 4003

    /**
     * Exponential backoff sequence:
     * retryIndex 0 -> 1000ms (1s)
     * retryIndex 1 -> 2000ms (2s)
     * retryIndex 2 -> 4000ms (4s)
     * retryIndex 3 -> 8000ms (8s)
     * retryIndex 4 -> 16000ms (16s)
     * retryIndex 5+ -> 30000ms (30s cap)
     */
    fun nextBackoffMs(retryIndex: Int): Long {
        val safeIdx = retryIndex.coerceAtLeast(0).coerceAtMost(5)
        return (BASE_DELAY_MS shl safeIdx).coerceAtMost(MAX_DELAY_MS)
    }

    /**
     * #91 Distinguish format errors (must NOT enter backoff reconnect) from transient network errors.
     */
    fun shouldReconnect(reason: DisconnectReason): Boolean = when (reason) {
        DisconnectReason.INVALID_URL,
        DisconnectReason.AUTH_REJECTED,
        DisconnectReason.FINGERPRINT_MISMATCH -> false
        DisconnectReason.NETWORK_ERROR,
        DisconnectReason.SERVER_CLOSED,
        DisconnectReason.SERVER_UNREACHABLE,
        DisconnectReason.TLS_ERROR,
        DisconnectReason.NONE -> true
    }

    /**
     * Validate a WebSocket URL (`ws://host:port` or `wss://host:port`).
     */
    fun validateWebSocketUrl(rawUrl: String?): UrlValidationResult {
        val trimmed = rawUrl?.trim().orEmpty()
        if (trimmed.isEmpty()) return UrlValidationResult.Invalid("Empty address")
        val uri = runCatching { URI(trimmed) }.getOrNull()
            ?: return UrlValidationResult.Invalid("Malformed URL")
        val scheme = uri.scheme?.lowercase().orEmpty()
        if (scheme != "ws" && scheme != "wss") {
            return UrlValidationResult.Invalid("Unsupported scheme: $scheme")
        }
        val host = uri.host?.trim().orEmpty()
        if (host.isEmpty() || host.any { it.isWhitespace() }) {
            return UrlValidationResult.Invalid("Invalid host")
        }
        val port = uri.port
        if (port !in 1..65535) {
            return UrlValidationResult.Invalid("Invalid port: $port")
        }
        return UrlValidationResult.Valid(
            scheme = scheme,
            host = host,
            port = port,
            normalizedUrl = "$scheme://$host:$port",
        )
    }

    fun classifyCloseCode(code: Int): DisconnectReason = when (code) {
        CLOSE_CODE_UNAUTHORIZED, CLOSE_CODE_REVOKED -> DisconnectReason.AUTH_REJECTED
        else -> DisconnectReason.SERVER_CLOSED
    }

    fun classifyFailure(t: Throwable?): DisconnectReason {
        var cur = t
        var depth = 0
        while (cur != null && depth < 10) {
            val name = cur.javaClass.simpleName
            val msg = cur.message.orEmpty().lowercase()
            if (name == "FingerprintMismatchException" || msg.contains("fingerprint mismatch")) {
                return DisconnectReason.FINGERPRINT_MISMATCH
            }
            // #22: tell "server never answered" apart from generic network / TLS failures
            if (cur is java.net.SocketTimeoutException || msg.contains("timeout") || msg.contains("timed out")) {
                return DisconnectReason.SERVER_UNREACHABLE
            }
            if (cur is java.net.ConnectException || cur is java.net.NoRouteToHostException) {
                return DisconnectReason.SERVER_UNREACHABLE
            }
            if (cur is javax.net.ssl.SSLException) {
                return DisconnectReason.TLS_ERROR
            }
            cur = cur.cause
            depth++
        }
        return DisconnectReason.NETWORK_ERROR
    }

    /** RTT color tier for UI visualization (#11): <50 green, <150 yellow, else red. */
    fun rttTier(rttMs: Long): String = when {
        rttMs < 0L -> "unknown"
        rttMs < 50L -> "green"
        rttMs < 150L -> "yellow"
        else -> "red"
    }
}
