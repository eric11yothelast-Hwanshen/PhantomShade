package com.hwanshen.phantomshade.ui.theme

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.graphics.drawable.ColorDrawable
import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.view.WindowCompat

enum class ThemeMode(val prefValue: String) {
    SYSTEM("system"),
    LIGHT("light"),
    DARK("dark"),
    ;

    companion object {
        const val KEY_THEME_MODE = "themeMode"
        const val KEY_DYNAMIC_COLOR = "dynamicColor"

        fun fromPref(raw: String?, legacyDarkTheme: Boolean = true): ThemeMode = when (raw) {
            "system" -> SYSTEM
            "light" -> LIGHT
            "dark" -> DARK
            else -> if (legacyDarkTheme) DARK else LIGHT
        }
    }
}

val ColorScheme.shadeSemantic: ShadeSemanticColors
    @Composable get() = LocalShadeSemanticColors.current

private val ShadeDarkColorScheme = darkColorScheme(
    primary = ShadeColors.SpectralAccent,
    onPrimary = ShadeColors.AbyssBackground,
    primaryContainer = ShadeColors.SpectralContainerDark,
    onPrimaryContainer = ShadeColors.SpectralContainerLight,
    secondary = Color(0xFFA79CF9),
    onSecondary = ShadeColors.AbyssBackground,
    secondaryContainer = Color(0xFF23293D),
    onSecondaryContainer = ShadeColors.DarkOnSurface,
    tertiary = ShadeColors.StatusOk,
    onTertiary = ShadeColors.AbyssBackground,
    tertiaryContainer = Color(0xFF0D2E25),
    onTertiaryContainer = Color(0xFF6EE7B7),
    error = ShadeColors.StatusError,
    onError = Color(0xFF450A0A),
    errorContainer = Color(0xFF3B151B),
    onErrorContainer = Color(0xFFFCA5A5),
    background = ShadeColors.AbyssBackground,
    onBackground = ShadeColors.DarkOnSurface,
    surface = ShadeColors.AbyssSurface,
    onSurface = ShadeColors.DarkOnSurface,
    surfaceVariant = ShadeColors.AbyssSurfaceVariant,
    onSurfaceVariant = ShadeColors.DarkOnSurfaceVariant,
    outline = Color(0xFF475569),
    outlineVariant = ShadeColors.OutlineDim,
    surfaceContainerLowest = Color(0xFF080A0F),
    surfaceContainerLow = ShadeColors.AbyssSurface,
    surfaceContainer = ShadeColors.AbyssSurfaceElevated,
    surfaceContainerHigh = ShadeColors.AbyssSurfaceVariant,
    surfaceContainerHighest = Color(0xFF232C3F),
)

private val ShadeLightColorScheme = lightColorScheme(
    primary = ShadeColors.SpectralAccentDeep,
    onPrimary = Color.White,
    primaryContainer = ShadeColors.SpectralContainerLight,
    onPrimaryContainer = ShadeColors.SpectralContainerDark,
    secondary = Color(0xFF5647B8),
    onSecondary = Color.White,
    secondaryContainer = ShadeColors.DaySurfaceVariant,
    onSecondaryContainer = ShadeColors.LightOnSurface,
    tertiary = ShadeColors.StatusOkLight,
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFD1FAE5),
    onTertiaryContainer = Color(0xFF065F46),
    error = ShadeColors.StatusErrorLight,
    onError = Color.White,
    errorContainer = Color(0xFFFEE2E2),
    onErrorContainer = Color(0xFF991B1B),
    background = ShadeColors.DayBackground,
    onBackground = ShadeColors.LightOnSurface,
    surface = ShadeColors.DaySurface,
    onSurface = ShadeColors.LightOnSurface,
    surfaceVariant = ShadeColors.DaySurfaceVariant,
    onSurfaceVariant = ShadeColors.LightOnSurfaceVariant,
    outline = Color(0xFF94A3B8),
    outlineVariant = Color(0xFFDDE2EE),
    surfaceContainerLowest = ShadeColors.DaySurface,
    surfaceContainerLow = Color(0xFFF9FAFD),
    surfaceContainer = ShadeColors.DaySurfaceVariant,
    surfaceContainerHigh = Color(0xFFE4E8F2),
    surfaceContainerHighest = Color(0xFFD9DFEC),
)

private val ShadeTypography = Typography(
    headlineSmall = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 22.sp,
        lineHeight = 28.sp,
        letterSpacing = (-0.2).sp,
    ),
    titleLarge = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 20.sp,
        lineHeight = 26.sp,
        letterSpacing = (-0.1).sp,
    ),
    titleMedium = TextStyle(
        fontWeight = FontWeight.SemiBold,
        fontSize = 16.sp,
        lineHeight = 22.sp,
    ),
    titleSmall = TextStyle(
        fontWeight = FontWeight.Medium,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    bodyLarge = TextStyle(
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp,
    ),
    bodyMedium = TextStyle(
        fontWeight = FontWeight.Normal,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    bodySmall = TextStyle(
        fontWeight = FontWeight.Normal,
        fontSize = 12.sp,
        lineHeight = 17.sp,
    ),
    labelLarge = TextStyle(
        fontWeight = FontWeight.Medium,
        fontSize = 14.sp,
        lineHeight = 20.sp,
    ),
    labelMedium = TextStyle(
        fontWeight = FontWeight.Medium,
        fontSize = 12.sp,
        lineHeight = 16.sp,
    ),
    labelSmall = TextStyle(
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 14.sp,
    ),
)

val ShadeShapes = Shapes(
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(14.dp),
    large = RoundedCornerShape(20.dp),
    extraLarge = RoundedCornerShape(24.dp),
)

object ShadeTokens {
    val CardCorner = 20.dp
    val InputCorner = 14.dp
    val PillCorner = 14.dp
    val SheetCorner = 20.dp
    val MinRowHeight = 64.dp
    const val TabTransitionEnterMs = 200
    const val TabTransitionExitMs = 150
}

val LocalHighContrast = staticCompositionLocalOf { false }

private tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}

@Composable
fun PhantomShadeTheme(
    darkTheme: Boolean,
    dynamicColor: Boolean = false,
    accentPreset: AccentPreset = AccentPreset.PURPLE,
    highContrast: Boolean = false,
    content: @Composable () -> Unit,
) {
    val context = LocalContext.current
    val baseScheme = when {
        dynamicColor && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S -> {
            if (darkTheme) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        }
        darkTheme -> ShadeDarkColorScheme
        else -> ShadeLightColorScheme
    }
    val colorScheme = WcagContrast.applyAccentAndContrast(
        base = baseScheme,
        preset = accentPreset,
        darkTheme = darkTheme,
        dynamicColor = dynamicColor,
        highContrast = highContrast,
    )
    val baseSemantic = if (darkTheme) ShadeDarkSemanticColors else ShadeLightSemanticColors
    val semanticColors = if (highContrast) {
        baseSemantic.copy(
            cardBorder = if (darkTheme) Color.White.copy(alpha = 0.55f) else Color(0xFF0F172A).copy(alpha = 0.60f),
        )
    } else {
        baseSemantic
    }
    val view = LocalView.current

    if (!view.isInEditMode) {
        val bgArgb = colorScheme.background.toArgb()
        SideEffect {
            val window = context.findActivity()?.window
            if (window != null) {
                window.setBackgroundDrawable(ColorDrawable(bgArgb))
                val controller = WindowCompat.getInsetsController(window, view)
                controller.isAppearanceLightStatusBars = !darkTheme
                controller.isAppearanceLightNavigationBars = !darkTheme
            }
        }
    }

    CompositionLocalProvider(
        LocalShadeSemanticColors provides semanticColors,
        LocalHighContrast provides highContrast,
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = ShadeTypography,
            shapes = ShadeShapes,
            content = content,
        )
    }
}

@Composable
fun PhantomShadeTheme(
    themeMode: ThemeMode,
    dynamicColor: Boolean = false,
    accentPreset: AccentPreset = AccentPreset.PURPLE,
    highContrast: Boolean = false,
    content: @Composable () -> Unit,
) {
    val effectiveDark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }
    PhantomShadeTheme(
        darkTheme = effectiveDark,
        dynamicColor = dynamicColor,
        accentPreset = accentPreset,
        highContrast = highContrast,
        content = content,
    )
}
