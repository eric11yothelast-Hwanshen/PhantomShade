// PhantomShade - Voice command alias normalizer (#37, #64)
// Supports multi-to-one mapping ("幻影/換影/喚影" -> "小影"), case-insensitive,
// and Traditional/Simplified Chinese folding. Pure Kotlin for JVM unit testing.
package com.hwanshen.phantomshade.voice

import java.util.Locale

object AliasNormalizer {

    private const val TRAD_CHARS =
        "記事本體關閉開啟瀏覽網機電腦聲靜調鎖檢頁載靈喚換影話說寫畫圖檔視窗鍵盤飛訊號語音盤算鐘點時間歷錄製觸發動作"
    private const val SIMP_CHARS =
        "记事本体关闭开启浏览网机电脑声静调锁检页载灵唤换影话说写画图档视窗键盘飞讯号语音盘算钟点时间历录制触发动作"

    private val tradToSimp: Map<Char, Char> = buildMap {
        val len = minOf(TRAD_CHARS.length, SIMP_CHARS.length)
        for (i in 0 until len) {
            put(TRAD_CHARS[i], SIMP_CHARS[i])
        }
    }

    /** Fold case and Traditional -> Simplified Chinese characters. */
    fun fold(text: String): String {
        val trimmed = text.trim().lowercase(Locale.ROOT)
        if (trimmed.isEmpty()) return ""
        val sb = StringBuilder(trimmed.length)
        for (ch in trimmed) {
            sb.append(tradToSimp[ch] ?: ch)
        }
        return sb.toString()
    }

    /**
     * Normalize recognized text using the alias map.
     * Supports slash-separated multi-to-one keys (e.g. "幻影/換影/喚影" to "小影"),
     * case-insensitive matching, and Traditional/Simplified tolerance.
     */
    fun normalize(text: String, aliases: Map<String, String>): String {
        val raw = text.trim()
        if (raw.isEmpty() || aliases.isEmpty()) return raw

        val pairs = mutableListOf<Pair<String, String>>()
        for ((key, value) in aliases) {
            val target = value.trim()
            if (target.isEmpty()) continue
            for (sub in key.split('/')) {
                val folded = fold(sub)
                if (folded.isNotEmpty()) {
                    pairs.add(folded to target)
                }
            }
        }
        if (pairs.isEmpty()) return raw

        // 1) Exact full-string match first
        val foldedRaw = fold(raw)
        for ((srcFolded, target) in pairs) {
            if (foldedRaw == srcFolded) return target
        }

        // 2) Substring replacement (longest key first)
        pairs.sortByDescending { it.first.length }
        var current = raw
        for ((srcFolded, target) in pairs) {
            val curFolded = fold(current)
            if (!curFolded.contains(srcFolded)) continue
            val sb = StringBuilder()
            var pos = 0
            val slen = srcFolded.length
            while (pos < current.length) {
                val idx = curFolded.indexOf(srcFolded, pos)
                if (idx < 0) {
                    sb.append(current.substring(pos))
                    break
                }
                sb.append(current.substring(pos, idx))
                sb.append(target)
                pos = idx + slen
            }
            current = sb.toString()
        }
        return current
    }
}
