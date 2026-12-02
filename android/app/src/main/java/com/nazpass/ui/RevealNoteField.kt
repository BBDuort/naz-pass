package com.nazpass.ui

import android.graphics.Paint
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextLayoutResult

private const val ENTRANCE_MS = 180
private const val REVEAL_MS = 480
private const val PREVIEW_LIMIT = 384
private const val GLYPHS = "abcdefghjkmnpqrstuvwxyz23456789"

@Composable
internal fun Modifier.destinationEntrance(): Modifier {
    val progress = remember { Animatable(0f) }
    LaunchedEffect(progress) { progress.animateTo(1f, tween(ENTRANCE_MS)) }
    return graphicsLayer {
        alpha = progress.value
        translationY = gap.toPx() * (1f - alpha)
    }
}

@Composable
internal fun RevealNoteField(value: String, change: (String) -> Unit) {
    val colors = MaterialTheme.colorScheme
    val touch = LocalTouch.current
    val progress = remember { Animatable(if (value.isEmpty()) 1f else 0f) }
    var interrupted by remember { mutableStateOf(false) }
    var focused by remember { mutableStateOf(false) }
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val ink = remember { Paint(Paint.ANTI_ALIAS_FLAG) }
    LaunchedEffect(interrupted) {
        if (interrupted) progress.snapTo(1f)
        else progress.animateTo(1f, tween(REVEAL_MS, easing = LinearEasing))
    }
    val style = MaterialTheme.typography.bodyLarge.copy(color = colors.onSurface)
    Column(Modifier.fillMaxWidth().background(colors.surfaceContainerLowest, MaterialTheme.shapes.small)
        .border(edgeWidth, if (focused) colors.primary else colors.outline, MaterialTheme.shapes.small)
        .padding(inset), verticalArrangement = Arrangement.spacedBy(gap)) {
        Text(Ui.noteText, style = MaterialTheme.typography.labelMedium, color = colors.onSurfaceVariant)
        BasicTextField(value, { if (touch()) { interrupted = true; change(it) } },
            Modifier.fillMaxWidth().semantics { contentDescription = Ui.noteText }.onFocusChanged {
                focused = it.isFocused
                if (focused) interrupted = true
            }, textStyle = style, minLines = 4, onTextLayout = { layout = it },
            keyboardOptions = KeyboardOptions(autoCorrectEnabled = false),
            cursorBrush = SolidColor(colors.primary), decorationBox = { inner ->
                Box(Modifier.drawWithContent {
                    drawContent()
                    val text = layout ?: return@drawWithContent
                    if (interrupted || progress.value >= 1f || text.layoutInput.text.text != value) return@drawWithContent
                    val end = minOf(value.length, PREVIEW_LIMIT)
                    val canvas = drawContext.canvas.nativeCanvas
                    val frame = (progress.value * GLYPHS.length).toInt()
                    for (i in (progress.value * end).toInt() until end) {
                        val char = value[i]
                        if (char !in 'a'..'z' && char !in 'A'..'Z' && char !in '0'..'9') continue
                        val box = text.getBoundingBox(i)
                        if (box.width <= 0 || canvas.quickReject(box.left, box.top, box.right, box.bottom, android.graphics.Canvas.EdgeType.AA)) continue
                        ink.color = colors.surfaceContainerLowest.toArgb()
                        canvas.drawRect(box.left, box.top, box.right, box.bottom, ink)
                        val glyph = GLYPHS[(i * 17 + frame) % GLYPHS.length].toString()
                        ink.color = colors.primary.toArgb()
                        ink.textSize = style.fontSize.toPx()
                        ink.textScaleX = 1f
                        ink.textScaleX = box.width / ink.measureText(glyph)
                        canvas.drawText(glyph, box.left, text.getLineBaseline(text.getLineForOffset(i)), ink)
                    }
                }) { inner() }
            })
    }
}
