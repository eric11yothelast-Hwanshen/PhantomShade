package com.hwanshen.phantomshade.widget

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF

/**
 * #70 Canvas progress ring bitmap renderer for home-screen Todo/Link ring widget
 * (ported from PhantomCheck WidgetRingRenderer pattern).
 */
object WidgetRingRenderer {

    fun computeRingSweepDegrees(done: Int, total: Int): Float {
        if (total <= 0) return 0f
        val ratio = (done.coerceAtLeast(0).toFloat() / total.toFloat()).coerceIn(0f, 1f)
        return (ratio * 360f).coerceIn(0f, 360f)
    }

    fun renderProgressRing(
        sizePx: Int = 96,
        done: Int,
        total: Int,
        trackColor: Int = 0x3394A3B8,
        progressColor: Int = 0xFF7C6DFA.toInt(),
    ): Bitmap {
        val safeSize = sizePx.coerceIn(32, 512)
        val bmp = Bitmap.createBitmap(safeSize, safeSize, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bmp)
        val strokeWidth = safeSize * 0.12f
        val inset = strokeWidth / 2f + 2f
        val rect = RectF(inset, inset, safeSize - inset, safeSize - inset)

        val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE
            this.strokeWidth = strokeWidth
            strokeCap = Paint.Cap.ROUND
            color = trackColor
        }
        canvas.drawOval(rect, trackPaint)

        val sweep = computeRingSweepDegrees(done, total)
        if (sweep > 0f) {
            val progPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                style = Paint.Style.STROKE
                this.strokeWidth = strokeWidth
                strokeCap = Paint.Cap.ROUND
                color = progressColor
            }
            canvas.drawArc(rect, -90f, sweep, false, progPaint)
        }
        return bmp
    }
}
