package com.nazpass.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.Easing
import androidx.compose.animation.core.tween
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer

private const val EDITOR_FADE_MS = 200
private const val INITIAL_EDITOR_OPACITY = 0.45f
private val editorEasing = Easing { fraction ->
    val remaining = 1f - fraction
    1f - remaining * remaining * remaining
}

@Composable
internal fun Modifier.editorSectionEntrance(): Modifier {
    val opacity = remember { Animatable(INITIAL_EDITOR_OPACITY) }
    LaunchedEffect(opacity) {
        opacity.animateTo(1f, tween(EDITOR_FADE_MS, easing = editorEasing))
    }
    return graphicsLayer { alpha = opacity.value }
}
