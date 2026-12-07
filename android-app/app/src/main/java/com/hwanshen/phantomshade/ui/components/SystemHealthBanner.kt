package com.hwanshen.phantomshade.ui.components

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.PowerManager
import android.provider.Settings
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.PermissionHubActivity
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import java.io.File

enum class HealthIssueType {
    OVERLAY_REVOKED,
    VOICE_MODEL_MISSING,
    BATTERY_RESTRICTED,
    NOTIFICATION_DENIED,
}

data class HealthCheckInputs(
    val overlayGranted: Boolean,
    val voiceModelReady: Boolean,
    val batteryUnrestricted: Boolean,
    val notificationGranted: Boolean,
)

data class SystemHealthState(
    val issues: List<HealthIssueType>,
) {
    val isHealthy: Boolean get() = issues.isEmpty()
}

/**
 * Pure health evaluation logic for #52 SystemHealthBanner (unit-testable).
 * Checks voice model state strictly via prefs/files without importing the voice package.
 */
object SystemHealthEvaluator {
    const val PREFS_NAME = "phantomshade"
    const val KEY_VOICE_MODEL_READY = "voiceModelReady"

    fun evaluate(inputs: HealthCheckInputs): SystemHealthState {
        val issues = buildList {
            if (!inputs.overlayGranted) add(HealthIssueType.OVERLAY_REVOKED)
            if (!inputs.voiceModelReady) add(HealthIssueType.VOICE_MODEL_MISSING)
            if (!inputs.batteryUnrestricted) add(HealthIssueType.BATTERY_RESTRICTED)
            if (!inputs.notificationGranted) add(HealthIssueType.NOTIFICATION_DENIED)
        }
        return SystemHealthState(issues)
    }

    /**
     * Checks Shell 3's voice model availability via SharedPreferences or filesDir/models
     * without importing any class from the voice package.
     */
    fun isVoiceModelPresent(context: Context): Boolean {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (prefs.getBoolean(KEY_VOICE_MODEL_READY, false)) return true
        val modelsDir = File(context.filesDir, "models")
        if (modelsDir.isDirectory) {
            val files = modelsDir.listFiles()
            if (files != null && files.any { it.isFile && it.length() > 0L }) return true
        }
        return false
    }

    fun inspect(context: Context): SystemHealthState {
        val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
        val batteryOk = try {
            pm?.isIgnoringBatteryOptimizations(context.packageName) == true
        } catch (_: Throwable) {
            true
        }
        val notifOk = if (Build.VERSION.SDK_INT >= 33) {
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS,
            ) == PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
        return evaluate(
            HealthCheckInputs(
                overlayGranted = Settings.canDrawOverlays(context),
                voiceModelReady = isVoiceModelPresent(context),
                batteryUnrestricted = batteryOk,
                notificationGranted = notifOk,
            ),
        )
    }
}

/**
 * #52 Home System Health Banner placed directly below TopAppBar in AppRoot.
 * Hidden automatically when all checks pass; can be collapsed for the current session.
 */
@Composable
fun SystemHealthBanner(
    modifier: Modifier = Modifier,
    onOpenPermissionHub: (() -> Unit)? = null,
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var resumeTick by remember { mutableIntStateOf(0) }
    var dismissedInSession by rememberSaveable { mutableStateOf(false) }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                resumeTick++
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    val health = remember(resumeTick) { SystemHealthEvaluator.inspect(context) }
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val openHub = onOpenPermissionHub ?: { PermissionHubActivity.launch(context) }

    AnimatedVisibility(
        visible = !health.isHealthy && !dismissedInSession,
        enter = ShadeMotion.ExpandEnter,
        exit = ShadeMotion.ExpandExit,
        modifier = modifier,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp)
                .clip(RoundedCornerShape(ShadeTokens.InputCorner))
                .background(semantic.statusPendingContainer)
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = stringResource(R.string.health_banner_title, health.issues.size),
                    style = MaterialTheme.typography.titleSmall,
                    color = semantic.onStatusPendingContainer,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                TextButton(
                    onClick = { dismissedInSession = true },
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                    colors = ButtonDefaults.textButtonColors(
                        contentColor = semantic.onStatusPendingContainer,
                    ),
                ) {
                    Text(
                        text = stringResource(R.string.health_banner_dismiss),
                        style = MaterialTheme.typography.labelMedium,
                    )
                }
            }

            health.issues.forEach { issue ->
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = "• " + stringResource(issue.labelRes()),
                        style = MaterialTheme.typography.bodySmall,
                        color = semantic.onStatusPendingContainer,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = openHub,
                        contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp),
                        colors = ButtonDefaults.textButtonColors(
                            contentColor = semantic.onStatusPendingContainer,
                        ),
                    ) {
                        Text(
                            text = stringResource(R.string.health_banner_fix),
                            style = MaterialTheme.typography.labelMedium,
                        )
                    }
                }
            }
        }
    }
}

private fun HealthIssueType.labelRes(): Int = when (this) {
    HealthIssueType.OVERLAY_REVOKED -> R.string.health_issue_overlay
    HealthIssueType.VOICE_MODEL_MISSING -> R.string.health_issue_voice_model
    HealthIssueType.BATTERY_RESTRICTED -> R.string.health_issue_battery
    HealthIssueType.NOTIFICATION_DENIED -> R.string.health_issue_notification
}
