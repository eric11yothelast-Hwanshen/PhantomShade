package com.hwanshen.phantomshade.security

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import java.security.GeneralSecurityException
import javax.crypto.AEADBadTagException

/**
 * Abstract key-value store backing so [SecureStoreEngine] can be unit-tested on JVM
 * without Android Keystore hardware, while production uses [EncryptedSharedPreferences].
 */
interface KeyValueBacking {
    fun getString(key: String): String?
    fun putString(key: String, value: String?)
    fun remove(key: String)
    fun clear()
}

/**
 * Pure-logic encrypted store engine with plaintext migration and Keystore corruption recovery.
 */
class SecureStoreEngine(
    private val secureProvider: () -> KeyValueBacking,
    private val resetSecureStore: () -> KeyValueBacking,
    private val legacyPlaintext: KeyValueBacking? = null,
) {
    private val lock = Any()

    @Volatile
    private var cachedBacking: KeyValueBacking? = null

    @Volatile
    var keystoreRecoveryCount: Int = 0
        private set

    @Volatile
    var lastKeystoreRecoveryAtMs: Long = 0L
        private set

    private fun backing(): KeyValueBacking {
        cachedBacking?.let { return it }
        synchronized(lock) {
            cachedBacking?.let { return it }
            return try {
                secureProvider().also { cachedBacking = it }
            } catch (t: Throwable) {
                if (isKeystoreCorruption(t)) {
                    recoverLocked()
                } else {
                    throw t
                }
            }
        }
    }

    private fun recoverLocked(): KeyValueBacking {
        cachedBacking = null
        keystoreRecoveryCount++
        lastKeystoreRecoveryAtMs = System.currentTimeMillis()
        return resetSecureStore().also { cachedBacking = it }
    }

    fun readStringSafe(key: String): String? {
        return try {
            backing().getString(key)
        } catch (t: Throwable) {
            if (isKeystoreCorruption(t)) {
                synchronized(lock) { recoverLocked() }
                null
            } else {
                throw t
            }
        }
    }

    fun writeStringSafe(key: String, value: String?) {
        try {
            if (value == null) backing().remove(key) else backing().putString(key, value)
        } catch (t: Throwable) {
            if (isKeystoreCorruption(t)) {
                val recovered = synchronized(lock) { recoverLocked() }
                if (value == null) recovered.remove(key) else recovered.putString(key, value)
            } else {
                throw t
            }
        }
    }

    /**
     * Migrates any legacy plaintext pairing secrets from standard SharedPreferences
     * into the encrypted store, then immediately wipes the plaintext keys.
     *
     * @return number of migrated keys
     */
    fun migratePlaintextTokensIfNeeded(): Int {
        val legacy = legacyPlaintext ?: return 0
        var migrated = 0
        for ((legacyKey, secureKey) in LEGACY_KEY_MAP) {
            val plain = legacy.getString(legacyKey)
            if (!plain.isNullOrBlank()) {
                if (readStringSafe(secureKey).isNullOrBlank()) {
                    writeStringSafe(secureKey, plain)
                }
                legacy.remove(legacyKey)
                migrated++
            }
        }
        return migrated
    }

    fun getBearerToken(): String? = readStringSafe(KEY_BEARER_TOKEN)
    fun setBearerToken(token: String?) = writeStringSafe(KEY_BEARER_TOKEN, token)

    fun getTlsCertFingerprint(): String? = readStringSafe(KEY_TLS_FINGERPRINT)
    fun setTlsCertFingerprint(fingerprint: String?) = writeStringSafe(KEY_TLS_FINGERPRINT, fingerprint)

    fun getDeviceId(): String? = readStringSafe(KEY_DEVICE_ID)
    fun setDeviceId(deviceId: String?) = writeStringSafe(KEY_DEVICE_ID, deviceId)

    fun clearAll() {
        synchronized(lock) {
            try {
                backing().clear()
            } catch (t: Throwable) {
                if (isKeystoreCorruption(t)) {
                    recoverLocked()
                }
            }
        }
    }

    companion object {
        const val KEY_BEARER_TOKEN = "bearer_token"
        const val KEY_TLS_FINGERPRINT = "tls_cert_fingerprint"
        const val KEY_DEVICE_ID = "device_id"

        /** Plaintext legacy keys that may exist in standard "phantomshade" prefs. */
        val LEGACY_KEY_MAP = mapOf(
            "token" to KEY_BEARER_TOKEN,
            "bearerToken" to KEY_BEARER_TOKEN,
            "authToken" to KEY_BEARER_TOKEN,
            "tlsCertFingerprint" to KEY_TLS_FINGERPRINT,
            "deviceId" to KEY_DEVICE_ID,
        )

        /**
         * Walks the cause chain up to depth 12 to detect Android Keystore / Tink AEAD corruption
         * (mirrors PhantomCheck's EncryptedByokStore.isKeystoreCorruption).
         */
        fun isKeystoreCorruption(error: Throwable?): Boolean {
            var cur = error
            var depth = 0
            while (cur != null && depth < 12) {
                if (cur is AEADBadTagException || cur is GeneralSecurityException) return true
                val name = cur.javaClass.name
                if (name.contains("AEADBadTagException") ||
                    name.contains("InvalidProtocolBufferException") ||
                    name.contains("KeyStoreException")
                ) {
                    return true
                }
                cur = cur.cause
                depth++
            }
            return false
        }
    }
}

private class SharedPrefsBacking(private val prefs: SharedPreferences) : KeyValueBacking {
    override fun getString(key: String): String? = prefs.getString(key, null)
    override fun putString(key: String, value: String?) {
        prefs.edit().putString(key, value).apply()
    }

    override fun remove(key: String) {
        prefs.edit().remove(key).apply()
    }

    override fun clear() {
        prefs.edit().clear().apply()
    }
}

/**
 * #55 Android Keystore encrypted storage singleton.
 * Stores pairing Bearer Token, TLS certificate fingerprint, and deviceId via
 * EncryptedSharedPreferences (MasterKey AES256_GCM). Never logs secret values.
 */
object SecureStore {
    private const val TAG = "SecureStore"
    private const val ENCRYPTED_PREFS_FILE = "phantomshade_secure_prefs"
    private const val LEGACY_PREFS_FILE = "phantomshade"

    @Volatile
    private var engineInstance: SecureStoreEngine? = null
    private val initLock = Any()

    private fun createEncryptedPrefs(appCtx: Context): SharedPreferences {
        val masterKey = MasterKey.Builder(appCtx)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        return EncryptedSharedPreferences.create(
            appCtx,
            ENCRYPTED_PREFS_FILE,
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    private fun resetCorruptedStore(appCtx: Context): KeyValueBacking {
        Log.w(TAG, "Keystore corruption detected; resetting encrypted store")
        try {
            appCtx.deleteSharedPreferences(ENCRYPTED_PREFS_FILE)
        } catch (_: Throwable) {
            // Fallback clear below
        }
        try {
            appCtx.getSharedPreferences(ENCRYPTED_PREFS_FILE, Context.MODE_PRIVATE)
                .edit().clear().commit()
        } catch (_: Throwable) {
            // Best effort
        }
        return SharedPrefsBacking(createEncryptedPrefs(appCtx))
    }

    fun engine(context: Context): SecureStoreEngine {
        engineInstance?.let { return it }
        synchronized(initLock) {
            engineInstance?.let { return it }
            val appCtx = context.applicationContext
            val legacyPrefs = appCtx.getSharedPreferences(LEGACY_PREFS_FILE, Context.MODE_PRIVATE)
            return SecureStoreEngine(
                secureProvider = { SharedPrefsBacking(createEncryptedPrefs(appCtx)) },
                resetSecureStore = { resetCorruptedStore(appCtx) },
                legacyPlaintext = SharedPrefsBacking(legacyPrefs),
            ).also {
                engineInstance = it
                try {
                    it.migratePlaintextTokensIfNeeded()
                } catch (_: Throwable) {
                    // Never crash app startup on migration failure
                }
            }
        }
    }

    fun getBearerToken(context: Context): String? = engine(context).getBearerToken()
    fun setBearerToken(context: Context, token: String?) = engine(context).setBearerToken(token)

    fun getTlsCertFingerprint(context: Context): String? = engine(context).getTlsCertFingerprint()
    fun setTlsCertFingerprint(context: Context, fingerprint: String?) =
        engine(context).setTlsCertFingerprint(fingerprint)

    fun getDeviceId(context: Context): String? = engine(context).getDeviceId()
    fun setDeviceId(context: Context, deviceId: String?) = engine(context).setDeviceId(deviceId)
}
