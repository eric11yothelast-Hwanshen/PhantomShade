package com.hwanshen.phantomshade.ui.theme

import android.graphics.Bitmap
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import kotlin.math.max
import kotlin.math.min

/**
 * #62 16x16 quantized wallpaper dominant color & WCAG AA/AAA scrim calculator
 * (ported from PhantomCheck's WallpaperPaletteExtractor).
 */
data class WallpaperScrimInfo(
    val scrimTint: Color,
    val recommendedAlpha: Float,
    val avgLuminance: Double,
)

object WallpaperPaletteExtractor {
    private const val SAMPLE_SIZE = 16
    private const val MAX_CACHE_ENTRIES = 16

    private val cache = object : LinkedHashMap<String, WallpaperScrimInfo>(MAX_CACHE_ENTRIES, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, WallpaperScrimInfo>?): Boolean =
            size > MAX_CACHE_ENTRIES
    }

    fun extract(
        imageBitmap: ImageBitmap,
        isDark: Boolean,
        highContrast: Boolean,
        onSurface: Color,
        cacheKey: String,
    ): WallpaperScrimInfo {
        val fullKey = "$cacheKey|$isDark|$highContrast|${onSurface.value}"
        synchronized(cache) {
            cache[fullKey]?.let { return it }
        }
        val info = runCatching {
            val androidBmp = imageBitmap.asAndroidBitmap()
            computeFromBitmap(androidBmp, isDark, highContrast, onSurface)
        }.getOrElse {
            defaultScrim(isDark, highContrast)
        }
        synchronized(cache) {
            cache[fullKey] = info
        }
        return info
    }

    fun defaultScrim(isDark: Boolean, highContrast: Boolean): WallpaperScrimInfo {
        val tint = if (isDark) Color(0xFF0E0A18) else Color(0xFFFAF8FF)
        val alpha = when {
            highContrast && isDark -> 0.84f
            highContrast && !isDark -> 0.92f
            isDark -> 0.58f
            else -> 0.82f
        }
        return WallpaperScrimInfo(tint, alpha, if (isDark) 0.15 else 0.85)
    }

    /** Pure-JVM WCAG scrim alpha solver for a given average background & dominant color. */
    fun computeScrimForColors(
        avgBgColor: Color,
        dominantColor: Color,
        isDark: Boolean,
        highContrast: Boolean,
        onSurface: Color,
    ): WallpaperScrimInfo {
        val scrimTint = if (isDark) {
            blend(Color(0xFF0E0A18), dominantColor, 0.85f)
        } else {
            blend(Color(0xFFFAF8FF), dominantColor, 0.88f)
        }
        val baseAlpha = when {
            highContrast && isDark -> 0.84f
            highContrast && !isDark -> 0.92f
            isDark -> 0.58f
            else -> 0.82f
        }
        val targetRatio = if (highContrast) 7.0 else 4.5
        var alpha = baseAlpha
        while (alpha < 0.96f) {
            val composed = compositeOver(scrimTint.copy(alpha = alpha), avgBgColor)
            if (WcagContrast.contrastRatio(onSurface, composed) >= targetRatio) {
                break
            }
            alpha = (alpha + 0.04f).coerceAtMost(0.96f)
        }
        return WallpaperScrimInfo(
            scrimTint = scrimTint,
            recommendedAlpha = alpha,
            avgLuminance = WcagContrast.relativeLuminance(avgBgColor).coerceIn(0.0, 1.0),
        )
    }

    private fun computeFromBitmap(
        source: Bitmap,
        isDark: Boolean,
        highContrast: Boolean,
        onSurface: Color,
    ): WallpaperScrimInfo {
        val scaled = Bitmap.createScaledBitmap(source, SAMPLE_SIZE, SAMPLE_SIZE, true)
        val pixels = IntArray(SAMPLE_SIZE * SAMPLE_SIZE)
        try {
            scaled.getPixels(pixels, 0, SAMPLE_SIZE, 0, 0, SAMPLE_SIZE, SAMPLE_SIZE)
        } finally {
            if (scaled !== source) scaled.recycle()
        }

        val hueBins = FloatArray(12)
        val hueBinR = FloatArray(12)
        val hueBinG = FloatArray(12)
        val hueBinB = FloatArray(12)
        var sumR = 0.0
        var sumG = 0.0
        var sumB = 0.0
        val total = pixels.size.coerceAtLeast(1)
        val hsv = FloatArray(3)

        for (px in pixels) {
            val r = ((px shr 16) and 0xFF) / 255f
            val g = ((px shr 8) and 0xFF) / 255f
            val b = (px and 0xFF) / 255f
            sumR += r
            sumG += g
            sumB += b
            android.graphics.Color.RGBToHSV(
                (px shr 16) and 0xFF,
                (px shr 8) and 0xFF,
                px and 0xFF,
                hsv,
            )
            val sat = hsv[1]
            val value = hsv[2]
            if (sat >= 0.08f && value >= 0.10f) {
                val bin = (((hsv[0] % 360f) + 360f) % 360f / 30f).toInt().coerceIn(0, 11)
                val weight = sat * (0.4f + 0.6f * value)
                hueBins[bin] += weight
                hueBinR[bin] += r * weight
                hueBinG[bin] += g * weight
                hueBinB[bin] += b * weight
            }
        }

        val avgBgColor = Color(
            red = (sumR / total).toFloat().coerceIn(0f, 1f),
            green = (sumG / total).toFloat().coerceIn(0f, 1f),
            blue = (sumB / total).toFloat().coerceIn(0f, 1f),
            alpha = 1f,
        )

        var bestBin = -1
        var bestWeight = 0f
        for (i in 0 until 12) {
            if (hueBins[i] > bestWeight) {
                bestWeight = hueBins[i]
                bestBin = i
            }
        }

        val dominantColor = if (bestBin >= 0 && bestWeight > 0f) {
            val dr = (hueBinR[bestBin] / bestWeight).coerceIn(0f, 1f)
            val dg = (hueBinG[bestBin] / bestWeight).coerceIn(0f, 1f)
            val db = (hueBinB[bestBin] / bestWeight).coerceIn(0f, 1f)
            android.graphics.Color.RGBToHSV(
                (dr * 255f).toInt(),
                (dg * 255f).toInt(),
                (db * 255f).toInt(),
                hsv,
            )
            hsv[1] = min(hsv[1], 0.20f)
            hsv[2] = if (isDark) min(hsv[2], 0.24f) else max(hsv[2], 0.90f)
            Color(android.graphics.Color.HSVToColor(hsv))
        } else {
            if (isDark) Color(0xFF0E0A18) else Color(0xFFFAF8FF)
        }

        return computeScrimForColors(avgBgColor, dominantColor, isDark, highContrast, onSurface)
    }

    private fun blend(a: Color, b: Color, weightA: Float): Color {
        val wa = weightA.coerceIn(0f, 1f)
        val wb = 1f - wa
        return Color(
            red = (a.red * wa + b.red * wb).coerceIn(0f, 1f),
            green = (a.green * wa + b.green * wb).coerceIn(0f, 1f),
            blue = (a.blue * wa + b.blue * wb).coerceIn(0f, 1f),
            alpha = 1f,
        )
    }

    private fun compositeOver(fg: Color, bg: Color): Color {
        val a = fg.alpha.coerceIn(0f, 1f)
        val inv = 1f - a
        return Color(
            red = (fg.red * a + bg.red * inv).coerceIn(0f, 1f),
            green = (fg.green * a + bg.green * inv).coerceIn(0f, 1f),
            blue = (fg.blue * a + bg.blue * inv).coerceIn(0f, 1f),
            alpha = 1f,
        )
    }
}
