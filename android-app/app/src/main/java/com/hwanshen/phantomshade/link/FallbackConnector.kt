package com.hwanshen.phantomshade.link

data class HostCandidate(
    val host: String,
    val port: Int,
    val name: String = "",
    val lastSuccessMs: Long = 0L,
    val fingerprint: String = "",
    val token: String = "",
)

data class FallbackAttemptResult(
    val succeeded: HostCandidate?,
    val tried: List<HostCandidate>,
    val allFailed: Boolean,
)

/**
 * #08 Pure, testable historical-host fallback logic when mDNS discovery fails or times out.
 *
 * Orders candidates with the most recently successful host first (deduped by host:port)
 * and probes each candidate sequentially with a 2-second timeout.
 */
object FallbackConnector {

    const val DEFAULT_PROBE_TIMEOUT_MS = 2000L

    fun orderCandidates(
        pairedHosts: List<HostCandidate>,
        savedHost: String?,
        savedPort: Int,
    ): List<HostCandidate> {
        val seen = LinkedHashSet<String>()
        val combined = ArrayList<HostCandidate>()

        val sortedPaired = pairedHosts
            .filter { it.host.isNotBlank() && it.port in 1..65535 }
            .sortedByDescending { it.lastSuccessMs }

        for (c in sortedPaired) {
            val key = "${c.host.trim()}:${c.port}"
            if (seen.add(key)) {
                combined.add(c.copy(host = c.host.trim()))
            }
        }

        val sh = savedHost?.trim().orEmpty()
        if (sh.isNotBlank() && savedPort in 1..65535) {
            val key = "$sh:$savedPort"
            if (seen.add(key)) {
                combined.add(HostCandidate(host = sh, port = savedPort, name = "Saved host", lastSuccessMs = 0L))
            }
        }
        return combined
    }

    /**
     * Sequentially probe candidates with an injectable [probe] function (receives candidate and timeoutMs).
     */
    fun probeSequentially(
        candidates: List<HostCandidate>,
        timeoutMs: Long = DEFAULT_PROBE_TIMEOUT_MS,
        probe: (candidate: HostCandidate, timeoutMs: Long) -> Boolean,
    ): FallbackAttemptResult {
        val tried = ArrayList<HostCandidate>()
        for (c in candidates) {
            tried.add(c)
            val ok = runCatching { probe(c, timeoutMs) }.getOrDefault(false)
            if (ok) {
                return FallbackAttemptResult(succeeded = c, tried = tried, allFailed = false)
            }
        }
        return FallbackAttemptResult(succeeded = null, tried = tried, allFailed = true)
    }
}
