package com.hwanshen.phantomshade.security

import android.content.Context
import android.content.SharedPreferences
import android.util.Log
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import java.io.File
import java.security.GeneralSecurityException
import java.security.KeyStore
import javax.crypto.AEADBadTagException

/**
 * Pure-JVM configuration model & validation helpers for #69 BYOK Phone AI.
 * Strictly zero default credentials, endpoints, or models.
 */
data class ByokConfig(
    val baseUrl: String = "",
    val apiKey: String = "",
    val model: String = "",
    val streamEnabled: Boolean = true,
) {
    val isConfigured: Boolean
        get() = baseUrl.trim().isNotBlank() &&
            apiKey.trim().isNotBlank() &&
            model.trim().isNotBlank()
}

interface ByokKeyValueStorage {
    fun getString(key: String, defValue: String): String
    fun putString(key: String, value: String)
    fun getBoolean(key: String, defValue: Boolean): Boolean
    fun putBoolean(key: String, value: Boolean)
    fun clear()
}

class ByokStoreEngine(private val storage: ByokKeyValueStorage) {

    fun load(): ByokConfig = ByokConfig(
        baseUrl = storage.getString(KEY_BASE_URL, "").trim(),
        apiKey = storage.getString(KEY_API_KEY, "").trim(),
        model = storage.getString(KEY_MODEL, "").trim(),
        streamEnabled = storage.getBoolean(KEY_STREAM_ENABLED, true),
    )

    fun save(config: ByokConfig) {
        storage.putString(KEY_BASE_URL, config.baseUrl.trim())
        storage.putString(KEY_API_KEY, config.apiKey.trim())
        storage.putString(KEY_MODEL, config.model.trim())
        storage.putBoolean(KEY_STREAM_ENABLED, config.streamEnabled)
    }

    fun clearAll() {
        storage.clear()
    }

    companion object {
        const val KEY_BASE_URL = "byok_base_url"
        const val KEY_API_KEY = "byok_api_key"
        const val KEY_MODEL = "byok_model"
        const val KEY_STREAM_ENABLED = "byok_stream_enabled"

        /** Detect Android Keystore / Tink AEAD corruption signatures for self-healing. */
        fun isKeystoreCorruption(t: Throwable): Boolean {
            var cur: Throwable? = t
            var depth = 0
            while (cur != null && depth < 12) {
                if (cur is AEADBadTagException || cur is GeneralSecurityException) {
                    return true
                }
                val cls = cur.javaClass.name
                val msg = cur.message.orEmpty()
                if (cls.contains("KeyStore", ignoreCase = true) ||
                    cls.contains("BadPadding", ignoreCase = true) ||
                    cls.contains("AEAD", ignoreCase = true) ||
                    msg.contains("Keystore", ignoreCase = true) ||
                    msg.contains("BadTag", ignoreCase = true) ||
                    msg.contains("decryption failed", ignoreCase = true) ||
                    msg.contains("Signature/MAC verification failed", ignoreCase = true)
                ) {
                    return true
                }
                cur = cur.cause
                depth++
            }
            return false
        }

        fun redactApiKey(apiKey: String): String {
            val trimmed = apiKey.trim()
            if (trimmed.isEmpty()) return ""
            if (trimmed.length <= 8) return "****"
            return "${trimmed.take(4)}…${trimmed.takeLast(4)}"
        }
    }
}

/**
 * #69 Encrypted BYOK store backed by Android Keystore (`AES256_GCM` MasterKey + `EncryptedSharedPreferences`).
 * Includes automatic `resetCorruptedStore` self-healing matching PhantomCheck's pattern.
 */
object EncryptedByokStore {
    private const val TAG = "EncryptedByokStore"
    private const val PREFS_NAME = "phantom_byok_encrypted"
    private const val MASTER_KEY_ALIAS = "_androidx_security_master_key_"

    @Volatile
    var lastRecoveredFromCorruption: Boolean = false
        private set

    fun load(context: Context): ByokConfig {
        val prefs = openPrefsWithRecovery(context.applicationContext) ?: return ByokConfig()
        return try {
            ByokStoreEngine(SharedPrefsAdapter(prefs)).load()
        } catch (t: Throwable) {
            if (ByokStoreEngine.isKeystoreCorruption(t)) {
                Log.w(TAG, "Detected corrupted encrypted BYOK read; resetting store", t)
                resetCorruptedStore(context.applicationContext)
                lastRecoveredFromCorruption = true
            } else {
                Log.w(TAG, "Failed reading encrypted BYOK store", t)
            }
            ByokConfig()
        }
    }

    fun save(context: Context, config: ByokConfig): Boolean {
        val app = context.applicationContext
        val prefs = openPrefsWithRecovery(app) ?: return false
        return try {
            ByokStoreEngine(SharedPrefsAdapter(prefs)).save(config)
            true
        } catch (t: Throwable) {
            if (ByokStoreEngine.isKeystoreCorruption(t)) {
                Log.w(TAG, "Corruption while saving BYOK config; resetting and retrying", t)
                resetCorruptedStore(app)
                lastRecoveredFromCorruption = true
                val retryPrefs = createEncryptedPrefs(app) ?: return false
                return runCatching {
                    ByokStoreEngine(SharedPrefsAdapter(retryPrefs)).save(config)
                    true
                }.getOrDefault(false)
            }
            Log.e(TAG, "Failed saving BYOK config", t)
            false
        }
    }

    fun clear(context: Context) {
        val app = context.applicationContext
        val prefs = openPrefsWithRecovery(app)
        if (prefs != null) {
            runCatching {
                ByokStoreEngine(SharedPrefsAdapter(prefs)).clearAll()
            }.onFailure {
                resetCorruptedStore(app)
            }
        } else {
            resetCorruptedStore(app)
        }
    }

    fun consumeRecoveryFlag(): Boolean {
        val v = lastRecoveredFromCorruption
        lastRecoveredFromCorruption = false
        return v
    }

    fun resetCorruptedStore(context: Context) {
        val app = context.applicationContext
        runCatching {
            app.deleteSharedPreferences(PREFS_NAME)
        }
        runCatching {
            val prefsFile = File(app.filesDir.parentFile, "shared_prefs/$PREFS_NAME.xml")
            if (prefsFile.exists()) {
                prefsFile.delete()
            }
        }
        runCatching {
            val ks = KeyStore.getInstance("AndroidKeyStore")
            ks.load(null)
            if (ks.containsAlias(MASTER_KEY_ALIAS)) {
                ks.deleteEntry(MASTER_KEY_ALIAS)
            }
        }
    }

    private fun openPrefsWithRecovery(app: Context): SharedPreferences? {
        return try {
            createEncryptedPrefs(app)
        } catch (t: Throwable) {
            if (ByokStoreEngine.isKeystoreCorruption(t)) {
                Log.w(TAG, "Corrupted MasterKey / EncryptedSharedPreferences detected; recovering", t)
                resetCorruptedStore(app)
                lastRecoveredFromCorruption = true
                runCatching { createEncryptedPrefs(app) }.getOrNull()
            } else {
                Log.e(TAG, "Failed creating EncryptedSharedPreferences", t)
                null
            }
        }
    }

    private fun createEncryptedPrefs(app: Context): SharedPreferences? {
        val masterKey = MasterKey.Builder(app)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        return EncryptedSharedPreferences.create(
            app,
            PREFS_NAME,
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    private class SharedPrefsAdapter(
        private val prefs: SharedPreferences,
    ) : ByokKeyValueStorage {
        override fun getString(key: String, defValue: String): String =
            prefs.getString(key, defValue) ?: defValue

        override fun putString(key: String, value: String) {
            prefs.edit().putString(key, value).apply()
        }

        override fun getBoolean(key: String, defValue: Boolean): Boolean =
            prefs.getBoolean(key, defValue)

        override fun putBoolean(key: String, value: Boolean) {
            prefs.edit().putBoolean(key, value).apply()
        }

        override fun clear() {
            prefs.edit().clear().apply()
        }
    }
}
