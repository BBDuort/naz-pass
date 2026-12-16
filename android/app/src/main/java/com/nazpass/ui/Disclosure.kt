package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription

private const val OPEN_ANGLE = 180f
private const val CLOSED_ANGLE = 0f

@Composable
internal fun Disclosure(
    title: String,
    expanded: Boolean,
    toggle: () -> Unit,
    content: @Composable ColumnScope.() -> Unit,
) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    Surface(onClick = { if (touch()) toggle() }, shape = MaterialTheme.shapes.small, border = panelBorder(),
        color = if (expanded) colors.primaryContainer else colors.surfaceContainer,
        modifier = Modifier.fillMaxWidth().semantics { stateDescription = if (expanded) Ui.expanded else Ui.collapsed }) {
        Row(Modifier.heightIn(min = touchTarget).padding(horizontal = inset), verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            Icon(Icons.Outlined.ExpandMore, null, Modifier.rotate(if (expanded) OPEN_ANGLE else CLOSED_ANGLE))
        }
    }
    if (expanded) {
        Column(Modifier.fillMaxWidth().editorSectionEntrance(), verticalArrangement = Arrangement.spacedBy(inset), content = content)
    }
}
