package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.MacroSyncParser
import com.hwanshen.phantomshade.link.SyncedMacro
import com.hwanshen.phantomshade.voice.AliasNormalizer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #64 (macros.sync & alias normalization JUnit suite).
 */
class MacroSyncAndAliasTest {

    @Test
    fun parseFullEnvelopeValidMacros() {
        val json = """
            {
              "v": 1,
              "type": "macros.sync",
              "data": {
                "macros": [
                  {"id": "m1", "label": "Quick Save", "trigger": "save doc"},
                  {"id": "m2", "label": "", "trigger": "open notes"}
                ]
              }
            }
        """.trimIndent()

        val result = MacroSyncParser.parseJson(json)
        assertEquals(
            listOf(
                SyncedMacro("m1", "Quick Save", "save doc"),
                SyncedMacro("m2", "open notes", "open notes"),
            ),
            result,
        )
    }

    @Test
    fun parseSkipsMissingFieldsAndWrongTypes() {
        val json = """
            {
              "macros": [
                {"id": "ok-1", "label": "Valid", "trigger": "run build"},
                {"label": "Missing Id", "trigger": "x"},
                {"id": "missing-trigger", "label": "No Trigger"},
                {"id": 123, "label": "Numeric Id", "trigger": "bad"},
                {"id": "num-trigger", "label": "Numeric Trigger", "trigger": 456},
                "not-an-object",
                {"id": "  ", "label": "Blank Id", "trigger": "x"}
              ]
            }
        """.trimIndent()

        val result = MacroSyncParser.parseJson(json)
        assertEquals(1, result.size)
        assertEquals(SyncedMacro("ok-1", "Valid", "run build"), result[0])
    }

    @Test
    fun parseMalformedJsonReturnsEmptyList() {
        assertTrue(MacroSyncParser.parseJson("not valid json {{{").isEmpty())
        assertTrue(MacroSyncParser.parseJson("{}").isEmpty())
        assertTrue(MacroSyncParser.parseJson("""{"macros": "not-an-array"}""").isEmpty())
    }

    @Test
    fun aliasNormalizerMultiToOne() {
        val aliases = mapOf(
            "幻影/換影/喚影" to "小影",
            "記事本/記事部" to "notepad",
        )
        assertEquals("小影", AliasNormalizer.normalize("幻影", aliases))
        assertEquals("小影", AliasNormalizer.normalize("換影", aliases))
        assertEquals("小影", AliasNormalizer.normalize("喚影", aliases))
        assertEquals("notepad", AliasNormalizer.normalize("記事部", aliases))
    }

    @Test
    fun aliasNormalizerCaseInsensitiveAndTradSimp() {
        val aliases = mapOf(
            "記事部" to "notepad",
            "Open Calc" to "calculator",
        )
        assertEquals("notepad", AliasNormalizer.normalize("记事部", aliases))
        assertEquals("calculator", AliasNormalizer.normalize("OPEN CALC", aliases))
        assertEquals("請幫我開 notepad", AliasNormalizer.normalize("請幫我開 记事部", aliases))
    }
}
