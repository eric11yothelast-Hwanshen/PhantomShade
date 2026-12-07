package com.hwanshen.phantomshade.ui.components

import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic

/**
 * Spatial surface depth tier for [GlassCard].
 * - [SURFACE]: standard layered card with 1dp hairline border and top inner sheen.
 * - [FLOATING]: hero / primary status card with elevated surface fill and subtle ambient shadow.
 */
enum class GlassTier {
    SURFACE,
    FLOATING,
}

/**
 * Draw-phase inner rim sheen (top bright highlight fading downward), zero per-frame recomposition.
 * Safe across API 26-35 without requiring RenderEffect / Haze.
 */
private fun Modifier.innerGlowBorder(
    cornerRadius: Dp,
    isDark: Boolean,
    tier: GlassTier,
): Modifier = drawWithCache {
    val strokePx = 0.75.dp.toPx()
    val inset = strokePx / 2f
    val r = (cornerRadius.toPx() - inset).coerceAtLeast(0f)
    val rectSize = Size(
        (size.width - strokePx).coerceAtLeast(0f),
        (size.height - strokePx).coerceAtLeast(0f),
    )
    val stroke = Stroke(width = strokePx)
    val brush = if (isDark) {
        val topAlpha = if (tier == GlassTier.FLOATING) 0.20f else 0.12f
        Brush.verticalGradient(
            colors = listOf(
                Color.White.copy(alpha = topAlpha),
                Color.White.copy(alpha = 0.02f),
            ),
            startY = 0f,
            endY = size.height,
        )
    } else {
        val topAlpha = if (tier == GlassTier.FLOATING) 0.85f else 0.70f
        Brush.verticalGradient(
            colors = listOf(
                Color.White.copy(alpha = topAlpha),
                Color(0xFF0F172A).copy(alpha = 0.06f),
            ),
            startY = 0f,
            endY = size.height,
        )
    }
    onDrawWithContent {
        drawContent()
        drawRoundRect(
            brush = brush,
            topLeft = Offset(inset, inset),
            size = rectSize,
            cornerRadius = CornerRadius(r, r),
            style = stroke,
        )
    }
}

/**
 * Layered glass-inspired card container: solid depth-stepped surface + 1dp border +
 * top inner highlight + optional floating shadow. Animates height changes smoothly.
 */
@Composable
fun GlassCard(
    modifier: Modifier = Modifier,
    tier: GlassTier = GlassTier.SURFACE,
    cornerRadius: Dp = ShadeTokens.CardCorner,
    contentPadding: Dp = 16.dp,
    verticalSpacing: Dp = 12.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val shape = remember(cornerRadius) { RoundedCornerShape(cornerRadius) }
    val isDark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val backgroundColor = when (tier) {
        GlassTier.SURFACE -> MaterialTheme.colorScheme.surface
        GlassTier.FLOATING -> semantic.floatingSurface
    }
    val shadowMod = if (tier == GlassTier.FLOATING) {
        Modifier.shadow(
            elevation = if (isDark) 8.dp else 6.dp,
            shape = shape,
            ambientColor = Color.Black.copy(alpha = if (isDark) 0.35f else 0.10f),
            spotColor = MaterialTheme.colorScheme.primary.copy(alpha = if (isDark) 0.20f else 0.12f),
        )
    } else {
        Modifier
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .then(shadowMod)
            .clip(shape)
            .background(backgroundColor, shape)
            .border(width = 1.dp, color = semantic.cardBorder, shape = shape)
            .innerGlowBorder(cornerRadius = cornerRadius, isDark = isDark, tier = tier)
            .animateContentSize(
                animationSpec = spring(
                    dampingRatio = Spring.DampingRatioNoBouncy,
                    stiffness = Spring.StiffnessMediumLow,
                ),
            ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(contentPadding),
            verticalArrangement = Arrangement.spacedBy(verticalSpacing),
            content = content,
        )
    }
}
