package com.hwanshen.phantomshade.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.spring
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.toggleableState
import androidx.compose.ui.state.ToggleableState
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import kotlinx.coroutines.launch

/**
 * Custom spring-animated switch with Role.Switch accessibility semantics,
 * continuous draw-phase color interpolation, and tap + horizontal drag support.
 */
@Composable
fun ShadeSwitch(
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val context = LocalContext.current
    val trackWidth = 52.dp
    val trackHeight = 30.dp
    val thumbSize = 22.dp
    val travel = trackWidth - thumbSize - 8.dp

    val interactionSource = remember { MutableInteractionSource() }
    val scope = rememberCoroutineScope()
    val currentChecked by rememberUpdatedState(checked)
    val currentOnCheckedChange by rememberUpdatedState(onCheckedChange)

    val thumbSpring = remember {
        spring<Float>(dampingRatio = 0.62f, stiffness = 520f)
    }

    val progressAnim = remember { Animatable(if (checked) 1f else 0f) }
    var dragging by remember { mutableStateOf(false) }
    var dragPos by remember { mutableFloatStateOf(if (checked) 1f else 0f) }
    val checkPath = remember { Path() }

    LaunchedEffect(checked, dragging) {
        if (!dragging) {
            progressAnim.animateTo(
                targetValue = if (checked) 1f else 0f,
                animationSpec = thumbSpring,
            )
        }
    }

    fun commitDrag(finalChecked: Boolean) {
        val startPos = if (dragPos.isFinite()) dragPos.coerceIn(0f, 1f) else if (currentChecked) 1f else 0f
        dragging = false
        if (finalChecked != currentChecked) {
            currentOnCheckedChange(finalChecked)
        }
        scope.launch {
            progressAnim.snapTo(startPos)
            progressAnim.animateTo(
                targetValue = if (finalChecked) 1f else 0f,
                animationSpec = thumbSpring,
            )
        }
    }

    val colors = MaterialTheme.colorScheme
    val trackOn = colors.primary
    val trackOff = colors.surfaceVariant
    val thumbOn = colors.onPrimary
    val thumbOff = colors.outline
    val stateAlpha = if (enabled) 1f else 0.4f

    fun progressNow(): Float {
        val raw = if (dragging) dragPos else progressAnim.value
        return if (raw.isFinite()) raw.coerceIn(0f, 1f) else if (checked) 1f else 0f
    }

    Box(
        modifier = modifier
            .size(trackWidth, trackHeight)
            .drawBehind {
                val p = progressNow()
                drawRoundRect(
                    color = lerp(trackOff, trackOn, p).let { it.copy(alpha = it.alpha * stateAlpha) },
                    cornerRadius = CornerRadius(size.height / 2f),
                )
            }
            .clickable(
                enabled = enabled,
                interactionSource = interactionSource,
                indication = null,
            ) {
                if (enabled && !dragging) {
                    currentOnCheckedChange(!currentChecked)
                }
            }
            .semantics {
                role = Role.Switch
                toggleableState = ToggleableState(checked)
                stateDescription = context.getString(if (checked) R.string.common_on else R.string.common_off)
            }
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                detectHorizontalDragGestures(
                    onDragStart = {
                        dragPos = progressAnim.value.coerceIn(0f, 1f)
                        dragging = true
                    },
                    onHorizontalDrag = { change, dragAmount ->
                        change.consume()
                        val travelPx = travel.toPx()
                        if (travelPx.isFinite() && travelPx > 0f && dragAmount.isFinite()) {
                            dragPos = (dragPos + dragAmount / travelPx).coerceIn(0f, 1f)
                        }
                    },
                    onDragEnd = { commitDrag(dragPos > 0.5f) },
                    onDragCancel = { commitDrag(currentChecked) },
                )
            },
        contentAlignment = Alignment.CenterStart,
    ) {
        Box(
            modifier = Modifier
                .padding(start = 4.dp)
                .graphicsLayer {
                    translationX = travel.toPx() * progressNow()
                }
                .size(thumbSize)
                .drawBehind {
                    val p = progressNow()
                    val thumbColor = lerp(thumbOff, thumbOn, p)
                    drawCircle(
                        color = Color.Black.copy(alpha = 0.16f * stateAlpha),
                        radius = size.minDimension / 2f,
                        center = Offset(size.width / 2f, size.height / 2f + 1.dp.toPx()),
                    )
                    drawCircle(color = thumbColor.copy(alpha = stateAlpha))
                    val check = ((p - 0.45f) / 0.55f).coerceIn(0f, 1f)
                    if (check > 0f) {
                        val w = size.width
                        val h = size.height
                        checkPath.rewind()
                        checkPath.moveTo(w * 0.28f, h * 0.52f)
                        checkPath.lineTo(w * 0.44f, h * 0.67f)
                        checkPath.lineTo(w * 0.72f, h * 0.35f)
                        drawPath(
                            path = checkPath,
                            color = trackOn.copy(alpha = check * stateAlpha),
                            style = Stroke(
                                width = 2.dp.toPx(),
                                cap = StrokeCap.Round,
                                join = StrokeJoin.Round,
                            ),
                        )
                    }
                },
        )
    }
}
