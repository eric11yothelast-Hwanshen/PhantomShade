// PhantomShade - in-app APK self-update (v0.4.0, hardened in v0.5.0)
//
// Mirrors the PhantomCheck Android updater:
// 1. DownloadManager streams the release APK to the app-specific external dir
//    (no storage permission needed)
// 2. A FileProvider content URI is handed to ACTION_VIEW (INSTALL_PACKAGES
//    intent); the system installer then overwrites the existing app because
//    the applicationId is identical and versionCode only increases.
// 3. REQUEST_INSTALL_PACKAGES must be granted (Settings toggle) on Android 8+;
//    canInstall() checks it, requestInstallPermission() opens the settings page.
//
// v0.5.0 fixes:
// - registerReceiver now goes through ContextCompat with RECEIVER_EXPORTED.
//   Plain registerReceiver() throws SecurityException on Android 14+ (targetSdk
//   34/35), which crashed the app right after "Download & Install".
// - setDestinationInExternalFilesDir replaces setDestinationUri(file://...):
//   DownloadManager rejects file:// destinations on some Android 10+ builds and
//   the old path needed WRITE_EXTERNAL_STORAGE on older ones.
// - The download can be cancelled (DownloadManager.remove) and its real status
//   (running / successful / failed / paused) is reported, so the UI can stop
//   showing "Downloading... -1%" forever when a download fails.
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
import java.io.File

object UpdateInstaller {

    enum class Status { IDLE, RUNNING, PAUSED, SUCCESSFUL, FAILED, UNKNOWN }

    data class Progress(val status: Status, val percent: Int, val reason: Int)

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
                    Uri.parse("package:${context.packageName}")
                )
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
            } catch (t: Throwable) {
                // Some OEM ROMs do not expose this screen; the installer will prompt instead.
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
        val dir = updatesDir(context) ?: context.cacheDir
        // Clean older staged APKs so the folder never grows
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
        return dm.enqueue(request)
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
                cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
            val total =
                cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
            val pct = if (total > 0) (bytesSoFar * 100 / total).coerceIn(0, 100) else -1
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
        } catch (t: Throwable) {
            false
        }
    }

    /** Launch the system installer for a finished download (ACTION_VIEW + FileProvider). */
    fun installDownloadedApk(context: Context, downloadId: Long): Boolean {
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val uri = try {
            dm.getUriForDownloadedFile(downloadId)
        } catch (t: Throwable) {
            null
        } ?: return false
        return installApkUri(context, uri)
    }

    /** Install an APK file directly (e.g. after our own download). */
    fun installApkFile(context: Context, file: File): Boolean {
        if (!file.isFile()) return false
        return try {
            val uri = FileProvider.getUriForFile(
                context, "${context.packageName}.fileprovider", file
            )
            installApkUri(context, uri)
        } catch (t: Throwable) {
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
        } catch (t: Throwable) {
            false
        }
    }

    /**
     * Register a completion receiver; returns it for unregistering.
     * Uses ContextCompat so Android 14+ (targetSdk 34/35) does not throw.
     */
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
            ContextCompat.RECEIVER_EXPORTED,  // the broadcast comes from the system
        )
        return receiver
    }

    /** Unregister without crashing when the activity is already gone. */
    fun unregisterQuietly(context: Context, receiver: BroadcastReceiver?) {
        if (receiver == null) return
        try {
            context.unregisterReceiver(receiver)
        } catch (t: Throwable) {
            // already unregistered / process shutting down
        }
    }

    /** Unused but kept for parity: package-installed listener hook point. */
    fun isPackageInstalled(context: Context, pkg: String): Boolean {
        return try {
            context.packageManager.getPackageInfo(pkg, 0)
            true
        } catch (e: PackageManager.NameNotFoundException) {
            false
        }
    }
}
