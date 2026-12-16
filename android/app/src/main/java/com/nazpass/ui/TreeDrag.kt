package com.nazpass.ui

import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.clickable
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.unit.toSize
import com.nazpass.engine.FolderNode
import com.nazpass.engine.ROOT_FOLDER_ID
import com.nazpass.engine.TreeNode
import kotlinx.coroutines.delay

private val liftElevation = 6.dp
private const val LIFT_SCALE = 1.02f
private const val FOLDER_EDGE_FRACTION = 0.25f
private const val LEAF_MIDPOINT = 0.5f
private const val SCROLL_INTERVAL_MS = 16L

internal class TreeDrag {
    var source by mutableStateOf<String?>(null)
        private set
    var target by mutableStateOf<DropTarget?>(null)
        private set

    fun start(id: String) {
        source = id
        target = null
    }

    fun hover(value: DropTarget?) {
        if (source != null) target = value
    }

    fun cancel() {
        source = null
        target = null
    }
}

private data class DropRow(val folder: Boolean, val coordinates: LayoutCoordinates) {
    fun hit(id: String, y: Float): DropTarget? {
        if (!coordinates.isAttached) return null
        val bounds = coordinates.rect()
        if (bounds.height <= 0f || y !in bounds.top..bounds.bottom) return null
        val fraction = (y - bounds.top) / bounds.height
        val zone = when {
            id == ROOT_FOLDER_ID -> DropZone.Into
            !folder -> if (fraction < LEAF_MIDPOINT) DropZone.Before else DropZone.After
            fraction < FOLDER_EDGE_FRACTION -> DropZone.Before
            fraction > 1f - FOLDER_EDGE_FRACTION -> DropZone.After
            else -> DropZone.Into
        }
        return DropTarget(id, zone)
    }
}

private fun LayoutCoordinates.rect() = Rect(positionInRoot(), size.toSize())

internal class DragSurface(val drag: TreeDrag) {
    private val rows = mutableMapOf<String, DropRow>()
    var viewport: LayoutCoordinates? = null
    var pointer: Offset? = null

    fun register(node: TreeNode, coordinates: LayoutCoordinates) {
        rows[node.id] = DropRow(node is FolderNode, coordinates)
    }

    fun remove(id: String) {
        rows.remove(id)
        if (drag.source == id) drag.cancel()
    }

    fun track() {
        val point = pointer
        val bounds = viewport?.takeIf { it.isAttached }?.rect()
        val target = if (point == null || bounds == null || point !in bounds) null else {
            rows.firstNotNullOfOrNull { (id, row) -> row.hit(id, point.y) }
        }
        drag.hover(target)
    }
}

@Composable
internal fun rememberDragSurface(drag: TreeDrag, scroll: ScrollState): DragSurface {
    val surface = remember(drag) { DragSurface(drag) }
    val density = LocalDensity.current
    DisposableEffect(surface) { onDispose { drag.cancel() } }
    LaunchedEffect(surface, drag.source) {
        val edge = with(density) { dragScrollEdge.toPx() }
        val step = with(density) { dragScrollStep.toPx() }
        while (drag.source != null) {
            delay(SCROLL_INTERVAL_MS)
            val bounds = surface.viewport?.takeIf { it.isAttached }?.rect() ?: break
            val point = surface.pointer ?: continue
            if (point !in bounds) continue
            surface.track()
            when {
                point.y < bounds.top + edge -> scroll.scrollBy(-step)
                point.y > bounds.bottom - edge -> scroll.scrollBy(step)
            }
        }
    }
    return surface
}

@Composable
internal fun Modifier.dropRow(surface: DragSurface, node: TreeNode): Modifier {
    val id = node.id
    DisposableEffect(surface, id) { onDispose { surface.remove(id) } }
    val row = onGloballyPositioned { surface.register(node, it) }
    val lifted = surface.drag.source == id
    val zone = surface.drag.target?.takeIf { !lifted && it.id == id }?.zone
    val color = MaterialTheme.colorScheme.primary
    val corners = MaterialTheme.shapes.small
    val lift by dragFraction(lifted)
    val frame by dragFraction(zone == DropZone.Into)
    val before by dragFraction(zone == DropZone.Before)
    val after by dragFraction(zone == DropZone.After)
    val label = when (zone) {
        DropZone.Before -> Ui.before(node.title)
        DropZone.After -> Ui.after(node.title)
        DropZone.Into -> Ui.into(node.title)
        null -> null
    }
    return row.zIndex(if (lifted) 1f else 0f).graphicsLayer {
        shape = corners
        scaleX = 1f + (LIFT_SCALE - 1f) * lift
        scaleY = scaleX
        shadowElevation = liftElevation.toPx() * lift
    }.semantics { if (label != null) stateDescription = label }.drawWithContent {
        drawContent()
        val width = dragIndicator.toPx()
        val radius = CornerRadius(controlRadius.toPx())
        if (lift > 0f) drawRoundRect(color, cornerRadius = radius, alpha = DRAG_TINT * lift)
        if (frame > 0f) drawRoundRect(color, Offset(width, width) * HALF,
            size.copy(width = size.width - width, height = size.height - width),
            cornerRadius = radius, style = Stroke(width), alpha = frame)
        fun bar(y: Float, amount: Float) {
            if (amount <= 0f) return
            val length = size.width * amount
            drawRoundRect(color, Offset((size.width - length) * HALF, y), size.copy(width = length, height = width),
                cornerRadius = CornerRadius(width * HALF), alpha = amount)
        }
        bar(0f, before)
        bar(size.height - width, after)
    }
}

@Composable
private fun dragFraction(active: Boolean) = animateFloatAsState(if (active) 1f else 0f, motion(DRAG_MS), label = "drag")

@Composable
internal fun DragHandle(
    surface: DragSurface,
    node: TreeNode,
    expanded: Boolean,
    selected: Boolean,
    open: () -> Unit,
    move: (String, DropTarget) -> Unit,
) {
    val touch = LocalTouch.current
    val drag = surface.drag
    val id = node.id
    var handle by remember { mutableStateOf<LayoutCoordinates?>(null) }
    Box(Modifier.size(touchTarget).semantics { contentDescription = Ui.drag(node.title) }
        .clickable(onClick = open).onGloballyPositioned { handle = it }
        .pointerInput(surface, id) {
            detectDragGestures(
                onDragStart = { start ->
                    if (touch()) {
                        surface.pointer = handle?.takeIf { it.isAttached }?.localToRoot(start)
                        drag.start(id)
                        surface.track()
                    }
                },
                onDragCancel = {
                    surface.pointer = null
                    drag.cancel()
                },
                onDragEnd = {
                    if (drag.source == id) {
                        surface.track()
                        val target = drag.target
                        surface.pointer = null
                        drag.cancel()
                        if (target != null && touch()) move(id, target)
                    }
                },
            ) { change, _ ->
                val origin = handle
                if (drag.source == id && origin != null && origin.isAttached && touch()) {
                    change.consume()
                    surface.pointer = origin.localToRoot(change.position)
                    surface.track()
                }
            }
        }, contentAlignment = Alignment.Center) {
        TreeIcon(node, expanded, selected)
    }
}
