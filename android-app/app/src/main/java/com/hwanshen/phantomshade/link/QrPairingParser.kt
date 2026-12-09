package com.hwanshen.phantomshade.link

import org.json.JSONObject

data class QrPairingPayload(
    val v: Int,
    val name: String,
    val ip: String,
    val port: Int,
    val fp: String,
    val token: String,
    /** #22 optional epoch-ms deadline; 0 means "no expiry declared". */
    val expiresAtMs: Long = 0L,
)

sealed interface QrParseResult {
    data class Valid(val payload: QrPairingPayload) : QrParseResult
    data class VersionMismatch(val foundVersion: Int, val expectedVersion: Int) : QrParseResult

    /** #22: a well-formed code that the desktop marked as no longer usable. */
    data class Expired(val payload: QrPairingPayload) : QrParseResult
    data class Invalid(val reason: String) : QrParseResult
}

/**
 * #06 Defensive QR pairing payload parser (inspired by PhantomCheck's QrPairingParser.kt).
 * Untrusted input: missing fields, wrong types, invalid IP/port/fingerprint/token never crash.
 *
 * Expected v1 JSON contract (#05):
 *   {"v":1,"name":"<hostname>","ip":"<IPv4>","port":47826,"fp":"<64hex>","token":"<hex>"}
 */
object QrPairingParser {

    const val EXPECTED_VERSION = 1

    private val ipv4Regex = Regex(
        "^((25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)\\.){3}(25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)$"
    )
    private val fp64HexRegex = Regex("^[0-9a-fA-F]{64}$")
    private val tokenHexRegex = Regex("^[0-9a-fA-F]{16,128}$")

    fun parse(raw: String?, nowMs: Long = System.currentTimeMillis()): QrParseResult {
        val text = raw?.trim().orEmpty()
        if (text.isBlank() || text.length > 2048 || !text.startsWith("{")) {
            return QrParseResult.Invalid("not_json")
        }

        val obj = runCatching { JSONObject(text) }.getOrNull()
            ?: return QrParseResult.Invalid("malformed_json")

        val vRaw = obj.opt("v")
        val v = when (vRaw) {
            is Int -> vRaw
            is Number -> if (vRaw.toDouble() % 1.0 == 0.0) vRaw.toInt() else null
            else -> null
        } ?: return QrParseResult.Invalid("missing_v")

        if (v != EXPECTED_VERSION) {
            return QrParseResult.VersionMismatch(v, EXPECTED_VERSION)
        }

        val nameVal = obj.opt("name")
        val name = (nameVal as? String)?.trim().orEmpty().take(64)
        if (name.isBlank()) return QrParseResult.Invalid("missing_name")

        val ipVal = obj.opt("ip")
        val ip = (ipVal as? String)?.trim().orEmpty()
        if (!ipv4Regex.matches(ip)) return QrParseResult.Invalid("invalid_ip")

        val portRaw = obj.opt("port")
        val port = when (portRaw) {
            is Int -> portRaw
            is Number -> if (portRaw.toDouble() % 1.0 == 0.0) portRaw.toInt() else null
            else -> null
        } ?: return QrParseResult.Invalid("missing_port")
        if (port !in 1024..65535) return QrParseResult.Invalid("invalid_port")

        val fpVal = obj.opt("fp")
        val fp = (fpVal as? String)?.trim()?.lowercase().orEmpty()
        if (!fp64HexRegex.matches(fp)) return QrParseResult.Invalid("invalid_fingerprint")

        val tokenVal = obj.opt("token")
        val token = (tokenVal as? String)?.trim()?.lowercase().orEmpty()
        if (!tokenHexRegex.matches(token)) return QrParseResult.Invalid("invalid_token")

        // #22: optional expiry (epoch ms). Absent / non-numeric values keep the QR valid forever.
        val expRaw = obj.opt("exp")
        val exp = when (expRaw) {
            is Long -> expRaw
            is Int -> expRaw.toLong()
            is Number -> expRaw.toLong()
            else -> 0L
        }.coerceAtLeast(0L)

        val payload = QrPairingPayload(
            v = v,
            name = name,
            ip = ip,
            port = port,
            fp = fp,
            token = token,
            expiresAtMs = exp,
        )
        if (exp > 0L && nowMs > exp) {
            return QrParseResult.Expired(payload)
        }
        return QrParseResult.Valid(payload)
    }
}
