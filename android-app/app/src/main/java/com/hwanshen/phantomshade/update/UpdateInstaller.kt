// PhantomShade - in-app APK self-update (v0.4.0, hardened in v0.5.0, upgraded in #73 v0.8.0)
package com.hwanshen.phantomshade.update

import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.hwanshen.phantomshade.UpdateChecker
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.InputStream
import java.security.MessageDigest

object UpdateInstaller {

    enum class Status { IDLE, RUNNING, PAUSED, SUCCESSFUL, FAILED, UNKNOWN }

    /** #73 Async SHA-256 verification status. */
    enum class VerifyStatus { VERIFIED, SKIPPED_NO_SIDECAR, MISMATCH_DELETED, ERROR }

    data class Progress(val status: Status, val percent: Int, val reason: Int)

    private const val SHA_CACHE_PREFS = "phantom_apk_sha256_cache"
    private val SHA_HEX_REGEX = Regex("^[0-9a-fA-F]{64}$")

    /** downloadId -> .sha256 sidecar URL for the staged APK (set in downloadApk). */
    private val pendingSha256 = mutableMapOf<Long, String>()

    /** Pure-JVM parser extracting a valid 64-hex SHA-256 digest from sidecar content (#73). */
    fun parseSha256Hex(raw: String?): String? {
        if (raw.isNullOrBlank()) return null
        return raw.trim()
            .split(Regex("\\s+"))
            .firstOrNull { SHA_HEX_REGEX.matches(it) }
            ?.lowercase()
    }

    /** Pure-JVM SHA-256 hex digest helper for JUnit tests. */
    fun computeSha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return digest.joinToString("") { "%02x".format(it) }
    }

    fun cacheVersionSha256Url(context: Context, versionTag: String, sha256Url: String?) {
        val cleanTag = versionTag.trim()
        if (cleanTag.isEmpty() || !UpdateChecker.isAllowedDownloadUrl(sha256Url)) return
        context.applicationContext
            .getSharedPreferences(SHA_CACHE_PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString("ver_$cleanTag", sha256Url)
            .apply()
    }

    fun getCachedVersionSha256Url(context: Context, versionTag: String?): String? {
        val cleanTag = versionTag?.trim().orEmpty()
        if (cleanTag.isEmpty()) return null
        val url = context.applicationContext
            .getSharedPreferences(SHA_CACHE_PREFS, Context.MODE_PRIVATE)
            .getString("ver_$cleanTag", null)
        return if (UpdateChecker.isAllowedDownloadUrl(url)) url else null
    }

    private fun cacheDownloadSha256Url(context: Context, downloadId: Long, sha256Url: String) {
        if (!UpdateChecker.isAllowedDownloadUrl(sha256Url)) return
        context.applicationContext
            .getSharedPreferences(SHA_CACHE_PREFS, Context.MODE_PRIVATE)
            .edit()
            .putString("dl_$downloadId", sha256Url)
            .apply()
    }

    private fun consumeDownloadSha256Url(context: Context, downloadId: Long): String? {
        val prefs = context.applicationContext.getSharedPreferences(SHA_CACHE_PREFS, Context.MODE_PRIVATE)
        val key = "dl_$downloadId"
        val url = prefs.getString(key, null)
        if (url != null) prefs.edit().remove(key).apply()
        return if (UpdateChecker.isAllowedDownloadUrl(url)) url else null
    }

    /** Whether the user has allowed "Install unknown apps" for this app (Android 8+). */
    fun canInstall(context: Context): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.packageManager.canRequestPackageInstalls()
        } else {
            true
        }
    }

    /** Open the system "Install unknown apps" page for this app (Android 8+). */
    fun requestInstallPermission(context: Context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            try {
                val intent = Intent(
                    android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:${context.packageName}"),
                )
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
            } catch (_: Throwable) {
            }
        }
    }

    fun updatesDir(context: Context): File? {
        val base = context.getExternalFilesDir(null) ?: context.filesDir
        return File(base, "updates").apply {
            if (!exists() && !mkdirs()) return null
        }
    }

    /**
     * Download the APK with the system DownloadManager.
     * Returns the download ID (use it with any DownloadManager query for progress).
     */
    fun downloadApk(context: Context, url: String, versionTag: String): Long {
        if (!UpdateChecker.isAllowedDownloadUrl(url)) {
            throw SecurityException("Download host not in GitHub allowlist: $url")
        }
        val dir = updatesDir(context) ?: context.cacheDir
        dir.listFiles()?.forEach { it.delete() }
        val safeTag = versionTag.replace(Regex("[^0-9A-Za-z._-]"), "_")
        val fileName = "PhantomShade-$safeTag.apk"
        val request = DownloadManager.Request(Uri.parse(url))
            .setTitle("PhantomShade $versionTag")
            .setDescription("Downloading update...")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(true)
            .setDestinationInExternalFilesDir(context, null, "updates/$fileName")
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val id = dm.enqueue(request)

        val info = UpdateChecker.lastInfo
        val shaUrl = if (info != null && info.apkUrl == url && UpdateChecker.isAllowedDownloadUrl(info.sha256Url)) {
            info.sha256Url!!
        } else {
            getCachedVersionSha256Url(context, versionTag)
        }
        if (shaUrl != null) {
            pendingSha256[id] = shaUrl
            cacheDownloadSha256Url(context, id, shaUrl)
            cacheVersionSha256Url(context, versionTag, shaUrl)
        }
        return id
    }

    /** Real status + percent of a download (percent is -1 when unknown). */
    fun progress(context: Context, downloadId: Long): Progress {
        if (downloadId < 0) return Progress(Status.IDLE, -1, 0)
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val query = DownloadManager.Query().setFilterById(downloadId)
        dm.query(query).use { cursor ->
            if (!cursor.moveToFirst()) return Progress(Status.UNKNOWN, -1, 0)
            val status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
            val reason = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
            val bytesSoFar =
                cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
            val total =
                cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
            val pct = if (total > 0) ((bytesSoFar * 100) / total).toInt().coerceIn(0, 100) else -1
            val mapped = when (status) {
                DownloadManager.STATUS_RUNNING -> Status.RUNNING
                DownloadManager.STATUS_PAUSED -> Status.PAUSED
                DownloadManager.STATUS_SUCCESSFUL -> Status.SUCCESSFUL
                DownloadManager.STATUS_FAILED -> Status.FAILED
                else -> Status.UNKNOWN
            }
            return Progress(mapped, pct, reason)
        }
    }

    /** Abort an in-flight download (best effort). */
    fun cancelDownload(context: Context, downloadId: Long): Boolean {
        if (downloadId < 0) return false
        return try {
            val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            dm.remove(downloadId) > 0
        } catch (_: Throwable) {
            false
        }
    }

    /**
     * #73 Off-main-thread SHA-256 verification using memory + persistent URL cache.
     * Deletes both the downloaded file and DownloadManager record when hash mismatches.
     */
    suspend fun verifyDownloadedApkSuspend(
        context: Context,
        downloadId: Long,
        versionTag: String? = null,
    ): VerifyStatus = withContext(Dispatchers.IO) {
        val appCtx = context.applicationContext
        val sha256Url = pendingSha256.remove(downloadId)
            ?: consumeDownloadSha256Url(appCtx, downloadId)
            ?: getCachedVersionSha256Url(appCtx, versionTag)
            ?: return@withContext VerifyStatus.SKIPPED_NO_SIDECAR

        val dm = appCtx.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val uri = runCatching { dm.getUriForDownloadedFile(downloadId) }.getOrNull()
            ?: return@withContext VerifyStatus.ERROR

        val expected = fetchSha256(sha256Url) ?: return@withContext VerifyStatus.ERROR
        val actual = sha256OfUri(appCtx, uri) ?: return@withContext VerifyStatus.ERROR

        if (!expected.equals(actual, ignoreCase = true)) {
            runCatching {
                uri.path?.let { p -> File(p).takeIf { it.isFile }?.delete() }
            }
            runCatching { dm.remove(downloadId) }
            VerifyStatus.MISMATCH_DELETED
        } else {
            VerifyStatus.VERIFIED
        }
    }

    /** Launches the installer for a download that already passed [verifyDownloadedApkSuspend]. */
    fun launchInstallerForVerifiedDownload(context: Context, downloadId: Long): Boolean {
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val uri = runCatching { dm.getUriForDownloadedFile(downloadId) }.getOrNull() ?: return false
        return installApkUri(context, uri)
    }

    /** Launch the system installer for a finished download (backwards-compatible synchronous entry). */
    fun installDownloadedApk(context: Context, downloadId: Long): Boolean {
        if (!verifyDownloadedApk(context, downloadId, pendingSha256.remove(downloadId))) {
            return false
        }
        return launchInstallerForVerifiedDownload(context, downloadId)
    }

    fun verifyDownloadedApk(context: Context, downloadId: Long, sha256Url: String?): Boolean {
        if (sha256Url == null) return true
        return try {
            val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            val uri = dm.getUriForDownloadedFile(downloadId) ?: return false
            val expected = fetchSha256(sha256Url) ?: return false
            val actual = sha256OfUri(context.applicationContext, uri) ?: return false
            if (!expected.equals(actual, ignoreCase = true)) {
                runCatching { uri.path?.let { File(it).takeIf { f -> f.isFile }?.delete() } }
                runCatching { dm.remove(downloadId) }
                false
            } else {
                true
            }
        } catch (_: Throwable) {
            false
        }
    }

    private fun fetchSha256(url: String): String? {
        if (!UpdateChecker.isAllowedDownloadUrl(url)) return null
        return try {
            val conn = (java.net.URL(url).openConnection() as java.net.HttpURLConnection).apply {
                connectTimeout = 8_000
                readTimeout = 8_000
            }
            conn.inputStream.bufferedReader(Charsets.UTF_8).use {
                parseSha256Hex(it.readText())
            }
        } catch (_: Throwable) {
            null
        }
    }

    private fun sha256OfUri(context: Context, uri: Uri): String? {
        val pathFile = uri.path?.let { File(it) }?.takeIf { it.isFile }
        return try {
            if (pathFile != null) {
                pathFile.inputStream().use { sha256FromStream(it) }
            } else {
                context.contentResolver.openInputStream(uri)?.use { sha256FromStream(it) }
            }
        } catch (_: Throwable) {
            null
        }
    }

    private fun sha256FromStream(input: InputStream): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buf = ByteArray(1 shl 20)
        while (true) {
            val n = input.read(buf)
            if (n <= 0) break
            digest.update(buf, 0, n)
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    fun installApkFile(context: Context, file: File): Boolean {
        if (!file.isFile) return false
        return try {
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.fileprovider",
                file,
            )
            installApkUri(context, uri)
        } catch (_: Throwable) {
            false
        }
    }

    private fun installApkUri(context: Context, uri: Uri): Boolean {
        if (!canInstall(context)) return false
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            context.startActivity(intent)
            true
        } catch (_: Throwable) {
            false
        }
    }

    fun registerDownloadComplete(context: Context, downloadId: Long, onReady: () -> Unit): BroadcastReceiver {
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context, intent: Intent) {
                if (intent.action != DownloadManager.ACTION_DOWNLOAD_COMPLETE) return
                val id = intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1)
                if (id == downloadId) onReady()
            }
        }
        ContextCompat.registerReceiver(
            context,
            receiver,
            IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE),
            ContextCompat.RECEIVER_EXPORTED,
        )
        return receiver
    }

    fun unregisterQuietly(context: Context, receiver: BroadcastReceiver?) {
        if (receiver == null) return
        try {
            context.unregisterReceiver(receiver)
        } catch (_: Throwable) {
        }
    }

    fun isPackageInstalled(context: Context, pkg: String): Boolean {
        return try {
            context.packageManager.getPackageInfo(pkg, 0)
            true
        } catch (_: PackageManager.NameNotFoundException) {
            false
        }
    }
}
