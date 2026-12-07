package com.hwanshen.phantomshade.ui.components

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic

enum class StatusTone {
    OK,
    PENDING,
    IDLE,
    ERROR,
}

/**
 * Semantic status capsule (colored dot + concise label) replacing all emoji status indicators.
 * Optionally pulses the indicator dot when [pulse] is true (e.g. connecting or scanning).
 */
@Composable
fun StatusPill(
    text: String,
    tone: StatusTone,
    modifier: Modifier = Modifier,
    pulse: Boolean = false,
) {
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val targetDot = when (tone) {
        StatusTone.OK -> semantic.statusOk
        StatusTone.PENDING -> semantic.statusPending
        StatusTone.IDLE -> semantic.statusIdle
        StatusTone.ERROR -> semantic.statusError
    }
    val targetBg = when (tone) {
        StatusTone.OK -> semantic.statusOkContainer
        StatusTone.PENDING -> semantic.statusPendingContainer
        StatusTone.IDLE -> semantic.statusIdleContainer
        StatusTone.ERROR -> semantic.statusErrorContainer
    }
    val targetText = when (tone) {
        StatusTone.OK -> semantic.onStatusOkContainer
        StatusTone.PENDING -> semantic.onStatusPendingContainer
        StatusTone.IDLE -> semantic.onStatusIdleContainer
        StatusTone.ERROR -> semantic.onStatusErrorContainer
    }

    val dotColor by animateColorAsState(targetDot, tween(200), label = "pillDot")
    val bgColor by animateColorAsState(targetBg, tween(200), label = "pillBg")
    val textColor by animateColorAsState(targetText, tween(200), label = "pillText")

    val dotAlpha = if (pulse) {
        val transition = rememberInfiniteTransition(label = "pillPulse")
        val anim by transition.animateFloat(
            initialValue = 1f,
            targetValue = 0.30f,
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = 750),
                repeatMode = RepeatMode.Reverse,
            ),
            label = "pillPulseAlpha",
        )
        anim
    } else {
        1f
    }

    Row(
        modifier = modifier
            .clip(RoundedCornerShape(ShadeTokens.PillCorner))
            .background(bgColor)
            .padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(
            modifier = Modifier
                .size(8.dp)
                .graphicsLayer { alpha = dotAlpha }
                .clip(CircleShape)
                .background(dotColor),
        )
        Text(
            text = text,
            style = MaterialTheme.typography.labelMedium,
            color = textColor,
            maxLines = 1,
            softWrap = false,
            overflow = TextOverflow.Ellipsis,
        )
    }
}
