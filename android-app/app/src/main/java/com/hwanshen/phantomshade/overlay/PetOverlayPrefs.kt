package com.hwanshen.phantomshade.overlay

import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.net.Uri
import android.webkit.MimeTypeMap
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.CopyOnWriteArraySet
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * SharedPreferences keys, avatar file helpers, radial menu polar math,
 * and cross-component sync bus for Shell 2 (#26, #27, #28, #92).
 */
object PetOverlayPrefs {
    const val PREFS_NAME = "phantomshade"
    const val KEY_PET_SCALE = "petScale"
    const val KEY_PET_X = "petX"
    const val KEY_PET_Y = "petY"
    const val KEY_IDLE_ALPHA = "petIdleAlpha"
    const val KEY_EDGE_PEEK_RATIO = "petEdgePeekRatio"
    const val KEY_AVATAR_PATH = "petAvatarPath"
    const val KEY_AVATAR_SHAPE = "petAvatarShape"

    const val SHAPE_CIRCLE = "circle"
    const val SHAPE_ROUNDED = "rounded"
    const val SHAPE_ORIGINAL = "original"

    const val ACTION_PET_SETTINGS_CHANGED = "com.hwanshen.phantomshade.PET_SETTINGS_CHANGED"

    const val SCALE_MIN = 0.5f
    const val SCALE_MAX = 2.0f
    const val ALPHA_MIN = 0.20f
    const val ALPHA_MAX = 1.0f

    fun prefs(context: Context): SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun clampScale(scale: Float): Float =
        if (scale.isFinite()) scale.coerceIn(SCALE_MIN, SCALE_MAX) else 1.0f

    fun clampIdleAlpha(alpha: Float): Float =
        if (alpha.isFinite()) alpha.coerceIn(ALPHA_MIN, ALPHA_MAX) else 0.45f

    fun sanitizePeekRatio(ratio: Float): Float = when {
        ratio <= 0.5f -> 0.4f
        ratio <= 0.7f -> 0.6f
        else -> 0.8f
    }

    fun getScale(context: Context): Float =
        clampScale(prefs(context).getFloat(KEY_PET_SCALE, 1.0f))

    fun setScale(context: Context, scale: Float) {
        prefs(context).edit().putFloat(KEY_PET_SCALE, clampScale(scale)).apply()
        notifySettingsChanged(context)
    }

    fun getIdleAlpha(context: Context): Float =
        clampIdleAlpha(prefs(context).getFloat(KEY_IDLE_ALPHA, 0.45f))

    fun setIdleAlpha(context: Context, alpha: Float) {
        prefs(context).edit().putFloat(KEY_IDLE_ALPHA, clampIdleAlpha(alpha)).apply()
        notifySettingsChanged(context)
    }

    fun getEdgePeekRatio(context: Context): Float =
        sanitizePeekRatio(prefs(context).getFloat(KEY_EDGE_PEEK_RATIO, 0.8f))

    fun setEdgePeekRatio(context: Context, ratio: Float) {
        prefs(context).edit().putFloat(KEY_EDGE_PEEK_RATIO, sanitizePeekRatio(ratio)).apply()
        notifySettingsChanged(context)
    }

    fun getAvatarPath(context: Context): String? {
        val path = prefs(context).getString(KEY_AVATAR_PATH, null) ?: return null
        return if (path.isNotBlank() && File(path).isFile) path else null
    }

    fun getAvatarShape(context: Context): String {
        val raw = prefs(context).getString(KEY_AVATAR_SHAPE, SHAPE_CIRCLE) ?: SHAPE_CIRCLE
        return when (raw) {
            SHAPE_CIRCLE, SHAPE_ROUNDED, SHAPE_ORIGINAL -> raw
            else -> SHAPE_CIRCLE
        }
    }

    fun setAvatarShape(context: Context, shape: String) {
        val clean = when (shape) {
            SHAPE_CIRCLE, SHAPE_ROUNDED, SHAPE_ORIGINAL -> shape
            else -> SHAPE_CIRCLE
        }
        prefs(context).edit().putString(KEY_AVATAR_SHAPE, clean).apply()
        notifySettingsChanged(context)
    }

    /** Copy a user-selected content URI (PNG/WebP/GIF) into app-private filesDir (#26). */
    fun copyUriToInternalAvatar(context: Context, uri: Uri): File? {
        return try {
            val resolver = context.contentResolver
            val mime = resolver.getType(uri) ?: "image/png"
            val ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime)?.lowercase()
                ?.takeIf { it in setOf("png", "gif", "webp", "jpg", "jpeg") }
                ?: "png"
            val avatarDir = File(context.filesDir, "pet_avatar").apply { mkdirs() }
            // Remove older avatar files so only the active one stays on disk
            avatarDir.listFiles()?.forEach { it.delete() }
            val outFile = File(avatarDir, "avatar.$ext")
            resolver.openInputStream(uri)?.use { input ->
                FileOutputStream(outFile).use { output ->
                    input.copyTo(output)
                }
            } ?: return null
            if (!outFile.isFile || outFile.length() == 0L) {
                outFile.delete()
                return null
            }
            prefs(context).edit().putString(KEY_AVATAR_PATH, outFile.absolutePath).apply()
            notifySettingsChanged(context)
            outFile
        } catch (_: Throwable) {
            null
        }
    }

    fun clearCustomAvatar(context: Context) {
        try {
            File(context.filesDir, "pet_avatar").deleteRecursively()
        } catch (_: Throwable) {
        }
        prefs(context).edit().remove(KEY_AVATAR_PATH).apply()
        notifySettingsChanged(context)
    }

    fun notifySettingsChanged(context: Context) {
        try {
            val intent = Intent(ACTION_PET_SETTINGS_CHANGED).setPackage(context.packageName)
            context.sendBroadcast(intent)
        } catch (_: Throwable) {
        }
        PetSyncBus.notifySettingsChanged()
    }

    /**
     * Pure polar-coordinate layout for the radial/fan quick menu (#27).
     * When docked on the left edge, items fan rightward (-72° to +72°).
     * When docked on the right edge, items fan leftward (108° to 252°).
     */
    fun computeRadialMenuOffsets(
        count: Int,
        radiusPx: Float,
        dockedLeft: Boolean,
    ): List<Pair<Float, Float>> {
        if (count <= 0) return emptyList()
        if (count == 1) {
            val x = if (dockedLeft) radiusPx else -radiusPx
            return listOf(x to 0f)
        }
        val startDeg = if (dockedLeft) -72.0 else 108.0
        val endDeg = if (dockedLeft) 72.0 else 252.0
        val step = (endDeg - startDeg) / (count - 1).toDouble()
        return List(count) { i ->
            val rad = (startDeg + step * i) * PI / 180.0
            val dx = (cos(rad) * radiusPx).toFloat()
            val dy = (sin(rad) * radiusPx).toFloat()
            dx to dy
        }
    }
}

/**
 * In-process sync bus bridging LinkClient -> FloatingPetService & PetScreen (#28, #92)
 * without modifying AppStateHolder.kt or shared-protocol.
 */
object PetSyncBus {
    @Volatile
    var desktopState: String = "idle"
        private set

    @Volatile
    var desktopSkinName: String = ""
        private set

    private val stateListeners = CopyOnWriteArraySet<(String, String) -> Unit>()
    private val settingsListeners = CopyOnWriteArraySet<() -> Unit>()

    fun updateDesktopState(state: String, message: String = "") {
        val cleanState = state.trim().ifEmpty { "idle" }
        desktopState = cleanState
        val trimmedMsg = message.trim()
        if (trimmedMsg.startsWith("skin:", ignoreCase = true)) {
            val skin = trimmedMsg.substringAfter(":").trim()
            if (skin.isNotEmpty()) {
                desktopSkinName = skin
            }
        }
        val skinSnapshot = desktopSkinName
        stateListeners.forEach { listener ->
            try {
                listener(cleanState, skinSnapshot)
            } catch (_: Throwable) {
            }
        }
    }

    fun addStateListener(listener: (String, String) -> Unit) {
        stateListeners.add(listener)
    }

    fun removeStateListener(listener: (String, String) -> Unit) {
        stateListeners.remove(listener)
    }

    fun addSettingsListener(listener: () -> Unit) {
        settingsListeners.add(listener)
    }

    fun removeSettingsListener(listener: () -> Unit) {
        settingsListeners.remove(listener)
    }

    fun notifySettingsChanged() {
        settingsListeners.forEach { listener ->
            try {
                listener()
            } catch (_: Throwable) {
            }
        }
    }
}
