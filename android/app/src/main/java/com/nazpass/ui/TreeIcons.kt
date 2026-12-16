package com.nazpass.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.unit.dp
import com.nazpass.engine.AccountNode
import com.nazpass.engine.FolderNode
import com.nazpass.engine.TreeNode

internal val treeIconSize = 18.dp
internal const val ARTBOARD = 24f
internal const val ICON_STROKE = 1.8f
private val keyCenter = Offset(7f, 8f)
private const val KEY_RADIUS = 5f
private val outline = Stroke(ICON_STROKE, cap = StrokeCap.Round, join = StrokeJoin.Round)
private val closedFolder = Path().apply {
    moveTo(2f, 19f)
    lineTo(2f, 5f)
    lineTo(9f, 5f)
    lineTo(12f, 8f)
    lineTo(21f, 8f)
    lineTo(21f, 19f)
    close()
}
private val openFolder = Path().apply {
    moveTo(2f, 19f)
    lineTo(2f, 5f)
    lineTo(9f, 5f)
    lineTo(12f, 8f)
    lineTo(20f, 8f)
    lineTo(20f, 11f)
    moveTo(2f, 19f)
    lineTo(5f, 11f)
    lineTo(23f, 11f)
    lineTo(20f, 19f)
    close()
}
private val keyStem = Path().apply {
    moveTo(11f, 12f)
    lineTo(20f, 21f)
    lineTo(22f, 19f)
    moveTo(17f, 18f)
    lineTo(20f, 15f)
}
private val paper = Path().apply {
    moveTo(5f, 21f)
    lineTo(5f, 3f)
    lineTo(14f, 3f)
    lineTo(19f, 8f)
    lineTo(19f, 21f)
    close()
    moveTo(14f, 3f)
    lineTo(14f, 8f)
    lineTo(19f, 8f)
    moveTo(9f, 12f)
    lineTo(15f, 12f)
    moveTo(9f, 16f)
    lineTo(13f, 16f)
}

@Composable
internal fun TreeIcon(node: TreeNode, expanded: Boolean, selected: Boolean) {
    val token = when {
        selected -> Token.AccentText
        node is FolderNode -> Token.Accent
        node is AccountNode -> Token.Success
        else -> Token.TextMuted
    }
    val ink = LocalPalette.current[token]
    val path = when (node) {
        is FolderNode -> if (expanded) openFolder else closedFolder
        is AccountNode -> keyStem
        else -> paper
    }
    Canvas(Modifier.size(treeIconSize)) {
        scale(size.width / ARTBOARD, pivot = Offset.Zero) {
            if (node is AccountNode) drawCircle(ink, KEY_RADIUS, keyCenter, style = outline)
            drawPath(path, ink, style = outline)
        }
    }
}
