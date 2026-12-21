package com.nazpass.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

private val checkWidth = 12.dp
private val checkGap = 5.dp
private val checkStroke = 1.8.dp
private val checkBend = Offset(4f, 4f)
private val checkEnd = Offset(11f, -4f)
private const val SUCCESS_TINT = 0.15f
private const val SUCCESS_PULSE = 0.25f
private val buttonPadding = PaddingValues(horizontal = inset, vertical = gap)

@Composable
internal fun Action(label: String, enabled: Boolean = true, danger: Boolean = false, act: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val source = remember { MutableInteractionSource() }
    OutlinedButton({ if (touch()) act() }, Modifier.pressFeedback(source), enabled, interactionSource = source,
        shape = MaterialTheme.shapes.small, contentPadding = buttonPadding,
        colors = ButtonDefaults.outlinedButtonColors(containerColor = colors.surfaceVariant,
            contentColor = if (danger) colors.error else colors.onSurface),
        border = BorderStroke(edgeWidth, if (danger) colors.error else colors.edge)) { Text(label) }
}

@Composable
internal fun Primary(label: String, enabled: Boolean = true, modifier: Modifier = Modifier.fillMaxWidth(), act: () -> Unit) {
    val touch = LocalTouch.current
    val source = remember { MutableInteractionSource() }
    var blocked by remember { mutableIntStateOf(0) }
    val feedback = if (enabled) Modifier else Modifier.pointerInput(touch) {
        detectTapGestures { if (touch()) blocked++ }
    }
    Button({ if (touch()) act() }, modifier.shake(blocked).then(feedback).pressFeedback(source, primary = true),
        enabled, shape = MaterialTheme.shapes.small, interactionSource = source, contentPadding = buttonPadding) {
        Text(label, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
private fun CopyFeedback(copy: () -> Boolean, confirmation: Int = 0, content: @Composable (Float, Boolean, () -> Unit) -> Unit) {
    val touch = LocalTouch.current
    var request by remember { mutableIntStateOf(0) }
    var copied by remember { mutableStateOf(false) }
    val fraction = remember { Animatable(0f) }
    LaunchedEffect(confirmation) {
        if (confirmation != 0) {
            copied = true
            request++
        }
    }
    if (request != 0) LaunchedEffect(request) {
        if (copied) {
            fraction.animateTo(1f, motion(COPY_MS))
            delay(COPY_HOLD_MS)
            copied = false
            fraction.animateTo(0f, motion(COPY_MS))
        } else fraction.snapTo(0f)
    }
    content(fraction.value, copied) {
        copied = touch() && copy()
        request++
    }
}

@Composable
private fun LatchedFeedback(latched: Boolean, copy: () -> Boolean, content: @Composable (Float, Boolean, () -> Unit) -> Unit) {
    val touch = LocalTouch.current
    val fraction = remember { Animatable(if (latched) 1f else 0f) }
    LaunchedEffect(latched) {
        val target = if (latched) 1f else 0f
        if (fraction.value != target) fraction.animateTo(target, motion(COPY_MS))
    }
    content(fraction.value, latched) { if (touch()) copy() }
}

private fun successTint(progress: Float) = SUCCESS_TINT * progress + SUCCESS_PULSE * progress * (1f - progress)

@Composable
internal fun CopyButton(
    value: String,
    enabled: Boolean = value.isNotEmpty(),
    label: String = Ui.copy,
    latched: Boolean? = null,
    copy: () -> Boolean,
) {
    if (latched != null) {
        LatchedFeedback(enabled && latched, copy) { progress, confirmed, click ->
            FeedbackButtonContent(label, Ui.copied, enabled, primary = false, progress, confirmed, click)
        }
    } else key(value, enabled) {
        FeedbackButton(label, Ui.copied, enabled, act = copy)
    }
}

@Composable
internal fun FeedbackButton(label: String, result: String, enabled: Boolean, primary: Boolean = false,
                            confirmation: Int = 0, act: () -> Boolean) {
    CopyFeedback(act, confirmation) { progress, confirmed, click ->
        FeedbackButtonContent(label, result, enabled, primary, progress, confirmed, click)
    }
}

@Composable
private fun FeedbackButtonContent(
    label: String,
    result: String,
    enabled: Boolean,
    primary: Boolean,
    progress: Float,
    confirmed: Boolean,
    click: () -> Unit,
) {
    val colors = MaterialTheme.colorScheme
    val ink = if (primary) colors.onPrimary else LocalPalette.current[Token.Success]
    val source = remember { MutableInteractionSource() }
    val fill = if (primary) colors.primary else colors.surfaceVariant
    OutlinedButton(click, Modifier.pressFeedback(source, primary), enabled, shape = MaterialTheme.shapes.small,
        interactionSource = source, border = BorderStroke(edgeWidth, if (primary) fill else colors.edge),
        contentPadding = PaddingValues(horizontal = gap, vertical = gap),
        colors = ButtonDefaults.outlinedButtonColors(containerColor = lerp(fill, ink, successTint(progress)),
            contentColor = if (primary) colors.onPrimary else colors.onSurface)) {
        Box(contentAlignment = Alignment.Center) {
            Text(label, Modifier.alpha(1f - progress).visibleLabel(!confirmed))
            Row(Modifier.alpha(progress).visibleLabel(confirmed), horizontalArrangement = Arrangement.spacedBy(checkGap),
                verticalAlignment = Alignment.CenterVertically) {
                Checkmark(ink, progress)
                Text(result, color = ink)
            }
        }
    }
}

private fun Modifier.visibleLabel(visible: Boolean) = if (visible) this else clearAndSetSemantics { }

internal fun copyMarkColor(selected: Boolean, colors: ColorScheme, palette: Palette) =
    if (selected) colors.onPrimary else palette[Token.Success]

@Composable
internal fun CopyIconButton(
    value: String,
    tint: Color,
    selected: Boolean,
    latched: Boolean? = null,
    copy: () -> Boolean,
) {
    @Composable
    fun content(progress: Float, copied: Boolean, click: () -> Unit) {
        val ink = copyMarkColor(selected, MaterialTheme.colorScheme, LocalPalette.current)
        IconButton(click, Modifier.semantics {
            contentDescription = Ui.copy
            if (copied) stateDescription = Ui.copied
        }, enabled = value.isNotEmpty(), colors = IconButtonDefaults.iconButtonColors(
            containerColor = ink.copy(alpha = successTint(progress)))) {
            Icon(Icons.Outlined.ContentCopy, null, Modifier.alpha(1f - progress), tint)
            Checkmark(ink, progress, Modifier.alpha(progress))
        }
    }
    if (latched != null) {
        LatchedFeedback(value.isNotEmpty() && latched, copy) { progress, copied, click -> content(progress, copied, click) }
    } else key(value) {
        CopyFeedback(copy) { progress, copied, click -> content(progress, copied, click) }
    }
}

@Composable
private fun Checkmark(ink: Color, progress: Float, modifier: Modifier = Modifier) {
    Canvas(modifier.size(checkWidth)) {
        if (progress <= 0f) return@Canvas
        val path = Path().apply {
            moveTo(0f, center.y)
            lineTo(checkBend.x * density, center.y + checkBend.y * density)
            lineTo(checkEnd.x * density, center.y + checkEnd.y * density)
        }
        val measure = PathMeasure().apply { setPath(path, false) }
        val segment = Path()
        measure.getSegment(0f, measure.length * progress, segment)
        drawPath(segment, ink, style = Stroke(checkStroke.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}
