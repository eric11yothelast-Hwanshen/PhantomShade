package com.hwanshen.phantomshade.link

import java.util.ArrayDeque

/**
 * Pure, testable serial resolution queue for Android NsdManager (#07, #77).
 *
 * Prevents `NsdManager.FAILURE_ALREADY_ACTIVE (3)` by ensuring only one resolve
 * operation is in flight at any time. Subsequent `enqueue()` calls wait until
 * `onResolveFinished()` is invoked.
 */
class MdnsResolveQueue<T>(
    private val keyOf: (T) -> String,
    private val dispatchResolve: (T) -> Unit,
) {
    private val pending = ArrayDeque<T>()
    private val queuedKeys = HashSet<String>()
    private var activeKey: String? = null

    @Synchronized
    fun enqueue(item: T) {
        val key = keyOf(item)
        if (key == activeKey || queuedKeys.contains(key)) return
        if (activeKey == null) {
            activeKey = key
            dispatchResolve(item)
        } else {
            queuedKeys.add(key)
            pending.addLast(item)
        }
    }

    @Synchronized
    fun onResolveFinished() {
        val next = pending.pollFirst()
        if (next != null) {
            val key = keyOf(next)
            queuedKeys.remove(key)
            activeKey = key
            dispatchResolve(next)
        } else {
            activeKey = null
        }
    }

    @Synchronized
    fun removeByKey(key: String) {
        if (!queuedKeys.remove(key)) return
        val iter = pending.iterator()
        while (iter.hasNext()) {
            if (keyOf(iter.next()) == key) {
                iter.remove()
                break
            }
        }
    }

    @Synchronized
    fun clear() {
        pending.clear()
        queuedKeys.clear()
        activeKey = null
    }

    @Synchronized
    fun pendingCount(): Int = pending.size

    @Synchronized
    fun isBusy(): Boolean = activeKey != null

    companion object {
        const val FAILURE_INTERNAL_ERROR = 0
        const val FAILURE_ALREADY_ACTIVE = 3
        const val FAILURE_MAX_LIMIT = 4

        /**
         * #77 Translate Android NsdManager error codes into user-readable diagnostics.
         */
        fun describeErrorCode(errorCode: Int): String = when (errorCode) {
            FAILURE_INTERNAL_ERROR ->
                "mDNS internal network error ($errorCode) — Wi-Fi may block Multicast"
            FAILURE_ALREADY_ACTIVE ->
                "mDNS resolve already active or AP isolated ($errorCode)"
            FAILURE_MAX_LIMIT ->
                "mDNS max concurrent requests reached ($errorCode) — try again shortly"
            else ->
                "mDNS resolve failed (code $errorCode) — Wi-Fi/AP may block Multicast"
        }
    }
}
