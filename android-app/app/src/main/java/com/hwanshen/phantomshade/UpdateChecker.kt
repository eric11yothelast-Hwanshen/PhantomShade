// PhantomShade - GitHub Release update check (same policy as PhantomCheck)
//
// stable (default): GET /releases/latest -> only official (non-prerelease) releases
// beta: GET /releases?per_page=20 -> includes prereleases, picks the highest semver
//
// Principles:
// - No token (anonymous 60 req/hour is enough); 403/429 and offline all return null silently
// - Blocking: callers must run it on a background thread (e.g. Thread { } or coroutine IO)
// - notes: the release body, shown scrollable on the About card
//   (same as the PhantomCheck ReleaseNotesPreviewBox)
package com.hwanshen.phantomshade

import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

object UpdateChecker {

    data class UpdateInfo(
        val latest: String,
        val url: String,
        val isNewer: Boolean,
        val notes: String,
        /** v0.4.0: the release APK asset URL for the in-app installer (null when absent). */
        val apkUrl: String?,
        /** v0.5.0: the matching .apk.sha256 sidecar URL (null when not published). */
        val sha256Url: String?,
    )

    /**
     * v0.5.0 (second review round): the last successful check. UpdateInstaller
     * reads sha256Url from here so MainActivity does not have to thread it
     * through every call. Cleared never; it is only a cache of public data.
     */
    @Volatile
    var lastInfo: UpdateInfo? = null
        private set

    /**
     * #87 Download domain allowlist (mirrors desktop self_update._ALLOWED_DOWNLOAD_HOSTS).
     * Only HTTPS URLs on GitHub's official download hosts are accepted.
     */
    private val ALLOWED_DOWNLOAD_HOSTS = setOf(
        "github.com",
        "githubusercontent.com",
        "githubassets.com",
        "github-releases.com",
    )

    fun isAllowedDownloadUrl(url: String?): Boolean {
        if (url.isNullOrBlank()) return false
        return try {
            val parsed = java.net.URI(url.trim())
            if (!"https".equals(parsed.scheme, ignoreCase = true)) return false
            val host = parsed.host?.lowercase()?.trimEnd('.') ?: return false
            ALLOWED_DOWNLOAD_HOSTS.any { allowed ->
                host == allowed || host.endsWith(".$allowed")
            }
        } catch (_: Throwable) {
            false
        }
    }

    /**
     * Pick the release APK asset URL.
     *
     * v0.5.0: CI publishes both app-debug.apk and app-release.apk. The old
     * implementation kept the *first* APK it saw, so the in-app updater
     * installed the debug build. Now a non-debug APK always wins, and a name
     * containing "phantomshade" is preferred over anything else.
     */
    private fun pickApkUrl(release: JSONObject): String? {
        val assets = release.optJSONArray("assets") ?: return null
        var best: String? = null
        var bestScore = -1
        for (i in 0 until assets.length()) {
            val a = assets.optJSONObject(i) ?: continue
            val name = a.optString("name", "").lowercase()
            val url = a.optString("browser_download_url", "")
            if (url.isEmpty() || !name.endsWith(".apk")) continue
            if (!isAllowedDownloadUrl(url)) continue
            var score = 0
            if (name.contains("phantomshade")) score += 2
            if (name.contains("release")) score += 4
            if (name.contains("debug")) score -= 8  // debuggable build: never auto-install it
            if (score > bestScore) {
                bestScore = score
                best = url
            }
        }
        return best
    }

    /**
     * v0.5.0: the .sha256 sidecar published next to the chosen APK
     * (CI uploads "<apk name>.sha256" for every asset). Null when absent;
     * the installer then skips verification with a visible warning.
     */
    private fun pickSha256Url(release: JSONObject, apkUrl: String?): String? {
        if (apkUrl == null) return null
        val wanted = apkUrl.substringAfterLast('/')
        val assets = release.optJSONArray("assets") ?: return null
        for (i in 0 until assets.length()) {
            val a = assets.optJSONObject(i) ?: continue
            val name = a.optString("name", "")
            if (name == "$wanted.sha256") {
                val url = a.optString("browser_download_url", "").ifEmpty { null }
                return if (isAllowedDownloadUrl(url)) url else null
            }
        }
        return null
    }

    private val client = OkHttpClient.Builder()
        .callTimeout(10, TimeUnit.SECONDS)
        .connectTimeout(10, TimeUnit.SECONDS)
        .build()

    private const val API_BASE = "https://api.github.com/repos/${Version.REPO_OWNER}/${Version.REPO_NAME}"

    /** 'v0.1.2' -> 0*1000000 + 1*1000 + 2; non-numeric suffixes ignored. */
    fun semverKey(tag: String): Long {
        val parts = tag.trim().trimStart('v', 'V').split(".")
        var key = 0L
        for (i in 0 until 3) {
            val digits = parts.getOrNull(i)?.takeWhile { it.isDigit() } ?: ""
            key = key * 1000 + (digits.toLongOrNull() ?: 0L)
        }
        return key
    }

    /** Any failure (offline / rate limit / parse error) returns null; the caller shows "check failed". */
    fun check(channel: String = "stable"): UpdateInfo? {
        return try {
            val best: JSONObject = if (channel == "beta") {
                val body = fetch("$API_BASE/releases?per_page=20") ?: return null
                val arr = JSONArray(body)
                var result: JSONObject? = null
                for (i in 0 until arr.length()) {
                    val rel = arr.optJSONObject(i) ?: continue
                    if (rel.optBoolean("draft")) continue
                    if (result == null ||
                        semverKey(rel.optString("tag_name")) > semverKey(result.optString("tag_name"))
                    ) result = rel
                }
                result ?: return null
            } else {
                val body = fetch("$API_BASE/releases/latest") ?: return null
                JSONObject(body)
            }
            val latest = best.optString("tag_name", "")
            if (latest.isEmpty()) return null
            val apkUrl = pickApkUrl(best)
            val info = UpdateInfo(
                latest = latest,
                url = best.optString("html_url", Version.RELEASES_URL),
                isNewer = semverKey(latest) > semverKey(Version.APP_VERSION),
                notes = best.optString("body", "").take(4000),
                apkUrl = apkUrl,
                sha256Url = pickSha256Url(best, apkUrl),
            )
            lastInfo = info
            return info
        } catch (t: Throwable) {
            null
        }
    }

    private fun fetch(url: String): String? {
        val request = Request.Builder()
            .url(url)
            .header("User-Agent", "PhantomShade/${Version.APP_VERSION} (update-check)")
            .header("Accept", "application/vnd.github+json")
            .build()
        client.newCall(request).execute().use { resp ->
            if (!resp.isSuccessful) return null
            return resp.body?.string()
        }
    }
}

