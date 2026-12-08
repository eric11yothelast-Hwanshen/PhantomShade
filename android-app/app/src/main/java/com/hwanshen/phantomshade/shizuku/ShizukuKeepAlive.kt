package com.hwanshen.phantomshade.shizuku

import android.content.Context
import android.os.Build
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class ShizukuDiagItem(
    val label: String,
    val ok: Boolean,
    val detail: String,
)

/**
 * #67 Shizuku shell-level keep-alive enhancements & diagnostics (self-only commands).
 */
object ShizukuKeepAlive {

    suspend fun applyKeepAliveEnhancements(ctx: Context): List<ShizukuDiagItem> =
        withContext(Dispatchers.IO) {
            val appCtx = ctx.applicationContext
            val pkg = appCtx.packageName
            if (!ShizukuSafetyValidator.isSafePackageName(pkg)) return@withContext emptyList()
            val results = mutableListOf<ShizukuDiagItem>()

            val idleRes = ShizukuManager.execCommand(appCtx, "dumpsys deviceidle whitelist +$pkg")
            results += ShizukuDiagItem(
                label = appCtx.getString(R.string.shizuku_diag_whitelist),
                ok = idleRes.isSuccess,
                detail = idleRes.output.ifBlank {
                    appCtx.getString(if (idleRes.isSuccess) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail)
                },
            )

            val ops = listOf(
                "RUN_IN_BACKGROUND",
                "RUN_ANY_IN_BACKGROUND",
                "WAKE_LOCK",
                "SYSTEM_ALERT_WINDOW",
            )
            var allOpsOk = true
            ops.forEach { op ->
                val r = ShizukuManager.execCommand(appCtx, "cmd appops set $pkg $op allow")
                if (!r.isSuccess) allOpsOk = false
            }
            results += ShizukuDiagItem(
                label = appCtx.getString(R.string.shizuku_diag_appops),
                ok = allOpsOk,
                detail = appCtx.getString(if (allOpsOk) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail),
            )

            val bucketRes = ShizukuManager.execCommand(appCtx, "am set-standby-bucket $pkg active")
            results += ShizukuDiagItem(
                label = appCtx.getString(R.string.shizuku_diag_bucket),
                ok = bucketRes.isSuccess,
                detail = bucketRes.output.ifBlank {
                    appCtx.getString(if (bucketRes.isSuccess) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail)
                },
            )

            val permRes = grantNotificationPermission(appCtx)
            results += ShizukuDiagItem(
                label = appCtx.getString(R.string.shizuku_diag_notif_perm),
                ok = permRes.isSuccess,
                detail = permRes.output.ifBlank {
                    appCtx.getString(if (permRes.isSuccess) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail)
                },
            )

            if (ShadePrefs.isShizukuWatchdogEnabled(appCtx)) {
                val wdOk = ShizukuManager.startWatchdog(appCtx)
                results += ShizukuDiagItem(
                    label = appCtx.getString(R.string.shizuku_diag_watchdog),
                    ok = wdOk,
                    detail = appCtx.getString(if (wdOk) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail),
                )
            }

            results
        }

    suspend fun grantNotificationPermission(ctx: Context): ShellResult = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        val pkg = appCtx.packageName
        if (!ShizukuSafetyValidator.isSafePackageName(pkg)) {
            return@withContext ShellResult(1, "invalid package")
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ShizukuManager.execCommand(appCtx, "pm grant $pkg android.permission.POST_NOTIFICATIONS")
        } else {
            ShellResult(0, appCtx.getString(R.string.shizuku_diag_ok))
        }
    }

    suspend fun runDiagnostics(ctx: Context): List<ShizukuDiagItem> = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        val pkg = appCtx.packageName
        if (!ShizukuSafetyValidator.isSafePackageName(pkg)) return@withContext emptyList()
        val items = mutableListOf<ShizukuDiagItem>()

        val idleRes = ShizukuManager.execCommand(appCtx, "dumpsys deviceidle whitelist")
        val inWhitelist = idleRes.isSuccess && idleRes.output.lineSequence().any { line ->
            line.split(',', ' ', '\t').any { token -> token.trim() == pkg }
        }
        items += ShizukuDiagItem(
            label = appCtx.getString(R.string.shizuku_diag_whitelist),
            ok = inWhitelist,
            detail = appCtx.getString(if (inWhitelist) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail),
        )

        val appOpsRes = ShizukuManager.execCommand(appCtx, "cmd appops get $pkg RUN_ANY_IN_BACKGROUND")
        val bgAllowed = appOpsRes.isSuccess && appOpsRes.output.contains("allow", ignoreCase = true)
        items += ShizukuDiagItem(
            label = appCtx.getString(R.string.shizuku_diag_appops),
            ok = bgAllowed,
            detail = appOpsRes.output.ifBlank {
                appCtx.getString(if (bgAllowed) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail)
            },
        )

        val bucketRes = ShizukuManager.execCommand(appCtx, "am get-standby-bucket $pkg")
        val bucketText = bucketRes.output.trim()
        val bucketOk = bucketRes.isSuccess && (bucketText.contains("active", true) || bucketText == "10" || bucketText == "5")
        items += ShizukuDiagItem(
            label = appCtx.getString(R.string.shizuku_diag_bucket),
            ok = bucketOk,
            detail = bucketText.ifBlank { appCtx.getString(R.string.shizuku_diag_fail) },
        )

        ShizukuManager.refreshState(appCtx)
        val wdActive = ShizukuManager.state.value.isWatchdogActive
        items += ShizukuDiagItem(
            label = appCtx.getString(R.string.shizuku_diag_watchdog),
            ok = wdActive,
            detail = appCtx.getString(if (wdActive) R.string.shizuku_diag_ok else R.string.shizuku_diag_fail),
        )
        items
    }
}
