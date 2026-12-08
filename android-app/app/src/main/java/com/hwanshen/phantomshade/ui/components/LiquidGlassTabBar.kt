package com.hwanshen.phantomshade.ui.components

import android.view.HapticFeedbackConstants
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.min
import kotlin.math.roundToInt

private const val MAX_INDEX_VELOCITY = 24f
private val NavBarDropletInsetDp = 20.dp
private val NavBarDropletMinWidthDp = 36.dp
private val NavBarDropletHeightDp = 44.dp

private fun Float.finiteOr(fallback: Float): Float = if (isFinite()) this else fallback

/** Pure-JVM math helpers for #58 LiquidGlassTabBar (unit-testable). */
object LiquidGlassTabMath {
    fun computeDropletStretch(indexVelocity: Float): Float {
        if (!indexVelocity.isFinite()) return 0f
        return min(0.38f, abs(indexVelocity) / 6f).coerceIn(0f, 0.38f)
    }

    fun computeTargetIndexOnRelease(
        releaseIndex: Float,
        indexVelocity: Float,
        tabCount: Int,
        fallbackIndex: Int,
    ): Int {
        if (tabCount <= 0) return 0
        val maxIdxInt = tabCount - 1
        val safeRelease = if (releaseIndex.isFinite()) releaseIndex.coerceIn(0f, maxIdxInt.toFloat()) else fallbackIndex.toFloat()
        val safeVel = if (indexVelocity.isFinite()) indexVelocity.coerceIn(-MAX_INDEX_VELOCITY, MAX_INDEX_VELOCITY) else 0f
        val projected = safeRelease + safeVel * 0.25f
        return when {
            !projected.isFinite() -> fallbackIndex.coerceIn(0, maxIdxInt)
            abs(safeVel) < 1f -> safeRelease.roundToInt().coerceIn(0, maxIdxInt)
            else -> projected.roundToInt().coerceIn(0, maxIdxInt)
        }
    }
}

/**
 * #58 Floating capsule liquid-glass bottom navigation bar (ported from PhantomCheck LiquidGlassTabBar):
 * - Floating rounded pill capsule with frosted surface highlight & outline
 * - Canvas Bézier droplet indicator stretched dynamically by Animatable / drag velocity
 * - Direct snapTo finger tracking during horizontal drag + fling projection
 * - HapticFeedbackConstants.CONTEXT_CLICK tactile confirmation
 */
@Composable
fun LiquidGlassTabBar(
    tabCount: Int,
    selectedTabIndex: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier,
    tabs: @Composable RowScope.() -> Unit,
) {
    val capsuleShape = RoundedCornerShape(30.dp)
    val isDark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val capsuleBg = if (isDark) {
        semantic.floatingSurface.copy(alpha = 0.90f)
    } else {
        MaterialTheme.colorScheme.surface.copy(alpha = 0.94f)
    }
    val view = LocalView.current

    Box(
        modifier = modifier
            .fillMaxWidth()
            .windowInsetsPadding(WindowInsets.navigationBars)
            .padding(horizontal = 16.dp, vertical = 10.dp),
    ) {
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxWidth()
                .shadow(
                    elevation = if (isDark) 12.dp else 8.dp,
                    shape = capsuleShape,
                    ambientColor = Color.Black.copy(alpha = if (isDark) 0.42f else 0.14f),
                    spotColor = MaterialTheme.colorScheme.primary.copy(alpha = if (isDark) 0.25f else 0.16f),
                )
                .clip(capsuleShape)
                .background(capsuleBg, capsuleShape)
                .border(1.dp, semantic.cardBorder, capsuleShape)
                .phantomSheen(cornerRadius = 30.dp, isDark = isDark),
        ) {
            val barWidth = maxWidth
            val scope = rememberCoroutineScope()
            val density = LocalDensity.current
            val maxIndexInt = (tabCount - 1).coerceAtLeast(0)
            val safeSelectedIndex = if (tabCount > 0) selectedTabIndex.coerceIn(0, maxIndexInt) else 0
            val currentSelectedTabIndex by rememberUpdatedState(safeSelectedIndex)
            val currentOnSelect by rememberUpdatedState(onSelect)

            var isDragging by remember { mutableStateOf(false) }
            var dragIndex by remember { mutableFloatStateOf(safeSelectedIndex.toFloat()) }
            var dragVelocityIndex by remember { mutableFloatStateOf(0f) }
            var lastHapticHoveredIdx by remember { mutableIntStateOf(safeSelectedIndex) }

            val velocityTracker = remember { VelocityTracker() }
            val dropletTop = MaterialTheme.colorScheme.primaryContainer.copy(alpha = if (isDark) 0.72f else 0.85f)
            val dropletBottom = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = if (isDark) 0.58f else 0.72f)
            val sheenColor = remember { Color.White.copy(alpha = 0.36f) }
            val rimColor = MaterialTheme.colorScheme.primary.copy(alpha = if (isDark) 0.35f else 0.25f)
            val dropletColors = remember(dropletTop, dropletBottom) { listOf(dropletTop, dropletBottom) }
            val sheenColors = remember(sheenColor) { listOf(sheenColor, Color.Transparent) }
            val dropletPath = remember { Path() }
            val rimStroke = remember(density) { Stroke(width = with(density) { 1.dp.toPx() }) }
            val brushCache = remember(dropletColors, sheenColors) {
                object {
                    var lastTop = Float.NaN
                    var lastBottom = Float.NaN
                    var lastHalfH = Float.NaN
                    var dropletBrush: Brush? = null
                    var sheenBrush: Brush? = null
                }
            }
            val animatedIndex = remember { Animatable(safeSelectedIndex.toFloat()) }
            val dropletSpring = remember { PhantomMotion.NavIndicatorSpring }

            LaunchedEffect(safeSelectedIndex, tabCount) {
                if (tabCount <= 0) return@LaunchedEffect
                val target = safeSelectedIndex.toFloat()
                if (!animatedIndex.value.isFinite()) {
                    animatedIndex.snapTo(target)
                } else if (animatedIndex.targetValue != target) {
                    animatedIndex.animateTo(target, dropletSpring)
                }
            }

            Canvas(
                modifier = Modifier
                    .matchParentSize()
                    .padding(vertical = 6.dp),
            ) {
                if (tabCount <= 0 || size.width <= 0f || size.height <= 0f) return@Canvas
                val barWidthPx = barWidth.toPx().let { if (it.isFinite() && it > 0f) it else size.width }
                val canvasTabWidthPx = barWidthPx / tabCount
                if (!canvasTabWidthPx.isFinite() || canvasTabWidthPx <= 0f) return@Canvas
                val maxIndexFloat = (tabCount - 1).toFloat()
                val rawIndex = if (isDragging) dragIndex else animatedIndex.value
                val index = rawIndex.finiteOr(safeSelectedIndex.toFloat()).coerceIn(0f, maxIndexFloat)
                val rawVelocity = if (isDragging) dragVelocityIndex else animatedIndex.velocity
                val velocity = rawVelocity.finiteOr(0f).coerceIn(-MAX_INDEX_VELOCITY, MAX_INDEX_VELOCITY)
                val centerX = canvasTabWidthPx * (index + 0.5f)
                val insetPx = NavBarDropletInsetDp.toPx()
                val baseWidth = (canvasTabWidthPx - insetPx).coerceAtLeast(NavBarDropletMinWidthDp.toPx())
                val baseHeight = NavBarDropletHeightDp.toPx()
                val stretch = LiquidGlassTabMath.computeDropletStretch(velocity)
                val halfWidth = baseWidth * (1f + stretch) / 2f
                val halfHeight = baseHeight * (1f - stretch * 0.45f) / 2f
                val centerY = size.height / 2f
                if (!centerX.isFinite() || !centerY.isFinite() || halfWidth <= 0f || halfHeight <= 0f) {
                    return@Canvas
                }
                val left = centerX - halfWidth
                val right = centerX + halfWidth
                val top = centerY - halfHeight
                val bottom = centerY + halfHeight
                dropletPath.rewind()
                dropletPath.moveTo(left, centerY)
                dropletPath.cubicTo(left, top, left + halfWidth * 0.6f, top, centerX, top)
                dropletPath.cubicTo(right - halfWidth * 0.6f, top, right, top, right, centerY)
                dropletPath.cubicTo(right, bottom, right - halfWidth * 0.6f, bottom, centerX, bottom)
                dropletPath.cubicTo(left + halfWidth * 0.6f, bottom, left, bottom, left, centerY)
                dropletPath.close()

                val safeEndY = bottom.coerceAtLeast(top + 1f)
                val safeSheenEndY = (top + halfHeight).coerceAtLeast(top + 1f)
                if (brushCache.dropletBrush == null ||
                    brushCache.lastTop != top ||
                    brushCache.lastBottom != safeEndY ||
                    brushCache.lastHalfH != halfHeight
                ) {
                    brushCache.lastTop = top
                    brushCache.lastBottom = safeEndY
                    brushCache.lastHalfH = halfHeight
                    brushCache.dropletBrush = Brush.verticalGradient(
                        colors = dropletColors,
                        startY = top,
                        endY = safeEndY,
                    )
                    brushCache.sheenBrush = Brush.verticalGradient(
                        colors = sheenColors,
                        startY = top,
                        endY = safeSheenEndY,
                    )
                }
                drawPath(path = dropletPath, brush = brushCache.dropletBrush!!)
                drawPath(path = dropletPath, brush = brushCache.sheenBrush!!)
                drawPath(path = dropletPath, color = rimColor, style = rimStroke)
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(PhantomMotion.NavBarHeight)
                    .pointerInput(tabCount) {
                        if (tabCount <= 0) return@pointerInput
                        detectHorizontalDragGestures(
                            onDragStart = {
                                val maxIdx = (tabCount - 1).toFloat()
                                dragIndex = animatedIndex.value
                                    .finiteOr(currentSelectedTabIndex.toFloat())
                                    .coerceIn(0f, maxIdx)
                                isDragging = true
                                dragVelocityIndex = 0f
                                lastHapticHoveredIdx = currentSelectedTabIndex
                                velocityTracker.resetTracking()
                            },
                            onDragEnd = {
                                val maxIdxInt = tabCount - 1
                                val fallbackIdx = currentSelectedTabIndex.coerceIn(0, maxIdxInt)
                                val releaseIndex = dragIndex.finiteOr(fallbackIdx.toFloat()).coerceIn(0f, maxIdxInt.toFloat())
                                isDragging = false
                                val effectiveTabWidthPx = size.width.toFloat() / tabCount
                                val rawVelX = velocityTracker.calculateVelocity().x
                                val indexVelocity = if (effectiveTabWidthPx > 0f && rawVelX.isFinite()) {
                                    (rawVelX / effectiveTabWidthPx).coerceIn(-MAX_INDEX_VELOCITY, MAX_INDEX_VELOCITY)
                                } else 0f
                                val target = LiquidGlassTabMath.computeTargetIndexOnRelease(
                                    releaseIndex = releaseIndex,
                                    indexVelocity = indexVelocity,
                                    tabCount = tabCount,
                                    fallbackIndex = fallbackIdx,
                                )
                                dragVelocityIndex = 0f
                                scope.launch {
                                    animatedIndex.snapTo(releaseIndex)
                                    animatedIndex.animateTo(target.toFloat(), dropletSpring)
                                }
                                if (target != currentSelectedTabIndex) {
                                    performShadeHaptic(view, HapticFeedbackConstants.CONTEXT_CLICK)
                                    currentOnSelect(target)
                                }
                            },
                            onDragCancel = {
                                val maxIdxInt = tabCount - 1
                                val fallbackIdx = currentSelectedTabIndex.coerceIn(0, maxIdxInt)
                                val cancelIndex = dragIndex.finiteOr(fallbackIdx.toFloat()).coerceIn(0f, maxIdxInt.toFloat())
                                isDragging = false
                                dragVelocityIndex = 0f
                                scope.launch {
                                    animatedIndex.snapTo(cancelIndex)
                                    animatedIndex.animateTo(fallbackIdx.toFloat(), dropletSpring)
                                }
                            },
                            onHorizontalDrag = { change, _ ->
                                change.consume()
                                val effectiveTabWidthPx = size.width.toFloat() / tabCount
                                if (effectiveTabWidthPx <= 0f) return@detectHorizontalDragGestures
                                val x = change.position.x
                                if (!x.isFinite()) return@detectHorizontalDragGestures
                                velocityTracker.addPosition(change.uptimeMillis, change.position)
                                val rawVelX = velocityTracker.calculateVelocity().x
                                dragVelocityIndex = if (rawVelX.isFinite()) {
                                    (rawVelX / effectiveTabWidthPx).coerceIn(-MAX_INDEX_VELOCITY, MAX_INDEX_VELOCITY)
                                } else 0f
                                val nextIndex = (x / effectiveTabWidthPx - 0.5f).coerceIn(0f, (tabCount - 1).toFloat())
                                dragIndex = nextIndex
                                val snappedHover = nextIndex.roundToInt().coerceIn(0, tabCount - 1)
                                if (snappedHover != lastHapticHoveredIdx) {
                                    lastHapticHoveredIdx = snappedHover
                                    performShadeHaptic(view, HapticFeedbackConstants.CONTEXT_CLICK)
                                }
                                scope.launch { animatedIndex.snapTo(nextIndex) }
                            },
                        )
                    },
            ) {
                tabs()
            }
        }
    }
}

@Composable
fun LiquidGlassTabBarItem(
    selected: Boolean,
    onClick: () -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    painter: Painter? = null,
    badgeColor: Color? = null,
) {
    val view = LocalView.current
    val contentColor by animateColorAsState(
        targetValue = if (selected) {
            MaterialTheme.colorScheme.primary
        } else {
            MaterialTheme.colorScheme.onSurfaceVariant
        },
        animationSpec = tween(durationMillis = 180),
        label = "tabContentColor",
    )
    val iconScale by animateFloatAsState(
        targetValue = if (selected) 1.12f else 1f,
        animationSpec = PhantomMotion.NavIndicatorSpring,
        label = "tabIconScale",
    )

    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
        modifier = modifier
            .fillMaxHeight()
            .padding(horizontal = 2.dp)
            .clickable(
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                onClickLabel = label,
                onClick = {
                    performShadeHaptic(view, HapticFeedbackConstants.CONTEXT_CLICK)
                    onClick()
                },
            ),
    ) {
        Box(
            modifier = Modifier.graphicsLayer {
                scaleX = iconScale
                scaleY = iconScale
            },
            contentAlignment = Alignment.Center,
        ) {
            when {
                painter != null -> Icon(
                    painter = painter,
                    contentDescription = label,
                    tint = contentColor,
                    modifier = Modifier.size(22.dp),
                )
                icon != null -> Icon(
                    imageVector = icon,
                    contentDescription = label,
                    tint = contentColor,
                    modifier = Modifier.size(22.dp),
                )
            }
            if (badgeColor != null) {
                Box(
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .offset(x = 4.dp, y = (-2).dp)
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(badgeColor),
                )
            }
        }
        Spacer(Modifier.height(2.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = contentColor,
            maxLines = 1,
            softWrap = false,
            overflow = TextOverflow.Ellipsis,
        )
    }
}
