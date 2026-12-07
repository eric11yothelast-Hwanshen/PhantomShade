// 幻影 PhantomShade — GitHub Release 更新檢查（沿用幻訊 PhantomCheck 更新制度）
//
// stable（預設）：GET /releases/latest → 只看非 prerelease 的正式版
// beta：GET /releases?per_page=20 → 含 prerelease，取 semver 最高者
//
// 原則：
// - 無 token（匿名 60 次/小時足夠）；403/429 與離線一律靜默回 null
// - 阻塞式：呼叫端須在背景執行緒呼叫（如 Thread { } 或 coroutine IO）
// - notes：Release 更新內容（body），供關於卡片捲動顯示（幻訊 ReleaseNotesPreviewBox 同款）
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
    )

    private val client = OkHttpClient.Builder()
        .callTimeout(10, TimeUnit.SECONDS)
        .connectTimeout(10, TimeUnit.SECONDS)
        .build()

    private const val API_BASE = "https://api.github.com/repos/${Version.REPO_OWNER}/${Version.REPO_NAME}"

    /** 'v0.1.2' → 0*1000000 + 1*1000 + 2；非數字後綴忽略。 */
    fun semverKey(tag: String): Long {
        val parts = tag.trim().trimStart('v', 'V').split(".")
        var key = 0L
        for (i in 0 until 3) {
            val digits = parts.getOrNull(i)?.takeWhile { it.isDigit() } ?: ""
            key = key * 1000 + (digits.toLongOrNull() ?: 0L)
        }
        return key
    }

    /** 失敗（離線 / 限流 / 解析錯誤）一律回 null，由呼叫端顯示「檢查失敗」。 */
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
            UpdateInfo(
                latest = latest,
                url = best.optString("html_url", Version.RELEASES_URL),
                isNewer = semverKey(latest) > semverKey(Version.APP_VERSION),
                notes = best.optString("body", "").take(4000),
            )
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
