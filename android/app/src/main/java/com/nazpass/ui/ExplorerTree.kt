package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsHoveredAsState
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.text.style.TextOverflow
import com.nazpass.engine.*

@Composable
internal fun ExplorerTree(
    modifier: Modifier,
    session: VaultSession,
    tree: TreeController,
    root: FolderNode,
    focus: FocusRequester,
    searchFocused: (Boolean) -> Unit,
    create: (Boolean) -> Unit,
    menu: (String) -> Unit,
    copyPassword: (AccountNode) -> Boolean,
) {
    val browser = tree.browser
    val touch = LocalTouch.current
    val expanded = browser.expanded(root.id)
    val toggle = { if (touch()) browser.toggle(root.id) }
    val surface = rememberDragSurface(session.navigation.drag, browser.scroll)
    val keepNote = browser.selected.takeIf { tree.notes }
    val matches = remember(root, browser.query, keepNote) { root.searchTree(browser.query, keepNote) }
    LaunchedEffect(browser.query) {
        if (browser.filtering) browser.scroll.scrollTo(0)
    }
    Pane(modifier.onGloballyPositioned { surface.viewport = it }, scroll = browser.scroll) {
        Row(Modifier.fillMaxWidth().dropRow(surface, root), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).clickable(onClick = toggle)) {
                Heading(root.name)
                ItemCount(root)
            }
            FolderChevron(root, expanded, toggle)
            CreateMenu(tree.notes, create)
        }
        Field(if (tree.notes) Ui.searchNotes else Ui.search, browser.query, tree::search,
            fieldModifier = Modifier.focusRequester(focus).onFocusChanged { searchFocused(it.isFocused) },
            trailing = {
                ClearSearch(browser.query.isNotEmpty()) {
                    tree.search("")
                    focus.requestFocus()
                }
            })
        when {
            matches != null && matches.isEmpty() -> EmptyState(if (tree.notes) Ui.noMatchingNotes else Ui.noResults)
            root.children.isEmpty() -> EmptyState(if (tree.notes) Ui.emptyNotes else Ui.emptyAccounts)
            else -> ExpandSection(expanded) {
                Branch(root, ROOT_LEVEL, matches, tree, surface, session.clipboard, copyPassword, menu)
            }
        }
    }
}

@Composable
private fun ClearSearch(visible: Boolean, clear: () -> Unit) {
    val touch = LocalTouch.current
    val fraction by animateFloatAsState(if (visible) 1f else 0f, motion(CLEAR_MS), label = "clearSearch")
    if (visible || fraction > 0f) {
        IconButton({ if (touch()) clear() }, Modifier.graphicsLayer {
            alpha = fraction
            scaleX = CLEAR_SCALE + (1f - CLEAR_SCALE) * fraction
            scaleY = scaleX
        }, enabled = visible) { Icon(Icons.Outlined.Close, Ui.clearSearch, Modifier.size(treeIconSize)) }
    }
}

private const val ROOT_LEVEL = 0
private const val ROW_HOVER_TINT = 0.12f
private const val SUBTITLE_LINES = 2

@Composable
private fun Branch(
    folder: FolderNode,
    level: Int,
    matches: Set<String>?,
    tree: TreeController,
    surface: DragSurface,
    clipboard: SecretClipboard,
    copyPassword: (AccountNode) -> Boolean,
    menu: (String) -> Unit,
) {
    val browser = tree.browser
    Column {
        folder.children.forEach { node ->
            if (matches != null && node.id !in matches) return@forEach
            key(node.id) {
                val expanded = node is FolderNode && browser.expanded(node.id)
                val touch = LocalTouch.current
                val open = {
                    if (touch()) {
                        if (node is FolderNode) browser.toggle(node.id) else tree.select(node.id)
                    }
                }
                TreeRow(node, level, expanded, browser.selected == node.id, surface, open,
                    actions = { if (touch()) menu(node.id) },
                    move = { id, target -> tree.move(id, target) }, clipboard = clipboard, copyPassword = copyPassword)
                if (node is FolderNode) ExpandSection(expanded) {
                    Branch(node, level + 1, matches, tree, surface, clipboard, copyPassword, menu)
                }
            }
        }
    }
}

@Composable
private fun TreeRow(
    node: TreeNode,
    level: Int,
    expanded: Boolean,
    selected: Boolean,
    surface: DragSurface,
    open: () -> Unit,
    actions: () -> Unit,
    move: (String, DropTarget) -> Unit,
    clipboard: SecretClipboard,
    copyPassword: (AccountNode) -> Boolean,
) {
    val colors = MaterialTheme.colorScheme
    val interactions = remember { MutableInteractionSource() }
    val hovered by interactions.collectIsHoveredAsState()
    val hover by animateFloatAsState(if (hovered) ROW_HOVER_TINT else 0f, motion(DRAG_MS), label = "rowHover")
    val foreground = if (selected) colors.onPrimary else colors.onSurface
    val secondary = if (selected) colors.onPrimary else colors.onSurfaceVariant
    Row(Modifier.fillMaxWidth().padding(start = minOf(gap * level, maxTreeIndent))
        .dropRow(surface, node).clip(MaterialTheme.shapes.small)
        .background(if (selected) colors.primary else lerp(colors.surface, colors.primary, hover))
        .combinedClickable(interactionSource = interactions, onLongClickLabel = Ui.itemActions, onLongClick = actions, onClick = open)
        .heightIn(min = touchTarget), verticalAlignment = Alignment.CenterVertically) {
        DragHandle(surface, node, expanded, selected, open, move)
        Column(Modifier.weight(1f).padding(vertical = gap)) {
            Text(node.title, style = MaterialTheme.typography.titleSmall, color = foreground,
                maxLines = SUBTITLE_LINES, overflow = TextOverflow.Ellipsis)
            if (node is FolderNode) ItemCount(node)
            if (node is AccountNode && node.identifier.isNotEmpty()) {
                Text(node.identifier, style = MaterialTheme.typography.bodySmall, color = secondary,
                    maxLines = SUBTITLE_LINES, overflow = TextOverflow.Ellipsis)
            }
        }
        if (node is FolderNode) FolderChevron(node, expanded, open)
        if (node is AccountNode) {
            val latched = clipboard.activeSource == accountPasswordSource(node.id)
            CopyIconButton(node.password, foreground, selected, latched = latched) { copyPassword(node) }
        }
        IconButton(actions) { Icon(Icons.Outlined.MoreHoriz, Ui.itemActions, tint = foreground) }
    }
}

@Composable
private fun FolderChevron(folder: FolderNode, expanded: Boolean, toggle: () -> Unit) {
    IconButton(toggle) { Chevron(expanded, Ui.folderDisclosure(folder.name, expanded)) }
}

@Composable
private fun ItemCount(folder: FolderNode) {
    Text(Ui.itemCount(folder.children.size), style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun CreateMenu(notes: Boolean, create: (Boolean) -> Unit) {
    val touch = LocalTouch.current
    var expanded by remember { mutableStateOf(false) }
    val angle by animateFloatAsState(if (expanded) createMenuAngle else closedAngle, motion(SECTION_MS), label = "createMenu")
    Box {
        FilledIconButton({ if (touch()) expanded = !expanded }) {
            Icon(Icons.Outlined.Add, Ui.addItem, Modifier.rotate(angle))
        }
        DropdownMenu(expanded, { if (touch()) expanded = false }, Modifier.trackTouch(touch)) {
            DropdownMenuItem({ Text(if (notes) Ui.newNote else Ui.newEntry) }, {
                if (touch()) { expanded = false; create(false) }
            })
            DropdownMenuItem({ Text(Ui.newFolder) }, {
                if (touch()) { expanded = false; create(true) }
            })
        }
    }
}

@Composable
internal fun EmptyState(label: String) {
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small,
        color = MaterialTheme.colorScheme.surfaceContainer, border = panelBorder()) {
        Text(label, Modifier.padding(gutter), color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyMedium)
    }
}
