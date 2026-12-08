// PhantomShade - global floating pet service (Shell 2 + Shell 5 v0.8.0 overhaul)
// - #26/#63: Custom PNG/WebP/GIF avatar with Circle / Rounded / Original clipping,
//            built-in 4 vector characters (no emoji), accent styling & lock dot.
// - #27/#79: Persisted position, continuous 50%-200% scale, idle alpha, edge peek ratio
//            (40%/60%/80%), single-tap radial menu (zero emoji), double-tap command/AI input.
// - #66: Radial Quick Note trigger & floating quick-note input synced to Room + PC.
// - #71: Persistent foreground notification with 3 quick action buttons (Show/Hide, Voice, Disconnect).
// - #74: Position lock (drag disabled, 2s long-press unlock), 600ms hold temp-hide,
//        fullscreen landscape auto-hide, and desktop remote pet.state visibility.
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
import android.content.res.Configuration
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Outline
import android.graphics.PixelFormat
import android.graphics.Point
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
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewOutlineProvider
import android.view.WindowInsets
import android.view.WindowManager
import android.view.animation.OvershootInterpolator
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.annotation.DrawableRes
import androidx.compose.ui.graphics.toArgb
import androidx.core.app.NotificationCompat
import com.hwanshen.phantomshade.MainActivity
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.data.AppDatabaseHolder
import com.hwanshen.phantomshade.data.NoteEntity
import com.hwanshen.phantomshade.service.PetNotificationActionReceiver
import com.hwanshen.phantomshade.ui.theme.AccentPreset
import com.hwanshen.phantomshade.util.ShadePrefs
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors
import kotlin.math.roundToInt

/** Command bus: floating pet overlay & widgets -> app-scoped handlers. */
object CommandBus {
    @Volatile
    var handler: ((String) -> Unit)? = null

    @Volatile
    var disconnectHandler: (() -> Unit)? = null

    @Volatile
    var quickNoteHandler: ((String) -> Unit)? = null

    @Volatile
    var openAiChatHandler: ((String) -> Unit)? = null
}

class FloatingPetService : Service() {

    private lateinit var windowManager: WindowManager
    private val mainHandler = Handler(Looper.getMainLooper())
    private val ioExecutor = Executors.newSingleThreadExecutor()

    private var petView: FrameLayout? = null
    private var petParams: WindowManager.LayoutParams? = null
    private var avatarImageView: ImageView? = null
    private var vectorAvatarView: ImageView? = null
    private var statusBadgeDot: View? = null
    private var lockBadgeView: ImageView? = null
    private var animatedDrawable: AnimatedImageDrawable? = null

    private var radialMenuView: FrameLayout? = null
    private var inputView: LinearLayout? = null
    private var quickNoteView: LinearLayout? = null
    private var lastTapAt = 0L
    private var isDocked = false

    @Volatile
    private var userTempHidden = false

    @Volatile
    private var fullscreenHidden = false

    @Volatile
    private var remoteHidden = !PetSyncBus.remoteVisible

    private var pendingLongPress: Runnable? = null

    private val prefsListener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ ->
        mainHandler.post {
            applyLiveAppearance()
            evaluateFullscreenAutoHide()
        }
    }

    private val settingsReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == PetOverlayPrefs.ACTION_PET_SETTINGS_CHANGED) {
                mainHandler.post {
                    applyLiveAppearance()
                    evaluateFullscreenAutoHide()
                }
            }
        }
    }

    private val syncStateListener: (String, String) -> Unit = { state, _ ->
        mainHandler.post { updateStateBadge(state) }
    }

    private val syncSettingsListener: () -> Unit = {
        mainHandler.post {
            applyLiveAppearance()
            evaluateFullscreenAutoHide()
        }
    }

    private val syncVisibilityListener: (Boolean) -> Unit = { visible ->
        mainHandler.post {
            remoteHidden = !visible
            recomputePetVisibility()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        activeInstance = this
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
        PetSyncBus.addVisibilityListener(syncVisibilityListener)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(
                this,
                getString(R.string.pet_overlay_perm_required),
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
        when (intent?.action) {
            ACTION_TOGGLE_VISIBILITY -> toggleTemporaryHidden()
            ACTION_REFRESH_NOTIFICATION -> refreshNotification()
            ACTION_REEVALUATE_VISIBILITY -> evaluateFullscreenAutoHide()
        }
        if (petView == null) {
            showPet()
        } else {
            applyLiveAppearance()
            evaluateFullscreenAutoHide()
        }
        return START_STICKY
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        mainHandler.post {
            evaluateFullscreenAutoHide()
        }
    }

    private fun toggleTemporaryHidden() {
        userTempHidden = !userTempHidden
        if (userTempHidden) {
            hideRadialMenu()
            hideCommandInput()
            hideQuickNoteInput()
        }
        recomputePetVisibility()
    }

    private fun recomputePetVisibility() {
        val shouldHide = userTempHidden || fullscreenHidden || remoteHidden
        if (shouldHide) {
            hideRadialMenu()
        }
        petView?.visibility = if (shouldHide) View.GONE else View.VISIBLE
        refreshNotification()
    }

    private fun evaluateFullscreenAutoHide() {
        val autoHide = PetOverlayPrefs.isAutoHideFullscreen(this)
        val isLandscape = PetOverlayPrefs.isLandscapeConfig(this)
        val fullscreen = isLandscape && detectFullscreenMetrics()
        fullscreenHidden = PetInteractionLogic.shouldAutoHideForFullscreen(
            autoHideEnabled = autoHide,
            isLandscape = isLandscape,
            isFullscreenMetrics = fullscreen,
        )
        recomputePetVisibility()
    }

    @Suppress("DEPRECATION")
    private fun detectFullscreenMetrics(): Boolean {
        return try {
            if (Build.VERSION.SDK_INT >= 30) {
                val insets = windowManager.currentWindowMetrics.windowInsets
                !insets.isVisible(WindowInsets.Type.statusBars()) ||
                    !insets.isVisible(WindowInsets.Type.navigationBars())
            } else {
                val usable = Point()
                val real = Point()
                val disp = windowManager.defaultDisplay
                disp.getSize(usable)
                disp.getRealSize(real)
                usable.x == real.x && usable.y == real.y
            }
        } catch (_: Throwable) {
            false
        }
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID,
                    getString(R.string.pet_channel_name),
                    NotificationManager.IMPORTANCE_LOW,
                ).apply { setShowBadge(false) },
            )
        }
    }

    private fun refreshNotification() {
        try {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.notify(NOTIF_ID, buildNotification())
        } catch (_: Throwable) {
        }
    }

    private fun buildNotification(): Notification {
        val linked = PetOverlayPrefs.prefs(this).getBoolean("linkConnected", false)
        val hidden = userTempHidden || fullscreenHidden || remoteHidden
        val title = getString(
            if (hidden) R.string.fg_notif_title_hidden else R.string.fg_notif_title_running,
        )
        val subtitle = getString(
            if (linked) R.string.fg_notif_subtitle_linked else R.string.fg_notif_subtitle_offline,
        )

        val piFlags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val openPending = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            },
            piFlags,
        )

        val toggleIntent = PendingIntent.getBroadcast(
            this,
            101,
            Intent(this, PetNotificationActionReceiver::class.java).setAction(
                PetNotificationActionReceiver.ACTION_TOGGLE_HIDE,
            ),
            piFlags,
        )
        val voiceIntent = PendingIntent.getBroadcast(
            this,
            102,
            Intent(this, PetNotificationActionReceiver::class.java).setAction(
                PetNotificationActionReceiver.ACTION_TRIGGER_VOICE,
            ),
            piFlags,
        )
        val disconnectIntent = PendingIntent.getBroadcast(
            this,
            103,
            Intent(this, PetNotificationActionReceiver::class.java).setAction(
                PetNotificationActionReceiver.ACTION_DISCONNECT_PC,
            ),
            piFlags,
        )

        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(title)
            .setContentText(subtitle)
            .setSmallIcon(R.drawable.ic_stat_shade)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(openPending)
            .addAction(
                R.drawable.ic_action_eye,
                getString(if (hidden) R.string.fg_action_toggle_show else R.string.fg_action_toggle_hide),
                toggleIntent,
            )
            .addAction(
                R.drawable.ic_action_mic,
                getString(R.string.fg_action_voice),
                voiceIntent,
            )

        if (linked) {
            builder.addAction(
                R.drawable.ic_action_disconnect,
                getString(R.string.fg_action_disconnect),
                disconnectIntent,
            )
        }
        return builder.build()
    }

    private fun dp(value: Float): Int =
        TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, resources.displayMetrics).roundToInt()

    private fun accentColorArgb(): Int {
        val preset = AccentPreset.fromId(ShadePrefs.getAccentPresetId(this))
        return preset.lightPrimary.toArgb()
    }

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
        val vecView = ImageView(this).apply {
            scaleType = ImageView.ScaleType.FIT_CENTER
            val pad = dp(10f)
            setPadding(pad, pad, pad, pad)
            visibility = View.VISIBLE
        }
        val badgeDot = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(stateColorFor(PetSyncBus.desktopState))
                setStroke(dp(1.5f), Color.WHITE)
            }
        }
        val lockIcon = ImageView(this).apply {
            setImageResource(R.drawable.ic_action_lock)
            setColorFilter(Color.WHITE)
            val pad = dp(2.5f)
            setPadding(pad, pad, pad, pad)
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(0xD91E293B.toInt())
                setStroke(dp(1f), accentColorArgb())
            }
            visibility = if (PetOverlayPrefs.isPositionLocked(this@FloatingPetService)) View.VISIBLE else View.GONE
        }

        container.addView(imgView, FrameLayout.LayoutParams(petSizePx, petSizePx, Gravity.CENTER))
        container.addView(vecView, FrameLayout.LayoutParams(petSizePx, petSizePx, Gravity.CENTER))
        val badgeSize = dp(12f)
        container.addView(
            badgeDot,
            FrameLayout.LayoutParams(badgeSize, badgeSize, Gravity.TOP or Gravity.END).apply {
                topMargin = dp(2f)
                marginEnd = dp(2f)
            },
        )
        val lockSize = dp(16f)
        container.addView(
            lockIcon,
            FrameLayout.LayoutParams(lockSize, lockSize, Gravity.TOP or Gravity.START).apply {
                topMargin = dp(2f)
                marginStart = dp(2f)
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
        var longPressTriggered = false
        var lastLockedToastMs = 0L

        container.setOnTouchListener { _, event ->
            val locked = PetOverlayPrefs.isPositionLocked(this@FloatingPetService)
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downRawX = event.rawX
                    downRawY = event.rawY
                    startPx = params.x
                    startPy = params.y
                    dragging = false
                    longPressTriggered = false
                    isDocked = false
                    container.alpha = 1f
                    pendingLongPress?.let { mainHandler.removeCallbacks(it) }
                    val delayMs = if (locked) {
                        PetInteractionLogic.UNLOCK_HOLD_MS
                    } else {
                        PetInteractionLogic.HIDE_LONG_PRESS_MS
                    }
                    val task = Runnable {
                        longPressTriggered = true
                        container.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                        when (PetInteractionLogic.resolveLongPressAction(locked)) {
                            LongPressResult.UNLOCK_POSITION -> {
                                PetOverlayPrefs.setPositionLocked(this@FloatingPetService, false)
                                applyLiveAppearance()
                                Toast.makeText(
                                    this@FloatingPetService,
                                    getString(R.string.pet_toast_unlocked),
                                    Toast.LENGTH_SHORT,
                                ).show()
                            }
                            LongPressResult.TEMP_HIDE -> {
                                userTempHidden = true
                                recomputePetVisibility()
                                Toast.makeText(
                                    this@FloatingPetService,
                                    getString(R.string.pet_toast_temp_hidden),
                                    Toast.LENGTH_SHORT,
                                ).show()
                            }
                        }
                    }
                    pendingLongPress = task
                    mainHandler.postDelayed(task, delayMs)
                    true
                }

                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downRawX
                    val dy = event.rawY - downRawY
                    if (dx * dx + dy * dy > 81f) {
                        pendingLongPress?.let { mainHandler.removeCallbacks(it) }
                        pendingLongPress = null
                        if (!PetInteractionLogic.canStartDrag(locked)) {
                            val now = SystemClock.elapsedRealtime()
                            if (now - lastLockedToastMs > 2_500L) {
                                lastLockedToastMs = now
                                Toast.makeText(
                                    this@FloatingPetService,
                                    getString(R.string.pet_toast_locked),
                                    Toast.LENGTH_SHORT,
                                ).show()
                            }
                            return@setOnTouchListener true
                        }
                        if (!dragging) {
                            dragging = true
                            hideRadialMenu()
                        }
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
                    pendingLongPress?.let { mainHandler.removeCallbacks(it) }
                    pendingLongPress = null
                    if (!longPressTriggered) {
                        if (dragging) stickToEdge(container, params) else handleTap()
                    }
                    true
                }

                else -> false
            }
        }

        petView = container
        petParams = params
        avatarImageView = imgView
        vectorAvatarView = vecView
        statusBadgeDot = badgeDot
        lockBadgeView = lockIcon
        windowManager.addView(container, params)
        applyLiveAppearance()
        evaluateFullscreenAutoHide()
    }

    private fun computePetSizePx(scale: Float): Int {
        val baseDp = 64f * PetOverlayPrefs.clampScale(scale)
        return dp(baseDp).coerceAtLeast(dp(32f))
    }

    /** #92 / #63 / #74: Apply scale, opacity, built-in vector/custom avatar, shape, and lock indicator live. */
    private fun applyLiveAppearance() {
        val container = petView ?: return
        val params = petParams ?: return
        val imgView = avatarImageView ?: return
        val vecView = vectorAvatarView ?: return

        val scale = PetOverlayPrefs.getScale(this)
        val sizePx = computePetSizePx(scale)
        params.width = sizePx
        params.height = sizePx
        imgView.layoutParams = FrameLayout.LayoutParams(sizePx, sizePx, Gravity.CENTER)
        vecView.layoutParams = FrameLayout.LayoutParams(sizePx, sizePx, Gravity.CENTER)

        val avatarPath = PetOverlayPrefs.getAvatarPath(this)
        val shape = PetOverlayPrefs.getAvatarShape(this)
        bindAvatarImage(imgView, vecView, avatarPath, shape)

        lockBadgeView?.visibility =
            if (PetOverlayPrefs.isPositionLocked(this)) View.VISIBLE else View.GONE

        if (isDocked) {
            container.alpha = PetOverlayPrefs.getIdleAlpha(this)
        }
        updateStateBadge(PetSyncBus.desktopState)
        try {
            windowManager.updateViewLayout(container, params)
        } catch (_: Exception) {
        }
    }

    /** #26 & #63: Render PNG/WebP/GIF with clipping or crisp tinted vector preset (zero emoji). */
    private fun bindAvatarImage(
        imgView: ImageView,
        vecView: ImageView,
        avatarPath: String?,
        shape: String,
    ) {
        animatedDrawable?.stop()
        animatedDrawable = null

        fun applyBuiltinVector() {
            val preset = PetOverlayPrefs.getBuiltinCharacter(this)
            val accent = accentColorArgb()
            vecView.setImageResource(preset.drawableRes)
            vecView.setColorFilter(Color.WHITE)
            vecView.background = GradientDrawable().apply {
                this.shape = GradientDrawable.OVAL
                setColor(0xE0121722.toInt())
                setStroke(dp(2f), accent)
            }
            imgView.setImageDrawable(null)
            imgView.visibility = View.GONE
            vecView.visibility = View.VISIBLE
        }

        if (avatarPath == null) {
            applyBuiltinVector()
            return
        }

        val file = File(avatarPath)
        if (!file.isFile) {
            applyBuiltinVector()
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
            applyBuiltinVector()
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
                imgView.scaleType = ImageView.ScaleType.FIT_CENTER
                imgView.clipToOutline = false
                imgView.outlineProvider = ViewOutlineProvider.BACKGROUND
            }
        }
        imgView.invalidateOutline()
        imgView.visibility = View.VISIBLE
        vecView.visibility = View.GONE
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
                val bounds = windowManager.maximumWindowMetrics.bounds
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

    /** #79: Single-tap opens radial menu; double-tap opens command/AI input. */
    private fun handleTap() {
        val now = SystemClock.elapsedRealtime()
        if (now - lastTapAt < 320L) {
            hideRadialMenu()
            toggleCommandInput()
        } else {
            toggleRadialMenu()
        }
        lastTapAt = now
    }

    /** #27: Snap to nearer left/right edge with peek ratio (40%/60%/80%) & idle alpha. */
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

    private data class RadialItem(
        @DrawableRes val iconRes: Int,
        val label: String,
        val onClick: () -> Unit,
    )

    /** #27 / #66 / #74 / #79: Vector-icon radial quick menu (zero emoji). */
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
        val locked = PetOverlayPrefs.isPositionLocked(this)
        val accent = accentColorArgb()

        val overlay = FrameLayout(this).apply {
            setOnClickListener { hideRadialMenu() }
        }

        val items = listOf(
            RadialItem(
                iconRes = R.drawable.ic_action_mic,
                label = getString(R.string.pet_radial_voice),
            ) {
                CommandBus.handler?.invoke("voice") ?: openMainApp()
            },
            RadialItem(
                iconRes = R.drawable.ic_action_chat,
                label = getString(R.string.pet_radial_input),
            ) {
                toggleCommandInput()
            },
            RadialItem(
                iconRes = R.drawable.ic_action_note,
                label = getString(R.string.pet_radial_note),
            ) {
                toggleQuickNoteInput()
            },
            RadialItem(
                iconRes = R.drawable.ic_action_lock,
                label = getString(if (locked) R.string.pet_radial_unlock else R.string.pet_radial_lock),
            ) {
                val nextLocked = !PetOverlayPrefs.isPositionLocked(this)
                PetOverlayPrefs.setPositionLocked(this, nextLocked)
                applyLiveAppearance()
                Toast.makeText(
                    this,
                    getString(if (nextLocked) R.string.pet_toast_locked else R.string.pet_toast_unlocked),
                    Toast.LENGTH_SHORT,
                ).show()
            },
            RadialItem(
                iconRes = R.drawable.ic_action_clip,
                label = getString(R.string.pet_radial_clipboard),
            ) {
                CommandBus.handler?.invoke("sync clipboard")
                    ?: Toast.makeText(this, getString(R.string.pet_clipboard_requested), Toast.LENGTH_SHORT).show()
            },
            RadialItem(
                iconRes = R.drawable.ic_action_eye,
                label = getString(R.string.pet_radial_hide),
            ) {
                userTempHidden = true
                recomputePetVisibility()
                Toast.makeText(this, getString(R.string.pet_toast_temp_hidden), Toast.LENGTH_SHORT).show()
            },
        )

        val radiusPx = dp(98f).toFloat()
        val btnSize = dp(54f)
        val offsets = PetOverlayPrefs.computeRadialMenuOffsets(items.size, radiusPx, dockedLeft)
        val springInterpolator = OvershootInterpolator(1.35f)

        items.forEachIndexed { idx, item ->
            val (dx, dy) = offsets[idx]
            val targetX = (petCenterX + dx - btnSize / 2f).coerceIn(dp(8f).toFloat(), (screenW - btnSize - dp(8f)).toFloat())
            val targetY = (petCenterY + dy - btnSize / 2f).coerceIn(dp(24f).toFloat(), (screenH - btnSize - dp(24f)).toFloat())

            val pill = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                background = GradientDrawable().apply {
                    shape = GradientDrawable.OVAL
                    setColor(0xEE161B28.toInt())
                    setStroke(dp(1.5f), accent)
                }
                val icon = ImageView(this@FloatingPetService).apply {
                    setImageResource(item.iconRes)
                    setColorFilter(Color.WHITE)
                }
                val labelView = TextView(this@FloatingPetService).apply {
                    text = item.label
                    textSize = 9f
                    setTextColor(Color.WHITE)
                    gravity = Gravity.CENTER
                    maxLines = 1
                }
                addView(icon, LinearLayout.LayoutParams(dp(19f), dp(19f)))
                addView(labelView, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT))

                alpha = 0f
                scaleX = 0.4f
                scaleY = 0.4f
                x = petCenterX - btnSize / 2f
                y = petCenterY - btnSize / 2f
                setOnClickListener {
                    hideRadialMenu()
                    item.onClick()
                }
            }
            overlay.addView(pill, FrameLayout.LayoutParams(btnSize, btnSize))
            pill.animate()
                .x(targetX)
                .y(targetY)
                .alpha(1f)
                .scaleX(1f)
                .scaleY(1f)
                .setStartDelay(idx * 24L)
                .setDuration(230L)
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
                },
            )
        } catch (_: Throwable) {
        }
    }

    private fun toggleCommandInput() {
        hideQuickNoteInput()
        if (inputView != null) {
            hideCommandInput()
            return
        }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
            background = GradientDrawable().apply {
                cornerRadius = dp(16f).toFloat()
                setColor(0xEE16181D.toInt())
                setStroke(dp(1f), accentColorArgb())
            }
        }
        val input = EditText(this).apply {
            hint = getString(R.string.pet_cmd_hint)
            setTextColor(Color.WHITE)
            setHintTextColor(0x88FFFFFF.toInt())
            background = null
        }
        val send = Button(this).apply { text = getString(R.string.pet_cmd_run) }
        layout.addView(input, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        layout.addView(send)

        val params = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
            width = resources.displayMetrics.widthPixels - dp(32f)
            height = WindowManager.LayoutParams.WRAP_CONTENT
            gravity = Gravity.BOTTOM or Gravity.START
            x = dp(16f)
            y = dp(48f)
            softInputMode = WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE
        }

        send.setOnClickListener {
            val cmd = input.text.toString().trim()
            if (cmd.isNotEmpty()) {
                val handler = CommandBus.handler
                if (handler != null) handler(cmd)
                else Toast.makeText(this, getString(R.string.pet_command_received, cmd), Toast.LENGTH_SHORT).show()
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

    /** #66 Radial Quick Note input bar saving directly to Room + syncing to PC. */
    private fun toggleQuickNoteInput() {
        hideCommandInput()
        if (quickNoteView != null) {
            hideQuickNoteInput()
            return
        }
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
            background = GradientDrawable().apply {
                cornerRadius = dp(16f).toFloat()
                setColor(0xEE16181D.toInt())
                setStroke(dp(1f), accentColorArgb())
            }
        }
        val input = EditText(this).apply {
            hint = getString(R.string.pet_quick_note_hint)
            setTextColor(Color.WHITE)
            setHintTextColor(0x88FFFFFF.toInt())
            background = null
        }
        val saveBtn = Button(this).apply { text = getString(R.string.pet_quick_note_save) }
        layout.addView(input, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        layout.addView(saveBtn)

        val params = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
            width = resources.displayMetrics.widthPixels - dp(32f)
            height = WindowManager.LayoutParams.WRAP_CONTENT
            gravity = Gravity.BOTTOM or Gravity.START
            x = dp(16f)
            y = dp(48f)
            softInputMode = WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE
        }

        saveBtn.setOnClickListener {
            val content = input.text.toString().trim()
            if (content.isNotEmpty()) {
                val quickHandler = CommandBus.quickNoteHandler
                if (quickHandler != null) {
                    quickHandler(content)
                } else {
                    val appCtx = applicationContext
                    ioExecutor.execute {
                        runCatching {
                            val now = System.currentTimeMillis()
                            val note = NoteEntity(
                                id = UUID.randomUUID().toString(),
                                content = content,
                                pinned = false,
                                deleted = false,
                                updatedAt = now,
                                createdAt = now,
                                syncedAt = 0L,
                            )
                            kotlinx.coroutines.runBlocking {
                                AppDatabaseHolder.db(appCtx).noteDao().upsert(note)
                            }
                        }
                    }
                }
                Toast.makeText(this, getString(R.string.pet_quick_note_saved), Toast.LENGTH_SHORT).show()
            }
            hideQuickNoteInput()
        }

        quickNoteView = layout
        windowManager.addView(layout, params)
    }

    private fun hideQuickNoteInput() {
        quickNoteView?.let {
            try {
                windowManager.removeView(it)
            } catch (_: Exception) {
            }
        }
        quickNoteView = null
    }

    override fun onDestroy() {
        if (activeInstance === this) {
            activeInstance = null
        }
        pendingLongPress?.let { mainHandler.removeCallbacks(it) }
        pendingLongPress = null
        hideRadialMenu()
        hideCommandInput()
        hideQuickNoteInput()
        animatedDrawable?.stop()
        animatedDrawable = null
        ioExecutor.shutdownNow()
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
        PetSyncBus.removeVisibilityListener(syncVisibilityListener)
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

        const val ACTION_TOGGLE_VISIBILITY = "com.hwanshen.phantomshade.overlay.ACTION_TOGGLE_VISIBILITY"
        const val ACTION_REFRESH_NOTIFICATION = "com.hwanshen.phantomshade.overlay.ACTION_REFRESH_NOTIFICATION"
        const val ACTION_REEVALUATE_VISIBILITY = "com.hwanshen.phantomshade.overlay.ACTION_REEVALUATE_VISIBILITY"

        @Volatile
        private var activeInstance: FloatingPetService? = null

        fun toggleVisibilityIfRunning(): Boolean {
            val svc = activeInstance ?: return false
            svc.mainHandler.post { svc.toggleTemporaryHidden() }
            return true
        }

        fun refreshNotificationIfRunning() {
            val svc = activeInstance ?: return
            svc.mainHandler.post { svc.refreshNotification() }
        }

        fun onConfigurationChangedIfRunning() {
            val svc = activeInstance ?: return
            svc.mainHandler.post { svc.evaluateFullscreenAutoHide() }
        }
    }
}
