package com.nazpass.ui

import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.DriveFileMove
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import com.nazpass.engine.*

internal enum class TreeAction { Menu, CreateFolder, CreateNote, Rename, Move, Delete }

internal data class Operation(val action: TreeAction, val id: String)

@Composable
internal fun TreeActions(
    session: VaultSession,
    tree: TreeController,
    locations: Map<String, Located>,
    operation: Operation,
    copyPassword: (AccountNode) -> Boolean,
    change: (Operation?) -> Unit,
) {
    val target = locations[operation.id] ?: return
    val node = target.node
    val cancel = { change(null) }
    fun choose(action: TreeAction) = change(Operation(action, node.id))
    fun entry(account: AccountNode?, parent: String) {
        val data = session.vault ?: return
        session.navigation.entry = EntryDraft(account, parent, data.key2Profiles)
        cancel()
    }
    when (operation.action) {
        TreeAction.Menu -> Sheet(node.title, cancel, revealTitle = node !is FolderNode) {
            when (node) {
                is AccountNode -> {
                    ItemAction(Ui.copyPassword, Icons.Outlined.ContentCopy) {
                        cancel()
                        copyPassword(node)
                    }
                    if (node.identifier.isNotEmpty()) ItemAction(Ui.copyUsername, Icons.Outlined.Person) {
                        session.copy(node.identifier, accountUsernameSource(node.id))
                        cancel()
                    }
                    ItemAction(Ui.edit, Icons.Outlined.Edit) { entry(node, target.parents.last().id) }
                }
                is FolderNode -> {
                    ItemAction(if (tree.notes) Ui.newNote else Ui.newEntry, Icons.Outlined.Add) {
                        if (tree.notes) choose(TreeAction.CreateNote) else entry(null, node.id)
                    }
                    if (target.parents.size < MAX_TREE_DEPTH) {
                        ItemAction(Ui.newFolder, Icons.Outlined.CreateNewFolder) { choose(TreeAction.CreateFolder) }
                    } else Text(Ui.depth)
                }
                is NoteNode -> Unit
            }
            ItemAction(Ui.move, Icons.AutoMirrored.Outlined.DriveFileMove) { choose(TreeAction.Move) }
            if (node !is AccountNode) ItemAction(Ui.rename, Icons.Outlined.Edit) { choose(TreeAction.Rename) }
            ItemAction(Ui.delete, Icons.Outlined.DeleteOutline, destructive = true) { choose(TreeAction.Delete) }
        }
        TreeAction.CreateFolder, TreeAction.CreateNote -> {
            val folder = operation.action == TreeAction.CreateFolder
            NameSheet(if (folder) Ui.newFolder else Ui.newNote, cancel = cancel) { name ->
                val item = if (folder) FolderNode(newId(), name) else NoteNode(newId(), name, "")
                if (tree.create(node.id, item)) cancel()
            }
        }
        TreeAction.Rename -> NameSheet(Ui.rename, node.title, cancel = cancel) {
            if (tree.rename(node.id, it)) cancel()
        }
        TreeAction.Delete -> Sheet(Ui.deleteItem, cancel) {
            RevealText(target.path, MaterialTheme.typography.bodyLarge)
            Primary(Ui.delete) { if (tree.delete(node)) cancel() }
        }
        TreeAction.Move -> MoveSheet(target, locations, cancel) {
            if (tree.move(node.id, it, selectMoved = true)) cancel()
        }
    }
}

@Composable
private fun MoveSheet(target: Located, locations: Map<String, Located>, cancel: () -> Unit, move: (DropTarget) -> Unit) {
    Sheet(Ui.move, cancel) {
        val siblings = target.parents.last().children
        val index = siblings.indexOfFirst { it.id == target.node.id }
        Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
            Action(Ui.earlier, index > 0) { move(DropTarget(siblings[index - 1].id, DropZone.Before)) }
            Action(Ui.later, index < siblings.lastIndex) { move(DropTarget(siblings[index + 1].id, DropZone.After)) }
        }
        val destinations = remember(locations, target) { MoveRules(target).destinations(locations.values) }
        if (destinations.isEmpty()) Text(Ui.noDestination)
        destinations.forEach { destination ->
            Action(destination.path) { move(DropTarget(destination.node.id, DropZone.Into)) }
        }
    }
}

@Composable
private fun ItemAction(label: String, icon: ImageVector, destructive: Boolean = false, choose: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val source = remember { MutableInteractionSource() }
    Surface(onClick = { if (touch()) choose() }, modifier = Modifier.fillMaxWidth().pressFeedback(source),
        interactionSource = source,
        shape = MaterialTheme.shapes.small, color = colors.surfaceContainer,
        contentColor = if (destructive) colors.error else colors.onSurface) {
        Row(Modifier.heightIn(min = touchTarget).padding(horizontal = inset),
            horizontalArrangement = Arrangement.spacedBy(inset), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null)
            Text(label, style = MaterialTheme.typography.labelLarge)
        }
    }
}
