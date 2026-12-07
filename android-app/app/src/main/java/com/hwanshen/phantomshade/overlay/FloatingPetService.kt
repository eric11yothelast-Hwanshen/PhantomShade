// 幻影 PhantomShade — 全域懸浮精靈服務
// 拖拽/貼邊/雙擊手勢參考 princekin-f/EasyFloat 的 TouchUtils：
//   - dx²+dy² < 81 視為點擊（非拖拽）
//   - TYPE_APPLICATION_OVERLAY + FLAG_NOT_FOCUSABLE | FLAG_NOT_TOUCH_MODAL
//   - 鬆手後 ValueAnimator 貼邊吸附 + 半透明化
//
// v0.2.0：改為前哨服務（Foreground Service，specialUse 型）。
// 原因：BootReceiver 開機自啟在 Android 8+ 只允許背景啟動「前哨服務」，
// 純 Service 會被系統拒絕（IllegalStateException）→ 開機自啟靜默失敗。
// 前哨通知為 LOW 重要度、常駐不干擾（幻訊懸浮精靈同款做法）。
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

/** 指令匯流排：懸浮精靈輸入框 → MainActivity 註冊的處理器（WebSocket 轉發等）。 */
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
            Toast.makeText(this, "請先授予「顯示在其他應用程式上層」權限", Toast.LENGTH_LONG).show()
            stopSelf()
            return START_NOT_STICKY
        }
        // 前哨服務：開機自啟（startForegroundService）要求 5 秒內必須 startForeground
        try {
            startForeground(NOTIF_ID, buildNotification())
        } catch (t: Throwable) {
            // Android 13+ 未授權通知等少見情境：服務仍可運作，通知不顯示
        }
        if (petView == null) showPet()
        return START_NOT_STICKY
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID, "懸浮精靈", NotificationManager.IMPORTANCE_LOW
                ).apply { setShowBadge(false) }
            )
        }
    }

    private fun buildNotification(): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("幻影懸浮精靈運行中")
            .setContentText("幽靈在桌面上陪著你 👻（點通知回到主控台）")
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
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(6, 6, 6, 6)
        }
        val pet = TextView(this).apply {
            text = "👻"
            textSize = 40f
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
            x = 40
            y = 240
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
                        params.x = startPx + dx.toInt()
                        params.y = startPy + dy.toInt()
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

    private fun handleTap() {
        val now = SystemClock.elapsedRealtime()
        if (now - lastTapAt < 320) {
            toggleCommandInput()
        } else {
            Toast.makeText(this, "雙擊喚出指令輸入框", Toast.LENGTH_SHORT).show()
        }
        lastTapAt = now
    }

    /** 鬆手貼邊：吸附至較近的左右邊緣並半透明化。 */
    private fun stickToEdge(view: LinearLayout, params: WindowManager.LayoutParams) {
        val screenW = resources.displayMetrics.widthPixels
        val target = if (params.x + view.width / 2 < screenW / 2) 0 else screenW - view.width
        val anim = ValueAnimator.ofInt(params.x, target)
        anim.addUpdateListener { animator ->
            params.x = animator.animatedValue as Int
            windowManager.updateViewLayout(view, params)
        }
        anim.duration = 200
        anim.start()
        view.alpha = 0.45f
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
            hint = "對幻影說指令…"
            setTextColor(Color.WHITE)
            setHintTextColor(0x88FFFFFF.toInt())
            background = null
        }
        val send = Button(this).apply { text = "執行" }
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
                else Toast.makeText(this, "已接收指令：$cmd", Toast.LENGTH_SHORT).show()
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
