package com.nazpass.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer

internal val LocalEntranceComplete = staticCompositionLocalOf { true }

internal enum class Page { Explorer, Detail, Editor }

internal data class Destination(val tab: WorkspaceTab, val page: Page, val selection: Any?) {
    fun directionFrom(previous: Destination): Int = when {
        tab != previous.tab -> tab.ordinal.compareTo(previous.tab.ordinal)
        page < previous.page -> -1
        else -> 1
    }
}

@Composable
internal fun DetailEntrance(wide: Boolean, destination: Destination, content: @Composable (Modifier) -> Unit) {
    if (wide) DestinationEntrance(destination, skipInitial = true, content = content)
    else content(Modifier)
}

@Composable
internal fun DestinationEntrance(destination: Destination, skipInitial: Boolean = false, content: @Composable (Modifier) -> Unit) {
    var previous by remember { mutableStateOf(destination) }
    val direction = remember(destination) { destination.directionFrom(previous) }
    SideEffect { previous = destination }
    val initial = remember(destination) { skipInitial && previous == destination }
    val parentComplete = LocalEntranceComplete.current
    val progress = remember(destination) { Animatable(if (initial) 1f else 0f) }
    var complete by remember(destination) { mutableStateOf(initial) }
    LaunchedEffect(progress) {
        if (!initial) progress.animateTo(1f, motion(PAGE_MS))
        complete = true
    }
    CompositionLocalProvider(LocalEntranceComplete provides (complete && parentComplete)) {
        content(Modifier.graphicsLayer {
            alpha = progress.value
            translationX = direction * pageOffset.toPx() * (1f - alpha)
        })
    }
}
