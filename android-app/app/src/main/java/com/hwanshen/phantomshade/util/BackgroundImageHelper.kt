package com.hwanshen.phantomshade.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.ExifInterface
import android.net.Uri
import android.util.Log
import android.util.LruCache
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import com.hwanshen.phantomshade.R
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream

/**
 * #62 Safe custom App background image helper (ported from PhantomCheck BackgroundImageHelper):
 * - Bounds-first inSampleSize downsampling + OOM fallback
 * - ExifInterface orientation normalization
 * - Atomic `.tmp` -> fsync -> rename write to `filesDir/backgrounds/global.jpg`
 * - LruCache(1) bitmap cache for fast compose reads
 */
object BackgroundImageHelper {
    private const val TAG = "ShadeBackground"
    private const val FILE_NAME = "global.jpg"

    private val cacheLock = Any()
    private val bitmapCache = object : LruCache<String, ImageBitmap>(1) {}
    private val ioScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    fun backgroundDir(ctx: Context): File =
        File(ctx.applicationContext.filesDir, "backgrounds")

    fun backgroundFile(ctx: Context): File =
        File(backgroundDir(ctx), FILE_NAME)

    fun resolveBackgroundFile(ctx: Context): File? =
        if (ShadePrefs.hasCustomBackground(ctx)) backgroundFile(ctx) else null

    fun calculateInSampleSize(rawWidth: Int, rawHeight: Int, reqWidth: Int, reqHeight: Int): Int {
        var inSampleSize = 1
        val targetMax = maxOf(reqWidth, reqHeight).coerceAtLeast(1080)
        if (rawWidth > targetMax || rawHeight > targetMax) {
            while ((rawWidth / inSampleSize) > targetMax || (rawHeight / inSampleSize) > targetMax) {
                inSampleSize *= 2
            }
        }
        return inSampleSize.coerceAtLeast(1)
    }

    private fun readExifOrientation(appCtx: Context, uri: Uri): Int = runCatching {
        appCtx.contentResolver.openInputStream(uri)?.use { stream ->
            ExifInterface(stream).getAttributeInt(
                ExifInterface.TAG_ORIENTATION,
                ExifInterface.ORIENTATION_NORMAL,
            )
        } ?: ExifInterface.ORIENTATION_NORMAL
    }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)

    private fun writeBitmapAtomically(dir: File, outFile: File, bitmap: Bitmap): Boolean {
        if (!dir.exists()) dir.mkdirs()
        val tmpFile = File(dir, "${outFile.name}.tmp")
        return try {
            FileOutputStream(tmpFile).use { fos ->
                if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 86, fos)) {
                    runCatching { tmpFile.delete() }
                    return false
                }
                fos.flush()
                runCatching { fos.fd.sync() }
            }
            if (!tmpFile.renameTo(outFile)) {
                tmpFile.copyTo(outFile, overwrite = true)
                runCatching { tmpFile.delete() }
            }
            true
        } catch (e: Exception) {
            runCatching { tmpFile.delete() }
            throw e
        }
    }

    private fun decodeSampledWithOomFallback(appCtx: Context, uri: Uri, initialSample: Int): Bitmap? {
        var sample = initialSample.coerceAtLeast(1)
        repeat(3) {
            try {
                val opts = BitmapFactory.Options().apply {
                    inSampleSize = sample
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                }
                val stream = appCtx.contentResolver.openInputStream(uri) ?: return null
                var bmp: Bitmap? = null
                stream.use { bmp = BitmapFactory.decodeStream(it, null, opts) }
                if (bmp != null) return bmp
            } catch (_: OutOfMemoryError) {
                trimMemory()
                sample *= 2
            }
        }
        return null
    }

    suspend fun saveBackgroundFromUri(ctx: Context, uri: Uri): Result<File> = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        try {
            val orientation = readExifOrientation(appCtx, uri)
            val dm = appCtx.resources.displayMetrics
            val reqW = dm.widthPixels.coerceAtLeast(1080)
            val reqH = dm.heightPixels.coerceAtLeast(1920)

            val boundsOpts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            val openedBounds = appCtx.contentResolver.openInputStream(uri)
                ?: return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_open_failed)))
            openedBounds.use { stream ->
                BitmapFactory.decodeStream(stream, null, boundsOpts)
            }
            if (boundsOpts.outWidth <= 0 || boundsOpts.outHeight <= 0) {
                return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_invalid_bounds)))
            }

            val sampleSize = calculateInSampleSize(boundsOpts.outWidth, boundsOpts.outHeight, reqW, reqH)
            val rawDecoded = decodeSampledWithOomFallback(appCtx, uri, sampleSize)
                ?: return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_decode_failed)))
            val decoded = AssistantAvatarHelper.applyExifOrientation(rawDecoded, orientation)

            val dir = backgroundDir(appCtx)
            val outFile = backgroundFile(appCtx)
            try {
                if (!writeBitmapAtomically(dir, outFile, decoded)) {
                    return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_write_failed)))
                }
            } finally {
                if (!decoded.isRecycled) decoded.recycle()
            }

            ShadePrefs.setHasCustomBackground(appCtx, true)
            trimMemory()
            Result.success(outFile)
        } catch (e: CancellationException) {
            throw e
        } catch (e: OutOfMemoryError) {
            trimMemory()
            Result.failure(IllegalStateException(appCtx.getString(R.string.img_oom_failed, e.message ?: "OOM")))
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    fun removeBackground(ctx: Context) {
        val appCtx = ctx.applicationContext
        ShadePrefs.setHasCustomBackground(appCtx, false)
        trimMemory()
        ioScope.launch {
            runCatching {
                val f = backgroundFile(appCtx)
                if (f.exists()) f.delete()
                val tmp = File(backgroundDir(appCtx), "${f.name}.tmp")
                if (tmp.exists()) tmp.delete()
            }
        }
    }

    suspend fun loadBackgroundBitmap(
        file: File,
        targetW: Int,
        targetH: Int,
    ): ImageBitmap? = withContext(Dispatchers.IO) {
        val reqW = targetW.coerceAtLeast(360)
        val reqH = targetH.coerceAtLeast(640)
        try {
            if (!file.exists() || file.length() <= 0L) return@withContext null
            val key = "${file.absolutePath}:${file.lastModified()}:${reqW}x${reqH}"
            synchronized(cacheLock) {
                bitmapCache.get(key)?.let { return@withContext it }
            }
            val boundsOpts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(file.absolutePath, boundsOpts)
            if (boundsOpts.outWidth <= 0 || boundsOpts.outHeight <= 0) return@withContext null

            var sample = calculateInSampleSize(boundsOpts.outWidth, boundsOpts.outHeight, reqW, reqH)
            var bmp: Bitmap? = null
            repeat(3) {
                if (bmp == null) {
                    try {
                        val decodeOpts = BitmapFactory.Options().apply {
                            inSampleSize = sample
                            inPreferredConfig = Bitmap.Config.ARGB_8888
                        }
                        bmp = BitmapFactory.decodeFile(file.absolutePath, decodeOpts)
                    } catch (_: OutOfMemoryError) {
                        trimMemory()
                        sample *= 2
                    }
                }
            }
            val loaded = bmp ?: return@withContext null
            val img = loaded.asImageBitmap()
            synchronized(cacheLock) {
                bitmapCache.put(key, img)
            }
            img
        } catch (e: CancellationException) {
            throw e
        } catch (e: Throwable) {
            Log.w(TAG, "loadBackgroundBitmap failed: ${e.javaClass.simpleName}")
            trimMemory()
            null
        }
    }

    fun trimMemory() {
        synchronized(cacheLock) {
            bitmapCache.evictAll()
        }
    }
}
