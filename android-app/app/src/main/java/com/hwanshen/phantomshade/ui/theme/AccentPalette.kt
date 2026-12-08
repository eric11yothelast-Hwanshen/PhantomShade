package com.hwanshen.phantomshade.ui.theme

import androidx.compose.material3.ColorScheme
import androidx.compose.ui.graphics.Color
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

/**
 * #62 6-swatch accent system matching Windows Shell 1 (#08):
 * purple (#A78BFA), blue (#6EA8FE), green (#34D399), orange (#FB923C), pink (#F472B6), cyan (#22D3EE).
 */
enum class AccentPreset(
    val id: String,
    val darkPrimary: Color,
    val darkOnPrimary: Color,
    val darkContainer: Color,
    val darkOnContainer: Color,
    val lightPrimary: Color,
    val lightOnPrimary: Color,
    val lightContainer: Color,
    val lightOnContainer: Color,
) {
    PURPLE(
        id = "purple",
        darkPrimary = Color(0xFFA78BFA),
        darkOnPrimary = Color(0xFF0B0E14),
        darkContainer = Color(0xFF2D2459),
        darkOnContainer = Color(0xFFEDE9FE),
        lightPrimary = Color(0xFF5B45C6),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFEDE9FE),
        lightOnContainer = Color(0xFF2E1065),
    ),
    BLUE(
        id = "blue",
        darkPrimary = Color(0xFF6EA8FE),
        darkOnPrimary = Color(0xFF071326),
        darkContainer = Color(0xFF19325A),
        darkOnContainer = Color(0xFFDBEAFE),
        lightPrimary = Color(0xFF1D4ED8),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFDBEAFE),
        lightOnContainer = Color(0xFF1E3A8A),
    ),
    GREEN(
        id = "green",
        darkPrimary = Color(0xFF34D399),
        darkOnPrimary = Color(0xFF052017),
        darkContainer = Color(0xFF0E3B2E),
        darkOnContainer = Color(0xFFD1FAE5),
        lightPrimary = Color(0xFF047857),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFD1FAE5),
        lightOnContainer = Color(0xFF064E3B),
    ),
    ORANGE(
        id = "orange",
        darkPrimary = Color(0xFFFB923C),
        darkOnPrimary = Color(0xFF231004),
        darkContainer = Color(0xFF4A250B),
        darkOnContainer = Color(0xFFFFEDD5),
        lightPrimary = Color(0xFFC2410C),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFFFEDD5),
        lightOnContainer = Color(0xFF7C2D12),
    ),
    PINK(
        id = "pink",
        darkPrimary = Color(0xFFF472B6),
        darkOnPrimary = Color(0xFF26081A),
        darkContainer = Color(0xFF4C1637),
        darkOnContainer = Color(0xFFFCE7F3),
        lightPrimary = Color(0xFFBE185D),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFFCE7F3),
        lightOnContainer = Color(0xFF831843),
    ),
    CYAN(
        id = "cyan",
        darkPrimary = Color(0xFF22D3EE),
        darkOnPrimary = Color(0xFF051C24),
        darkContainer = Color(0xFF0D3A47),
        darkOnContainer = Color(0xFFCFFAFE),
        lightPrimary = Color(0xFF0E7490),
        lightOnPrimary = Color.White,
        lightContainer = Color(0xFFCFFAFE),
        lightOnContainer = Color(0xFF164E63),
    );

    companion object {
        fun fromId(id: String?): AccentPreset =
            entries.firstOrNull { it.id == id?.trim()?.lowercase() } ?: PURPLE
    }
}

/** Pure-JVM WCAG 2.1 luminance & contrast helpers for theme validation and adaptive scrims. */
object WcagContrast {
    fun relativeLuminance(color: Color): Double {
        fun lin(c: Float): Double =
            if (c <= 0.03928f) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
        return 0.2126 * lin(color.red) + 0.7152 * lin(color.green) + 0.0722 * lin(color.blue)
    }

    fun contrastRatio(fg: Color, bg: Color): Double {
        val l1 = relativeLuminance(fg)
        val l2 = relativeLuminance(bg)
        val lighter = max(l1, l2)
        val darker = min(l1, l2)
        return (lighter + 0.05) / (darker + 0.05)
    }

    fun applyAccentAndContrast(
        base: ColorScheme,
        preset: AccentPreset,
        darkTheme: Boolean,
        dynamicColor: Boolean,
        highContrast: Boolean,
    ): ColorScheme {
        var scheme = if (!dynamicColor) {
            if (darkTheme) {
                base.copy(
                    primary = preset.darkPrimary,
                    onPrimary = preset.darkOnPrimary,
                    primaryContainer = preset.darkContainer,
                    onPrimaryContainer = preset.darkOnContainer,
                )
            } else {
                base.copy(
                    primary = preset.lightPrimary,
                    onPrimary = preset.lightOnPrimary,
                    primaryContainer = preset.lightContainer,
                    onPrimaryContainer = preset.lightOnContainer,
                )
            }
        } else {
            base
        }

        if (highContrast) {
            scheme = if (darkTheme) {
                scheme.copy(
                    background = Color(0xFF000000),
                    surface = Color(0xFF080A0F),
                    surfaceVariant = Color(0xFF141926),
                    onBackground = Color.White,
                    onSurface = Color.White,
                    onSurfaceVariant = Color(0xFFE2E8F0),
                    outline = Color(0xFFCBD5E1),
                    outlineVariant = Color(0xFF94A3B8),
                    primary = if (contrastRatio(scheme.primary, Color(0xFF080A0F)) >= 7.0) {
                        scheme.primary
                    } else {
                        Color(0xFFE2D9FF)
                    },
                )
            } else {
                scheme.copy(
                    background = Color.White,
                    surface = Color.White,
                    surfaceVariant = Color(0xFFEFF2F9),
                    onBackground = Color.Black,
                    onSurface = Color.Black,
                    onSurfaceVariant = Color(0xFF1E293B),
                    outline = Color(0xFF1E293B),
                    outlineVariant = Color(0xFF475569),
                    primary = if (contrastRatio(scheme.primary, Color.White) >= 7.0) {
                        scheme.primary
                    } else {
                        Color(0xFF1E1B4B)
                    },
                )
            }
        }
        return scheme
    }
}
