// PhantomShade - global floating pet service (Shell 2 overhaul)
// - #26: Custom PNG/WebP/GIF avatar (ImageDecoder + AnimatedImageDrawable on API 28+,
//        BitmapFactory fallback on API 26-27) with Circle / Rounded / Original clipping,
//        fallback 👽 Emoji when unset.
// - #27: Persisted position, continuous 50%-200% scale, idle alpha, edge peek ratio
//        (40%/60%/80%), and single-tap radial/fan quick menu with spring/overshoot motion.
// - #28: Live desktop state badge dot & short label synced via PetSyncBus.
// - #79: Single-tap opens radial menu (no more "Double-tap" Toast spam); double-tap opens input.
// - #80: onStartCommand returns START_STICKY so the service recovers cleanly when killed.
// - #92: Live BroadcastReceiver + SharedPreferences listener updates running overlay immediately.
package com.hwanshen.phantomshade.overlay

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.SharedPreferences
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Outline
import android.graphics.PixelFormat
import android.graphics.drawable.AnimatedImageDrawable
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewOutlineProvider
import android.view.WindowManager
import android.view.animation.OvershootInterpolator
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import java.io.File
import kotlin.math.roundToInt

/** Command bus: floating pet input -> handler registered by MainActivity (WebSocket forwarding etc.). */
object CommandBus {
    @Volatile
    var handler: ((String) -> Unit)? = null
}

class FloatingPetService : Service() {

    private lateinit var windowManager: WindowManager
    private val mainHandler = Handler(Looper.getMainLooper())

    private var petView: FrameLayout? = null
    private var petParams: WindowManager.LayoutParams? = null
    private var avatarImageView: ImageView? = null
    private var emojiTextView: TextView? = null
    private var statusBadgeDot: View? = null
    private var animatedDrawable: AnimatedImageDrawable? = null

    private var radialMenuView: FrameLayout? = null
    private var inputView: LinearLayout? = null
    private var lastTapAt = 0L
    private var isDocked = false

    private val prefsListener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ ->
        mainHandler.post { applyLiveAppearance() }
    }

    private val settingsReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == PetOverlayPrefs.ACTION_PET_SETTINGS_CHANGED) {
                mainHandler.post { applyLiveAppearance() }
            }
        }
    }

    private val syncStateListener: (String, String) -> Unit = { state, _ ->
        mainHandler.post { updateStateBadge(state) }
    }

    private val syncSettingsListener: () -> Unit = {
        mainHandler.post { applyLiveAppearance() }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        ensureChannel()
        PetOverlayPrefs.prefs(this).registerOnSharedPreferenceChangeListener(prefsListener)
        val filter = IntentFilter(PetOverlayPrefs.ACTION_PET_SETTINGS_CHANGED)
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(settingsReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("UnspecifiedRegisterReceiverFlag")
            registerReceiver(settingsReceiver, filter)
        }
        PetSyncBus.addStateListener(syncStateListener)
        PetSyncBus.addSettingsListener(syncSettingsListener)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(
                this,
                "Please grant the 'Display over other apps' permission first",
                Toast.LENGTH_LONG,
            ).show()
            stopSelf()
            return START_NOT_STICKY
        }
        try {
            startForeground(NOTIF_ID, buildNotification())
        } catch (_: Throwable) {
            // Android 13+ without notification permission: service still runs.
        }
        if (petView == null) {
            showPet()
        } else {
            applyLiveAppearance()
        }
        // #80: START_STICKY so Android automatically recreates the floating pet after process kill.
        return START_STICKY
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID, "Floating pet", NotificationManager.IMPORTANCE_LOW
                ).apply { setShowBadge(false) }
            )
        }
    }

    private fun buildNotification(): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("PhantomShade floating pet running")
            .setContentText("Tap to return to PhantomShade")
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .setContentIntent(
                PendingIntent.getActivity(
                    this,
                    0,
                    Intent(this, MainActivity::class.java),
                    if (Build.VERSION.SDK_INT >= 23) PendingIntent.FLAG_IMMUTABLE else 0,
                )
            )
            .build()
    }

    private fun dp(value: Float): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, resources.displayMetrics).roundToInt()

    @SuppressLint("ClickableViewAccessibility")
    private fun showPet() {
        val prefs = PetOverlayPrefs.prefs(this)
        val (screenW, screenH) = screenBounds()
        val petSizePx = computePetSizePx(PetOverlayPrefs.getScale(this))

        val savedX = prefs.getInt(PetOverlayPrefs.KEY_PET_X, 24)
            .coerceIn(-petSizePx, maxOf(0, screenW - 24))
        val savedY = prefs.getInt(PetOverlayPrefs.KEY_PET_Y, 240)
            .coerceIn(0, maxOf(0, screenH - petSizePx))

        val container = FrameLayout(this)

        val imgView = ImageView(this).apply {
            scaleType = ImageView.ScaleType.CENTER_CROP
            visibility = View.GONE
        }
        val emojiView = TextView(this).apply {
            text = "👽"
            gravity = Gravity.CENTER
            visibility = View.VISIBLE
        }
        val badgeDot = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(stateColorFor(PetSyncBus.desktopState))
                setStroke(dp(1.5f), Color.WHITE)
            }
        }

        container.addView(imgView, FrameLayout.LayoutParams(petSizePx, petSizePx, Gravity.CENTER))
        container.addView(emojiView, FrameLayout.LayoutParams(petSizePx, petSizePx, Gravity.CENTER))
        val badgeSize = dp(12f)
        container.addView(
            badgeDot,
            FrameLayout.LayoutParams(badgeSize, badgeSize, Gravity.TOP or Gravity.END).apply {
                topMargin = dp(2f)
                marginEnd = dp(2f)
            },
        )

        val params = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
            width = petSizePx
            height = petSizePx
            gravity = Gravity.TOP or Gravity.START
            x = savedX
            y = savedY
        }

        var downRawX = 0f
        var downRawY = 0f
        var startPx = 0
        var startPy = 0
        var dragging = false

        container.setOnTouchListener { _, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downRawX = event.rawX
                    downRawY = event.rawY
                    startPx = params.x
                    startPy = params.y
                    dragging = false
                    isDocked = false
                    container.alpha = 1f
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downRawX
                    val dy = event.rawY - downRawY
                    if (!dragging && dx * dx + dy * dy > 81) {
                        dragging = true
                        hideRadialMenu()
                    }
                    if (dragging) {
                        val (sw, sh) = screenBounds()
                        val w = params.width.coerceAtLeast(1)
                        val h = params.height.coerceAtLeast(1)
                        params.x = (startPx + dx.toInt()).coerceIn(-w / 2, maxOf(0, sw - w / 2))
                        params.y = (startPy + dy.toInt()).coerceIn(0, maxOf(0, sh - h))
                        windowManager.updateViewLayout(container, params)
                    }
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    if (dragging) stickToEdge(container, params) else handleTap()
                    true
                }
                else -> false
            }
        }

        petView = container
        petParams = params
        avatarImageView = imgView
        emojiTextView = emojiView
        statusBadgeDot = badgeDot
        windowManager.addView(container, params)
        applyLiveAppearance()
    }

    private fun computePetSizePx(scale: Float): Int {
        val baseDp = 64f * PetOverlayPrefs.clampScale(scale)
        return dp(baseDp).coerceAtLeast(dp(32f))
    }

    /** #92: Immediately apply size, opacity, avatar image, shape clipping, and badge without restarting. */
    private fun applyLiveAppearance() {
        val container = petView ?: return
        val params = petParams ?: return
        val imgView = avatarImageView ?: return
        val emojiView = emojiTextView ?: return

        val scale = PetOverlayPrefs.getScale(this)
        val sizePx = computePetSizePx(scale)
        params.width = sizePx
        params.height = sizePx
        imgView.layoutParams = FrameLayout.LayoutParams(sizePx, sizePx, Gravity.CENTER)
        emojiView.layoutParams = FrameLayout.LayoutParams(sizePx, sizePx, Gravity.CENTER)
        emojiView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 36f * scale)

        val avatarPath = PetOverlayPrefs.getAvatarPath(this)
        val shape = PetOverlayPrefs.getAvatarShape(this)
        bindAvatarImage(imgView, emojiView, avatarPath, shape)

        if (isDocked) {
            container.alpha = PetOverlayPrefs.getIdleAlpha(this)
        }
        updateStateBadge(PetSyncBus.desktopState)
        try {
            windowManager.updateViewLayout(container, params)
        } catch (_: Exception) {
        }
    }

    /** #26: Render PNG/WebP/GIF from filesDir with Circle / Rounded / Original clipping, or fallback 👽. */
    private fun bindAvatarImage(
        imgView: ImageView,
        emojiView: TextView,
        avatarPath: String?,
        shape: String,
    ) {
        animatedDrawable?.stop()
        animatedDrawable = null

        if (avatarPath == null) {
            imgView.setImageDrawable(null)
            imgView.visibility = View.GONE
            emojiView.visibility = View.VISIBLE
            return
        }

        val file = File(avatarPath)
        if (!file.isFile) {
            imgView.visibility = View.GONE
            emojiView.visibility = View.VISIBLE
            return
        }

        val loaded = try {
            if (Build.VERSION.SDK_INT >= 28) {
                val source = ImageDecoder.createSource(file)
                val drawable = ImageDecoder.decodeDrawable(source)
                imgView.setImageDrawable(drawable)
                if (drawable is AnimatedImageDrawable) {
                    drawable.repeatCount = AnimatedImageDrawable.REPEAT_INFINITE
                    drawable.start()
                    animatedDrawable = drawable
                }
                true
            } else {
                val bmp = BitmapFactory.decodeFile(file.absolutePath)
                if (bmp != null) {
                    imgView.setImageBitmap(bmp)
                    true
                } else {
                    false
                }
            }
        } catch (_: Throwable) {
            false
        }

        if (!loaded) {
            imgView.visibility = View.GONE
            emojiView.visibility = View.VISIBLE
            return
        }

        when (shape) {
            PetOverlayPrefs.SHAPE_CIRCLE -> {
                imgView.scaleType = ImageView.ScaleType.CENTER_CROP
                imgView.clipToOutline = true
                imgView.outlineProvider = object : ViewOutlineProvider() {
                    override fun getOutline(view: View, outline: Outline) {
                        outline.setOval(0, 0, view.width, view.height)
                    }
                }
            }
            PetOverlayPrefs.SHAPE_ROUNDED -> {
                imgView.scaleType = ImageView.ScaleType.CENTER_CROP
                imgView.clipToOutline = true
                val radiusPx = dp(16f).toFloat()
                imgView.outlineProvider = object : ViewOutlineProvider() {
                    override fun getOutline(view: View, outline: Outline) {
                        outline.setRoundRect(0, 0, view.width, view.height, radiusPx)
                    }
                }
            }
            else -> {
                // Original aspect ratio with transparent background preserved
                imgView.scaleType = ImageView.ScaleType.FIT_CENTER
                imgView.clipToOutline = false
                imgView.outlineProvider = ViewOutlineProvider.BACKGROUND
            }
        }
        imgView.invalidateOutline()
        imgView.visibility = View.VISIBLE
        emojiView.visibility = View.GONE
    }

    private fun updateStateBadge(state: String) {
        val dot = statusBadgeDot ?: return
        val bg = dot.background as? GradientDrawable ?: return
        bg.setColor(stateColorFor(state))
        dot.invalidate()
    }

    private fun stateColorFor(state: String): Int = when (state.lowercase()) {
        "thinking" -> 0xFFFBBF24.toInt()
        "coding" -> 0xFF34D399.toInt()
        "building" -> 0xFFFB923C.toInt()
        "listening" -> 0xFF22D3EE.toInt()
        "processing" -> 0xFFF472B6.toInt()
        "error" -> 0xFFF87171.toInt()
        "done" -> 0xFFA78BFA.toInt()
        "sleeping" -> 0xFF818CF8.toInt()
        else -> 0xFF60A5FA.toInt()
    }

    private fun screenBounds(): Pair<Int, Int> {
        return try {
            if (Build.VERSION.SDK_INT >= 30) {
                val wm = getSystemService(WindowManager::class.java)
                val bounds = wm.maximumWindowMetrics.bounds
                if (bounds.width() > 0 && bounds.height() > 0) {
                    bounds.width() to bounds.height()
                } else {
                    fallbackScreenBounds()
                }
            } else {
                fallbackScreenBounds()
            }
        } catch (_: Throwable) {
            fallbackScreenBounds()
        }
    }

    @Suppress("DEPRECATION")
    private fun fallbackScreenBounds(): Pair<Int, Int> {
        val dm = resources.displayMetrics
        return dm.widthPixels to dm.heightPixels
    }

    /** #79: Single-tap opens radial menu; double-tap opens command input (no Toast spam). */
    private fun handleTap() {
        val now = SystemClock.elapsedRealtime()
        if (now - lastTapAt < 320) {
            hideRadialMenu()
            toggleCommandInput()
        } else {
            toggleRadialMenu()
        }
        lastTapAt = now
    }

    /** #27: Snap to nearer left/right edge with configured peek ratio (40%/60%/80%) & idle alpha. */
    private fun stickToEdge(view: View, params: WindowManager.LayoutParams) {
        val (screenW, screenH) = screenBounds()
        val w = params.width.coerceAtLeast(dp(48f))
        val h = params.height.coerceAtLeast(dp(48f))
        val peekRatio = PetOverlayPrefs.getEdgePeekRatio(this)
        val hiddenPart = (w * (1f - peekRatio)).roundToInt()
        val dockLeft = params.x + w / 2 < screenW / 2
        val targetX = if (dockLeft) -hiddenPart else (screenW - w + hiddenPart)
        params.y = params.y.coerceIn(0, maxOf(0, screenH - h))

        val anim = ValueAnimator.ofInt(params.x, targetX)
        anim.addUpdateListener { animator ->
            params.x = animator.animatedValue as Int
            try {
                windowManager.updateViewLayout(view, params)
            } catch (_: Exception) {
            }
        }
        anim.duration = 220
        anim.start()
        isDocked = true
        view.alpha = PetOverlayPrefs.getIdleAlpha(this)

        PetOverlayPrefs.prefs(this).edit()
            .putInt(PetOverlayPrefs.KEY_PET_X, targetX)
            .putInt(PetOverlayPrefs.KEY_PET_Y, params.y)
            .apply()
    }

    /** #27 & #79: Radial/fan quick menu with spring-like overshoot animation. */
    private fun toggleRadialMenu() {
        if (radialMenuView != null) {
            hideRadialMenu()
            return
        }
        val params = petParams ?: return
        val (screenW, screenH) = screenBounds()
        val petW = params.width.coerceAtLeast(dp(48f))
        val petH = params.height.coerceAtLeast(dp(48f))
        val petCenterX = (params.x + petW / 2).coerceIn(dp(24f), screenW - dp(24f))
        val petCenterY = (params.y + petH / 2).coerceIn(dp(48f), screenH - dp(48f))
        val dockedLeft = petCenterX < screenW / 2

        val overlay = FrameLayout(this).apply {
            setOnClickListener { hideRadialMenu() }
        }

        val items = listOf(
            "🎙️\n${getString(R.string.pet_radial_voice)}" to {
                CommandBus.handler?.invoke("voice")
                    ?: openMainApp()
            },
            "⌨️\n${getString(R.string.pet_radial_input)}" to {
                toggleCommandInput()
            },
            "📡\n${getString(R.string.pet_radial_find_pc)}" to {
                openMainApp()
            },
            "📋\n${getString(R.string.pet_radial_clipboard)}" to {
                CommandBus.handler?.invoke("sync clipboard")
                    ?: Toast.makeText(this, "Clipboard sync requested", Toast.LENGTH_SHORT).show()
            },
            "🙈\n${getString(R.string.pet_radial_hide)}" to {
                stopSelf()
            },
        )

        val radiusPx = dp(92f).toFloat()
        val btnSize = dp(52f)
        val offsets = PetOverlayPrefs.computeRadialMenuOffsets(items.size, radiusPx, dockedLeft)
        val springInterpolator = OvershootInterpolator(1.35f)

        items.forEachIndexed { idx, (label, action) ->
            val (dx, dy) = offsets[idx]
            val targetX = (petCenterX + dx - btnSize / 2f).coerceIn(dp(8f).toFloat(), (screenW - btnSize - dp(8f)).toFloat())
            val targetY = (petCenterY + dy - btnSize / 2f).coerceIn(dp(24f).toFloat(), (screenH - btnSize - dp(24f)).toFloat())

            val btn = TextView(this).apply {
                text = label
                textSize = 10f
                setTextColor(Color.WHITE)
                gravity = Gravity.CENTER
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(0xEE1E293B.toInt())
                    setStroke(dp(1.5f), 0xFF60A5FA.toInt())
                }
                alpha = 0f
                scaleX = 0.4f
                scaleY = 0.4f
                x = petCenterX - btnSize / 2f
                y = petCenterY - btnSize / 2f
                setOnClickListener {
                    hideRadialMenu()
                    action()
                }
            }
            overlay.addView(btn, FrameLayout.LayoutParams(btnSize, btnSize))
            btn.animate()
                .x(targetX)
                .y(targetY)
                .alpha(1f)
                .scaleX(1f)
                .scaleY(1f)
                .setStartDelay(idx * 28L)
                .setDuration(240L)
                .setInterpolator(springInterpolator)
                .start()
        }

        val menuParams = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
            width = WindowManager.LayoutParams.MATCH_PARENT
            height = WindowManager.LayoutParams.MATCH_PARENT
            gravity = Gravity.TOP or Gravity.START
        }

        radialMenuView = overlay
        windowManager.addView(overlay, menuParams)
    }

    private fun hideRadialMenu() {
        radialMenuView?.let {
            try {
                windowManager.removeView(it)
            } catch (_: Exception) {
            }
        }
        radialMenuView = null
    }

    private fun openMainApp() {
        try {
            startActivity(
                Intent(this, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                }
            )
        } catch (_: Throwable) {
        }
    }

    private fun toggleCommandInput() {
        if (inputView != null) {
            hideCommandInput()
            return
        }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(12, 12, 12, 12)
            background = GradientDrawable().apply {
                cornerRadius = 16f
                setColor(0xEE16181D.toInt())
            }
        }
        val input = EditText(this).apply {
            hint = "Type a command..."
            setTextColor(Color.WHITE)
            setHintTextColor(0x88FFFFFF.toInt())
            background = null
        }
        val send = Button(this).apply { text = "Run" }
        layout.addView(input, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        layout.addView(send)

        val params = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
            width = resources.displayMetrics.widthPixels - 64
            height = WindowManager.LayoutParams.WRAP_CONTENT
            gravity = Gravity.BOTTOM or Gravity.START
            x = 32
            y = 64
            softInputMode = WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE
        }

        send.setOnClickListener {
            val cmd = input.text.toString().trim()
            if (cmd.isNotEmpty()) {
                val handler = CommandBus.handler
                if (handler != null) handler(cmd)
                else Toast.makeText(this, "Command received: $cmd", Toast.LENGTH_SHORT).show()
            }
            hideCommandInput()
        }

        inputView = layout
        windowManager.addView(layout, params)
    }

    private fun hideCommandInput() {
        inputView?.let {
            try {
                windowManager.removeView(it)
            } catch (_: Exception) {
            }
        }
        inputView = null
    }

    override fun onDestroy() {
        hideRadialMenu()
        hideCommandInput()
        animatedDrawable?.stop()
        animatedDrawable = null
        try {
            PetOverlayPrefs.prefs(this).unregisterOnSharedPreferenceChangeListener(prefsListener)
        } catch (_: Exception) {
        }
        try {
            unregisterReceiver(settingsReceiver)
        } catch (_: Exception) {
        }
        PetSyncBus.removeStateListener(syncStateListener)
        PetSyncBus.removeSettingsListener(syncSettingsListener)
        petView?.let {
            try {
                windowManager.removeView(it)
            } catch (_: Exception) {
            }
        }
        petView = null
        petParams = null
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL_ID = "phantomshade_pet"
        private const val NOTIF_ID = 1000
    }
}
