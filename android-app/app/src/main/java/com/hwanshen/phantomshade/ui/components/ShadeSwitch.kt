package com.hwanshen.phantomshade.ui.components

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier

/**
 * Legacy switch entrypoint delegating to [FluidSwitch] (#64).
 */
@Composable
fun ShadeSwitch(
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    FluidSwitch(
        checked = checked,
        onCheckedChange = onCheckedChange,
        modifier = modifier,
        enabled = enabled,
    )
}
