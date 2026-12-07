package com.hwanshen.phantomshade.link

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class SentCommandAudit(
    val ts: Long,
    val type: String,
    val summary: String,
    val result: String, // "sent" | "ok" | "failed" | "permission_denied"
)

data class GrantedPermissions(
    val allowUrlOpen: Boolean = true,
    val allowClipboardSync: Boolean = true,
    val allowVoiceCommand: Boolean = true,
    val allowApproval: Boolean = true,
)

/**
 * Local security store on Android (SharedPreferences `phantomshade_link_security`):
 * - Stable per-install deviceId (#75)
 * - Paired desktop hosts (IP, port, hostname, SHA-256 TLS fingerprint, per-device token, lastSuccessMs) (#03, #04, #08)
 * - Recent 20 sent remote commands & ack results (#10)
 */
object LinkSecurityStore {

    private const val PREFS_NAME = "phantomshade_link_security"
    private const val KEY_DEVICE_ID = "device_id"
    private const val KEY_PAIRED_HOSTS = "paired_hosts_json"
    private const val KEY_SENT_AUDIT = "sent_commands_audit_json"
    private const val MAX_SENT_AUDIT = 20

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    @Synchronized
    fun getOrCreateDeviceId(ctx: Context): String {
        val p = prefs(ctx)
        val existing = p.getString(KEY_DEVICE_ID, null)?.trim().orEmpty()
        if (existing.isNotEmpty()) return existing
        val created = UUID.randomUUID().toString()
        p.edit().putString(KEY_DEVICE_ID, created).apply()
        return created
    }

    @Synchronized
    fun getPairedHosts(ctx: Context): List<HostCandidate> {
        val raw = prefs(ctx).getString(KEY_PAIRED_HOSTS, null) ?: return emptyList()
        return runCatching {
            val arr = JSONArray(raw)
            val list = ArrayList<HostCandidate>(arr.length())
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                val host = o.optString("host", "").trim()
                val port = o.optInt("port", LinkProtocolConstants.DEFAULT_PORT)
                if (host.isNotEmpty() && port in 1..65535) {
                    list.add(
                        HostCandidate(
                            host = host,
                            port = port,
                            name = o.optString("name", ""),
                            lastSuccessMs = o.optLong("lastSuccessMs", 0L),
                            fingerprint = o.optString("fp", "").lowercase(),
                            token = o.optString("token", ""),
                        )
                    )
                }
            }
            list.sortedByDescending { it.lastSuccessMs }
        }.getOrDefault(emptyList())
    }

    @Synchronized
    fun findHost(ctx: Context, host: String): HostCandidate? {
        val norm = host.trim()
        return getPairedHosts(ctx).firstOrNull { it.host.equals(norm, ignoreCase = true) }
    }

    @Synchronized
    fun savePairing(ctx: Context, payload: QrPairingPayload) {
        val current = getPairedHosts(ctx).toMutableList()
        val idx = current.indexOfFirst { it.host.equals(payload.ip, ignoreCase = true) && it.port == payload.port }
        val entry = HostCandidate(
            host = payload.ip,
            port = payload.port,
            name = payload.name,
            lastSuccessMs = System.currentTimeMillis(),
            fingerprint = payload.fp.lowercase(),
            token = payload.token,
        )
        if (idx >= 0) current[idx] = entry else current.add(0, entry)
        persistHosts(ctx, current.take(12))
    }

    @Synchronized
    fun markHostSuccess(ctx: Context, host: String, port: Int) {
        val current = getPairedHosts(ctx).toMutableList()
        val idx = current.indexOfFirst { it.host.equals(host.trim(), ignoreCase = true) && it.port == port }
        val now = System.currentTimeMillis()
        if (idx >= 0) {
            current[idx] = current[idx].copy(lastSuccessMs = now)
        } else if (host.isNotBlank()) {
            current.add(0, HostCandidate(host = host.trim(), port = port, lastSuccessMs = now))
        }
        persistHosts(ctx, current.take(12))
    }

    private fun persistHosts(ctx: Context, list: List<HostCandidate>) {
        val arr = JSONArray()
        for (c in list) {
            arr.put(
                JSONObject()
                    .put("host", c.host)
                    .put("port", c.port)
                    .put("name", c.name)
                    .put("lastSuccessMs", c.lastSuccessMs)
                    .put("fp", c.fingerprint)
                    .put("token", c.token)
            )
        }
        prefs(ctx).edit().putString(KEY_PAIRED_HOSTS, arr.toString()).apply()
    }

    @Synchronized
    fun getSentAudit(ctx: Context): List<SentCommandAudit> {
        val raw = prefs(ctx).getString(KEY_SENT_AUDIT, null) ?: return emptyList()
        return runCatching {
            val arr = JSONArray(raw)
            val list = ArrayList<SentCommandAudit>(arr.length())
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                list.add(
                    SentCommandAudit(
                        ts = o.optLong("ts", 0L),
                        type = o.optString("type", ""),
                        summary = o.optString("summary", ""),
                        result = o.optString("result", "sent"),
                    )
                )
            }
            list
        }.getOrDefault(emptyList())
    }

    @Synchronized
    fun recordSentCommand(ctx: Context, type: String, summary: String, result: String) {
        val list = getSentAudit(ctx).toMutableList()
        list.add(
            0,
            SentCommandAudit(
                ts = System.currentTimeMillis(),
                type = type,
                summary = summary.take(80),
                result = result,
            )
        )
        val trimmed = list.take(MAX_SENT_AUDIT)
        val arr = JSONArray()
        for (item in trimmed) {
            arr.put(
                JSONObject()
                    .put("ts", item.ts)
                    .put("type", item.type)
                    .put("summary", item.summary)
                    .put("result", item.result)
            )
        }
        prefs(ctx).edit().putString(KEY_SENT_AUDIT, arr.toString()).apply()
    }

    @Synchronized
    fun updateLatestSentResult(ctx: Context, result: String) {
        val list = getSentAudit(ctx).toMutableList()
        if (list.isEmpty()) return
        list[0] = list[0].copy(result = result)
        val arr = JSONArray()
        for (item in list) {
            arr.put(
                JSONObject()
                    .put("ts", item.ts)
                    .put("type", item.type)
                    .put("summary", item.summary)
                    .put("result", item.result)
            )
        }
        prefs(ctx).edit().putString(KEY_SENT_AUDIT, arr.toString()).apply()
    }
}
