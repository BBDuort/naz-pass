package com.nazpass.ui

import com.nazpass.engine.AccountNode
import com.nazpass.engine.FolderNode
import com.nazpass.engine.NOTES_ROOT_NAME
import com.nazpass.engine.NoteNode
import com.nazpass.engine.TreeNode

internal fun Located.matches(query: String, draft: NoteDraft? = null): Boolean {
    val folded = query.trim { it.isWhitespace() }.caseFold()
    if (folded.isEmpty()) return true
    return when (node) {
        is AccountNode -> node.matchesFoldedQuery(folded)
        is NoteNode -> {
            val body = draft?.takeIf { it.id == node.id }?.text ?: node.content
            node.matchesNote(folded, body) || parents.drop(1).any { folded in it.name.caseFold() }
        }
        is FolderNode -> false
    }
}

private fun NoteNode.matchesNote(query: String, body: String) =
    query in name.caseFold() || query in body.caseFold()

internal fun FolderNode.searchTree(query: String, keepNote: String?): Set<String>? {
    val folded = query.trim { it.isWhitespace() }.caseFold()
    if (folded.isEmpty()) return null
    val matches = mutableSetOf<String>()
    val notes = name == NOTES_ROOT_NAME
    fun visit(node: TreeNode, branch: Boolean) {
        val visible = when (node) {
            is FolderNode -> {
                val include = branch || notes && folded in node.name.caseFold()
                node.children.forEach { visit(it, include) }
                include || node.children.any { it.id in matches }
            }
            is AccountNode -> node.matchesFoldedQuery(folded)
            is NoteNode -> branch || node.id == keepNote || node.matchesNote(folded, node.content)
        }
        if (visible) matches.add(node.id)
    }
    children.forEach { visit(it, false) }
    return matches
}
