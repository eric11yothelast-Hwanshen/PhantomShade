package com.hwanshen.phantomshade.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Clear
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Notifications
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.hwanshen.phantomshade.R
import com.hwanshen.phantomshade.ui.SettingsCatalog
import com.hwanshen.phantomshade.ui.SettingsCatalogEntry
import com.hwanshen.phantomshade.ui.SettingsCategory
import com.hwanshen.phantomshade.ui.SettingsCategoryRegistry
import com.hwanshen.phantomshade.ui.components.GlassCard
import com.hwanshen.phantomshade.ui.components.PhantomMotion
import com.hwanshen.phantomshade.ui.components.SectionHeader
import com.hwanshen.phantomshade.ui.components.ShadeIcons
import com.hwanshen.phantomshade.ui.components.StatusPill
import com.hwanshen.phantomshade.ui.components.StatusTone
import com.hwanshen.phantomshade.ui.theme.ShadeTokens

/**
 * #59 8-category searchable Settings home hub (ported from PhantomCheck SettingsHomeScreen):
 * - Top search bar indexing all 8 categories (automatically matches folded Advanced entries)
 * - 4 core categories visible immediately
 * - 4 advanced categories collapsed by default with persisted toggle state
 */
@Composable
fun SettingsHomeScreen(
    searchQuery: String,
    onSearchQueryChange: (String) -> Unit,
    advancedExpanded: Boolean,
    onToggleAdvancedExpanded: () -> Unit,
    shizukuInstalled: Boolean,
    onSelectCategory: (SettingsCategory) -> Unit,
    onSelectSearchHit: (SettingsCatalogEntry) -> Unit,
    modifier: Modifier = Modifier,
) {
    val entries = SettingsCatalog.entries.filter {
        shizukuInstalled || it.id != SettingsCatalog.ID_SHIZUKU
    }
    val localizedLabels = entries.associate { entry ->
        entry.id to "${stringResource(entry.titleRes)} ${stringResource(entry.subtitleRes)}"
    }
    val matchingIds = SettingsCatalog.filterMatchingIds(searchQuery, localizedLabels)
    val matchingEntries = entries.filter { it.id in matchingIds }

    LazyColumn(
        modifier = modifier
            .fillMaxSize()
            .padding(horizontal = 16.dp),
        contentPadding = PaddingValues(top = 12.dp, bottom = 112.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            OutlinedTextField(
                value = searchQuery,
                onValueChange = onSearchQueryChange,
                placeholder = { Text(stringResource(R.string.settings_search_placeholder)) },
                leadingIcon = {
                    Icon(imageVector = Icons.Rounded.Search, contentDescription = null)
                },
                trailingIcon = {
                    if (searchQuery.isNotEmpty()) {
                        IconButton(onClick = { onSearchQueryChange("") }) {
                            Icon(
                                imageVector = Icons.Rounded.Clear,
                                contentDescription = stringResource(R.string.common_cancel),
                            )
                        }
                    }
                },
                singleLine = true,
                shape = RoundedCornerShape(ShadeTokens.InputCorner),
                modifier = Modifier.fillMaxWidth(),
            )
        }

        if (searchQuery.isNotBlank()) {
            if (matchingEntries.isEmpty()) {
                item {
                    GlassCard {
                        Text(
                            text = stringResource(R.string.settings_search_empty),
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            } else {
                items(matchingEntries, key = { it.id }) { entry ->
                    val isFolded = SettingsCategoryRegistry.isFoldedByDefault(entry.id)
                    GlassCard(
                        modifier = Modifier
                            .clip(RoundedCornerShape(ShadeTokens.CardCorner))
                            .clickable { onSelectSearchHit(entry) },
                        contentPadding = 14.dp,
                        verticalSpacing = 4.dp,
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = stringResource(entry.titleRes),
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.weight(1f),
                            )
                            if (isFolded) {
                                StatusPill(
                                    text = stringResource(R.string.search_folded_badge),
                                    tone = StatusTone.PENDING,
                                )
                            }
                        }
                        Text(
                            text = "${stringResource(entry.category.titleRes)} · ${stringResource(entry.subtitleRes)}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
        } else {
            item {
                SectionHeader(title = stringResource(R.string.settings_primary_section))
            }
            items(SettingsCategoryRegistry.PRIMARY_CATEGORIES, key = { it.name }) { cat ->
                CategoryEntryCard(
                    category = cat,
                    onClick = { onSelectCategory(cat) },
                )
            }

            item {
                val arrowRotation by animateFloatAsState(
                    targetValue = if (advancedExpanded) 180f else 0f,
                    label = "advChevron",
                )
                Spacer(Modifier.height(4.dp))
                GlassCard(
                    modifier = Modifier
                        .clip(RoundedCornerShape(ShadeTokens.CardCorner))
                        .clickable(onClick = onToggleAdvancedExpanded),
                    contentPadding = 14.dp,
                    verticalSpacing = 2.dp,
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = stringResource(R.string.settings_advanced_group_title),
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.primary,
                            )
                            Text(
                                text = stringResource(R.string.settings_advanced_group_desc),
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Icon(
                            imageVector = Icons.Rounded.KeyboardArrowDown,
                            contentDescription = null,
                            modifier = Modifier.graphicsLayer { rotationZ = arrowRotation },
                        )
                    }
                }
            }

            item {
                AnimatedVisibility(
                    visible = advancedExpanded,
                    enter = PhantomMotion.ExpandEnter,
                    exit = PhantomMotion.ExpandExit,
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        SettingsCategoryRegistry.ADVANCED_CATEGORIES.forEach { cat ->
                            CategoryEntryCard(
                                category = cat,
                                onClick = { onSelectCategory(cat) },
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CategoryEntryCard(
    category: SettingsCategory,
    onClick: () -> Unit,
) {
    GlassCard(
        modifier = Modifier
            .clip(RoundedCornerShape(ShadeTokens.CardCorner))
            .clickable(onClick = onClick),
        contentPadding = 14.dp,
        verticalSpacing = 4.dp,
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Box(modifier = Modifier.size(28.dp), contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = categoryIcon(category),
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(22.dp),
                )
            }
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = stringResource(category.titleRes),
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Text(
                    text = stringResource(category.subtitleRes),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Icon(
                imageVector = Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

private fun categoryIcon(category: SettingsCategory): ImageVector = when (category) {
    SettingsCategory.QUICK -> ShadeIcons.Bolt
    SettingsCategory.PET_APPEARANCE -> ShadeIcons.Palette
    SettingsCategory.VOICE_MODELS -> ShadeIcons.Mic
    SettingsCategory.LINK -> ShadeIcons.Link
    SettingsCategory.KEEP_ALIVE -> ShadeIcons.Shield
    SettingsCategory.NOTIF_DND -> Icons.Rounded.Notifications
    SettingsCategory.DATA_BACKUP -> ShadeIcons.Storage
    SettingsCategory.ABOUT_UPDATES -> Icons.Rounded.Info
}
