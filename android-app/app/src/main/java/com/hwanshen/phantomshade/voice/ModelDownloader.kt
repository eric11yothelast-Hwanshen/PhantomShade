// PhantomShade - Android offline KWS / ASR / VAD model downloader (#33, #64)
// Parity with desktop-win/phantomshade/model_downloader.py:
// - HTTP Range resumable downloads (.part -> atomic rename on completion)
// - SHA-256 verification against expected digest
// - Progress callbacks + cancellation via AtomicBoolean
// - Installation under filesDir/models/ with manifest.json + clean deletion
package com.hwanshen.phantomshade.voice

import org.json.JSONObject
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicBoolean
import java.util.zip.ZipInputStream

enum class ModelKind { KWS, ASR, VAD }

data class ModelSpec(
    val id: String,
    val displayName: String,
    val archiveName: String,
    val url: String,
    val sha256: String,
    val sizeBytes: Long,
    val kind: ModelKind,
    val singleFile: Boolean = false,
)

data class InstalledModelRecord(
    val id: String,
    val version: String,
    val sha256: String,
    val path: String,
    val installedAt: Long,
)

/** Abstraction over HTTP streaming so unit tests can simulate 206 resume, 200 restart, and errors. */
interface DownloadTransport {
    data class Response(
        val statusCode: Int,
        val contentLength: Long,
        val stream: InputStream,
    ) : AutoCloseable {
        override fun close() {
            stream.close()
        }
    }

    fun open(url: String, rangeStart: Long): Response
}

class HttpUrlDownloadTransport(
    private val connectTimeoutMs: Int = 20_000,
    private val readTimeoutMs: Int = 60_000,
) : DownloadTransport {
    override fun open(url: String, rangeStart: Long): DownloadTransport.Response {
        val conn = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            instanceFollowRedirects = true
            connectTimeout = connectTimeoutMs
            readTimeout = readTimeoutMs
            setRequestProperty("User-Agent", "PhantomShade-Android-ModelDownloader/0.7")
            if (rangeStart > 0L) {
                setRequestProperty("Range", "bytes=$rangeStart-")
            }
        }
        val code = conn.responseCode
        val stream = if (code in 200..299) conn.inputStream else (conn.errorStream ?: InputStream.nullInputStream())
        val len = conn.contentLengthLong
        return DownloadTransport.Response(code, len, stream)
    }
}

class DownloadCancelledException(message: String = "Download cancelled") : IOException(message)

class Sha256MismatchException(
    val expected: String,
    val actual: String,
) : IOException("SHA-256 mismatch: expected $expected, got $actual")

class ModelDownloader(
    private val modelsRoot: File,
    private val transport: DownloadTransport = HttpUrlDownloadTransport(),
) {

    fun download(
        spec: ModelSpec,
        cancelFlag: AtomicBoolean = AtomicBoolean(false),
        onProgress: (downloadedBytes: Long, totalBytes: Long) -> Unit = { _, _ -> },
    ): InstalledModelRecord {
        modelsRoot.mkdirs()
        val destFile = File(modelsRoot, spec.archiveName)
        val partFile = File(modelsRoot, "${spec.archiveName}.part")
        val existingOffset = if (partFile.isFile) partFile.length() else 0L

        transport.open(spec.url, existingOffset).use { resp ->
            if (resp.statusCode != 200 && resp.statusCode != 206) {
                throw IOException("HTTP ${resp.statusCode} downloading ${spec.id}")
            }
            val resume = (resp.statusCode == 206 && existingOffset > 0L)
            val startOffset = if (resume) existingOffset else 0L
            val totalBytes = if (resp.contentLength > 0L) startOffset + resp.contentLength else spec.sizeBytes

            FileOutputStream(partFile, resume).use { out ->
                val buf = ByteArray(64 * 1024)
                var written = startOffset
                while (true) {
                    if (cancelFlag.get()) {
                        throw DownloadCancelledException("Cancelled ${spec.id}")
                    }
                    val n = resp.stream.read(buf)
                    if (n < 0) break
                    if (n > 0) {
                        out.write(buf, 0, n)
                        written += n
                        onProgress(written, totalBytes)
                    }
                }
                out.flush()
            }
        }

        val actualSha = computeSha256(partFile)
        if (spec.sha256.isNotBlank() && !verifySha256(actualSha, spec.sha256)) {
            partFile.delete()
            throw Sha256MismatchException(expected = spec.sha256, actual = actualSha)
        }

        if (destFile.exists()) destFile.delete()
        if (!partFile.renameTo(destFile)) {
            partFile.copyTo(destFile, overwrite = true)
            partFile.delete()
        }

        val installedPath = if (spec.singleFile) {
            destFile.absolutePath
        } else {
            val extractDir = File(modelsRoot, spec.id)
            if (destFile.name.endsWith(".zip", ignoreCase = true)) {
                extractZip(destFile, extractDir)
                destFile.delete()
                extractDir.absolutePath
            } else {
                // Keep archive in place if tar.bz2 (extracted when native/archive helper runs)
                destFile.absolutePath
            }
        }

        val record = InstalledModelRecord(
            id = spec.id,
            version = spec.archiveName.removeSuffix(".tar.bz2").removeSuffix(".zip"),
            sha256 = actualSha,
            path = installedPath,
            installedAt = System.currentTimeMillis(),
        )
        writeManifestEntry(record)
        return record
    }

    fun getInstalled(id: String): InstalledModelRecord? {
        val manifest = loadManifest()
        val obj = manifest.optJSONObject(id) ?: return null
        val path = obj.optString("path", "")
        if (path.isBlank() || !File(path).exists()) return null
        return InstalledModelRecord(
            id = id,
            version = obj.optString("version", ""),
            sha256 = obj.optString("sha256", ""),
            path = path,
            installedAt = obj.optLong("installedAt", 0L),
        )
    }

    fun deleteModel(id: String): Boolean {
        val manifest = loadManifest()
        val obj = manifest.optJSONObject(id)
        if (obj != null) {
            val path = obj.optString("path", "")
            if (path.isNotBlank()) {
                File(path).deleteRecursively()
            }
            manifest.remove(id)
            saveManifest(manifest)
        }
        val spec = CATALOG.firstOrNull { it.id == id }
        if (spec != null) {
            File(modelsRoot, spec.archiveName).deleteRecursively()
            File(modelsRoot, "${spec.archiveName}.part").delete()
            File(modelsRoot, spec.id).deleteRecursively()
        }
        return true
    }

    private fun manifestFile(): File = File(modelsRoot, MANIFEST_NAME)

    private fun loadManifest(): JSONObject {
        val f = manifestFile()
        if (!f.isFile) return JSONObject()
        return try {
            JSONObject(f.readText(Charsets.UTF_8))
        } catch (_: Throwable) {
            JSONObject()
        }
    }

    private fun writeManifestEntry(record: InstalledModelRecord) {
        val manifest = loadManifest()
        manifest.put(
            record.id,
            JSONObject()
                .put("version", record.version)
                .put("sha256", record.sha256)
                .put("path", record.path)
                .put("installedAt", record.installedAt),
        )
        saveManifest(manifest)
    }

    private fun saveManifest(manifest: JSONObject) {
        modelsRoot.mkdirs()
        val tmp = File(modelsRoot, "$MANIFEST_NAME.tmp")
        tmp.writeText(manifest.toString(2), Charsets.UTF_8)
        val target = manifestFile()
        if (target.exists()) target.delete()
        if (!tmp.renameTo(target)) {
            tmp.copyTo(target, overwrite = true)
            tmp.delete()
        }
    }

    private fun extractZip(zipFile: File, targetDir: File) {
        targetDir.mkdirs()
        val canonicalBase = targetDir.canonicalPath + File.separator
        ZipInputStream(FileInputStream(zipFile)).use { zis ->
            while (true) {
                val entry = zis.nextEntry ?: break
                val outFile = File(targetDir, entry.name)
                if (!outFile.canonicalPath.startsWith(canonicalBase)) {
                    throw IOException("Blocked zip path traversal: ${entry.name}")
                }
                if (entry.isDirectory) {
                    outFile.mkdirs()
                } else {
                    outFile.parentFile?.mkdirs()
                    FileOutputStream(outFile).use { fos -> zis.copyTo(fos) }
                }
                zis.closeEntry()
            }
        }
    }

    companion object {
        const val MANIFEST_NAME = "manifest.json"
        const val ID_KWS_ZH_EN = "kws-zh-en"
        const val ID_ASR_SENSEVOICE = "asr-sensevoice"
        const val ID_VAD_SILERO = "vad-silero"

        val CATALOG: List<ModelSpec> = listOf(
            ModelSpec(
                id = ID_KWS_ZH_EN,
                displayName = "KWS Wake (zh-en bilingual, ~31 MB)",
                archiveName = "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2",
                url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20.tar.bz2",
                sha256 = "68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6",
                sizeBytes = 32_885_699L,
                kind = ModelKind.KWS,
            ),
            ModelSpec(
                id = ID_ASR_SENSEVOICE,
                displayName = "ASR SenseVoice-small int8 (~155 MB)",
                archiveName = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2",
                url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2",
                sha256 = "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e",
                sizeBytes = 163_002_883L,
                kind = ModelKind.ASR,
            ),
            ModelSpec(
                id = ID_VAD_SILERO,
                displayName = "Silero VAD (~0.6 MB)",
                archiveName = "silero_vad.onnx",
                url = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx",
                sha256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
                sizeBytes = 643_854L,
                kind = ModelKind.VAD,
                singleFile = true,
            ),
        )

        fun computeSha256(file: File): String {
            val md = MessageDigest.getInstance("SHA-256")
            FileInputStream(file).use { fis ->
                val buf = ByteArray(64 * 1024)
                while (true) {
                    val n = fis.read(buf)
                    if (n < 0) break
                    md.update(buf, 0, n)
                }
            }
            return md.digest().joinToString("") { "%02x".format(it) }
        }

        fun verifySha256(actual: String, expected: String): Boolean {
            if (expected.isBlank()) return true
            return actual.trim().equals(expected.trim(), ignoreCase = true)
        }
    }
}
