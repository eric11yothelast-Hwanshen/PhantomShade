package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.ui.SettingsCatalog
import com.hwanshen.phantomshade.ui.SettingsCategory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PairingCelebrationCatalogTest {
    @Test
    fun pairingCelebrationEntryExistsAndSearchable() {
        val entry = SettingsCatalog.entryById(SettingsCatalog.ID_PAIRING_CELEBRATION)
        assertNotNull(entry)
        assertEquals(SettingsCategory.LINK, entry?.category)

        val enHits = SettingsCatalog.filterMatchingIds(
            "celebration",
            mapOf(SettingsCatalog.ID_PAIRING_CELEBRATION to "QR pairing celebration"),
        )
        assertTrue(SettingsCatalog.ID_PAIRING_CELEBRATION in enHits)

        val zhHits = SettingsCatalog.filterMatchingIds(
            "慶祝",
            mapOf(SettingsCatalog.ID_PAIRING_CELEBRATION to "QR 配對成功慶祝動效"),
        )
        assertTrue(SettingsCatalog.ID_PAIRING_CELEBRATION in zhHits)
    }
}
