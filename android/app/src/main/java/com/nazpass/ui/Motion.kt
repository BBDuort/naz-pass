package com.nazpass.ui

import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.flow.first
import kotlin.math.PI
import kotlin.math.sin

internal const val PAGE_MS = 220
internal const val SHEET_MS = 165
internal const val CLEAR_MS = 150
internal const val CLEAR_SCALE = 0.6f
internal const val SWATCH_MS = 90
internal const val SWATCH_POP = 1.06f
private const val SHEET_SCALE = 0.96f
private val sheetLift = 10.dp
internal const val THEME_MS = 220
internal const val TAB_MS = 220
internal const val SECTION_MS = 200
internal const val TOGGLE_MS = 165
internal const val PRESS_MS = 85
internal const val COPY_MS = 185
internal const val COPY_HOLD_MS = 1100L
internal const val STATUS_MS = 210
internal const val PULSE_MS = 1500
internal const val GAUGE_MS = 230
internal const val BANNER_MS = 175
internal const val SHAKE_MS = 260
internal const val SHAKE_CYCLES = 3
internal const val DRAG_MS = 145
internal const val HALF = 0.5f
internal const val FULL_TURN = 2 * PI
internal val pageOffset = 18.dp
internal val bannerOffset = 10.dp
private val shakeAmplitude = 6.dp
private val pressOffset = 1.dp
private const val PRESS_SCALE = 0.97f
private const val PRESS_TINT = 0.18f

internal val outCubic = Easing { fraction ->
    val remaining = 1f - fraction
    1f - remaining * remaining * remaining
}

internal fun <T> motion(duration: Int) = tween<T>(duration, easing = outCubic)

@Composable
internal fun Modifier.pressFeedback(source: MutableInteractionSource, primary: Boolean = false): Modifier {
    val pressed by source.collectIsPressedAsState()
    val fraction by animateFloatAsState(if (pressed) 1f else 0f, motion(PRESS_MS), label = "press")
    val colors = MaterialTheme.colorScheme
    val tint = if (primary) colors.onPrimary else colors.primary
    return graphicsLayer {
        scaleX = 1f - (1f - PRESS_SCALE) * fraction
        scaleY = scaleX
        translationY = pressOffset.toPx() * fraction
    }.drawWithContent {
        drawContent()
        if (fraction > 0f) drawRoundRect(tint, cornerRadius = CornerRadius(controlRadius.toPx()), alpha = PRESS_TINT * fraction)
    }
}

@Composable
internal fun Modifier.sheetEntrance(): Modifier {
    val progress = remember { Animatable(0f) }
    LaunchedEffect(progress) { progress.animateTo(1f, motion(SHEET_MS)) }
    return graphicsLayer {
        alpha = progress.value
        scaleX = SHEET_SCALE + (1f - SHEET_SCALE) * alpha
        scaleY = scaleX
        translationY = sheetLift.toPx() * (1f - alpha)
    }
}

internal fun shakeWave(fraction: Float) = sin(FULL_TURN * SHAKE_CYCLES * fraction).toFloat() * (1f - fraction)

@Composable
internal fun Modifier.shake(errorTick: Int): Modifier {
    val initial = remember { errorTick }
    val phase = remember { Animatable(1f) }
    LaunchedEffect(errorTick) {
        if (errorTick != initial) {
            phase.snapTo(0f)
            phase.animateTo(1f, tween(SHAKE_MS, easing = LinearEasing))
        }
    }
    return graphicsLayer { translationX = shakeAmplitude.toPx() * shakeWave(phase.value) }
}

@Composable
internal fun ExpandSection(expanded: Boolean, onOpened: (suspend () -> Unit)? = null, content: @Composable () -> Unit) {
    val state = remember { MutableTransitionState(expanded) }
    state.targetState = expanded
    if (onOpened != null) {
        val opened by rememberUpdatedState(onOpened)
        LaunchedEffect(expanded) {
            if (expanded && !state.currentState) {
                snapshotFlow { state.isIdle && state.currentState }.first { it }
                withFrameNanos { }
                opened()
            }
        }
    }
    AnimatedVisibility(
        visibleState = state,
        enter = expandVertically(motion(SECTION_MS), expandFrom = Alignment.Top) + fadeIn(motion(SECTION_MS)),
        exit = shrinkVertically(motion(SECTION_MS), shrinkTowards = Alignment.Top) + fadeOut(motion(SECTION_MS)),
    ) { content() }
}
