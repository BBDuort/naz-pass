package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics

private const val MOON_ANGLE = -35f
private const val MOON_RADIUS = 8f
private const val SUN_RADIUS = 5f
private const val CUT_OFFSET = 5f
private const val RAY_START = 8f
private const val RAY_END = 11f
private const val RAYS = 8
private const val TURN = 360f

@Composable
internal fun GateToggle(light: Boolean, toggle: () -> Unit) {
    val progress by animateFloatAsState(if (light) 1f else 0f, motion(THEME_MS), label = "gateIcon")
    val ink = MaterialTheme.colorScheme.onSurface
    val touch = LocalTouch.current
    IconButton({ if (touch()) toggle() }, Modifier.semantics {
        contentDescription = if (light) Ui.switchDark else Ui.switchLight
    }) {
        Canvas(Modifier.size(treeIconSize)) {
            val ratio = size.width / ARTBOARD
            translate(center.x, center.y) {
                scale(ratio, pivot = Offset.Zero) {
                    rotate(MOON_ANGLE * (1f - progress), pivot = Offset.Zero) {
                        val radius = MOON_RADIUS + (SUN_RADIUS - MOON_RADIUS) * progress
                        val offset = CUT_OFFSET + (ARTBOARD - CUT_OFFSET) * progress
                        val disc = Path().apply { addOval(Rect(Offset.Zero, radius)) }
                        val cut = Path().apply { addOval(Rect(Offset(offset, 0f), MOON_RADIUS)) }
                        drawPath(Path.combine(PathOperation.Difference, disc, cut), ink,
                            style = Stroke(ICON_STROKE, cap = StrokeCap.Round, join = StrokeJoin.Round))
                        val end = RAY_START + (RAY_END - RAY_START) * progress
                        repeat(RAYS) { index ->
                            rotate(TURN * index / RAYS, pivot = Offset.Zero) {
                                drawLine(ink, Offset(RAY_START, 0f), Offset(end, 0f),
                                    ICON_STROKE, StrokeCap.Round, alpha = progress)
                            }
                        }
                    }
                }
            }
        }
    }
}
