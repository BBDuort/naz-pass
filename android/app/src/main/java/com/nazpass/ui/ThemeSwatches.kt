package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.*
import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.nazpass.engine.VaultSettings

private val previewTokens = listOf(Token.Background, Token.Surface, Token.Accent)
private val dotRadius = 5.dp
private val dotPitch = 14.dp
private val swatchRadius = 11.dp
private val ringWidth = 2.dp
private val ringGap = 3.dp

@Composable
internal fun ThemeSelector(settings: VaultSettings, select: (String) -> Unit) {
    val choices = remember(settings.customThemes) {
        Preset.entries.map { it.id to it.title } + settings.customThemes.map { it.id to it.name }
    }
    val title = settings.activeTheme()?.name ?: Preset.entries.find {
        it.id == settings.theme && settings.customColors.isEmpty()
    }?.title ?: Ui.custom
    Choice(Ui.theme, title, choices.map { it.second }, preview = { index ->
        val palette = if (index == null) LocalPalette.current else remember(settings.customThemes, index) {
            Palette(settings.copy(theme = choices[index].first, customColors = emptyMap()))
        }
        val edge = MaterialTheme.colorScheme.outline
        Canvas(Modifier.padding(end = gap).size(dotPitch * previewTokens.size, dotPitch)) {
            previewTokens.forEachIndexed { position, token ->
                val point = Offset((position + HALF) * dotPitch.toPx(), center.y)
                drawCircle(palette[token], dotRadius.toPx(), point)
                drawCircle(edge, dotRadius.toPx(), point, style = Stroke(edgeWidth.toPx()))
            }
        }
    }) { index -> select(choices[index].first) }
}

@Composable
internal fun SwatchStrip(enabled: Boolean, active: Token?, pick: (Token) -> Unit) {
    val palette = LocalPalette.current
    val colors = MaterialTheme.colorScheme
    val touch = LocalTouch.current
    FlowRow(horizontalArrangement = Arrangement.spacedBy(tight), verticalArrangement = Arrangement.spacedBy(tight)) {
        Token.entries.forEach { token ->
            val source = remember { MutableInteractionSource() }
            val pressed by source.collectIsPressedAsState()
            val hovered by source.collectIsHoveredAsState()
            val focused by source.collectIsFocusedAsState()
            val highlight = pressed || hovered || focused || active == token
            val pop by animateFloatAsState(if (pressed || hovered) SWATCH_POP else 1f, motion(SWATCH_MS), label = token.field)
            Column(Modifier.clip(MaterialTheme.shapes.small)
                .clickable(source, indication = null, enabled = enabled, role = Role.Button) { if (touch()) pick(token) }
                .padding(horizontal = tight).heightIn(min = touchTarget),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Canvas(Modifier.size(touchTarget - inset).graphicsLayer { scaleX = pop; scaleY = pop }) {
                    drawCircle(palette[token], swatchRadius.toPx())
                    drawCircle(colors.outline, swatchRadius.toPx(), style = Stroke(edgeWidth.toPx()))
                    if (highlight) drawCircle(colors.primary, (swatchRadius + ringGap).toPx(), style = Stroke(ringWidth.toPx()))
                }
                Text(token.field, style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}
