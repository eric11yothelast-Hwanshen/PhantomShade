package com.hwanshen.phantomshade.link

import android.app.KeyguardManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.ApprovalPromptActivity
import com.hwanshen.phantomshade.util.ShadePrefs
import java.util.concurrent.ConcurrentHashMap

data class ActiveApprovalEntry(
    val payload: ApprovalPushPayload,
    val replyTo: String?,
    val receivedAtMs: Long,
)

/**
 * Pure-JVM single-settlement state machine for #72 remote approval requests.
 * Ensures each requestId resolves exactly once: Allow, Deny, or timeout -> "ask".
 */
class ApprovalStateMachine {
    private val active = ConcurrentHashMap<String, ActiveApprovalEntry>()

    fun register(payload: ApprovalPushPayload, replyTo: String?, nowMs: Long = System.currentTimeMillis()): Boolean {
        if (payload.requestId.isBlank()) return false
        active[payload.requestId] = ActiveApprovalEntry(payload, replyTo, nowMs)
        return true
    }

    fun get(requestId: String): ActiveApprovalEntry? = active[requestId]

    fun resolve(requestId: String, decision: String): Pair<ActiveApprovalEntry, String>? {
        val entry = active.remove(requestId) ?: return null
        val cleanDecision = when (decision.trim().lowercase()) {
            "allow", "deny", "ask" -> decision.trim().lowercase()
            else -> "ask"
        }
        return entry to cleanDecision
    }

    fun activeCount(): Int = active.size

    fun clear() = active.clear()
}

/**
 * #72 High-priority interactive approval notification coordinator:
 * - Receives `approval.push` / `approval.request` from PC
 * - Shows IMPORTANCE_HIGH notification with Allow / Deny PendingIntent actions
 * - Attaches fullScreenIntent ONLY when device is locked and setting is enabled
 * - Auto-responds with `decision = "ask"` on expiration and dismisses notification
 */
object ApprovalManager {
    const val CHANNEL_ID = "phantomshade_approval"
    const val ACTION_ALLOW = "com.hwanshen.phantomshade.approval.ACTION_ALLOW"
    const val ACTION_DENY = "com.hwanshen.phantomshade.approval.ACTION_DENY"
    const val EXTRA_REQUEST_ID = "request_id"
    const val EXTRA_TOOL_NAME = "tool_name"
    const val EXTRA_SUMMARY = "summary"
    const val EXTRA_SOURCE = "source"
    const val EXTRA_EXPIRES_AT_MS = "expires_at_ms"

    private const val NOTIF_BASE_ID = 4200
    private val stateMachine = ApprovalStateMachine()
    private val mainHandler = Handler(Looper.getMainLooper())
    private val timeoutRunnables = ConcurrentHashMap<String, Runnable>()

    @Volatile
    private var sender: ((requestId: String, decision: String, replyTo: String?) -> Boolean)? = null

    fun bindSender(callback: (requestId: String, decision: String, replyTo: String?) -> Boolean) {
        sender = callback
    }

    fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
            val channel = NotificationChannel(
                CHANNEL_ID,
                context.getString(R.string.approval_channel_name),
                NotificationManager.IMPORTANCE_HIGH,
            ).apply {
                enableVibration(true)
                setShowBadge(true)
            }
            nm.createNotificationChannel(channel)
        }
    }

    fun onApprovalReceived(
        context: Context,
        payload: ApprovalPushPayload,
        replyTo: String? = null,
    ) {
        val appCtx = context.applicationContext
        ensureChannel(appCtx)
        val now = System.currentTimeMillis()
        if (!stateMachine.register(payload, replyTo, now)) return

        val expiresInMs = payload.expiresInSec.coerceIn(5, 300) * 1000L
        val expiresAtMs = now + expiresInMs
        val notifId = notifIdFor(payload.requestId)

        val allowPi = PendingIntent.getBroadcast(
            appCtx,
            notifId * 10 + 1,
            Intent(appCtx, ApprovalActionReceiver::class.java).apply {
                action = ACTION_ALLOW
                putExtra(EXTRA_REQUEST_ID, payload.requestId)
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val denyPi = PendingIntent.getBroadcast(
            appCtx,
            notifId * 10 + 2,
            Intent(appCtx, ApprovalActionReceiver::class.java).apply {
                action = ACTION_DENY
                putExtra(EXTRA_REQUEST_ID, payload.requestId)
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val promptIntent = Intent(appCtx, ApprovalPromptActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(EXTRA_REQUEST_ID, payload.requestId)
            putExtra(EXTRA_TOOL_NAME, payload.toolName)
            putExtra(EXTRA_SUMMARY, payload.summary)
            putExtra(EXTRA_SOURCE, payload.source)
            putExtra(EXTRA_EXPIRES_AT_MS, expiresAtMs)
        }
        val promptPi = PendingIntent.getActivity(
            appCtx,
            notifId * 10 + 3,
            promptIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val builder = NotificationCompat.Builder(appCtx, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_shade)
            .setContentTitle(appCtx.getString(R.string.approval_notif_title, payload.toolName))
            .setContentText(payload.summary.ifBlank { payload.source })
            .setStyle(NotificationCompat.BigTextStyle().bigText(payload.summary))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_CALL)
            .setAutoCancel(true)
            .setContentIntent(promptPi)
            .addAction(0, appCtx.getString(R.string.approval_btn_allow), allowPi)
            .addAction(0, appCtx.getString(R.string.approval_btn_deny), denyPi)

        // Lock-screen fullScreenIntent strictly only while keyguard is locked
        val km = appCtx.getSystemService(Context.KEYGUARD_SERVICE) as? KeyguardManager
        val isLocked = km?.isKeyguardLocked == true
        if (isLocked && ShadePrefs.isApprovalLockScreenEnabled(appCtx)) {
            builder.setFullScreenIntent(promptPi, true)
        }

        runCatching {
            NotificationManagerCompat.from(appCtx).notify(notifId, builder.build())
        }

        timeoutRunnables.remove(payload.requestId)?.let { mainHandler.removeCallbacks(it) }
        val timeoutTask = Runnable {
            timeoutRunnables.remove(payload.requestId)
            resolve(appCtx, payload.requestId, "ask")
        }
        timeoutRunnables[payload.requestId] = timeoutTask
        mainHandler.postDelayed(timeoutTask, expiresInMs)
    }

    fun resolve(context: Context, requestId: String, decision: String): Boolean {
        val resolved = stateMachine.resolve(requestId, decision) ?: return false
        timeoutRunnables.remove(requestId)?.let { mainHandler.removeCallbacks(it) }
        runCatching {
            NotificationManagerCompat.from(context.applicationContext).cancel(notifIdFor(requestId))
        }
        val (entry, cleanDecision) = resolved
        return sender?.invoke(entry.payload.requestId, cleanDecision, entry.replyTo) ?: false
    }

    fun isPending(requestId: String): Boolean = stateMachine.get(requestId) != null

    private fun notifIdFor(requestId: String): Int =
        NOTIF_BASE_ID + (requestId.hashCode() and 0x0FFF)
}
