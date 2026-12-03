package com.nazpass.ui

import android.icu.text.BreakIterator
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import java.util.Locale

private const val ENTRANCE_MS = 180
private const val SCRAMBLE_HOLD_MS = 120
private const val REVEAL_SWEEP_MS = 720
private const val REVEAL_MS = SCRAMBLE_HOLD_MS + REVEAL_SWEEP_MS
private const val GLYPH_TICK_MS = 40
private const val WAVE_WIDTH = 4
private const val GLYPH_STRIDE = 17
private const val HALF = 0.5f
private const val GLYPHS = "abcdefghjkmnpqrstuvwxyz23456789"
private val LocalEntranceComplete = staticCompositionLocalOf { true }

@Composable
internal fun DestinationEntrance(content: @Composable (Modifier) -> Unit) {
    val progress = remember { Animatable(0f) }
    var complete by remember { mutableStateOf(false) }
    LaunchedEffect(progress) {
        progress.animateTo(1f, tween(ENTRANCE_MS))
        complete = true
    }
    CompositionLocalProvider(LocalEntranceComplete provides complete) {
        content(Modifier.graphicsLayer {
            alpha = progress.value
            translationY = gap.toPx() * (1f - alpha)
        })
    }
}

@Composable
internal fun RevealText(
    value: String,
    style: TextStyle,
    modifier: Modifier = Modifier,
    maxLines: Int = Int.MAX_VALUE,
    overflow: TextOverflow = TextOverflow.Clip,
) {
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val elapsed = rememberRevealElapsed(enabled = true, hasText = value.isNotEmpty())
    Text(value, modifier.revealText(value, style, elapsed, { layout }), style = style,
        maxLines = maxLines, overflow = overflow, onTextLayout = { layout = it })
}

@Composable
internal fun rememberRevealElapsed(enabled: Boolean, hasText: Boolean): Animatable<Float, *> {
    val ready = LocalEntranceComplete.current
    val elapsed = remember(enabled, hasText) { Animatable(if (enabled && hasText) 0f else REVEAL_MS.toFloat()) }
    LaunchedEffect(elapsed, ready) {
        if (enabled && hasText && ready) elapsed.animateTo(REVEAL_MS.toFloat(), tween(REVEAL_MS, easing = LinearEasing))
    }
    return elapsed
}

private data class Grapheme(val start: Int, val end: Int)

private fun revealableGraphemes(value: String): List<Grapheme> = buildList {
    val breaker = BreakIterator.getCharacterInstance(Locale.ROOT)
    breaker.setText(value)
    var start = breaker.first()
    var end = breaker.next()
    while (end != BreakIterator.DONE) {
        val point = value.codePointAt(start)
        if (!Character.isWhitespace(point) && !Character.isSpaceChar(point) &&
            Character.getType(point) != Character.CONTROL.toInt()) add(Grapheme(start, end))
        start = end
        end = breaker.next()
    }
}

@Composable
internal fun Modifier.revealText(
    value: String,
    style: TextStyle,
    elapsed: Animatable<Float, *>,
    layout: () -> TextLayoutResult?,
    active: Boolean = true,
): Modifier {
    if (!active || value.isEmpty()) return this
    val graphemes = remember(value) { revealableGraphemes(value) }
    val measure = rememberTextMeasurer(cacheSize = GLYPHS.length)
    val colors = MaterialTheme.colorScheme
    return drawWithContent {
        val text = layout()
        if (text == null || text.layoutInput.text.text != value || graphemes.isEmpty()) {
            if (text != null && text.layoutInput.text.text == value) drawContent()
            return@drawWithContent
        }
        val time = elapsed.value
        if (time >= REVEAL_MS) {
            drawContent()
            return@drawWithContent
        }
        val t = ((time - SCRAMBLE_HOLD_MS) / REVEAL_SWEEP_MS).coerceIn(0f, 1f)
        val settled = (graphemes.size * t * t * t).toInt()
        val frame = time.toInt() / GLYPH_TICK_MS
        val clip = drawContext.canvas.nativeCanvas.clipBounds
        val firstLine = text.getLineForVerticalPosition(clip.top.toFloat())
        val lastLine = text.getLineForVerticalPosition(clip.bottom.toFloat())
        val firstOffset = text.getLineStart(firstLine)
        val lastOffset = text.getLineEnd(lastLine, visibleEnd = true)
        val firstVisible = graphemes.binarySearchBy(firstOffset) { it.start }.let { if (it < 0) it.inv() else it }
        val first = maxOf(settled, firstVisible)
        val last = graphemes.binarySearchBy(lastOffset) { it.start }.let { if (it < 0) it.inv() else it }
        val covered = Path()
        for (index in first until last) {
            val (start, end) = graphemes[index]
            covered.addPath(text.getPathForRange(start, end))
        }
        clipPath(covered, ClipOp.Difference) { this@drawWithContent.drawContent() }
        for (index in first until last) {
            val (start, end) = graphemes[index]
            val cell = text.getPathForRange(start, end).getBounds()
            if (cell.width <= 0f || cell.height <= 0f) continue
            val glyph = GLYPHS[(index % GLYPHS.length * GLYPH_STRIDE + frame) % GLYPHS.length].toString()
            val glyphLayout = measure.measure(glyph, style)
            val width = glyphLayout.size.width.toFloat()
            if (width <= 0f) continue
            val center = Offset(cell.center.x, text.getLineBaseline(text.getLineForOffset(start)))
            val emphasis = (1f - (index - settled).toFloat() / WAVE_WIDTH).coerceAtLeast(0f)
            val tint = lerp(colors.onSurfaceVariant, colors.primary, emphasis)
            val scale = minOf(1f, cell.width / width)
            scale(scale, pivot = center) {
                drawText(glyphLayout, color = tint, topLeft = Offset(center.x - width * HALF, center.y - glyphLayout.firstBaseline))
            }
        }
    }
}
