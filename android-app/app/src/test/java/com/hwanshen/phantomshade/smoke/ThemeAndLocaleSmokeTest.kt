package com.hwanshen.phantomshade.smoke

import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.util.AppLocaleHelper
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File

/**
 * #62/#59 Theme & locale smoke test (pure JVM, CI-safe).
 * Validates accent presets, language mode normalization and EN/ZH string key parity.
 */
class ThemeAndLocaleSmokeTest {

    @Test
    fun accentPresetsMatchDesktopShellPalette() {
        assertEquals(
            listOf("purple", "blue", "green", "orange", "pink", "cyan"),
            AccentPreset.entries.map { it.id },
        )
        assertEquals(AccentPreset.PURPLE, AccentPreset.fromId(null))
        assertEquals(AccentPreset.PURPLE, AccentPreset.fromId("unknown"))
        assertEquals(AccentPreset.BLUE, AccentPreset.fromId(" BLUE "))
    }

    @Test
    fun languageModesNormalizeToSupportedSet() {
        assertEquals(AppLocaleHelper.MODE_SYSTEM, AppLocaleHelper.normalizeMode(null))
        assertEquals(AppLocaleHelper.MODE_SYSTEM, AppLocaleHelper.normalizeMode("fr-FR"))
        assertEquals(AppLocaleHelper.MODE_EN, AppLocaleHelper.normalizeMode("en-US"))
        assertEquals(AppLocaleHelper.MODE_ZH_TW, AppLocaleHelper.normalizeMode("zh-Hant-TW"))
        assertEquals(AppLocaleHelper.MODE_ZH_TW, AppLocaleHelper.normalizeMode(" zh-TW "))
        assertEquals(
            listOf(AppLocaleHelper.MODE_SYSTEM, AppLocaleHelper.MODE_EN, AppLocaleHelper.MODE_ZH_TW),
            AppLocaleHelper.SUPPORTED_MODES,
        )
    }

    @Test
    fun englishAndTraditionalChineseStringKeysMatch() {
        val resDir = listOf(File("src/main/res"), File("app/src/main/res")).firstOrNull { it.isDirectory }
            ?: fail("Could not locate app resources from ${File(".").absolutePath}").let { null }
        val en = collectStringKeys(File(resDir, "values"))
        val zh = collectStringKeys(File(resDir, "values-zh-rTW"))
        assertTrue("English strings are empty", en.isNotEmpty())
        assertEquals(en, zh)
    }

    private fun collectStringKeys(dir: File): Set<String> {
        val pattern = Regex("<string\\s+name=\"([^\"]+)\"")
        return dir.listFiles { file -> file.extension == "xml" }
            .orEmpty()
            .flatMap { file -> pattern.findAll(file.readText()).map { it.groupValues[1] } }
            .toSet()
    }
}
