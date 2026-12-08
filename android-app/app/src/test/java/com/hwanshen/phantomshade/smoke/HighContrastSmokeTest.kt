package com.hwanshen.phantomshade.smoke

import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.ui.theme.WcagContrast
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #62 WCAG high-contrast smoke test (pure JVM, CI-safe).
 * Verifies accent pairs stay readable and the high-contrast mode reaches AAA (7:1+).
 */
class HighContrastSmokeTest {

    @Test
    fun blackOnWhiteMatchesWcagBaseline() {
        assertEquals(21.0, WcagContrast.contrastRatio(Color.White, Color.Black), 0.01)
        assertEquals(1.0, WcagContrast.contrastRatio(Color.Black, Color.Black), 0.01)
    }

    @Test
    fun everyAccentPresetPassesAaOnPrimaryContrast() {
        for (preset in AccentPreset.entries) {
            val dark = WcagContrast.contrastRatio(preset.darkPrimary, preset.darkOnPrimary)
            val light = WcagContrast.contrastRatio(preset.lightPrimary, preset.lightOnPrimary)
            assertTrue("${preset.id} dark contrast was $dark", dark >= 4.5)
            assertTrue("${preset.id} light contrast was $light", light >= 4.5)
        }
    }

    @Test
    fun highContrastModeReachesAaaForPrimaryOnBackground() {
        val darkBase = darkColorScheme()
        val lightBase = lightColorScheme()
        for (preset in AccentPreset.entries) {
            val darkScheme = WcagContrast.applyAccentAndContrast(
                base = darkBase,
                preset = preset,
                darkTheme = true,
                dynamicColor = false,
                highContrast = true,
            )
            val darkRatio = WcagContrast.contrastRatio(darkScheme.primary, darkScheme.background)
            assertTrue("${preset.id} high-contrast dark ratio was $darkRatio", darkRatio >= 7.0)
            assertEquals(Color.White, darkScheme.onSurface)

            val lightScheme = WcagContrast.applyAccentAndContrast(
                base = lightBase,
                preset = preset,
                darkTheme = false,
                dynamicColor = false,
                highContrast = true,
            )
            val lightRatio = WcagContrast.contrastRatio(lightScheme.primary, lightScheme.background)
            assertTrue("${preset.id} high-contrast light ratio was $lightRatio", lightRatio >= 7.0)
            assertEquals(Color.Black, lightScheme.onSurface)
        }
    }
}
