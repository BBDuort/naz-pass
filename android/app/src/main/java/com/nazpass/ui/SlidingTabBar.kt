package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp

private val tabIndicator = 3.dp
private val tabInset = 10.dp

@Composable
internal fun SlidingTabBar(active: WorkspaceTab, select: (WorkspaceTab) -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val tabs = WorkspaceTab.entries
    val position by animateFloatAsState(active.ordinal.toFloat(), motion(TAB_MS), label = "tabIndicator")
    Row(Modifier.fillMaxWidth().selectableGroup().drawBehind {
        val width = size.width / tabs.size
        val left = if (layoutDirection == LayoutDirection.Ltr) position else tabs.lastIndex - position
        val inset = tabInset.toPx()
        val height = tabIndicator.toPx()
        drawRoundRect(colors.primary, Offset(left * width + inset, size.height - height),
            Size(width - inset * 2, height), CornerRadius(height * HALF))
    }) {
        tabs.forEach { tab ->
            val selected = tab == active
            Box(Modifier.weight(1f).heightIn(min = touchTarget).selectable(selected, role = Role.Tab) {
                if (touch()) select(tab)
            }, contentAlignment = Alignment.Center) {
                Text(tab.label, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold,
                    color = if (selected) colors.onSurface else colors.onSurfaceVariant)
            }
        }
    }
}
