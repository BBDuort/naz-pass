package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.dp

private val chevronHalfWidth = 3.dp
private val chevronHalfHeight = 2.dp
private val chevronStroke = 1.5.dp
private val chevronSize = 18.dp

@Composable
internal fun Chevron(expanded: Boolean, description: String? = null) {
    val angle by animateFloatAsState(if (expanded) folderAngle else closedAngle, motion(SECTION_MS), label = "chevron")
    val ink = LocalContentColor.current
    Canvas(Modifier.size(chevronSize).rotate(angle).semantics { if (description != null) contentDescription = description }) {
        val halfWidth = chevronHalfWidth.toPx()
        val rise = chevronHalfHeight.toPx()
        val point = center + Offset(0f, rise)
        drawLine(ink, center - Offset(halfWidth, rise), point, chevronStroke.toPx(), StrokeCap.Round)
        drawLine(ink, point, center + Offset(halfWidth, -rise), chevronStroke.toPx(), StrokeCap.Round)
    }
}

@Composable
internal fun Disclosure(
    title: String,
    expanded: Boolean,
    toggle: () -> Unit,
    onOpened: (suspend () -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val source = remember { MutableInteractionSource() }
    val fraction by animateFloatAsState(if (expanded) 1f else 0f, motion(SECTION_MS), label = "disclosure")
    Column(Modifier.fillMaxWidth()) {
        Surface(onClick = { if (touch()) toggle() }, shape = MaterialTheme.shapes.small, interactionSource = source,
            border = BorderStroke(edgeWidth, lerp(colors.edge, colors.primary, fraction)),
            color = lerp(colors.surfaceVariant, colors.primaryContainer, fraction), contentColor = colors.onSurface,
            modifier = Modifier.fillMaxWidth().pressFeedback(source).semantics {
                stateDescription = if (expanded) Ui.expanded else Ui.collapsed
            }) {
            Row(Modifier.heightIn(min = touchTarget).padding(horizontal = inset), verticalAlignment = Alignment.CenterVertically) {
                Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                Chevron(expanded)
            }
        }
        ExpandSection(expanded, onOpened) {
            Column(Modifier.fillMaxWidth().padding(top = gap), verticalArrangement = Arrangement.spacedBy(inset), content = content)
        }
    }
}
