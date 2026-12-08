package com.hwanshen.phantomshade.link

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * #72 Handles Allow / Deny notification action taps for desktop agent approvals.
 */
class ApprovalActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val requestId = intent.getStringExtra(ApprovalManager.EXTRA_REQUEST_ID)?.trim().orEmpty()
        if (requestId.isEmpty()) return
        val decision = when (intent.action) {
            ApprovalManager.ACTION_ALLOW -> "allow"
            ApprovalManager.ACTION_DENY -> "deny"
            else -> return
        }
        ApprovalManager.resolve(context.applicationContext, requestId, decision)
    }
}
