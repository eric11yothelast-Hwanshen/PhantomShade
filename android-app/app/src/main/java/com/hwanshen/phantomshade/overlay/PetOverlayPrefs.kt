package com.hwanshen.phantomshade.overlay

import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.res.Configuration
import android.net.Uri
import android.webkit.MimeTypeMap
import androidx.annotation.DrawableRes
import androidx.annotation.StringRes
import com.hwanshen.phantomshade.R
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.CopyOnWriteArraySet
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** #63 Built-in vector character presets for the Android floating pet (matching desktop styles). */
enum class PetCharacterPreset(
    val id: String,
    @DrawableRes val drawableRes: Int,
    @StringRes val labelRes: Int,
) {
    GHOST("ghost", R.drawable.ic_pet_ghost, R.string.pet_char_ghost),
    NEKO("neko", R.drawable.ic_pet_neko, R.string.pet_char_neko),
    BOT("bot", R.drawable.ic_pet_bot, R.string.pet_char_bot),
    SLIME("slime", R.drawable.ic_pet_slime, R.string.pet_char_slime);

    companion object {
        fun fromId(id: String?): PetCharacterPreset =
            entries.firstOrNull { it.id == id?.trim()?.lowercase() } ?: GHOST
    }
}

enum class LongPressResult {
    UNLOCK_POSITION,
    TEMP_HIDE,
}

/**
 * Pure-JVM interaction & visibility policy for #74 floating pet gestures & fullscreen auto-hide.
 */
object PetInteractionLogic {
    const val UNLOCK_HOLD_MS = 2_000L
    const val HIDE_LONG_PRESS_MS = 600L

    fun canStartDrag(positionLocked: Boolean): Boolean = !positionLocked

    fun resolveLongPressAction(positionLocked: Boolean): LongPressResult =
        if (positionLocked) LongPressResult.UNLOCK_POSITION else LongPressResult.TEMP_HIDE

    fun shouldAutoHideForFullscreen(
        autoHideEnabled: Boolean,
        isLandscape: Boolean,
        isFullscreenMetrics: Boolean,
    ): Boolean = autoHideEnabled && isLandscape && isFullscreenMetrics
}

/**
 * SharedPreferences keys, avatar file helpers, radial menu polar math,
 * and cross-component sync bus (#26, #27, #28, #63, #74, #92).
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
    const val KEY_LOCK_POSITION = "petLockPosition"
    const val KEY_AUTO_HIDE_FULLSCREEN = "petAutoHideFullscreen"
    const val KEY_BUILTIN_CHARACTER = "petBuiltinCharacter"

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

    fun isPositionLocked(context: Context): Boolean =
        prefs(context).getBoolean(KEY_LOCK_POSITION, false)

    fun setPositionLocked(context: Context, locked: Boolean) {
        prefs(context).edit().putBoolean(KEY_LOCK_POSITION, locked).apply()
        notifySettingsChanged(context)
    }

    fun isAutoHideFullscreen(context: Context): Boolean =
        prefs(context).getBoolean(KEY_AUTO_HIDE_FULLSCREEN, true)

    fun setAutoHideFullscreen(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_AUTO_HIDE_FULLSCREEN, enabled).apply()
        notifySettingsChanged(context)
    }

    fun getBuiltinCharacter(context: Context): PetCharacterPreset =
        PetCharacterPreset.fromId(prefs(context).getString(KEY_BUILTIN_CHARACTER, PetCharacterPreset.GHOST.id))

    fun setBuiltinCharacter(context: Context, preset: PetCharacterPreset) {
        prefs(context).edit().putString(KEY_BUILTIN_CHARACTER, preset.id).apply()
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

    fun isLandscapeConfig(context: Context): Boolean =
        context.resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE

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
 * In-process sync bus bridging LinkClient -> FloatingPetService & PetScreen (#28, #74, #92).
 */
object PetSyncBus {
    @Volatile
    var desktopState: String = "idle"
        private set

    @Volatile
    var desktopSkinName: String = ""
        private set

    @Volatile
    var remoteVisible: Boolean = true
        private set

    @Volatile
    var desktopSkinThumbBase64: String = ""
        private set

    private val stateListeners = CopyOnWriteArraySet<(String, String) -> Unit>()
    private val settingsListeners = CopyOnWriteArraySet<() -> Unit>()
    private val visibilityListeners = CopyOnWriteArraySet<(Boolean) -> Unit>()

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
            runCatching { listener(cleanState, skinSnapshot) }
        }
    }

    fun updateRemoteVisibility(visible: Boolean) {
        remoteVisible = visible
        visibilityListeners.forEach { listener ->
            runCatching { listener(visible) }
        }
    }

    fun updateDesktopSkinThumb(skinId: String, name: String, thumbBase64: String) {
        if (name.isNotBlank()) desktopSkinName = name
        else if (skinId.isNotBlank()) desktopSkinName = skinId
        if (thumbBase64.isNotBlank()) desktopSkinThumbBase64 = thumbBase64
        val st = desktopState
        val skin = desktopSkinName
        stateListeners.forEach { listener ->
            runCatching { listener(st, skin) }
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

    fun addVisibilityListener(listener: (Boolean) -> Unit) {
        visibilityListeners.add(listener)
    }

    fun removeVisibilityListener(listener: (Boolean) -> Unit) {
        visibilityListeners.remove(listener)
    }

    fun notifySettingsChanged() {
        settingsListeners.forEach { listener ->
            runCatching { listener() }
        }
    }
}
