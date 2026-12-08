package com.hwanshen.phantomshade.ui.screens

import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.overlay.PetCharacterPreset
import com.hwanshen.phantomshade.overlay.PetOverlayPrefs
import com.hwanshen.phantomshade.overlay.PetSyncBus
import com.hwanshen.phantomshade.ui.AppStateHolder
import com.hwanshen.phantomshade.ui.BentoSummaryData
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.GlassTier
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.SegmentedSelector
import com.hwanshen.phantomshade.ui.components.SettingsSwitchRow
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.home.BentoSummaryGrid
import com.hwanshen.phantomshade.ui.theme.ShadeTokens
import com.hwanshen.phantomshade.ui.theme.shadeSemantic
import com.hwanshen.phantomshade.util.AssistantAvatarCropDialog
import com.hwanshen.phantomshade.util.AssistantAvatarHelper
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * Tab 1 (#60/#63/#69/#74):
 * - 2x2 Bento summary dashboard at top
 * - Floating Pet start/stop hero card + Ask Phone AI shortcut (#69)
 * - 4 built-in vector characters + AssistantAvatarCropDialog image/GIF cropper (#63)
 * - Continuous size/opacity/edge-peek sliders + position lock + fullscreen auto-hide (#74)
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PetScreen(
    state: AppStateHolder,
    onRequestAudioPermission: () -> Unit,
    bentoData: BentoSummaryData = BentoSummaryData(
        petRunning = state.serviceRunning,
        linkConnected = state.connected,
    ),
    onNavigateLink: () -> Unit = {},
    onNavigateNotes: () -> Unit = {},
    onOpenVoiceModels: () -> Unit = {},
    onOpenAiChat: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val semantic = MaterialTheme.colorScheme.shadeSemantic

    var scaleSlider by remember { mutableFloatStateOf(PetOverlayPrefs.getScale(context)) }
    var idleAlphaSlider by remember { mutableFloatStateOf(PetOverlayPrefs.getIdleAlpha(context)) }
    var edgePeekRatio by remember { mutableFloatStateOf(PetOverlayPrefs.getEdgePeekRatio(context)) }
    var avatarShape by remember { mutableStateOf(PetOverlayPrefs.getAvatarShape(context)) }
    var hasCustomAvatar by remember { mutableStateOf(PetOverlayPrefs.getAvatarPath(context) != null) }
    var selectedCharacter by remember { mutableStateOf(PetOverlayPrefs.getBuiltinCharacter(context)) }
    var lockPosition by remember { mutableStateOf(PetOverlayPrefs.isPositionLocked(context)) }
    var autoHideFullscreen by remember { mutableStateOf(PetOverlayPrefs.isAutoHideFullscreen(context)) }
    var pendingCropUri by remember { mutableStateOf<Uri?>(null) }

    var desktopState by remember { mutableStateOf(PetSyncBus.desktopState) }
    var desktopSkin by remember { mutableStateOf(PetSyncBus.desktopSkinName) }

    DisposableEffect(Unit) {
        val listener: (String, String) -> Unit = { st, skin ->
            desktopState = st
            desktopSkin = skin
        }
        val settingsListener: () -> Unit = {
            lockPosition = PetOverlayPrefs.isPositionLocked(context)
            autoHideFullscreen = PetOverlayPrefs.isAutoHideFullscreen(context)
            selectedCharacter = PetOverlayPrefs.getBuiltinCharacter(context)
            hasCustomAvatar = PetOverlayPrefs.getAvatarPath(context) != null
        }
        PetSyncBus.addStateListener(listener)
        PetSyncBus.addSettingsListener(settingsListener)
        onDispose {
            PetSyncBus.removeStateListener(listener)
            PetSyncBus.removeSettingsListener(settingsListener)
        }
    }

    val avatarSavedMsg = stringResource(R.string.pet_avatar_saved)
    val avatarFailedMsg = stringResource(R.string.pet_avatar_failed)
    val avatarResetMsg = stringResource(R.string.pet_avatar_reset_done)

    val imagePicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri != null) {
            pendingCropUri = uri
        }
    }

    val peekValues = listOf(0.4f, 0.6f, 0.8f)
    val peekLabels = listOf(
        stringResource(R.string.pet_edge_peek_40),
        stringResource(R.string.pet_edge_peek_60),
        stringResource(R.string.pet_edge_peek_80),
    )
    val selectedPeekIndex = peekValues.indexOfFirst { kotlin.math.abs(it - edgePeekRatio) < 0.05f }
        .let { if (it >= 0) it else 2 }

    val shapeValues = listOf(
        PetOverlayPrefs.SHAPE_CIRCLE,
        PetOverlayPrefs.SHAPE_ROUNDED,
        PetOverlayPrefs.SHAPE_ORIGINAL,
    )
    val shapeLabels = listOf(
        stringResource(R.string.pet_avatar_shape_circle),
        stringResource(R.string.pet_avatar_shape_rounded),
        stringResource(R.string.pet_avatar_shape_original),
    )
    val selectedShapeIndex = shapeValues.indexOf(avatarShape).let { if (it >= 0) it else 0 }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        // ── #60 Home 2x2 Bento Summary Dashboard ────────────
        BentoSummaryGrid(
            data = bentoData,
            onPetClick = {
                if (state.serviceRunning) {
                    state.stopFloatingPet()
                } else {
                    state.startFloatingPet(onRequestAudioPermission)
                }
            },
            onLinkClick = onNavigateLink,
            onVoiceClick = onOpenVoiceModels,
            onNotesClick = onNavigateNotes,
        )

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
                        painter = painterResource(selectedCharacter.drawableRes),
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
                        if (lockPosition) {
                            StatusPill(
                                text = stringResource(R.string.bento_pet_locked),
                                tone = StatusTone.PENDING,
                            )
                        }
                        if (state.connected) {
                            StatusPill(
                                text = stringResource(R.string.pet_sync_desktop_badge, desktopState),
                                tone = StatusTone.OK,
                            )
                        }
                        if (desktopSkin.isNotBlank()) {
                            StatusPill(
                                text = stringResource(R.string.pet_sync_skin_badge, desktopSkin),
                                tone = StatusTone.IDLE,
                            )
                        }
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

            OutlinedButton(
                onClick = onOpenAiChat,
                modifier = Modifier.fillMaxWidth(),
            ) {
                Icon(
                    imageVector = ShadeIcons.Sparkles,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(stringResource(R.string.byok_open_chat_btn))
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

        // ── #63 Built-in Vector Characters & Custom Cropper ──
        GlassCard {
            SectionHeader(title = stringResource(R.string.pet_character_title))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                PetCharacterPreset.entries.forEach { preset ->
                    val isSelected = selectedCharacter == preset && !hasCustomAvatar
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(14.dp))
                            .background(
                                if (isSelected) MaterialTheme.colorScheme.primaryContainer
                                else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f),
                            )
                            .then(
                                if (isSelected) {
                                    Modifier.border(
                                        width = 1.5.dp,
                                        color = MaterialTheme.colorScheme.primary,
                                        shape = RoundedCornerShape(14.dp),
                                    )
                                } else {
                                    Modifier
                                },
                            )
                            .clickable {
                                selectedCharacter = preset
                                PetOverlayPrefs.setBuiltinCharacter(context, preset)
                                if (hasCustomAvatar) {
                                    PetOverlayPrefs.clearCustomAvatar(context)
                                    hasCustomAvatar = false
                                }
                            }
                            .padding(vertical = 10.dp, horizontal = 4.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Icon(
                            painter = painterResource(preset.drawableRes),
                            contentDescription = stringResource(preset.labelRes),
                            tint = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(28.dp),
                        )
                        Text(
                            text = stringResource(preset.labelRes),
                            style = MaterialTheme.typography.labelSmall,
                            color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }

            HorizontalDivider(color = semantic.cardBorder)
            SectionHeader(title = stringResource(R.string.pet_avatar_section_title))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Button(
                    onClick = { imagePicker.launch(arrayOf("image/*")) },
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.pet_avatar_pick_btn),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                OutlinedButton(
                    onClick = {
                        PetOverlayPrefs.clearCustomAvatar(context)
                        hasCustomAvatar = false
                        Toast.makeText(context, avatarResetMsg, Toast.LENGTH_SHORT).show()
                    },
                    enabled = hasCustomAvatar,
                    modifier = Modifier.weight(1f),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = stringResource(R.string.pet_avatar_reset_vector),
                        maxLines = 1,
                        softWrap = false,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            Text(
                text = stringResource(R.string.pet_avatar_shape_label),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            SegmentedSelector(
                options = shapeLabels,
                selectedIndex = selectedShapeIndex,
                onSelect = { idx ->
                    val chosen = shapeValues[idx]
                    avatarShape = chosen
                    PetOverlayPrefs.setAvatarShape(context, chosen)
                },
            )
        }

        // ── #27 / #74 Appearance, Position Lock & Fullscreen Auto-Hide ─
        GlassCard {
            SectionHeader(title = stringResource(R.string.pet_appearance_title))

            Text(
                text = stringResource(R.string.pet_scale_label, (scaleSlider * 100f).roundToInt()),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Slider(
                value = scaleSlider,
                onValueChange = { v ->
                    val snapped = (v * 20f).roundToInt() / 20f
                    scaleSlider = snapped
                    state.updatePetScale(snapped)
                    PetOverlayPrefs.setScale(context, snapped)
                },
                valueRange = PetOverlayPrefs.SCALE_MIN..PetOverlayPrefs.SCALE_MAX,
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                text = stringResource(R.string.pet_scale_live_hint),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )

            Text(
                text = stringResource(R.string.pet_idle_alpha_label, (idleAlphaSlider * 100f).roundToInt()),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Slider(
                value = idleAlphaSlider,
                onValueChange = { v ->
                    val snapped = (v * 20f).roundToInt() / 20f
                    idleAlphaSlider = snapped
                    PetOverlayPrefs.setIdleAlpha(context, snapped)
                },
                valueRange = PetOverlayPrefs.ALPHA_MIN..PetOverlayPrefs.ALPHA_MAX,
                modifier = Modifier.fillMaxWidth(),
            )

            Text(
                text = stringResource(R.string.pet_edge_peek_label),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            SegmentedSelector(
                options = peekLabels,
                selectedIndex = selectedPeekIndex,
                onSelect = { idx ->
                    val chosen = peekValues[idx]
                    edgePeekRatio = chosen
                    PetOverlayPrefs.setEdgePeekRatio(context, chosen)
                },
            )

            HorizontalDivider(color = semantic.cardBorder)
            SettingsSwitchRow(
                title = stringResource(R.string.pet_lock_position_title),
                subtitle = stringResource(R.string.pet_lock_position_subtitle),
                checked = lockPosition,
                onCheckedChange = { locked ->
                    lockPosition = locked
                    PetOverlayPrefs.setPositionLocked(context, locked)
                },
            )
            HorizontalDivider(color = semantic.cardBorder)
            SettingsSwitchRow(
                title = stringResource(R.string.pet_fullscreen_hide_title),
                subtitle = stringResource(R.string.pet_fullscreen_hide_subtitle),
                checked = autoHideFullscreen,
                onCheckedChange = { enabled ->
                    autoHideFullscreen = enabled
                    PetOverlayPrefs.setAutoHideFullscreen(context, enabled)
                },
            )
        }

        // ── Quick Gestures Card (#79, #74) ──────────────────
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
                text = stringResource(R.string.pet_tip_single_tap),
            )
            PetGestureRow(
                icon = Icons.Rounded.Check,
                text = stringResource(R.string.pet_tip_double_tap),
            )
            PetGestureRow(
                icon = Icons.Rounded.Lock,
                text = stringResource(R.string.pet_tip_long_press),
            )
        }
    }

    pendingCropUri?.let { uri ->
        AssistantAvatarCropDialog(
            uri = uri,
            initialShape = avatarShape,
            onDismiss = { pendingCropUri = null },
            onLoadError = { errMsg ->
                pendingCropUri = null
                Toast.makeText(context, errMsg, Toast.LENGTH_SHORT).show()
            },
            onConfirmCrop = { zoom, ox, oy, chosenShape ->
                pendingCropUri = null
                scope.launch {
                    val res = AssistantAvatarHelper.savePetAvatarFromUri(
                        ctx = context,
                        uri = uri,
                        zoomScale = zoom,
                        offsetXNorm = ox,
                        offsetYNorm = oy,
                        preferredShape = chosenShape,
                    )
                    res.onSuccess {
                        avatarShape = chosenShape
                        hasCustomAvatar = true
                        Toast.makeText(context, avatarSavedMsg, Toast.LENGTH_SHORT).show()
                    }.onFailure {
                        Toast.makeText(context, avatarFailedMsg, Toast.LENGTH_SHORT).show()
                    }
                }
            },
        )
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
