// PhantomShade - global floating pet service
// Drag/edge-snap/double-tap gestures based on princekin-f/EasyFloat's TouchUtils:
//   - dx²+dy² < 81 counts as a tap (not a drag)
//   - TYPE_APPLICATION_OVERLAY + FLAG_NOT_FOCUSABLE | FLAG_NOT_TOUCH_MODAL
//   - ValueAnimator edge snapping + dimming after release
//
// v0.2.0: converted to a foreground service (specialUse type).
// Reason: on Android 8+, BootReceiver may only start a foreground service in the
// background; a plain Service is rejected by the system (IllegalStateException)
// -> autostart-on-boot would silently fail.
// The foreground notification is LOW importance and unobtrusive (same approach as
// the PhantomCheck floating pet).
package com.hwanshen.phantomshade.overlay

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat

/** Command bus: floating pet input -> handler registered by MainActivity (WebSocket forwarding etc.). */
object CommandBus {
    @Volatile
    var handler: ((String) -> Unit)? = null
}

class FloatingPetService : Service() {

    private lateinit var windowManager: WindowManager
    private var petView: LinearLayout? = null
    private var inputView: LinearLayout? = null
    private var lastTapAt = 0L

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        ensureChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "Please grant the 'Display over other apps' permission first", Toast.LENGTH_LONG).show()
            stopSelf()
            return START_NOT_STICKY
        }
        // Foreground service: autostart-on-boot (startForegroundService) requires
        // startForeground within 5 seconds
        try {
            startForeground(NOTIF_ID, buildNotification())
        } catch (t: Throwable) {
            // Rare cases like Android 13+ without notification permission:
            // the service still runs, the notification just does not show
        }
        if (petView == null) showPet()
        return START_NOT_STICKY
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
            .setContentText("The ghost keeps you company on your screen 👻 (tap to return to the console)")
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .setContentIntent(
                android.app.PendingIntent.getActivity(
                    this, 0,
                    Intent(this, com.hwanshen.phantomshade.MainActivity::class.java),
                    if (Build.VERSION.SDK_INT >= 23)
                        android.app.PendingIntent.FLAG_IMMUTABLE
                    else 0
                )
            )
            .build()
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun showPet() {
        // v0.4.0: persisted pet size (S/M/L from the console) + last position
        val prefs = getSharedPreferences("phantomshade", Context.MODE_PRIVATE)
        val petScale = prefs.getFloat("petScale", 1.0f)
        val (screenW, screenH) = screenBounds()
        // v0.5.0: a position saved on another orientation / resolution could put
        // the pet completely off-screen; clamp it back into view.
        val savedX = prefs.getInt("petX", 40).coerceIn(0, maxOf(0, screenW - 96))
        val savedY = prefs.getInt("petY", 240).coerceIn(0, maxOf(0, screenH - 160))
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(6, 6, 6, 6)
        }
        val pet = TextView(this).apply {
            text = "👻"
            textSize = 40f * petScale
        }
        container.addView(pet)

        val params = WindowManager.LayoutParams().apply {
            type = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            format = PixelFormat.TRANSLUCENT
            flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
            width = WindowManager.LayoutParams.WRAP_CONTENT
            height = WindowManager.LayoutParams.WRAP_CONTENT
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
                    container.alpha = 1f
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = event.rawX - downRawX
                    val dy = event.rawY - downRawY
                    if (!dragging && dx * dx + dy * dy > 81) dragging = true
                    if (dragging) {
                        // v0.5.0: clamp inside the screen so the pet cannot be
                        // dragged into a corner where it becomes unreachable.
                        val (sw, sh) = screenBounds()
                        val maxX = maxOf(0, sw - container.width)
                        val maxY = maxOf(0, sh - container.height)
                        params.x = (startPx + dx.toInt()).coerceIn(0, maxX)
                        params.y = (startPy + dy.toInt()).coerceIn(0, maxY)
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
        windowManager.addView(container, params)
    }

    /** Current screen size in pixels (WindowMetrics on API 30+, displayMetrics before). */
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
        } catch (t: Throwable) {
            fallbackScreenBounds()
        }
    }

    @Suppress("DEPRECATION")
    private fun fallbackScreenBounds(): Pair<Int, Int> {
        val dm = resources.displayMetrics
        return dm.widthPixels to dm.heightPixels
    }

    private fun handleTap() {
        val now = SystemClock.elapsedRealtime()
        if (now - lastTapAt < 320) {
            toggleCommandInput()
        } else {
            Toast.makeText(this, "Double-tap to open the command input", Toast.LENGTH_SHORT).show()
        }
        lastTapAt = now
    }

    /** After release: snap to the nearer left/right edge, dim, and remember the position (v0.4.0). */
    private fun stickToEdge(view: LinearLayout, params: WindowManager.LayoutParams) {
        val (screenW, screenH) = screenBounds()
        val target = if (params.x + view.width / 2 < screenW / 2) 0 else maxOf(0, screenW - view.width)
        params.y = params.y.coerceIn(0, maxOf(0, screenH - view.height))
        val anim = ValueAnimator.ofInt(params.x, target)
        anim.addUpdateListener { animator ->
            params.x = animator.animatedValue as Int
            windowManager.updateViewLayout(view, params)
        }
        anim.duration = 200
        anim.start()
        view.alpha = 0.45f
        // v0.4.0: persist the resting position so the pet reappears where it was left
        getSharedPreferences("phantomshade", Context.MODE_PRIVATE).edit()
            .putInt("petX", target)
            .putInt("petY", params.y)
            .apply()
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
        hideCommandInput()
        petView?.let {
            try {
                windowManager.removeView(it)
            } catch (_: Exception) {
            }
        }
        petView = null
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL_ID = "phantomshade_pet"
        private const val NOTIF_ID = 1000
    }
}
