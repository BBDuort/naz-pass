package com.nazpass.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.progressSemantics
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.unit.dp
import kotlin.math.cos

private val switchWidth = 38.dp
private val switchHeight = 22.dp
private val trackInset = 2.dp
private val thumbInset = 3.dp
private val gaugeHeight = 5.dp
private val statusRadius = 14.dp
private const val GAUGE_SCALE_BITS = 128f
private const val WARNING_BITS = 32.0
private const val ACCENT_BITS = 64.0
private const val SUCCESS_BITS = 96.0
private const val STATUS_TINT = 0.10f
private const val STATUS_PULSE = 0.16f

@Composable
internal fun ToggleSwitch(checked: Boolean) {
    val position by animateFloatAsState(if (checked) 1f else 0f, motion(TOGGLE_MS), label = "switch")
    val colors = MaterialTheme.colorScheme
    Canvas(Modifier.size(switchWidth, switchHeight).padding(trackInset)) {
        val radius = size.height * HALF
        val curve = CornerRadius(radius)
        drawRoundRect(lerp(colors.background, colors.primary, position), cornerRadius = curve)
        drawRoundRect(colors.edge, cornerRadius = curve, style = Stroke(edgeWidth.toPx()))
        val thumb = lerp(colors.onSurfaceVariant, colors.onPrimary, (position / HALF).coerceAtMost(1f))
        drawCircle(thumb, radius - thumbInset.toPx(), Offset(radius + position * (size.width - size.height), radius))
    }
}

internal fun entropyInk(bits: Double) = when {
    bits < WARNING_BITS -> Token.Danger
    bits < ACCENT_BITS -> Token.Warning
    bits < SUCCESS_BITS -> Token.Accent
    else -> Token.Success
}

internal fun entropyRatio(bits: Double) = (bits.toFloat() / GAUGE_SCALE_BITS).coerceIn(0f, 1f)

@Composable
internal fun EntropyGauge(bits: Double) {
    val ratio = entropyRatio(bits)
    val fill by animateFloatAsState(ratio, motion(GAUGE_MS), label = "entropy")
    val color by animateColorAsState(LocalPalette.current[entropyInk(bits)], motion(GAUGE_MS), label = "entropyInk")
    PillBar(Modifier.height(gaugeHeight).progressSemantics(ratio), color) { fill }
}

@Composable
internal fun PillBar(modifier: Modifier, color: Color, progress: () -> Float) {
    val track = MaterialTheme.colorScheme.outlineVariant
    Canvas(modifier.fillMaxWidth()) {
        val curve = CornerRadius(size.height * HALF)
        drawRoundRect(track, cornerRadius = curve)
        val width = size.width * progress().coerceIn(0f, 1f)
        if (width > 0f) drawRoundRect(color, size = size.copy(width = width), cornerRadius = curve)
    }
}

@Composable
internal fun SaveStatus(session: VaultSession) {
    val (label, token) = when {
        session.saving -> Ui.saving to Token.Accent
        session.savePaused -> Ui.unsaved to Token.Danger
        session.dirty || session.navigation.noteDraft?.changed == true -> Ui.unsaved to Token.Warning
        session.navigation.entry?.changed == true -> Ui.draft to Token.Warning
        else -> Ui.saved to Token.Success
    }
    val palette = LocalPalette.current
    val ink by animateColorAsState(palette[token], motion(STATUS_MS), label = "saveStatus")
    val pulse = if (session.saving) {
        val phase by rememberInfiniteTransition(label = "saving").animateFloat(
            0f, 1f, infiniteRepeatable(tween(PULSE_MS, easing = LinearEasing)), label = "breath",
        )
        (1f - cos(FULL_TURN * phase).toFloat()) * HALF
    } else 0f
    Surface(shape = RoundedCornerShape(statusRadius), contentColor = ink,
        color = lerp(palette[Token.SurfaceAlt], ink, STATUS_TINT + STATUS_PULSE * pulse)) {
        Box(Modifier.heightIn(min = statusRadius * 2).padding(horizontal = inset), contentAlignment = Alignment.Center) {
            Text(label, style = MaterialTheme.typography.labelMedium)
        }
    }
}
