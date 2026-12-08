package com.hwanshen.phantomshade.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.media.ExifInterface
import android.net.Uri
import android.util.LruCache
import androidx.compose.foundation.Canvas as ComposeCanvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.PetOverlayPrefs
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * #63 Pet avatar picker, EXIF-aware downsampler, square/circle cropper (ported from PhantomCheck).
 */
object AssistantAvatarHelper {
    private const val AVATAR_OUTPUT_SIZE = 256
    private const val AVATAR_DECODE_TARGET = 512

    private val cacheLock = Any()
    private val bitmapCache = object : LruCache<String, ImageBitmap>(1) {}

    enum class CropMask { CIRCLE, SQUARE }

    data class CropTransform(
        val finalScale: Float,
        val scaledW: Float,
        val scaledH: Float,
        val maxDx: Float,
        val maxDy: Float,
        val dx: Float,
        val dy: Float,
    )

    /** Pure-JVM coordinate solver shared by preview Canvas and final cropped output. */
    fun computeCropTransform(
        srcW: Float,
        srcH: Float,
        viewportSize: Float,
        zoomScale: Float,
        offsetXNorm: Float,
        offsetYNorm: Float,
    ): CropTransform {
        val safeSrcW = srcW.coerceAtLeast(1f)
        val safeSrcH = srcH.coerceAtLeast(1f)
        val safeViewport = viewportSize.coerceAtLeast(1f)
        val safeZoom = zoomScale.coerceIn(1f, 4f)
        val baseScale = safeViewport / min(safeSrcW, safeSrcH)
        val finalScale = baseScale * safeZoom
        val scaledW = safeSrcW * finalScale
        val scaledH = safeSrcH * finalScale
        val maxDx = ((scaledW - safeViewport) / 2f).coerceAtLeast(0f)
        val maxDy = ((scaledH - safeViewport) / 2f).coerceAtLeast(0f)
        val clampedX = if (maxDx > 0f) offsetXNorm.coerceIn(-1f, 1f) else 0f
        val clampedY = if (maxDy > 0f) offsetYNorm.coerceIn(-1f, 1f) else 0f
        val dx = (safeViewport - scaledW) / 2f + clampedX * maxDx
        val dy = (safeViewport - scaledH) / 2f + clampedY * maxDy
        return CropTransform(
            finalScale = finalScale,
            scaledW = scaledW,
            scaledH = scaledH,
            maxDx = maxDx,
            maxDy = maxDy,
            dx = dx,
            dy = dy,
        )
    }

    fun calculateAvatarInSampleSize(
        rawWidth: Int,
        rawHeight: Int,
        targetMax: Int = AVATAR_DECODE_TARGET,
    ): Int {
        var inSampleSize = 1
        val safeTarget = targetMax.coerceAtLeast(128)
        if (rawWidth > safeTarget || rawHeight > safeTarget) {
            while ((rawWidth / inSampleSize) > safeTarget || (rawHeight / inSampleSize) > safeTarget) {
                inSampleSize *= 2
            }
        }
        return inSampleSize.coerceAtLeast(1)
    }

    fun isAnimatedGif(ctx: Context, uri: Uri): Boolean {
        val mime = ctx.contentResolver.getType(uri)?.lowercase().orEmpty()
        if (mime.contains("gif")) return true
        return uri.toString().lowercase().endsWith(".gif")
    }

    private fun readExifOrientation(appCtx: Context, uri: Uri): Int = runCatching {
        appCtx.contentResolver.openInputStream(uri)?.use { stream ->
            ExifInterface(stream).getAttributeInt(
                ExifInterface.TAG_ORIENTATION,
                ExifInterface.ORIENTATION_NORMAL,
            )
        } ?: ExifInterface.ORIENTATION_NORMAL
    }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)

    internal fun applyExifOrientation(bitmap: Bitmap, orientation: Int): Bitmap {
        val matrix = Matrix()
        when (orientation) {
            ExifInterface.ORIENTATION_ROTATE_90 -> matrix.postRotate(90f)
            ExifInterface.ORIENTATION_ROTATE_180 -> matrix.postRotate(180f)
            ExifInterface.ORIENTATION_ROTATE_270 -> matrix.postRotate(270f)
            ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> matrix.postScale(-1f, 1f)
            ExifInterface.ORIENTATION_FLIP_VERTICAL -> matrix.postScale(1f, -1f)
            ExifInterface.ORIENTATION_TRANSPOSE -> {
                matrix.postRotate(90f)
                matrix.postScale(-1f, 1f)
            }
            ExifInterface.ORIENTATION_TRANSVERSE -> {
                matrix.postRotate(270f)
                matrix.postScale(-1f, 1f)
            }
            else -> return bitmap
        }
        val rotated = Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
        if (rotated !== bitmap && !bitmap.isRecycled) {
            bitmap.recycle()
        }
        return rotated
    }

    private fun decodeSampledStreamWithOomFallback(appCtx: Context, uri: Uri, initialSampleSize: Int): Bitmap? {
        var sample = initialSampleSize.coerceAtLeast(1)
        repeat(3) {
            try {
                val opts = BitmapFactory.Options().apply {
                    inSampleSize = sample
                    inPreferredConfig = Bitmap.Config.ARGB_8888
                }
                val opened = appCtx.contentResolver.openInputStream(uri) ?: return null
                var bmp: Bitmap? = null
                opened.use { stream -> bmp = BitmapFactory.decodeStream(stream, null, opts) }
                if (bmp != null) return bmp
            } catch (_: OutOfMemoryError) {
                trimMemory()
                sample *= 2
            }
        }
        return null
    }

    suspend fun decodePreviewBitmapFromUri(ctx: Context, uri: Uri): Result<Bitmap> = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        try {
            val orientation = readExifOrientation(appCtx, uri)
            val boundsOpts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            val openedBounds = appCtx.contentResolver.openInputStream(uri)
                ?: return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_open_failed)))
            openedBounds.use { stream -> BitmapFactory.decodeStream(stream, null, boundsOpts) }
            if (boundsOpts.outWidth <= 0 || boundsOpts.outHeight <= 0) {
                return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_invalid_bounds)))
            }
            val sampleSize = calculateAvatarInSampleSize(boundsOpts.outWidth, boundsOpts.outHeight, AVATAR_DECODE_TARGET)
            val decoded = decodeSampledStreamWithOomFallback(appCtx, uri, sampleSize)
                ?: return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_decode_failed)))
            Result.success(applyExifOrientation(decoded, orientation))
        } catch (e: CancellationException) {
            throw e
        } catch (e: OutOfMemoryError) {
            trimMemory()
            Result.failure(IllegalStateException(appCtx.getString(R.string.img_oom_failed, e.message ?: "OOM")))
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    /**
     * Save cropped static avatar (256x256 PNG preserving transparency) to `filesDir/pet_avatar/avatar.png`
     * and update [PetOverlayPrefs] synchronously. For GIF URIs, preserves animated frames via raw copy.
     */
    suspend fun savePetAvatarFromUri(
        ctx: Context,
        uri: Uri,
        zoomScale: Float = 1f,
        offsetXNorm: Float = 0f,
        offsetYNorm: Float = 0f,
        preferredShape: String = PetOverlayPrefs.SHAPE_CIRCLE,
    ): Result<File> = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        try {
            if (isAnimatedGif(appCtx, uri)) {
                val copied = PetOverlayPrefs.copyUriToInternalAvatar(appCtx, uri)
                    ?: return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_write_failed)))
                PetOverlayPrefs.setAvatarShape(appCtx, preferredShape)
                return@withContext Result.success(copied)
            }

            val decoded = decodePreviewBitmapFromUri(appCtx, uri).getOrElse { return@withContext Result.failure(it) }
            val cropped = try {
                renderSquareCroppedAvatar(
                    source = decoded,
                    outputSize = AVATAR_OUTPUT_SIZE,
                    zoomScale = zoomScale.coerceIn(1f, 4f),
                    offsetXNorm = offsetXNorm.coerceIn(-1f, 1f),
                    offsetYNorm = offsetYNorm.coerceIn(-1f, 1f),
                )
            } finally {
                if (!decoded.isRecycled) decoded.recycle()
            }

            val avatarDir = File(appCtx.filesDir, "pet_avatar").apply { mkdirs() }
            avatarDir.listFiles()?.forEach { it.delete() }
            val outFile = File(avatarDir, "avatar.png")
            val tmpFile = File(avatarDir, "avatar.png.tmp")
            try {
                FileOutputStream(tmpFile).use { fos ->
                    if (!cropped.compress(Bitmap.CompressFormat.PNG, 100, fos)) {
                        runCatching { tmpFile.delete() }
                        return@withContext Result.failure(IllegalStateException(appCtx.getString(R.string.img_write_failed)))
                    }
                    fos.flush()
                    runCatching { fos.fd.sync() }
                }
                if (!tmpFile.renameTo(outFile)) {
                    tmpFile.copyTo(outFile, overwrite = true)
                    runCatching { tmpFile.delete() }
                }
            } catch (e: Exception) {
                runCatching { tmpFile.delete() }
                throw e
            } finally {
                if (!cropped.isRecycled) cropped.recycle()
            }

            PetOverlayPrefs.prefs(appCtx).edit()
                .putString(PetOverlayPrefs.KEY_AVATAR_PATH, outFile.absolutePath)
                .putString(PetOverlayPrefs.KEY_AVATAR_SHAPE, preferredShape)
                .apply()
            PetOverlayPrefs.notifySettingsChanged(appCtx)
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

    private fun renderSquareCroppedAvatar(
        source: Bitmap,
        outputSize: Int,
        zoomScale: Float,
        offsetXNorm: Float,
        offsetYNorm: Float,
    ): Bitmap {
        val out = Bitmap.createBitmap(outputSize, outputSize, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
        val transform = computeCropTransform(
            srcW = source.width.toFloat(),
            srcH = source.height.toFloat(),
            viewportSize = outputSize.toFloat(),
            zoomScale = zoomScale,
            offsetXNorm = offsetXNorm,
            offsetYNorm = offsetYNorm,
        )
        val matrix = Matrix().apply {
            postScale(transform.finalScale, transform.finalScale)
            postTranslate(transform.dx, transform.dy)
        }
        canvas.drawBitmap(source, matrix, paint)
        return out
    }

    fun trimMemory() {
        synchronized(cacheLock) {
            bitmapCache.evictAll()
        }
    }
}

/**
 * #63 Interactive Square / Circle Avatar Cropper Dialog (ported from PhantomCheck AssistantAvatarCropDialog).
 */
@Composable
fun AssistantAvatarCropDialog(
    uri: Uri,
    initialShape: String = PetOverlayPrefs.SHAPE_CIRCLE,
    onDismiss: () -> Unit,
    onLoadError: (String) -> Unit,
    onConfirmCrop: (zoomScale: Float, offsetXNorm: Float, offsetYNorm: Float, selectedShape: String) -> Unit,
) {
    val ctx = LocalContext.current
    var previewBitmap by remember(uri) { mutableStateOf<ImageBitmap?>(null) }
    var isLoading by remember(uri) { mutableStateOf(true) }
    var zoomScale by remember(uri) { mutableFloatStateOf(1f) }
    var offsetXNorm by remember(uri) { mutableFloatStateOf(0f) }
    var offsetYNorm by remember(uri) { mutableFloatStateOf(0f) }
    var boxSize by remember { mutableStateOf(IntSize.Zero) }
    var mask by remember(uri) {
        mutableStateOf(
            if (initialShape == PetOverlayPrefs.SHAPE_CIRCLE) {
                AssistantAvatarHelper.CropMask.CIRCLE
            } else {
                AssistantAvatarHelper.CropMask.SQUARE
            },
        )
    }

    val loadFailedFallback = stringResource(R.string.img_decode_failed)
    LaunchedEffect(uri) {
        isLoading = true
        val res = AssistantAvatarHelper.decodePreviewBitmapFromUri(ctx, uri)
        res.fold(
            onSuccess = { bmp ->
                previewBitmap = bmp.asImageBitmap()
                isLoading = false
            },
            onFailure = { err ->
                isLoading = false
                onLoadError(err.message ?: loadFailedFallback)
                onDismiss()
            },
        )
    }

    val maskOptions = listOf(
        stringResource(R.string.pet_avatar_crop_circle),
        stringResource(R.string.pet_avatar_crop_square),
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                text = stringResource(R.string.pet_avatar_crop_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.Bold,
            )
        },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text(
                    text = stringResource(R.string.pet_avatar_crop_hint),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                SegmentedSelector(
                    options = maskOptions,
                    selectedIndex = if (mask == AssistantAvatarHelper.CropMask.CIRCLE) 0 else 1,
                    onSelect = { idx ->
                        mask = if (idx == 0) {
                            AssistantAvatarHelper.CropMask.CIRCLE
                        } else {
                            AssistantAvatarHelper.CropMask.SQUARE
                        }
                    },
                )
                Box(
                    modifier = Modifier
                        .size(216.dp)
                        .aspectRatio(1f)
                        .clip(RoundedCornerShape(16.dp))
                        .background(Color.Black.copy(alpha = 0.85f))
                        .onSizeChanged { boxSize = it }
                        .pointerInput(uri, previewBitmap) {
                            detectTransformGestures { _, pan, zoom, _ ->
                                val newZoom = (zoomScale * zoom).coerceIn(1f, 3.5f)
                                zoomScale = newZoom
                                val img = previewBitmap ?: return@detectTransformGestures
                                val viewport = min(boxSize.width, boxSize.height).coerceAtLeast(1).toFloat()
                                val t = AssistantAvatarHelper.computeCropTransform(
                                    srcW = img.width.toFloat(),
                                    srcH = img.height.toFloat(),
                                    viewportSize = viewport,
                                    zoomScale = newZoom,
                                    offsetXNorm = offsetXNorm,
                                    offsetYNorm = offsetYNorm,
                                )
                                offsetXNorm = if (t.maxDx > 0f) {
                                    (offsetXNorm + (pan.x / t.maxDx)).coerceIn(-1f, 1f)
                                } else {
                                    0f
                                }
                                offsetYNorm = if (t.maxDy > 0f) {
                                    (offsetYNorm + (pan.y / t.maxDy)).coerceIn(-1f, 1f)
                                } else {
                                    0f
                                }
                            }
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    if (isLoading) {
                        CircularProgressIndicator()
                    } else {
                        previewBitmap?.let { img ->
                            val primaryColor = MaterialTheme.colorScheme.primary
                            ComposeCanvas(modifier = Modifier.fillMaxSize()) {
                                val viewport = min(size.width, size.height).coerceAtLeast(1f)
                                val t = AssistantAvatarHelper.computeCropTransform(
                                    srcW = img.width.toFloat(),
                                    srcH = img.height.toFloat(),
                                    viewportSize = viewport,
                                    zoomScale = zoomScale,
                                    offsetXNorm = offsetXNorm,
                                    offsetYNorm = offsetYNorm,
                                )
                                drawImage(
                                    image = img,
                                    dstOffset = IntOffset(t.dx.roundToInt(), t.dy.roundToInt()),
                                    dstSize = IntSize(
                                        t.scaledW.roundToInt().coerceAtLeast(1),
                                        t.scaledH.roundToInt().coerceAtLeast(1),
                                    ),
                                )
                                val strokePx = 2.5.dp.toPx()
                                if (mask == AssistantAvatarHelper.CropMask.CIRCLE) {
                                    val radius = size.minDimension / 2f - 4.dp.toPx()
                                    drawCircle(
                                        color = primaryColor,
                                        radius = radius,
                                        center = Offset(size.width / 2f, size.height / 2f),
                                        style = Stroke(width = strokePx),
                                    )
                                } else {
                                    val pad = 4.dp.toPx()
                                    drawRoundRect(
                                        color = primaryColor,
                                        topLeft = Offset(pad, pad),
                                        size = Size(size.width - pad * 2f, size.height - pad * 2f),
                                        cornerRadius = CornerRadius(18.dp.toPx(), 18.dp.toPx()),
                                        style = Stroke(width = strokePx),
                                    )
                                }
                            }
                        }
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(
                        text = stringResource(R.string.pet_avatar_crop_zoom),
                        style = MaterialTheme.typography.labelMedium,
                    )
                    Slider(
                        value = zoomScale,
                        onValueChange = {
                            val clamped = it.coerceIn(1f, 3.5f)
                            zoomScale = clamped
                            previewBitmap?.let { img ->
                                val viewport = min(boxSize.width, boxSize.height).coerceAtLeast(1).toFloat()
                                val t = AssistantAvatarHelper.computeCropTransform(
                                    srcW = img.width.toFloat(),
                                    srcH = img.height.toFloat(),
                                    viewportSize = viewport,
                                    zoomScale = clamped,
                                    offsetXNorm = offsetXNorm,
                                    offsetYNorm = offsetYNorm,
                                )
                                if (t.maxDx <= 0f) offsetXNorm = 0f
                                if (t.maxDy <= 0f) offsetYNorm = 0f
                            }
                        },
                        valueRange = 1f..3.5f,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = {
                            zoomScale = 1f
                            offsetXNorm = 0f
                            offsetYNorm = 0f
                        },
                    ) {
                        Text(stringResource(R.string.pet_avatar_crop_reset))
                    }
                }
            }
        },
        confirmButton = {
            Button(
                enabled = !isLoading && previewBitmap != null,
                onClick = {
                    val chosenShape = if (mask == AssistantAvatarHelper.CropMask.CIRCLE) {
                        PetOverlayPrefs.SHAPE_CIRCLE
                    } else {
                        PetOverlayPrefs.SHAPE_ROUNDED
                    }
                    onConfirmCrop(zoomScale, offsetXNorm, offsetYNorm, chosenShape)
                },
            ) {
                Text(stringResource(R.string.pet_avatar_crop_apply))
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text(stringResource(R.string.common_cancel))
            }
        },
    )
}
