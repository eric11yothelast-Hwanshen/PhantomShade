package com.hwanshen.phantomshade.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.ui.theme.ShadeTokens

/**
 * #59 Draw-phase shimmer skeleton components (mirrors PhantomCheck's PhantomSkeleton).
 * Zero per-frame recomposition: shimmer sweep is evaluated inside [drawWithCache].
 */
@Composable
fun rememberShimmerProgress(): State<Float> {
    val transition = rememberInfiniteTransition(label = "shadeShimmer")
    return transition.animateFloat(
        initialValue = -0.6f,
        targetValue = 1.6f,
        animationSpec = infiniteRepeatable(
            animation = tween(
                durationMillis = ShadeMotion.ShimmerCycleMs,
                easing = LinearEasing,
            ),
            repeatMode = RepeatMode.Restart,
        ),
        label = "shimmerProgress",
    )
}

fun Modifier.shadeShimmer(
    progressProvider: () -> Float,
    baseColor: Color,
    highlightColor: Color,
): Modifier = drawWithCache {
    onDrawBehind {
        val progress = progressProvider()
        val width = size.width.coerceAtLeast(1f)
        val band = width * 0.45f
        val startX = progress * width - band
        val brush = Brush.linearGradient(
            colors = listOf(baseColor, highlightColor, baseColor),
            start = Offset(startX, 0f),
            end = Offset(startX + band, size.height),
        )
        drawRect(brush = brush)
    }
}

@Composable
fun SkeletonBlock(
    modifier: Modifier = Modifier,
    height: Dp = 16.dp,
    cornerRadius: Dp = 8.dp,
    progressProvider: () -> Float,
) {
    val baseColor = MaterialTheme.colorScheme.surfaceVariant
    val highlightColor = MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f)
    Box(
        modifier = modifier
            .height(height)
            .clip(RoundedCornerShape(cornerRadius))
            .shadeShimmer(
                progressProvider = progressProvider,
                baseColor = baseColor,
                highlightColor = highlightColor,
            ),
    )
}

/**
 * Skeleton card shown while mDNS scanning is actively searching for a Windows desktop.
 */
@Composable
fun LinkScanSkeleton(
    modifier: Modifier = Modifier,
) {
    val progress = rememberShimmerProgress()
    GlassCard(
        modifier = modifier.fillMaxWidth(),
        verticalSpacing = 10.dp,
    ) {
        SkeletonBlock(
            modifier = Modifier.width(140.dp),
            height = 14.dp,
            progressProvider = { progress.value },
        )
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            SkeletonBlock(
                modifier = Modifier.weight(1f),
                height = 38.dp,
                cornerRadius = ShadeTokens.InputCorner,
                progressProvider = { progress.value },
            )
            SkeletonBlock(
                modifier = Modifier.width(88.dp),
                height = 38.dp,
                cornerRadius = ShadeTokens.InputCorner,
                progressProvider = { progress.value },
            )
        }
        SkeletonBlock(
            modifier = Modifier.fillMaxWidth(0.72f),
            height = 12.dp,
            progressProvider = { progress.value },
        )
    }
}

/**
 * Skeleton card for offline voice model initialization / download staging.
 */
@Composable
fun VoiceModelSkeleton(
    modifier: Modifier = Modifier,
) {
    val progress = rememberShimmerProgress()
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        SkeletonBlock(
            modifier = Modifier.fillMaxWidth(0.55f),
            height = 16.dp,
            progressProvider = { progress.value },
        )
        SkeletonBlock(
            modifier = Modifier.fillMaxWidth(),
            height = 12.dp,
            progressProvider = { progress.value },
        )
        SkeletonBlock(
            modifier = Modifier.fillMaxWidth(),
            height = 8.dp,
            cornerRadius = 4.dp,
            progressProvider = { progress.value },
        )
    }
}
