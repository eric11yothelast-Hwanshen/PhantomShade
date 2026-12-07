package com.hwanshen.phantomshade

import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.ui.AppStateLogic
import com.hwanshen.phantomshade.voice.DownloadCancelledException
import com.hwanshen.phantomshade.voice.DownloadTransport
import com.hwanshen.phantomshade.voice.ModelDownloader
import com.hwanshen.phantomshade.voice.ModelKind
import com.hwanshen.phantomshade.voice.ModelSpec
import com.hwanshen.phantomshade.voice.Sha256MismatchException
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean

/**
 * #33, #38, #64, #89, #93 pure-JVM JUnit tests for ModelDownloader (resume & sha256)
 * and AppStateLogic (service running check & 200-cap linkEvents).
 */
class VoiceModelDownloaderAndStateTest {

    private fun sha256Hex(bytes: ByteArray): String {
        val md = MessageDigest.getInstance("SHA-256")
        return md.digest(bytes).joinToString("") { "%02x".format(it) }
    }

    @Test
    fun modelDownloaderResumesHttp206AndVerifiesSha256() {
        val dir = Files.createTempDirectory("ps-models-resume").toFile()
        try {
            val fullPayload = "hello-sherpa-onnx-model-binary-content".toByteArray()
            val expectedSha = sha256Hex(fullPayload)
            val prefixLen = 10

            // Pre-populate .part file to trigger HTTP Range resume
            File(dir, "silero_vad.onnx.part").writeBytes(fullPayload.copyOfRange(0, prefixLen))

            var observedRangeStart = -1L
            val transport = object : DownloadTransport {
                override fun open(url: String, rangeStart: Long): DownloadTransport.Response {
                    observedRangeStart = rangeStart
                    val remaining = fullPayload.copyOfRange(rangeStart.toInt(), fullPayload.size)
                    return DownloadTransport.Response(
                        statusCode = 206,
                        contentLength = remaining.size.toLong(),
                        stream = ByteArrayInputStream(remaining),
                    )
                }
            }

            val spec = ModelSpec(
                id = "vad-test",
                displayName = "Test VAD",
                archiveName = "silero_vad.onnx",
                url = "https://example.invalid/silero_vad.onnx",
                sha256 = expectedSha,
                sizeBytes = fullPayload.size.toLong(),
                kind = ModelKind.VAD,
                singleFile = true,
            )

            val dl = ModelDownloader(dir, transport)
            val rec = dl.download(spec)
            assertEquals(prefixLen.toLong(), observedRangeStart)
            assertEquals(expectedSha, rec.sha256)
            assertTrue(File(rec.path).isFile)
            assertEquals(fullPayload.size.toLong(), File(rec.path).length())
            assertNotNull(dl.getInstalled("vad-test"))

            dl.deleteModel("vad-test")
            assertNull(dl.getInstalled("vad-test"))
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun modelDownloaderRejectsSha256MismatchAndCleansPartFile() {
        val dir = Files.createTempDirectory("ps-models-badsha").toFile()
        try {
            val payload = "corrupted-bytes".toByteArray()
            val transport = object : DownloadTransport {
                override fun open(url: String, rangeStart: Long): DownloadTransport.Response {
                    return DownloadTransport.Response(200, payload.size.toLong(), ByteArrayInputStream(payload))
                }
            }
            val spec = ModelSpec(
                id = "vad-bad",
                displayName = "Bad VAD",
                archiveName = "silero_vad.onnx",
                url = "https://example.invalid/silero_vad.onnx",
                sha256 = "0000000000000000000000000000000000000000000000000000000000000000",
                sizeBytes = payload.size.toLong(),
                kind = ModelKind.VAD,
                singleFile = true,
            )
            val dl = ModelDownloader(dir, transport)
            try {
                dl.download(spec)
                fail("Expected Sha256MismatchException")
            } catch (_: Sha256MismatchException) {
                assertFalse(File(dir, "silero_vad.onnx.part").exists())
                assertFalse(File(dir, "silero_vad.onnx").exists())
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun modelDownloaderSupportsCancellation() {
        val dir = Files.createTempDirectory("ps-models-cancel").toFile()
        try {
            val payload = ByteArray(1024) { 1 }
            val transport = object : DownloadTransport {
                override fun open(url: String, rangeStart: Long): DownloadTransport.Response {
                    return DownloadTransport.Response(200, payload.size.toLong(), ByteArrayInputStream(payload))
                }
            }
            val spec = ModelSpec(
                id = "vad-cancel",
                displayName = "Cancel VAD",
                archiveName = "silero_vad.onnx",
                url = "https://example.invalid/silero_vad.onnx",
                sha256 = "",
                sizeBytes = payload.size.toLong(),
                kind = ModelKind.VAD,
                singleFile = true,
            )
            val dl = ModelDownloader(dir, transport)
            try {
                dl.download(spec, cancelFlag = AtomicBoolean(true))
                fail("Expected DownloadCancelledException")
            } catch (_: DownloadCancelledException) {
                // expected
            }
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun linkEventsCappedAt200AndTrimsTail() {
        val list = mutableListOf<String>()
        for (i in 1..250) {
            AppStateLogic.prependCapped(list, "event-$i")
        }
        assertEquals(AppStateLogic.MAX_LINK_EVENTS, list.size)
        assertEquals("event-250", list.first())
        assertEquals("event-51", list.last())
    }

    @Test
    fun serviceRunningQueryMatchesFloatingPetService() {
        val target = FloatingPetService::class.java.name
        assertTrue(AppStateLogic.isServiceRunning(listOf("com.example.Other", target), target))
        assertFalse(AppStateLogic.isServiceRunning(listOf("com.example.Other"), target))
    }

    @Test
    fun commandBusHandlerReceivesCommands() {
        val received = mutableListOf<String>()
        CommandBus.handler = { received.add(it) }
        try {
            CommandBus.handler?.invoke("what time")
            assertEquals(listOf("what time"), received)
        } finally {
            CommandBus.handler = null
        }
    }
}
