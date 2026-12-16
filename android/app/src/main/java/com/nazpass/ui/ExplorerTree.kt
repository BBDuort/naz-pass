package com.nazpass.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
            fieldModifier = Modifier.focusRequester(focus).onFocusChanged { searchFocused(it.isFocused) })
        when {
            matches != null && matches.isEmpty() -> EmptyState(if (tree.notes) Ui.noMatchingNotes else Ui.noResults)
            root.children.isEmpty() -> EmptyState(if (tree.notes) Ui.emptyNotes else Ui.emptyAccounts)
            expanded -> Column(verticalArrangement = Arrangement.spacedBy(gap)) {
                Branch(root, ROOT_LEVEL, matches, tree, surface, session::copy, menu)
            }
        }
    }
}

private const val ROOT_LEVEL = 0
private const val SUBTITLE_LINES = 2

@Composable
private fun Branch(
    folder: FolderNode,
    level: Int,
    matches: Set<String>?,
    tree: TreeController,
    surface: DragSurface,
    copy: (String) -> Unit,
    menu: (String) -> Unit,
) {
    val browser = tree.browser
    folder.children.forEach { node ->
        if (matches != null && node.id !in matches) return@forEach
        key(node.id) {
            val expanded = node is FolderNode && browser.expanded(node.id)
            val touch = LocalTouch.current
            val colors = MaterialTheme.colorScheme
            val shape = MaterialTheme.shapes.small
            val background = when {
                browser.selected == node.id -> colors.primaryContainer
                node is FolderNode -> colors.surfaceContainerHigh
                else -> colors.surfaceContainer
            }
            val open = {
                if (touch()) {
                    if (node is FolderNode) browser.toggle(node.id) else tree.select(node.id)
                }
            }
            val actions = { if (touch()) menu(node.id) }
            Row(Modifier.fillMaxWidth().padding(start = minOf(gap * level, maxTreeIndent))
                .clip(shape).background(background).border(panelBorder(), shape).dropRow(surface, node)
                .combinedClickable(onLongClickLabel = Ui.itemActions, onLongClick = actions, onClick = open)
                .heightIn(min = touchTarget), verticalAlignment = Alignment.CenterVertically) {
                DragHandle(surface, node) { id, target -> tree.move(id, target) }
                Column(Modifier.weight(1f).padding(vertical = gap)) {
                    if (node is FolderNode) {
                        Text(node.name, style = MaterialTheme.typography.titleSmall, color = colors.primary)
                        ItemCount(node)
                    } else {
                        RevealText(node.title, MaterialTheme.typography.titleSmall)
                        if (node is AccountNode && node.identifier.isNotEmpty()) {
                            RevealText(node.identifier, MaterialTheme.typography.bodySmall.copy(color = colors.onSurfaceVariant),
                                maxLines = SUBTITLE_LINES, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
                if (node is FolderNode) FolderChevron(node, expanded, open)
                if (node is AccountNode) IconButton({ if (touch()) copy(node.password) }) {
                    Icon(Icons.Outlined.ContentCopy, Ui.copy)
                }
                IconButton(actions) { Icon(Icons.Outlined.MoreHoriz, Ui.itemActions) }
            }
            if (node is FolderNode && expanded) Branch(node, level + 1, matches, tree, surface, copy, menu)
        }
    }
}

@Composable
private fun FolderChevron(folder: FolderNode, expanded: Boolean, toggle: () -> Unit) {
    val angle by animateFloatAsState(if (expanded) folderAngle else closedAngle, label = "folderChevron")
    IconButton(toggle) {
        Icon(Icons.Outlined.ExpandMore, Ui.folderDisclosure(folder.name, expanded), Modifier.rotate(angle))
    }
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
    val angle by animateFloatAsState(if (expanded) createMenuAngle else closedAngle, label = "createMenu")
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
