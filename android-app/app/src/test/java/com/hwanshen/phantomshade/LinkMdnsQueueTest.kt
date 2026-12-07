package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.link.MdnsResolveQueue
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #64 / #07 / #77 Serial mDNS resolve queue & error code diagnostic tests.
 */
class LinkMdnsQueueTest {

    @Test
    fun threeConcurrentServicesResolveSequentiallyWithoutAlreadyActive() {
        val dispatched = mutableListOf<String>()
        val queue = MdnsResolveQueue<String>(
            keyOf = { it },
            dispatchResolve = { svc -> dispatched.add(svc) },
        )

        // Simulate 3 onServiceFound callbacks arriving simultaneously
        queue.enqueue("Desktop-A")
        queue.enqueue("Desktop-B")
        queue.enqueue("Desktop-C")

        // Only the first service may be actively resolving
        assertEquals(listOf("Desktop-A"), dispatched)
        assertTrue(queue.isBusy())
        assertEquals(2, queue.pendingCount())

        // Finish 1st -> 2nd dispatches
        queue.onResolveFinished()
        assertEquals(listOf("Desktop-A", "Desktop-B"), dispatched)
        assertEquals(1, queue.pendingCount())

        // Finish 2nd -> 3rd dispatches
        queue.onResolveFinished()
        assertEquals(listOf("Desktop-A", "Desktop-B", "Desktop-C"), dispatched)
        assertEquals(0, queue.pendingCount())

        // Finish 3rd -> idle
        queue.onResolveFinished()
        assertFalse(queue.isBusy())
    }

    @Test
    fun serviceLostRemovesPendingEntry() {
        val dispatched = mutableListOf<String>()
        val queue = MdnsResolveQueue<String>(keyOf = { it }, dispatchResolve = { dispatched.add(it) })
        queue.enqueue("Desktop-1")
        queue.enqueue("Desktop-2")
        queue.enqueue("Desktop-3")

        queue.removeByKey("Desktop-2")
        queue.onResolveFinished()
        assertEquals(listOf("Desktop-1", "Desktop-3"), dispatched)
    }

    @Test
    fun errorCodesTranslateToReadableDiagnostics() {
        val msg0 = MdnsResolveQueue.describeErrorCode(MdnsResolveQueue.FAILURE_INTERNAL_ERROR)
        val msg3 = MdnsResolveQueue.describeErrorCode(MdnsResolveQueue.FAILURE_ALREADY_ACTIVE)
        val msg4 = MdnsResolveQueue.describeErrorCode(MdnsResolveQueue.FAILURE_MAX_LIMIT)
        assertTrue(msg0.contains("0"))
        assertTrue(msg3.contains("3"))
        assertTrue(msg4.contains("4"))
    }
}
