package com.hwanshen.phantomshade.link

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.ImageFormat
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.media.ImageReader
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.view.Gravity
import android.view.Surface
import android.view.TextureView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.R
import java.util.concurrent.atomic.AtomicBoolean

/**
 * #06 Camera2 + ZXing QR code scanner Activity.
 *
 * Uses Android SDK Camera2 + TextureView + ImageReader (no CameraX boilerplate) and decodes
 * YUV luminance frames through ZXing (`com.google.zxing:core` declared in `deps_shell1.gradle`).
 * Uses reflective ZXing invocation so the module compiles cleanly even before Shell 5 merges
 * the `deps_*.gradle` loader loop into `app/build.gradle`, and degrades gracefully with a clear
 * message if the camera or ZXing runtime is unavailable.
 */
class QrScanActivity : Activity() {

    private lateinit var textureView: TextureView
    private lateinit var statusText: TextView

    private var cameraDevice: CameraDevice? = null
    private var captureSession: CameraCaptureSession? = null
    private var imageReader: ImageReader? = null
    private var bgThread: HandlerThread? = null
    private var bgHandler: Handler? = null
    private val handled = AtomicBoolean(false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
        }
        textureView = TextureView(this)
        root.addView(
            textureView,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT,
            )
        )

        val overlay = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(48, 96, 48, 64)
        }

        val title = TextView(this).apply {
            text = getString(R.string.link_qr_scan_title)
            setTextColor(Color.WHITE)
            textSize = 20f
            gravity = Gravity.CENTER
        }
        statusText = TextView(this).apply {
            text = getString(R.string.link_qr_scan_hint)
            setTextColor(Color.LTGRAY)
            textSize = 14f
            gravity = Gravity.CENTER
            setPadding(0, 16, 0, 24)
        }
        val cancelBtn = Button(this).apply {
            text = getString(R.string.common_cancel)
            setOnClickListener {
                setResult(RESULT_CANCELED)
                finish()
            }
        }
        overlay.addView(title)
        overlay.addView(statusText)
        overlay.addView(cancelBtn)

        root.addView(
            overlay,
            FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM,
            )
        )
        setContentView(root)

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            != PackageManager.PERMISSION_GRANTED
        ) {
            statusText.text = getString(R.string.link_qr_camera_denied)
            return
        }

        if (!ZxingBridge.isAvailable()) {
            statusText.text = getString(R.string.link_qr_scan_fallback)
            return
        }

        textureView.surfaceTextureListener = object : TextureView.SurfaceTextureListener {
            override fun onSurfaceTextureAvailable(surface: SurfaceTexture, width: Int, height: Int) {
                openCamera()
            }
            override fun onSurfaceTextureSizeChanged(surface: SurfaceTexture, width: Int, height: Int) {}
            override fun onSurfaceTextureDestroyed(surface: SurfaceTexture): Boolean = true
            override fun onSurfaceTextureUpdated(surface: SurfaceTexture) {}
        }
    }

    override fun onResume() {
        super.onResume()
        startBackgroundThread()
        if (textureView.isAvailable && cameraDevice == null) {
            openCamera()
        }
    }

    override fun onPause() {
        closeCamera()
        stopBackgroundThread()
        super.onPause()
    }

    private fun startBackgroundThread() {
        if (bgThread != null) return
        bgThread = HandlerThread("phantom-qr-cam").also {
            it.start()
            bgHandler = Handler(it.looper)
        }
    }

    private fun stopBackgroundThread() {
        bgThread?.quitSafely()
        runCatching { bgThread?.join(500L) }
        bgThread = null
        bgHandler = null
    }

    @Suppress("MissingPermission")
    private fun openCamera() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val manager = getSystemService(Context.CAMERA_SERVICE) as? CameraManager ?: return
        val cameraId = runCatching {
            manager.cameraIdList.firstOrNull { id ->
                val chars = manager.getCameraCharacteristics(id)
                chars.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
            } ?: manager.cameraIdList.firstOrNull()
        }.getOrNull()

        if (cameraId == null) {
            runOnUiThread { statusText.text = getString(R.string.link_qr_scan_fallback) }
            return
        }

        runCatching {
            manager.openCamera(
                cameraId,
                object : CameraDevice.StateCallback() {
                    override fun onOpened(camera: CameraDevice) {
                        cameraDevice = camera
                        startPreview(camera)
                    }

                    override fun onDisconnected(camera: CameraDevice) {
                        camera.close()
                        cameraDevice = null
                    }

                    override fun onError(camera: CameraDevice, error: Int) {
                        camera.close()
                        cameraDevice = null
                        runOnUiThread { statusText.text = getString(R.string.link_qr_scan_fallback) }
                    }
                },
                bgHandler,
            )
        }.onFailure {
            runOnUiThread { statusText.text = getString(R.string.link_qr_scan_fallback) }
        }
    }

    private fun startPreview(camera: CameraDevice) {
        val surfaceTexture = textureView.surfaceTexture ?: return
        surfaceTexture.setDefaultBufferSize(640, 480)
        val previewSurface = Surface(surfaceTexture)

        val reader = ImageReader.newInstance(640, 480, ImageFormat.YUV_420_888, 2).also { r ->
            r.setOnImageAvailableListener({ ir ->
                val image = ir.acquireLatestImage() ?: return@setOnImageAvailableListener
                try {
                    if (handled.get()) return@setOnImageAvailableListener
                    val yPlane = image.planes.firstOrNull() ?: return@setOnImageAvailableListener
                    val buf = yPlane.buffer
                    val bytes = ByteArray(buf.remaining())
                    buf.get(bytes)
                    val decoded = ZxingBridge.decodeYuv(bytes, image.width, image.height)
                    if (!decoded.isNullOrBlank() && handled.compareAndSet(false, true)) {
                        runOnUiThread {
                            setResult(RESULT_OK, Intent().putExtra(EXTRA_QR_RESULT, decoded))
                            finish()
                        }
                    }
                } finally {
                    image.close()
                }
            }, bgHandler)
        }
        imageReader = reader

        runCatching {
            @Suppress("DEPRECATION")
            camera.createCaptureSession(
                listOf(previewSurface, reader.surface),
                object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(session: CameraCaptureSession) {
                        captureSession = session
                        runCatching {
                            val req = camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                addTarget(previewSurface)
                                addTarget(reader.surface)
                            }.build()
                            session.setRepeatingRequest(req, null, bgHandler)
                        }
                    }

                    override fun onConfigureFailed(session: CameraCaptureSession) {
                        runOnUiThread { statusText.text = getString(R.string.link_qr_scan_fallback) }
                    }
                },
                bgHandler,
            )
        }
    }

    private fun closeCamera() {
        runCatching { captureSession?.close() }
        captureSession = null
        runCatching { cameraDevice?.close() }
        cameraDevice = null
        runCatching { imageReader?.close() }
        imageReader = null
    }

    companion object {
        const val EXTRA_QR_RESULT = "qr_result"
    }
}

/**
 * Runtime bridge to `com.google.zxing:core` (declared in `deps_shell1.gradle`).
 */
private object ZxingBridge {
    private val readerClass by lazy {
        runCatching { Class.forName("com.google.zxing.MultiFormatReader") }.getOrNull()
    }

    fun isAvailable(): Boolean = readerClass != null

    fun decodeYuv(yuv: ByteArray, width: Int, height: Int): String? {
        val rc = readerClass ?: return null
        return runCatching {
            val sourceCls = Class.forName("com.google.zxing.PlanarYUVLuminanceSource")
            val lumSourceCls = Class.forName("com.google.zxing.LuminanceSource")
            val binarizerCls = Class.forName("com.google.zxing.common.HybridBinarizer")
            val baseBinarizerCls = Class.forName("com.google.zxing.Binarizer")
            val bitmapCls = Class.forName("com.google.zxing.BinaryBitmap")

            val sourceCtor = sourceCls.getConstructor(
                ByteArray::class.java,
                Int::class.javaPrimitiveType,
                Int::class.javaPrimitiveType,
                Int::class.javaPrimitiveType,
                Int::class.javaPrimitiveType,
                Int::class.javaPrimitiveType,
                Int::class.javaPrimitiveType,
                Boolean::class.javaPrimitiveType,
            )
            val source = sourceCtor.newInstance(yuv, width, height, 0, 0, width, height, false)
            val binarizer = binarizerCls.getConstructor(lumSourceCls).newInstance(source)
            val bitmap = bitmapCls.getConstructor(baseBinarizerCls).newInstance(binarizer)
            val reader = rc.getDeclaredConstructor().newInstance()
            val decodeMethod = rc.getMethod("decode", bitmapCls)
            val result = decodeMethod.invoke(reader, bitmap) ?: return@runCatching null
            result.javaClass.getMethod("getText").invoke(result) as? String
        }.getOrNull()
    }
}
