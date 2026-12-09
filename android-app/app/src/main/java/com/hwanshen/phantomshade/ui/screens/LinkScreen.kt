package com.hwanshen.phantomshade.ui.screens

import android.app.Activity
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.link.DisconnectReason
import com.hwanshen.phantomshade.link.FallbackConnector
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.link.LinkProtocolConstants
import com.hwanshen.phantomshade.link.LinkSecurityStore
import com.hwanshen.phantomshade.link.QrPairingParser
import com.hwanshen.phantomshade.link.QrParseResult
import com.hwanshen.phantomshade.link.QrScanActivity
import com.hwanshen.phantomshade.link.ReconnectPolicy
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.GlassTier
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SettingsActionRow
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.net.InetSocketAddress
import java.net.Socket
import kotlin.math.cos
import kotlin.math.sin

/**
 * Tab 2: Desktop WebSocket link status, QR Scan / Paste Pairing, WSS TLS & RTT diagnostics,
 * historical host fallback, granted desktop permissions, recent 20 sent commands audit,
 * live event log, and battery status reporting.
 */
@Composable
fun LinkScreen(
    state: AppStateHolder,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val live by LinkClient.liveState.collectAsState()
    var pairingFeedback by remember { mutableStateOf<String?>(null) }
    var tryingFallback by remember { mutableStateOf(false) }
    var pendingCelebrationHost by remember { mutableStateOf<String?>(null) }
    var celebratingHost by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(state.connected, pendingCelebrationHost) {
        val pending = pendingCelebrationHost
        if (state.connected && pending != null) {
            pendingCelebrationHost = null
            if (ShadePrefs.isPairingCelebrationEnabled(context)) {
                celebratingHost = pending
            }
        }
    }

    LaunchedEffect(celebratingHost) {
        if (celebratingHost != null) {
            delay(2600L)
            celebratingHost = null
        }
    }

    fun applyPairingCode(raw: String?) {
        when (val parsed = QrPairingParser.parse(raw)) {
            is QrParseResult.Valid -> {
                val p = parsed.payload
                LinkSecurityStore.savePairing(context, p)
                state.host = p.ip
                state.port = p.port.toString()
                pairingFeedback = context.getString(R.string.link_qr_paired, p.name, p.ip, p.port)
                pendingCelebrationHost = p.name.ifBlank { p.ip }
                state.connectManual()
            }
            is QrParseResult.VersionMismatch -> {
                pairingFeedback = context.getString(
                    R.string.link_qr_invalid,
                    "v${parsed.foundVersion} != v${parsed.expectedVersion}",
                )
            }
            is QrParseResult.Invalid -> {
                pairingFeedback = context.getString(R.string.link_qr_invalid, parsed.reason)
            }
        }
    }

    val qrLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val raw = result.data?.getStringExtra(QrScanActivity.EXTRA_QR_RESULT)
            applyPairingCode(raw)
        }
    }

    fun runFallbackHosts() {
        if (tryingFallback) return
        val candidates = FallbackConnector.orderCandidates(
            pairedHosts = LinkSecurityStore.getPairedHosts(context),
            savedHost = state.host,
            savedPort = state.port.toIntOrNull() ?: LinkProtocolConstants.DEFAULT_PORT,
        )
        if (candidates.isEmpty()) {
            pairingFeedback = context.getString(R.string.link_fallback_none)
            return
        }
        tryingFallback = true
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                FallbackConnector.probeSequentially(candidates, FallbackConnector.DEFAULT_PROBE_TIMEOUT_MS) { cand, timeoutMs ->
                    runCatching {
                        Socket().use { s ->
                            s.connect(InetSocketAddress(cand.host, cand.port), timeoutMs.toInt())
                            true
                        }
                    }.getOrDefault(false)
                }
            }
            tryingFallback = false
            val winner = result.succeeded
            if (winner != null) {
                state.host = winner.host
                state.port = winner.port.toString()
                pairingFeedback = context.getString(R.string.link_fallback_trying, winner.host, winner.port)
                state.connectManual()
            } else {
                pairingFeedback = context.getString(R.string.link_multicast_blocked)
            }
        }
    }

    val statusTone = when {
        state.connected -> StatusTone.OK
        state.connecting || state.scanning || tryingFallback -> StatusTone.PENDING
        live.disconnectReason != DisconnectReason.NONE -> StatusTone.ERROR
        else -> StatusTone.IDLE
    }
    val statusText = when {
        state.connected -> stringResource(R.string.link_status_connected)
        state.connecting -> stringResource(R.string.link_status_connecting)
        state.scanning -> stringResource(R.string.link_btn_scanning)
        else -> stringResource(R.string.link_status_disconnected)
    }
    val peerSubtitle = when {
        state.connected && state.host.isNotBlank() ->
            stringResource(R.string.link_peer_connected, state.host, state.port)
        state.connecting && state.host.isNotBlank() ->
            stringResource(R.string.link_peer_connecting, state.host, state.port)
        state.host.isNotBlank() ->
            stringResource(R.string.link_peer_saved, state.host, state.port)
        else ->
            stringResource(R.string.link_peer_none)
    }

    val rttColor = when (ReconnectPolicy.rttTier(live.rttMs)) {
        "green" -> Color(0xFF22C55E)
        "yellow" -> Color(0xFFF59E0B)
        "red" -> Color(0xFFEF4444)
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }

    val disconnectReasonText = when (live.disconnectReason) {
        DisconnectReason.NETWORK_ERROR -> stringResource(R.string.link_reason_network)
        DisconnectReason.AUTH_REJECTED -> stringResource(R.string.link_reason_auth)
        DisconnectReason.FINGERPRINT_MISMATCH -> stringResource(R.string.link_reason_fp_mismatch)
        DisconnectReason.SERVER_CLOSED -> stringResource(R.string.link_reason_server_closed)
        DisconnectReason.INVALID_URL -> stringResource(R.string.link_reason_invalid_url)
        DisconnectReason.NONE -> null
    }

    Box(modifier = modifier.fillMaxSize()) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            // ── Connection Status + RTT + QR Pairing + Manual Controls Card ──
        GlassCard(tier = GlassTier.FLOATING) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                StatusPill(
                    text = statusText,
                    tone = statusTone,
                    pulse = state.connecting || state.scanning || tryingFallback,
                )
                Text(
                    text = peerSubtitle,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
            }

            // Live TLS + RTT + Reconnect Diagnostics Row (#03, #11)
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = stringResource(
                        if (live.tlsPinned) R.string.link_tls_pinned else R.string.link_tls_unpinned
                    ),
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.primary,
                )
                Text(
                    text = if (state.connected && live.rttMs >= 0L) {
                        stringResource(R.string.link_rtt_label, live.rttMs)
                    } else {
                        stringResource(R.string.link_rtt_unknown)
                    },
                    style = MaterialTheme.typography.labelSmall,
                    color = rttColor,
                )
            }

            if (live.reconnectInSec > 0 && !state.connected) {
                Text(
                    text = stringResource(R.string.link_reconnect_countdown, live.reconnectInSec),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }

            if (disconnectReasonText != null && !state.connected) {
                Text(
                    text = disconnectReasonText,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }

            if (!pairingFeedback.isNullOrBlank()) {
                Text(
                    text = pairingFeedback.orEmpty(),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary,
                )
            }

            HorizontalDivider(color = MaterialTheme.colorScheme.shadeSemantic.cardBorder)

            // QR Scan + Paste Pairing Code + Try Saved Hosts (#06, #08)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Button(
                    onClick = {
                        runCatching {
                            qrLauncher.launch(Intent(context, QrScanActivity::class.java))
                        }.onFailure {
                            pairingFeedback = context.getString(R.string.link_qr_scan_fallback)
                        }
                    },
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.link_btn_scan_qr),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                OutlinedButton(
                    onClick = {
                        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager
                        val clip = cm?.primaryClip?.getItemAt(0)?.coerceToText(context)?.toString()
                        if (clip.isNullOrBlank()) {
                            pairingFeedback = context.getString(R.string.link_qr_clipboard_empty)
                        } else {
                            applyPairingCode(clip)
                        }
                    },
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.link_btn_paste_pairing),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            HorizontalDivider(color = MaterialTheme.colorScheme.shadeSemantic.cardBorder)

            SectionHeader(title = stringResource(R.string.link_manual_title))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                OutlinedTextField(
                    value = state.host,
                    onValueChange = { state.host = it },
                    label = {
                        Text(
                            text = stringResource(R.string.link_input_host),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(ShadeTokens.InputCorner),
                    modifier = Modifier.weight(2f),
                )
                OutlinedTextField(
                    value = state.port,
                    onValueChange = { state.port = it },
                    label = {
                        Text(
                            text = stringResource(R.string.link_input_port),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(ShadeTokens.InputCorner),
                    modifier = Modifier.weight(1f),
                )
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Button(
                    onClick = { state.connectManual() },
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.link_btn_connect),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                OutlinedButton(
                    onClick = { state.startMdnsScan() },
                    enabled = !state.scanning,
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 10.dp),
                ) {
                    if (state.scanning) {
                        CircularProgressIndicator(
                            modifier = Modifier
                                .padding(end = 6.dp)
                                .size(14.dp),
                            strokeWidth = 2.dp,
                        )
                    }
                    Text(
                        text = stringResource(
                            if (state.scanning) R.string.link_btn_scanning else R.string.link_btn_scan,
                        ),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                OutlinedButton(
                    onClick = { state.disconnect() },
                    enabled = state.connected || state.connecting,
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.link_btn_disconnect),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }

            OutlinedButton(
                onClick = { runFallbackHosts() },
                enabled = !tryingFallback,
                modifier = Modifier.fillMaxWidth(),
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
            ) {
                Text(
                    text = stringResource(R.string.link_btn_try_history),
                    maxLines = 1,
                    softWrap = false,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }

        // ── Granted Desktop Permissions (#13) ───────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.link_perms_title))
            val p = live.permissions
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                StatusPill(
                    text = stringResource(R.string.link_perm_url),
                    tone = if (p.allowUrlOpen) StatusTone.OK else StatusTone.IDLE,
                )
                StatusPill(
                    text = stringResource(R.string.link_perm_clipboard),
                    tone = if (p.allowClipboardSync) StatusTone.OK else StatusTone.IDLE,
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                StatusPill(
                    text = stringResource(R.string.link_perm_voice),
                    tone = if (p.allowVoiceCommand) StatusTone.OK else StatusTone.IDLE,
                )
                StatusPill(
                    text = stringResource(R.string.link_perm_approval),
                    tone = if (p.allowApproval) StatusTone.OK else StatusTone.IDLE,
                )
            }
        }

        // ── Recent 20 Sent Commands Audit (#10) ─────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.link_sent_audit_title))
            if (live.recentSent.isEmpty()) {
                Text(
                    text = stringResource(R.string.link_sent_audit_empty),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    live.recentSent.take(20).forEach { entry ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "${entry.type}: ${entry.summary}",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f),
                            )
                            Text(
                                text = entry.result,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (entry.result == "ok" || entry.result == "sent") {
                                    MaterialTheme.colorScheme.primary
                                } else {
                                    MaterialTheme.colorScheme.error
                                },
                                modifier = Modifier.padding(start = 8.dp),
                            )
                        }
                    }
                }
            }
        }

        // ── Troubleshooting Checklist ───────────────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.link_troubleshoot_title))
            ChecklistItem(text = stringResource(R.string.link_troubleshoot_1))
            ChecklistItem(text = stringResource(R.string.link_troubleshoot_2))
            ChecklistItem(text = stringResource(R.string.link_troubleshoot_3))
        }

        // ── Live Event Log ──────────────────────────────────
        GlassCard {
            SectionHeader(
                title = stringResource(R.string.link_events_title),
                actionLabel = stringResource(R.string.common_clear),
                onAction = { state.clearEvents() },
            )
            if (state.linkEvents.isEmpty()) {
                Text(
                    text = stringResource(R.string.link_events_empty),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    state.linkEvents.take(8).forEach { event ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.Top,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Box(
                                modifier = Modifier
                                    .padding(top = 6.dp)
                                    .size(6.dp)
                                    .clip(CircleShape)
                                    .background(MaterialTheme.colorScheme.primary),
                            )
                            Text(
                                text = event,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }
                }
            }
        }

        // ── Battery Report Row ──────────────────────────────
        GlassCard(contentPadding = 12.dp, verticalSpacing = 0.dp) {
            SettingsActionRow(
                title = stringResource(R.string.link_battery_title),
                subtitle = stringResource(R.string.link_battery_subtitle),
                actionLabel = stringResource(R.string.link_battery_btn),
                onAction = { state.reportBattery() },
            )
        }
        }

        val powerSaver = ShadePrefs.getMotionMode(context) == ShadePrefs.MOTION_POWER_SAVER
        AnimatedVisibility(
            visible = celebratingHost != null,
            enter = if (powerSaver) {
                fadeIn(animationSpec = tween(160))
            } else {
                fadeIn(animationSpec = tween(220)) + scaleIn(
                    initialScale = 0.9f,
                    animationSpec = spring(
                        dampingRatio = Spring.DampingRatioMediumBouncy,
                        stiffness = Spring.StiffnessMediumLow,
                    ),
                )
            },
            exit = fadeOut(animationSpec = tween(180)) + scaleOut(targetScale = 0.95f),
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(horizontal = 16.dp, vertical = 14.dp),
        ) {
            PairingCelebrationOverlay(
                hostLabel = celebratingHost.orEmpty(),
                reduceMotion = powerSaver,
                onDismiss = { celebratingHost = null },
            )
        }
    }
}

@Composable
private fun PairingCelebrationOverlay(
    hostLabel: String,
    reduceMotion: Boolean,
    onDismiss: () -> Unit,
) {
    val badgeScale = remember { Animatable(if (reduceMotion) 1f else 0.45f) }
    val burstProgress = remember { Animatable(if (reduceMotion) 1f else 0f) }

    LaunchedEffect(hostLabel, reduceMotion) {
        if (!reduceMotion) {
            badgeScale.snapTo(0.45f)
            burstProgress.snapTo(0f)
            launch {
                badgeScale.animateTo(
                    targetValue = 1f,
                    animationSpec = spring(
                        dampingRatio = Spring.DampingRatioMediumBouncy,
                        stiffness = Spring.StiffnessMedium,
                    ),
                )
            }
            launch {
                burstProgress.animateTo(
                    targetValue = 1f,
                    animationSpec = tween(durationMillis = 1200),
                )
            }
        }
    }

    val colors = listOf(
        MaterialTheme.colorScheme.primary,
        MaterialTheme.colorScheme.tertiary,
        MaterialTheme.colorScheme.secondary,
        MaterialTheme.colorScheme.shadeSemantic.statusOk,
    )

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onDismiss),
    ) {
        if (!reduceMotion) {
            Canvas(modifier = Modifier.matchParentSize()) {
                val p = burstProgress.value
                val alpha = (1f - p).coerceIn(0f, 1f) * 0.85f
                if (alpha > 0.01f) {
                    val cx = size.width * 0.14f
                    val cy = size.height * 0.5f
                    for (i in 0 until 12) {
                        val angle = (i * 30.0) * (Math.PI / 180.0)
                        val radius = (18f + (i % 3) * 10f) + p * (72f + (i % 4) * 18f)
                        val px = cx + (cos(angle) * radius).toFloat()
                        val py = cy + (sin(angle) * radius).toFloat()
                        drawCircle(
                            color = colors[i % colors.size].copy(alpha = alpha),
                            radius = (5f - 2f * p).coerceAtLeast(1.5f),
                            center = Offset(px, py),
                        )
                    }
                }
            }
        }

        GlassCard(
            tier = GlassTier.FLOATING,
            modifier = Modifier
                .fillMaxWidth()
                .border(
                    width = 1.5.dp,
                    color = MaterialTheme.colorScheme.shadeSemantic.statusOk.copy(alpha = 0.72f),
                    shape = RoundedCornerShape(ShadeTokens.CardCorner),
                ),
            contentPadding = 14.dp,
            verticalSpacing = 6.dp,
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(40.dp)
                        .graphicsLayer {
                            scaleX = badgeScale.value
                            scaleY = badgeScale.value
                        }
                        .clip(CircleShape)
                        .background(MaterialTheme.colorScheme.shadeSemantic.statusOk.copy(alpha = 0.2f)),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Check,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.shadeSemantic.statusOk,
                        modifier = Modifier.size(24.dp),
                    )
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = stringResource(R.string.link_celebration_title),
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        text = stringResource(
                            R.string.link_celebration_desc,
                            hostLabel.ifBlank { stringResource(R.string.link_status_connected) },
                        ),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                TextButton(onClick = onDismiss) {
                    Text(text = stringResource(R.string.link_celebration_dismiss))
                }
            }
        }
    }
}

@Composable
private fun ChecklistItem(text: String) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(
            modifier = Modifier
                .size(22.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Rounded.Check,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(14.dp),
            )
        }
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
    }
}
