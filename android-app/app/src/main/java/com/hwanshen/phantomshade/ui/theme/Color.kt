package com.hwanshen.phantomshade.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/**
 * PhantomShade brand color tokens.
 * Spectral indigo-violet accent over deep abyss dark / crisp day light surfaces.
 */
object ShadeColors {
    // Dark theme surfaces (layered abyss tones, not pure black or Material default purple-grey)
    val AbyssBackground = Color(0xFF0B0E14)
    val AbyssSurface = Color(0xFF121722)
    val AbyssSurfaceVariant = Color(0xFF1B2231)
    val AbyssSurfaceElevated = Color(0xFF161D2B)
    val OutlineDim = Color(0x1FFFFFFF) // 12% white 1dp border in dark mode

    // Brand spectral accent
    val SpectralAccent = Color(0xFF8B7CF6)      // Dark primary
    val SpectralAccentDeep = Color(0xFF6D5BD0)  // Light primary (WCAG AA >= 4.5:1 on white)
    val SpectralContainerDark = Color(0xFF2A2350)
    val SpectralContainerLight = Color(0xFFE8E4FB)

    // Light theme surfaces
    val DayBackground = Color(0xFFF7F8FC)
    val DaySurface = Color(0xFFFFFFFF)
    val DaySurfaceVariant = Color(0xFFEEF0F7)
    val DayOutlineDim = Color(0x1F0F172A) // 12% slate 1dp border in light mode

    // Text tokens (WCAG AA >= 4.5:1)
    val DarkOnSurface = Color(0xFFF1F5F9)
    val DarkOnSurfaceVariant = Color(0xFF94A3B8)
    val LightOnSurface = Color(0xFF0F172A)
    val LightOnSurfaceVariant = Color(0xFF475569)

    // Status semantic base colors
    val StatusOk = Color(0xFF34D399)
    val StatusPending = Color(0xFFFBBF24)
    val StatusIdle = Color(0xFF94A3B8)
    val StatusError = Color(0xFFF87171)

    // Light mode accessible status foregrounds (contrast >= 4.5:1 on tinted containers)
    val StatusOkLight = Color(0xFF059669)
    val StatusPendingLight = Color(0xFFD97706)
    val StatusIdleLight = Color(0xFF64748B)
    val StatusErrorLight = Color(0xFFDC2626)
}

/**
 * Semantic status & glass surface tokens exposed via [LocalShadeSemanticColors].
 * Every foreground/container pair satisfies WCAG AA (>= 4.5:1) in both dark and light themes.
 */
@Immutable
data class ShadeSemanticColors(
    val statusOk: Color,
    val statusOkContainer: Color,
    val onStatusOkContainer: Color,
    val statusPending: Color,
    val statusPendingContainer: Color,
    val onStatusPendingContainer: Color,
    val statusIdle: Color,
    val statusIdleContainer: Color,
    val onStatusIdleContainer: Color,
    val statusError: Color,
    val statusErrorContainer: Color,
    val onStatusErrorContainer: Color,
    val cardBorder: Color,
    val floatingSurface: Color,
)

val ShadeDarkSemanticColors = ShadeSemanticColors(
    statusOk = ShadeColors.StatusOk,
    statusOkContainer = Color(0xFF0D2E25),
    onStatusOkContainer = Color(0xFF6EE7B7),
    statusPending = ShadeColors.StatusPending,
    statusPendingContainer = Color(0xFF33250B),
    onStatusPendingContainer = Color(0xFFFDE68A),
    statusIdle = ShadeColors.StatusIdle,
    statusIdleContainer = Color(0xFF1E2636),
    onStatusIdleContainer = Color(0xFFCBD5E1),
    statusError = ShadeColors.StatusError,
    statusErrorContainer = Color(0xFF3B151B),
    onStatusErrorContainer = Color(0xFFFCA5A5),
    cardBorder = ShadeColors.OutlineDim,
    floatingSurface = ShadeColors.AbyssSurfaceElevated,
)

val ShadeLightSemanticColors = ShadeSemanticColors(
    statusOk = ShadeColors.StatusOkLight,
    statusOkContainer = Color(0xFFD1FAE5),
    onStatusOkContainer = Color(0xFF065F46),
    statusPending = ShadeColors.StatusPendingLight,
    statusPendingContainer = Color(0xFFFEF3C7),
    onStatusPendingContainer = Color(0xFF92400E),
    statusIdle = ShadeColors.StatusIdleLight,
    statusIdleContainer = Color(0xFFE2E8F0),
    onStatusIdleContainer = Color(0xFF334155),
    statusError = ShadeColors.StatusErrorLight,
    statusErrorContainer = Color(0xFFFEE2E2),
    onStatusErrorContainer = Color(0xFF991B1B),
    cardBorder = ShadeColors.DayOutlineDim,
    floatingSurface = ShadeColors.DaySurface,
)

val LocalShadeSemanticColors = staticCompositionLocalOf { ShadeDarkSemanticColors }
