package com.hwanshen.phantomshade.ui.home

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.PetOverlayPrefs
import com.hwanshen.phantomshade.ui.BentoSummaryData
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic

/**
 * Pure-JVM value formatter & tone selector for #60 2x2 BentoSummaryGrid.
 */
object BentoSummaryFormatter {
    enum class PetBadgeKind { ACTIVE, LOCKED, STOPPED }

    fun petBadgeKind(petRunning: Boolean, petLocked: Boolean): PetBadgeKind = when {
        !petRunning -> PetBadgeKind.STOPPED
        petLocked -> PetBadgeKind.LOCKED
        else -> PetBadgeKind.ACTIVE
    }

    fun sanitizedLatencyMs(linkConnected: Boolean, latencyMs: Int?): Int? {
        if (!linkConnected || latencyMs == null || latencyMs < 0) return null
        return latencyMs
    }

    fun nonNegativeCount(v: Int): Int = v.coerceAtLeast(0)
}

/**
 * #60 Home Top 2x2 Bento Dashboard Grid (ported from PhantomCheck BentoSummaryGrid).
 * Displays live Floating Pet status, PC Link + RTT latency, Today's Voice count,
 * and Open Todos / Notes count. Clicking any card navigates directly to that workflow.
 */
@Composable
fun BentoSummaryGrid(
    data: BentoSummaryData,
    onPetClick: () -> Unit,
    onLinkClick: () -> Unit,
    onVoiceClick: () -> Unit,
    onNotesClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val semantic = MaterialTheme.colorScheme.shadeSemantic
    val charPreset = PetOverlayPrefs.getBuiltinCharacter(context)

    val petKind = BentoSummaryFormatter.petBadgeKind(data.petRunning, data.petLocked)
    val petValue = when (petKind) {
        BentoSummaryFormatter.PetBadgeKind.ACTIVE -> stringResource(R.string.bento_pet_active)
        BentoSummaryFormatter.PetBadgeKind.LOCKED -> stringResource(R.string.bento_pet_locked)
        BentoSummaryFormatter.PetBadgeKind.STOPPED -> stringResource(R.string.bento_pet_paused)
    }
    val petDotColor = when (petKind) {
        BentoSummaryFormatter.PetBadgeKind.ACTIVE -> semantic.statusOk
        BentoSummaryFormatter.PetBadgeKind.LOCKED -> semantic.statusPending
        BentoSummaryFormatter.PetBadgeKind.STOPPED -> semantic.statusIdle
    }

    val safeLatency = BentoSummaryFormatter.sanitizedLatencyMs(data.linkConnected, data.latencyMs)
    val linkValue = when {
        !data.linkConnected -> stringResource(R.string.bento_link_offline)
        safeLatency != null -> stringResource(R.string.bento_link_online, safeLatency)
        else -> stringResource(R.string.bento_link_online_pending)
    }
    val linkDotColor = if (data.linkConnected) semantic.statusOk else semantic.statusIdle

    val voiceCount = BentoSummaryFormatter.nonNegativeCount(data.todayVoiceCount)
    val voiceValue = stringResource(R.string.bento_voice_sub, voiceCount)

    val openTodos = BentoSummaryFormatter.nonNegativeCount(data.pendingTodosCount)
    val notesCount = BentoSummaryFormatter.nonNegativeCount(data.notesCount)
    val notesValue = stringResource(R.string.bento_notes_sub, openTodos, notesCount)

    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            BentoTile(
                title = stringResource(R.string.bento_pet_title),
                value = petValue,
                dotColor = petDotColor,
                painter = painterResource(charPreset.drawableRes),
                onClick = onPetClick,
                modifier = Modifier.weight(1f),
            )
            BentoTile(
                title = stringResource(R.string.bento_link_title),
                value = linkValue,
                dotColor = linkDotColor,
                icon = ShadeIcons.Link,
                onClick = onLinkClick,
                modifier = Modifier.weight(1f),
            )
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            BentoTile(
                title = stringResource(R.string.bento_voice_title),
                value = voiceValue,
                dotColor = MaterialTheme.colorScheme.primary,
                icon = ShadeIcons.Mic,
                onClick = onVoiceClick,
                modifier = Modifier.weight(1f),
            )
            BentoTile(
                title = stringResource(R.string.bento_notes_title),
                value = notesValue,
                dotColor = if (openTodos > 0) semantic.statusPending else semantic.statusOk,
                icon = ShadeIcons.Checklist,
                onClick = onNotesClick,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun BentoTile(
    title: String,
    value: String,
    dotColor: Color,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    painter: Painter? = null,
) {
    GlassCard(
        modifier = modifier
            .heightIn(min = 86.dp)
            .clip(RoundedCornerShape(ShadeTokens.CardCorner))
            .clickable(onClick = onClick),
        contentPadding = 12.dp,
        verticalSpacing = 8.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            when {
                painter != null -> Icon(
                    painter = painter,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(20.dp),
                )
                icon != null -> Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(20.dp),
                )
            }
            Box(
                modifier = Modifier
                    .size(8.dp)
                    .clip(CircleShape)
                    .background(dotColor),
            )
        }
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                softWrap = false,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = value,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                softWrap = false,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}
