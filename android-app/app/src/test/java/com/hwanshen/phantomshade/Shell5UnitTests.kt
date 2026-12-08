package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.data.AppDatabase
import com.hwanshen.phantomshade.data.DbMaintenance
import com.hwanshen.phantomshade.security.KeyValueBacking
import com.hwanshen.phantomshade.security.SecureStoreEngine
import com.hwanshen.phantomshade.service.KeepAliveDecision
import com.hwanshen.phantomshade.service.KeepAlivePolicy
import com.hwanshen.phantomshade.ui.PermissionHubLogic
import com.hwanshen.phantomshade.ui.PermissionStatus
import com.hwanshen.phantomshade.ui.SettingsCatalog
import com.hwanshen.phantomshade.ui.components.HealthCheckInputs
import com.hwanshen.phantomshade.ui.components.HealthIssueType
import com.hwanshen.phantomshade.ui.components.SystemHealthEvaluator
import com.hwanshen.phantomshade.ui.theme.ThemeMode
import com.hwanshen.phantomshade.util.AppLocaleHelper
import com.hwanshen.phantomshade.widget.LinkStatusWidgetProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import javax.crypto.AEADBadTagException

private class InMemoryBacking(
    private val map: MutableMap<String, String> = linkedMapOf(),
    var failWith: Throwable? = null,
) : KeyValueBacking {
    override fun getString(key: String): String? {
        failWith?.let { throw it }
        return map[key]
    }

    override fun putString(key: String, value: String?) {
        failWith?.let { throw it }
        if (value == null) map.remove(key) else map[key] = value
    }

    override fun remove(key: String) {
        failWith?.let { throw it }
        map.remove(key)
    }

    override fun clear() {
        failWith?.let { throw it }
        map.clear()
    }
}

class Shell5UnitTests {

    // ── #51 PermissionHubLogic ──────────────────────────────
    @Test
    fun permissionHub_evaluatesAllStatesAndPendingCount() {
        val snap = PermissionHubLogic.evaluateSnapshot(
            canDrawOverlays = true,
            hasRecordAudio = false,
            hasPostNotifications = false,
            sdkInt = 34,
            isIgnoringBatteryOptimizations = null,
            canInstallPackages = true,
        )
        assertEquals(PermissionStatus.GRANTED, snap.overlay)
        assertEquals(PermissionStatus.DENIED, snap.microphone)
        assertEquals(PermissionStatus.DENIED, snap.notifications)
        assertEquals(PermissionStatus.UNKNOWN, snap.batteryUnrestricted)
        assertEquals(PermissionStatus.GRANTED, snap.installUnknownApps)
        assertEquals(2, snap.pendingCount)
    }

    @Test
    fun permissionHub_notificationsGrantedPreApi33_andXiaomiDetection() {
        val snap = PermissionHubLogic.evaluateSnapshot(
            canDrawOverlays = true,
            hasRecordAudio = true,
            hasPostNotifications = false,
            sdkInt = 32,
            isIgnoringBatteryOptimizations = true,
            canInstallPackages = true,
        )
        assertEquals(PermissionStatus.GRANTED, snap.notifications)
        assertEquals(0, snap.pendingCount)
        assertEquals("package:com.hwanshen.phantomshade", PermissionHubLogic.buildPackageUri("com.hwanshen.phantomshade"))
        assertTrue(PermissionHubLogic.isXiaomiDevice("Xiaomi", "Redmi"))
        assertTrue(PermissionHubLogic.isXiaomiDevice("Other", "POCO"))
        assertFalse(PermissionHubLogic.isXiaomiDevice("Google", "Pixel"))
    }

    // ── #52 SystemHealthBanner ──────────────────────────────
    @Test
    fun systemHealth_hidesWhenAllHealthy_listsAllWhenMultipleFail() {
        val healthy = SystemHealthEvaluator.evaluate(
            HealthCheckInputs(
                overlayGranted = true,
                voiceModelReady = true,
                batteryUnrestricted = true,
                notificationGranted = true,
            ),
        )
        assertTrue(healthy.isHealthy)
        assertTrue(healthy.issues.isEmpty())

        val broken = SystemHealthEvaluator.evaluate(
            HealthCheckInputs(
                overlayGranted = false,
                voiceModelReady = false,
                batteryUnrestricted = true,
                notificationGranted = false,
            ),
        )
        assertFalse(broken.isHealthy)
        assertEquals(
            listOf(
                HealthIssueType.OVERLAY_REVOKED,
                HealthIssueType.VOICE_MODEL_MISSING,
                HealthIssueType.NOTIFICATION_DENIED,
            ),
            broken.issues,
        )
    }

    // ── #53 KeepAlivePolicy three-state decision ────────────
    @Test
    fun keepAliveDecision_threeStatesAndStrictUserOptIn() {
        assertEquals(
            KeepAliveDecision.ALREADY_ALIVE,
            KeepAlivePolicy.evaluateKeepAliveDecision(
                keepAliveEnabled = true,
                petShouldBeRunning = true,
                isServiceAlive = true,
                hasOverlayPermission = true,
            ),
        )
        assertEquals(
            KeepAliveDecision.SHOULD_START,
            KeepAlivePolicy.evaluateKeepAliveDecision(
                keepAliveEnabled = true,
                petShouldBeRunning = true,
                isServiceAlive = false,
                hasOverlayPermission = true,
            ),
        )
        // Never revive if user never started the pet
        assertEquals(
            KeepAliveDecision.DO_NOT_START,
            KeepAlivePolicy.evaluateKeepAliveDecision(
                keepAliveEnabled = true,
                petShouldBeRunning = false,
                isServiceAlive = false,
                hasOverlayPermission = true,
            ),
        )
        // Never revive without overlay permission
        assertEquals(
            KeepAliveDecision.DO_NOT_START,
            KeepAlivePolicy.evaluateKeepAliveDecision(
                keepAliveEnabled = true,
                petShouldBeRunning = true,
                isServiceAlive = false,
                hasOverlayPermission = false,
            ),
        )
    }

    // ── #54 Room Schema & 90-day retention calculation ──────
    @Test
    fun dbMaintenance_retentionCutoffIs90DaysAndSchemaVersionValid() {
        val now = 2_000_000_000_000L
        val expected = now - 90L * 24L * 60L * 60L * 1000L
        assertEquals(expected, DbMaintenance.retentionCutoffMs(now))
        assertEquals(2, AppDatabase.SCHEMA_VERSION)
        val schemaFile = File("schemas/com.hwanshen.phantomshade.data.AppDatabase/1.json")
        if (schemaFile.exists()) {
            val content = schemaFile.readText()
            assertTrue(content.contains("link_commands"))
            assertTrue(content.contains("voice_history"))
            assertTrue(content.contains("pushed_items"))
            assertTrue(content.contains("pending_commands"))
        }
        val schemaV2File = File("schemas/com.hwanshen.phantomshade.data.AppDatabase/2.json")
        if (schemaV2File.exists()) {
            val content = schemaV2File.readText()
            assertTrue(content.contains("\"notes\""))
            assertTrue(content.contains("\"todos\""))
        }
    }

    // ── #55 SecureStore round-trip, plaintext migration & corruption recovery ─
    @Test
    fun secureStore_roundTripMigrationAndKeystoreCorruptionRecovery() {
        val secure = InMemoryBacking()
        val legacy = InMemoryBacking(
            mutableMapOf(
                "token" to "legacy-secret-token",
                "tlsCertFingerprint" to "sha256:AABB",
                "deviceId" to "dev-01",
            ),
        )
        val freshAfterReset = InMemoryBacking()
        val engine = SecureStoreEngine(
            secureProvider = { secure },
            resetSecureStore = { freshAfterReset },
            legacyPlaintext = legacy,
        )

        // Plaintext migration moves secrets and wipes legacy keys
        val migrated = engine.migratePlaintextTokensIfNeeded()
        assertEquals(3, migrated)
        assertEquals("legacy-secret-token", engine.getBearerToken())
        assertEquals("sha256:AABB", engine.getTlsCertFingerprint())
        assertEquals("dev-01", engine.getDeviceId())
        assertNull(legacy.getString("token"))
        assertNull(legacy.getString("tlsCertFingerprint"))
        assertNull(legacy.getString("deviceId"))

        // Round-trip write/read
        engine.setBearerToken("new-token-123")
        assertEquals("new-token-123", engine.getBearerToken())

        // Simulate Keystore AEAD corruption on write -> self-heals & retries write
        assertTrue(SecureStoreEngine.isKeystoreCorruption(RuntimeException(AEADBadTagException("bad tag"))))
        secure.failWith = AEADBadTagException("corrupted keystore")
        engine.setBearerToken("recovered-token")
        assertEquals(1, engine.keystoreRecoveryCount)
        assertEquals("recovered-token", engine.getBearerToken())
    }

    // ── #57 ThemeMode & #58 AppLocaleHelper ─────────────────
    @Test
    fun themeModeAndLocaleNormalization() {
        assertEquals(ThemeMode.SYSTEM, ThemeMode.fromPref("system"))
        assertEquals(ThemeMode.LIGHT, ThemeMode.fromPref("light"))
        assertEquals(ThemeMode.DARK, ThemeMode.fromPref("dark"))
        assertEquals(ThemeMode.DARK, ThemeMode.fromPref(null, legacyDarkTheme = true))
        assertEquals(ThemeMode.LIGHT, ThemeMode.fromPref(null, legacyDarkTheme = false))

        assertEquals(AppLocaleHelper.MODE_ZH_TW, AppLocaleHelper.normalizeMode("zh-Hant-TW"))
        assertEquals(AppLocaleHelper.MODE_EN, AppLocaleHelper.normalizeMode("en-US"))
        assertEquals(AppLocaleHelper.MODE_SYSTEM, AppLocaleHelper.normalizeMode("fr"))
    }

    // ── #60 SettingsCatalog search filter ───────────────────
    @Test
    fun settingsCatalog_searchFiltersAccurately() {
        val all = SettingsCatalog.filterMatchingIds("")
        assertEquals(SettingsCatalog.entries.size, all.size)

        val dyn = SettingsCatalog.filterMatchingIds("dynamic")
        assertTrue(dyn.contains(SettingsCatalog.ID_DYNAMIC_COLOR))
        assertFalse(dyn.contains(SettingsCatalog.ID_ABOUT))

        val zh = SettingsCatalog.filterMatchingIds("看門狗")
        assertTrue(zh.contains(SettingsCatalog.ID_KEEP_ALIVE))

        val none = SettingsCatalog.filterMatchingIds("nonexistent_xyz_999")
        assertTrue(none.isEmpty())
    }

    // ── #61 LinkStatusWidget macro parser ───────────────────
    @Test
    fun widgetMacroParser_handlesEmptyAndCapsAtTwo() {
        assertTrue(LinkStatusWidgetProvider.parseCachedMacros(null).isEmpty())
        assertEquals(
            listOf("Lock PC", "Mute"),
            LinkStatusWidgetProvider.parseCachedMacros("Lock PC|Mute|Extra"),
        )
    }

    // ── #87 Update download domain allowlist ────────────────
    @Test
    fun updateAllowlist_acceptsGithubHttpsOnly() {
        assertTrue(
            UpdateChecker.isAllowedDownloadUrl(
                "https://github.com/eric11yothelast-Hwanshen/PhantomShade/releases/download/v0.7.0/app-release.apk",
            ),
        )
        assertTrue(
            UpdateChecker.isAllowedDownloadUrl(
                "https://objects.githubusercontent.com/github-production-release-asset/foo.apk",
            ),
        )
        assertTrue(
            UpdateChecker.isAllowedDownloadUrl(
                "https://release-assets.githubassets.com/foo.apk",
            ),
        )
        assertTrue(
            UpdateChecker.isAllowedDownloadUrl(
                "https://github-releases.com/foo.apk",
            ),
        )
        // Reject HTTP, spoofed suffix, and untrusted hosts
        assertFalse(UpdateChecker.isAllowedDownloadUrl("http://github.com/foo.apk"))
        assertFalse(UpdateChecker.isAllowedDownloadUrl("https://evilgithub.com/foo.apk"))
        assertFalse(UpdateChecker.isAllowedDownloadUrl("https://attacker.example.com/app.apk"))
        assertFalse(UpdateChecker.isAllowedDownloadUrl(""))
        assertFalse(UpdateChecker.isAllowedDownloadUrl(null))
    }
}
