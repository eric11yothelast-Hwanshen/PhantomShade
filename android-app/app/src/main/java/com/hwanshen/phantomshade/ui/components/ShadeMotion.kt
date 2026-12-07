package com.hwanshen.phantomshade.ui.components

import androidx.compose.animation.ContentTransform
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.exponentialDecay
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.ui.unit.IntOffset

/**
 * #59 Centralized motion tokens and transition specs for PhantomShade
 * (mirrors PhantomCheck's PhantomMotion).
 *
 * Physics springs drive spatial/interruptible transitions; short tweens drive alpha.
 */
object ShadeMotion {
    val EmphasizedDecelerate = CubicBezierEasing(0.05f, 0.7f, 0.1f, 1.0f)
    val EmphasizedAccelerate = CubicBezierEasing(0.3f, 0.0f, 0.8f, 0.15f)

    const val FadeEnterMs = 180
    const val FadeExitMs = 130
    const val ShimmerCycleMs = 1200

    val SpatialSpring = spring<IntOffset>(
        dampingRatio = 0.86f,
        stiffness = Spring.StiffnessMediumLow,
    )

    val FloatSpring = spring<Float>(
        dampingRatio = 0.78f,
        stiffness = 420f,
    )

    val StandardDecay = exponentialDecay<Float>(frictionMultiplier = 1.6f)

    val ExpandEnter: EnterTransition =
        expandVertically(animationSpec = spring(dampingRatio = 0.88f, stiffness = Spring.StiffnessMedium)) +
            fadeIn(animationSpec = tween(FadeEnterMs, easing = EmphasizedDecelerate))

    val ExpandExit: ExitTransition =
        shrinkVertically(animationSpec = spring(dampingRatio = 0.9f, stiffness = Spring.StiffnessMedium)) +
            fadeOut(animationSpec = tween(FadeExitMs, easing = EmphasizedAccelerate))

    /** Standard spring-based tab switch spec for AppRoot AnimatedContent. */
    fun tabTransitionSpec(direction: Int, slideOffsetPx: Int): ContentTransform {
        val enter = fadeIn(tween(FadeEnterMs, easing = EmphasizedDecelerate)) +
            slideInHorizontally(animationSpec = SpatialSpring) { direction * slideOffsetPx }
        val exit = fadeOut(tween(FadeExitMs, easing = EmphasizedAccelerate))
        return enter togetherWith exit
    }
}
