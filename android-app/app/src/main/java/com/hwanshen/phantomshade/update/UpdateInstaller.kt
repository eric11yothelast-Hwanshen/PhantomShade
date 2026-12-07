// PhantomShade - in-app APK self-update (v0.4.0)
//
// Mirrors the PhantomCheck Android updater:
// 1. DownloadManager streams the release APK to
//    getExternalFilesDir()/updates/ (no storage permission needed)
// 2. A FileProvider content URI is handed to ACTION_VIEW (INSTALL_PACKAGES
//    intent); the system installer then overwrites the existing app because
//    the applicationId is identical and versionCode only increases.
// 3. REQUEST_INSTALL_PACKAGES must be granted (Settings toggle) on Android 8+;
//    canInstall() checks it, requestInstallPermission() opens the settings page.
//
// The download runs through the system DownloadManager, so it survives the app
// process being killed; the completion callback fires via the returned ID.
package com.hwanshen.phantomshade.update

import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import java.io.File

object UpdateInstaller {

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
            val intent = Intent(
                android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:${context.packageName}")
            )
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
        }
    }

    /**
     * Download the APK with the system DownloadManager.
     * Returns the download ID (use it with any DownloadManager query for progress).
     */
    fun downloadApk(context: Context, url: String, versionTag: String): Long {
        val dir = File(context.getExternalFilesDir(null), "updates").apply {
            if (!exists()) mkdirs()
        }
        // Clean older staged APKs so the folder never grows
        dir.listFiles()?.forEach { it.delete() }
        val file = File(dir, "PhantomShade-$versionTag.apk")
        val request = DownloadManager.Request(Uri.parse(url))
            .setTitle("PhantomShade $versionTag")
            .setDescription("Downloading update...")
            .setDestinationUri(Uri.fromFile(file))
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(true)
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        return dm.enqueue(request)
    }

    /** Download progress in percent, or -1 when the download is not running. */
    fun downloadProgress(context: Context, downloadId: Long): Int {
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val query = DownloadManager.Query().setFilterById(downloadId)
        dm.query(query).use { cursor ->
            if (!cursor.moveToFirst()) return -1
            val status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
            if (status != DownloadManager.STATUS_RUNNING &&
                status != DownloadManager.STATUS_PAUSED
            ) return -1
            val bytesSoFar =
                cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
            val total =
                cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
            return if (total > 0) bytesSoFar * 100 / total else 0
        }
    }

    /** Launch the system installer for a finished download (ACTION_VIEW + FileProvider). */
    fun installDownloadedApk(context: Context, downloadId: Long): Boolean {
        val dm = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val uri = dm.getUriForDownloadedFile(downloadId) ?: return false
        return installApkUri(context, uri)
    }

    /** Install an APK file directly (e.g. after our own download). */
    fun installApkFile(context: Context, file: File): Boolean {
        if (!file.isFile()) return false
        val uri = FileProvider.getUriForFile(
            context, "${context.packageName}.fileprovider", file
        )
        return installApkUri(context, uri)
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

    /** Convenience: register a completion receiver; returns it for unregistering. */
    fun registerDownloadComplete(context: Context, downloadId: Long, onReady: () -> Unit): BroadcastReceiver {
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context, intent: Intent) {
                if (intent.action != DownloadManager.ACTION_DOWNLOAD_COMPLETE) return
                val id = intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1)
                if (id == downloadId) onReady()
            }
        }
        context.registerReceiver(
            receiver,
            IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE)
        )
        return receiver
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
