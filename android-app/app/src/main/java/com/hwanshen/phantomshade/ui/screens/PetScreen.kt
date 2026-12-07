package com.hwanshen.phantomshade.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.GlassTier
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone

/**
 * Tab 1: Floating Pet control, overlay permission helper, size selector, and gesture tips.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PetScreen(
    state: AppStateHolder,
    onRequestAudioPermission: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val sizeScales = listOf(0.8f, 1.0f, 1.2f)
    val sizeLabels = listOf(
        stringResource(R.string.pet_size_small),
        stringResource(R.string.pet_size_medium),
        stringResource(R.string.pet_size_large),
    )
    val selectedSizeIndex = sizeScales.indexOfFirst { it == state.petScale }.let { if (it >= 0) it else 1 }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // ── Hero Card ───────────────────────────────────────
        GlassCard(tier = GlassTier.FLOATING) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(64.dp)
                        .clip(RoundedCornerShape(18.dp))
                        .background(MaterialTheme.colorScheme.primaryContainer),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        painter = painterResource(R.drawable.ic_pet_ghost),
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(36.dp),
                    )
                }

                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Text(
                        text = stringResource(R.string.pet_hero_title),
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        StatusPill(
                            text = stringResource(
                                if (state.serviceRunning) R.string.pet_status_running else R.string.pet_status_stopped,
                            ),
                            tone = if (state.serviceRunning) StatusTone.OK else StatusTone.IDLE,
                        )
                        StatusPill(
                            text = stringResource(
                                if (state.overlayGranted) R.string.pet_perm_granted else R.string.pet_perm_missing,
                            ),
                            tone = if (state.overlayGranted) StatusTone.OK else StatusTone.ERROR,
                        )
                    }
                }

                Button(
                    onClick = {
                        if (state.serviceRunning) {
                            state.stopFloatingPet()
                        } else {
                            state.startFloatingPet(onRequestAudioPermission)
                        }
                    },
                    colors = if (state.serviceRunning) {
                        ButtonDefaults.buttonColors(
                            containerColor = MaterialTheme.colorScheme.surfaceVariant,
                            contentColor = MaterialTheme.colorScheme.onSurface,
                        )
                    } else {
                        ButtonDefaults.buttonColors()
                    },
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(
                            if (state.serviceRunning) R.string.pet_btn_stop else R.string.pet_btn_start,
                        ),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }

        // ── Overlay Permission Prompt (visible only when missing) ─
        AnimatedVisibility(
            visible = !state.overlayGranted,
            enter = expandVertically() + fadeIn(),
            exit = shrinkVertically() + fadeOut(),
        ) {
            GlassCard {
                SectionHeader(title = stringResource(R.string.pet_perm_section_title))
                Text(
                    text = stringResource(R.string.pet_perm_description),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Button(
                        onClick = { state.openOverlayPermissionSettings() },
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                    ) {
                        Text(
                            text = stringResource(R.string.pet_perm_btn_grant),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    OutlinedButton(
                        onClick = { state.recheckOverlayPermission() },
                        modifier = Modifier.weight(1f),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                    ) {
                        Text(
                            text = stringResource(R.string.pet_perm_btn_recheck),
                            maxLines = 1,
                            softWrap = false,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
        }

        // ── Appearance: Pet Size ────────────────────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.pet_appearance_title))
            SegmentedSelector(
                options = sizeLabels,
                selectedIndex = selectedSizeIndex,
                onSelect = { idx -> state.updatePetScale(sizeScales[idx]) },
            )
            Text(
                text = stringResource(R.string.pet_size_hint),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }

        // ── Quick Gestures Card ─────────────────────────────
        GlassCard {
            SectionHeader(title = stringResource(R.string.pet_tips_title))
            PetGestureRow(
                icon = Icons.Rounded.PlayArrow,
                text = stringResource(R.string.pet_tip_drag),
            )
            PetGestureRow(
                icon = Icons.Rounded.Info,
                text = stringResource(R.string.pet_tip_edge),
            )
            PetGestureRow(
                icon = Icons.Rounded.Check,
                text = stringResource(R.string.pet_tip_double_tap),
            )
        }
    }
}

@Composable
private fun PetGestureRow(
    icon: ImageVector,
    text: String,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(
            modifier = Modifier
                .size(28.dp)
                .clip(CircleShape)
                .background(MaterialTheme.colorScheme.surfaceVariant),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(16.dp),
            )
        }
        Text(
            text = text,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
    }
}
