package com.nazpass.ui

import com.nazpass.engine.AccountNode
import com.nazpass.engine.FolderNode
import com.nazpass.engine.MAX_TREE_DEPTH
import com.nazpass.engine.NoteNode
import com.nazpass.engine.TreeNode

internal val TreeNode.title: String get() = when (this) {
    is FolderNode -> name
    is AccountNode -> label.ifEmpty { Ui.untitled }
    is NoteNode -> name
}

internal data class Located(val node: TreeNode, val parents: List<FolderNode>) {
    val path get() = (parents.map { it.name } + node.title).joinToString(Ui.pathSeparator)
}

internal fun FolderNode.locationIndex(): Map<String, Located> = buildMap {
    fun visit(node: TreeNode, parents: List<FolderNode>) {
        put(node.id, Located(node, parents))
        if (node is FolderNode) node.children.forEach { visit(it, parents + node) }
    }
    visit(this@locationIndex, emptyList())
}

private fun FolderNode.transform(target: String, change: (TreeNode) -> TreeNode?): FolderNode {
    fun visit(node: TreeNode): TreeNode? {
        if (node.id == target) return change(node)
        if (node is FolderNode) {
            node.children.forEachIndexed { index, child ->
                val updated = visit(child)
                if (updated !== child) {
                    val children = node.children.toMutableList()
                    if (updated == null) children.removeAt(index) else children[index] = updated
                    return node.copy(children = children)
                }
            }
        }
        return node
    }
    return visit(this) as FolderNode
}

internal fun FolderNode.put(parent: String, item: TreeNode, index: Int? = null) = transform(parent) {
    val folder = it as FolderNode
    folder.copy(children = folder.children.toMutableList().apply { add(index ?: size, item) })
}

internal fun FolderNode.replace(item: TreeNode) = transform(item.id) { item }
internal fun FolderNode.remove(id: String) = transform(id) { null }

internal fun FolderNode.rename(id: String, name: String) = transform(id) {
    when (it) {
        is FolderNode -> it.copy(name = name)
        is NoteNode -> it.copy(name = name)
        is AccountNode -> it
    }
}

private fun FolderNode.levels(): Int =
    1 + (children.filterIsInstance<FolderNode>().maxOfOrNull { it.levels() } ?: 0)

internal class MoveRules(private val item: Located) {
    private val levels = (item.node as? FolderNode)?.levels() ?: 0

    fun warning(destination: Located): String? = when {
        destination.node.id == item.node.id || destination.parents.any { it.id == item.node.id } -> Ui.cycle
        destination.parents.size + levels > MAX_TREE_DEPTH -> Ui.depth
        else -> null
    }

    fun destinations(locations: Collection<Located>) = locations.filter {
        it.node is FolderNode && it.node.id != item.parents.last().id && warning(it) == null
    }
}

internal enum class DropZone { Before, Into, After }

internal data class DropTarget(val id: String, val zone: DropZone)

internal data class TreeMove(val id: String, val parent: String, val index: Int) {
    fun apply(root: FolderNode): FolderNode {
        val current = root.locationIndex().getValue(id)
        return root.remove(id).put(parent, current.node, index)
    }
}

internal fun Map<String, Located>.planMove(id: String, target: DropTarget, warn: (String) -> Unit): TreeMove? {
    val source = get(id) ?: return null
    val origin = source.parents.lastOrNull() ?: return null
    val anchor = get(target.id) ?: return null
    val destination = if (target.zone == DropZone.Into) anchor else get(anchor.parents.lastOrNull()?.id) ?: return null
    val parent = destination.node as? FolderNode ?: return null
    MoveRules(source).warning(destination)?.let {
        warn(it)
        return null
    }
    val siblings = parent.children
    val anchorIndex = siblings.indexOfFirst { it.id == target.id }
    var index = when (target.zone) {
        DropZone.Before -> anchorIndex
        DropZone.After -> anchorIndex + 1
        DropZone.Into -> siblings.size
    }
    if (origin.id == parent.id) {
        val old = siblings.indexOfFirst { it.id == id }
        if (old < index) index--
        if (old == index) return null
    }
    return TreeMove(id, parent.id, index)
}

internal fun AccountNode.matchesFoldedQuery(query: String): Boolean =
    (listOf(label, identifier) + uris + customFields.flatMap { listOf(it.key, it.value) })
        .any { it.caseFold().contains(query) }

