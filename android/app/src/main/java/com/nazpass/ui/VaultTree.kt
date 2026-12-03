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

internal fun FolderNode.put(parent: String, item: TreeNode) = transform(parent) {
    val folder = it as FolderNode
    folder.copy(children = folder.children + item)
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

internal fun Collection<Located>.destinations(item: Located): List<Located> {
    val parentId = item.parents.last().id
    val depth = item.parents.size
    var height = 0
    val candidates = filter { location ->
        when {
            location.node !is FolderNode || location.node.id == parentId || location.node.id == item.node.id -> false
            location.parents.getOrNull(depth)?.id == item.node.id -> {
                height = maxOf(height, location.parents.size - depth)
                false
            }
            else -> true
        }
    }
    return if (item.node is FolderNode) candidates.filter { it.parents.size + 1 + height <= MAX_TREE_DEPTH } else candidates
}

internal fun AccountNode.matchesFoldedQuery(query: String): Boolean =
    (listOf(label, identifier) + customFields.flatMap { listOf(it.key, it.value) })
        .any { it.caseFold().contains(query) }

