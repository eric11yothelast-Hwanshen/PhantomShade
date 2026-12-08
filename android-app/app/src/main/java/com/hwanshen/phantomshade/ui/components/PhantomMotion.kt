package com.hwanshen.phantomshade.ui.components

import android.content.ContentResolver
import android.content.Context
import android.database.ContentObserver
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.HapticFeedbackConstants
import android.view.View
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.VisibilityThreshold
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyItemScope
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.util.ShadePrefs
import com.hwanshen.phantomshade.util.ShadeSettingsBus
import kotlinx.coroutines.delay

/**
 * #64 Phantom Aurora unified spring physics & motion vocabulary (ported from PhantomCheck).
 */
object PhantomMotion {
    val EmphasizedDecelerate = CubicBezierEasing(0.05f, 0.7f, 0.1f, 1f)
    val EmphasizedAccelerate = CubicBezierEasing(0.3f, 0f, 0.8f, 0.15f)

    const val StaggerStepMillis = 36L
    const val StaggerMaxItems = 8

    val ExpandEnter: EnterTransition =
        expandVertically(
            animationSpec = spring(
                dampingRatio = Spring.DampingRatioNoBouncy,
                stiffness = Spring.StiffnessMediumLow,
                visibilityThreshold = IntSize.VisibilityThreshold,
            ),
            expandFrom = Alignment.Top,
        ) + fadeIn(animationSpec = tween(durationMillis = 200, delayMillis = 40))

    val ExpandExit: ExitTransition =
        shrinkVertically(
            animationSpec = tween(durationMillis = 220, easing = EmphasizedAccelerate),
            shrinkTowards = Alignment.Top,
        ) + fadeOut(animationSpec = tween(durationMillis = 120))

    val PageEnter: EnterTransition =
        slideInHorizontally(
            animationSpec = spring(
                dampingRatio = Spring.DampingRatioNoBouncy,
                stiffness = Spring.StiffnessMediumLow,
            ),
            initialOffsetX = { it / 10 },
        ) + fadeIn(
            animationSpec = tween(
                durationMillis = 180,
                delayMillis = 40,
                easing = EmphasizedDecelerate,
            ),
        )

    val PageExit: ExitTransition =
        slideOutHorizontally(
            animationSpec = tween(durationMillis = 200, easing = EmphasizedAccelerate),
            targetOffsetX = { -it / 20 },
        ) + fadeOut(animationSpec = tween(durationMillis = 120))

    val PagePopEnter: EnterTransition =
        slideInHorizontally(
            animationSpec = spring(
                dampingRatio = Spring.DampingRatioNoBouncy,
                stiffness = Spring.StiffnessMediumLow,
            ),
            initialOffsetX = { -it / 20 },
        ) + fadeIn(
            animationSpec = tween(
                durationMillis = 180,
                delayMillis = 40,
                easing = EmphasizedDecelerate,
            ),
        )

    val PagePopExit: ExitTransition =
        slideOutHorizontally(
            animationSpec = tween(durationMillis = 200, easing = EmphasizedAccelerate),
            targetOffsetX = { it / 10 },
        ) + fadeOut(animationSpec = tween(durationMillis = 120))

    val SearchOverlayEnter: EnterTransition =
        fadeIn(animationSpec = tween(durationMillis = 200, easing = EmphasizedDecelerate)) +
            scaleIn(
                initialScale = 0.96f,
                animationSpec = spring(
                    dampingRatio = Spring.DampingRatioNoBouncy,
                    stiffness = Spring.StiffnessMedium,
                ),
            )

    val SearchOverlayExit: ExitTransition =
        fadeOut(animationSpec = tween(durationMillis = 120)) +
            scaleOut(
                targetScale = 0.96f,
                animationSpec = tween(durationMillis = 160, easing = EmphasizedAccelerate),
            )

    val NavIndicatorSpring = spring<Float>(dampingRatio = 0.5f, stiffness = 400f)
    val NavBarHeight: Dp = 66.dp

    val BentoCardPopSpring = spring<Float>(
        dampingRatio = 0.78f,
        stiffness = Spring.StiffnessMediumLow,
    )
}

enum class PhoneMotionProfile {
    BALANCED,
    POWER_SAVER,
    OFF;

    val isFull: Boolean get() = this == BALANCED
    val isReduced: Boolean get() = this != BALANCED
}

private object SystemAnimatorScaleObserver {
    private val lock = Any()
    private val scaleState = mutableFloatStateOf(1f)
    @Volatile
    private var initialized = false
    private var refCount = 0
    private var registeredObserver: ContentObserver? = null
    private var registeredResolver: ContentResolver? = null

    val currentScale: Float
        get() = scaleState.floatValue

    private fun readScale(resolver: ContentResolver): Float =
        try {
            Settings.Global.getFloat(resolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f)
        } catch (_: Exception) {
            1f
        }

    fun ensureInitialized(context: Context) {
        if (initialized) return
        val resolver = (context.applicationContext ?: context).contentResolver
        synchronized(lock) {
            if (!initialized) {
                scaleState.floatValue = readScale(resolver)
                initialized = true
            }
        }
    }

    fun acquire(context: Context) {
        val resolver = (context.applicationContext ?: context).contentResolver
        synchronized(lock) {
            if (refCount == 0) {
                scaleState.floatValue = readScale(resolver)
                initialized = true
                val uri = Settings.Global.getUriFor(Settings.Global.ANIMATOR_DURATION_SCALE)
                if (uri != null) {
                    val observer = object : ContentObserver(Handler(Looper.getMainLooper())) {
                        override fun onChange(selfChange: Boolean) {
                            scaleState.floatValue = readScale(resolver)
                        }
                    }
                    val ok = runCatching {
                        resolver.registerContentObserver(uri, false, observer)
                        true
                    }.getOrDefault(false)
                    if (ok) {
                        registeredObserver = observer
                        registeredResolver = resolver
                    }
                }
            }
            refCount++
        }
    }

    fun release() {
        synchronized(lock) {
            if (refCount <= 0) return
            refCount--
            if (refCount == 0) {
                val obs = registeredObserver
                val res = registeredResolver
                registeredObserver = null
                registeredResolver = null
                if (obs != null && res != null) {
                    runCatching { res.unregisterContentObserver(obs) }
                }
            }
        }
    }
}

@Composable
fun rememberMotionProfile(): PhoneMotionProfile {
    val ctx = LocalContext.current
    val appCtx = remember(ctx) { ctx.applicationContext ?: ctx }
    val prefsVer by ShadeSettingsBus.version.collectAsState()
    remember(appCtx) {
        SystemAnimatorScaleObserver.ensureInitialized(appCtx)
        true
    }
    DisposableEffect(appCtx) {
        SystemAnimatorScaleObserver.acquire(appCtx)
        onDispose { SystemAnimatorScaleObserver.release() }
    }
    val scale = SystemAnimatorScaleObserver.currentScale
    val userMode = remember(appCtx, prefsVer) { ShadePrefs.getMotionMode(appCtx) }
    return when {
        !scale.isFinite() || scale <= 0f -> PhoneMotionProfile.OFF
        userMode == ShadePrefs.MOTION_POWER_SAVER -> PhoneMotionProfile.POWER_SAVER
        else -> PhoneMotionProfile.BALANCED
    }
}

@Composable
fun rememberMotionEnabled(): Boolean = rememberMotionProfile() == PhoneMotionProfile.BALANCED

/** Trigger crisp CONTEXT_CLICK haptic feedback via the active Compose View. */
fun performShadeHaptic(view: View, constant: Int = HapticFeedbackConstants.CONTEXT_CLICK) {
    runCatching { view.performHapticFeedback(constant) }
}

@Composable
fun rememberShadeHaptic(): (Int) -> Unit {
    val view = LocalView.current
    return remember(view) {
        { constant: Int -> performShadeHaptic(view, constant) }
    }
}

/** Draw-phase button press scale feedback (#64). */
@Composable
fun Modifier.pressableScale(pressedScale: Float = 0.96f): Modifier {
    val motionOn = rememberMotionEnabled()
    var pressed by remember { mutableStateOf(false) }
    val scale by animateFloatAsState(
        targetValue = if (pressed && motionOn) pressedScale else 1f,
        animationSpec = spring(dampingRatio = 0.72f, stiffness = 550f),
        label = "pressableScale",
    )
    return this
        .pointerInput(motionOn) {
            awaitEachGesture {
                awaitFirstDown(requireUnconsumed = false)
                pressed = true
                waitForUpOrCancellation()
                pressed = false
            }
        }
        .graphicsLayer {
            scaleX = scale
            scaleY = scale
        }
}

val LocalPhantomEnterRegistry = staticCompositionLocalOf<MutableSet<Any>?> { null }

@Composable
fun Modifier.phantomEnter(index: Int, enabled: Boolean = true, key: Any? = null): Modifier {
    val motionOn = rememberMotionEnabled()
    val registry = LocalPhantomEnterRegistry.current
    val alreadyPlayed = remember { key != null && registry?.contains(key) == true }
    val active = enabled && motionOn && !alreadyPlayed && index in 0 until PhantomMotion.StaggerMaxItems
    val progress = remember { Animatable(if (active) 0f else 1f) }
    LaunchedEffect(Unit) {
        if (key != null) registry?.add(key)
        if (active) {
            delay(index * PhantomMotion.StaggerStepMillis)
            progress.animateTo(
                1f,
                spring(dampingRatio = 0.85f, stiffness = Spring.StiffnessMediumLow),
            )
        }
    }
    val dy = with(LocalDensity.current) { 14.dp.toPx() }
    return this.graphicsLayer {
        val p = progress.value
        if (p < 1f) {
            alpha = p.coerceIn(0f, 1f)
            translationY = (1f - p) * dy
        }
    }
}

fun LazyListScope.phantomItem(
    order: Int,
    key: Any? = null,
    contentType: Any? = null,
    content: @Composable LazyItemScope.() -> Unit,
) {
    item(key = key, contentType = contentType) {
        val itemScope = this
        Box(modifier = Modifier.phantomEnter(order, key = key)) {
            itemScope.content()
        }
    }
}

@Composable
fun Modifier.phantomPopIn(initialScale: Float = 0.92f, delayMillis: Int = 0): Modifier {
    val motionOn = rememberMotionEnabled()
    val progress = remember { Animatable(if (motionOn) 0f else 1f) }
    LaunchedEffect(Unit) {
        if (motionOn) {
            if (delayMillis > 0) delay(delayMillis.toLong())
            progress.animateTo(
                1f,
                spring(dampingRatio = 0.8f, stiffness = Spring.StiffnessMediumLow),
            )
        }
    }
    return this.graphicsLayer {
        val p = progress.value
        if (p < 1f) {
            val s = initialScale + (1f - initialScale) * p
            scaleX = s
            scaleY = s
            alpha = p.coerceIn(0f, 1f)
        }
    }
}

@Composable
fun PhantomChevron(
    expanded: Boolean,
    modifier: Modifier = Modifier,
    contentDescription: String? = null,
    tint: Color = LocalContentColor.current,
    iconSize: Dp = 24.dp,
) {
    val rotation by animateFloatAsState(
        targetValue = if (expanded) 180f else 0f,
        animationSpec = spring(dampingRatio = 0.75f, stiffness = Spring.StiffnessMediumLow),
        label = "phantomChevron",
    )
    Icon(
        imageVector = Icons.Rounded.KeyboardArrowDown,
        contentDescription = contentDescription,
        tint = tint,
        modifier = modifier
            .size(iconSize)
            .graphicsLayer { rotationZ = rotation },
    )
}

fun Modifier.phantomSheen(cornerRadius: Dp, isDark: Boolean): Modifier =
    this.drawWithCache {
        val radius = cornerRadius.toPx()
        val strokeWidth = 1.dp.toPx()
        val rimBrush = Brush.verticalGradient(
            colors = listOf(
                Color.White.copy(alpha = if (isDark) 0.28f else 0.85f),
                Color.White.copy(alpha = if (isDark) 0.05f else 0.20f),
                Color.Transparent,
            ),
            startY = 0f,
            endY = size.height,
        )
        val inset = strokeWidth / 2f
        val rimSize = Size(
            (size.width - strokeWidth).coerceAtLeast(0f),
            (size.height - strokeWidth).coerceAtLeast(0f),
        )
        val rimStroke = Stroke(width = strokeWidth)
        onDrawBehind {
            drawRoundRect(
                brush = rimBrush,
                topLeft = Offset(inset, inset),
                size = rimSize,
                cornerRadius = CornerRadius((radius - inset).coerceAtLeast(0f)),
                style = rimStroke,
            )
        }
    }

@Composable
fun PhantomAnimatedCount(
    count: Int,
    modifier: Modifier = Modifier,
    style: TextStyle = LocalTextStyle.current,
    color: Color = Color.Unspecified,
    fontWeight: FontWeight? = null,
    format: (Int) -> String = { it.toString() },
) {
    val motionOn = rememberMotionEnabled()
    if (!motionOn) {
        Text(
            text = format(count),
            modifier = modifier,
            style = style,
            color = color,
            fontWeight = fontWeight,
            maxLines = 1,
            softWrap = false,
        )
        return
    }
    AnimatedContent(
        targetState = count,
        modifier = modifier,
        transitionSpec = {
            val dir = if (targetState >= initialState) 1 else -1
            (slideInVertically(tween(220, easing = PhantomMotion.EmphasizedDecelerate)) { dir * it / 2 } +
                fadeIn(tween(200)))
                .togetherWith(
                    slideOutVertically(tween(160, easing = PhantomMotion.EmphasizedAccelerate)) { -dir * it / 2 } +
                        fadeOut(tween(140)),
                )
                .using(SizeTransform(clip = false))
        },
        label = "phantomAnimatedCount",
    ) { value ->
        Text(
            text = format(value),
            style = style,
            color = color,
            fontWeight = fontWeight,
            maxLines = 1,
            softWrap = false,
        )
    }
}
