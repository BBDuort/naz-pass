package com.nazpass.ui

import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Test

class TreeMoveTest {
    private val first = NoteNode(newId(), "First", "one")
    private val last = NoteNode(newId(), "Last", "two")
    private val child = FolderNode(newId(), "Child", listOf(last))
    private val branch = FolderNode(newId(), "Branch", listOf(child))
    private val root = emptyVault().notes.copy(children = listOf(first, branch))

    @Test fun movingAcrossParentsResolvesIndicesAfterRemovalAndPreservesSubtrees() {
        val lifted = root.move(last, first, DropZone.Before)
        assertEquals(listOf(last.id, first.id, branch.id), lifted.children.map { it.id })
        val reordered = lifted.move(last, branch, DropZone.After)
        assertEquals(listOf(first, lifted.children.last(), last), reordered.children)
        val nested = reordered.move(last, child, DropZone.Into)
        assertEquals(root, nested)
        val moved = root.move(first, last, DropZone.After)
        val destination = moved.locationIndex().getValue(child.id).node as FolderNode
        assertEquals(listOf(last, first), destination.children)
        assertEquals(root, moved.move(first, branch, DropZone.Before))
    }

    @Test fun invalidAndNoOpTargetsNeverProduceAnUpdate() {
        val locations = root.locationIndex()
        fun reject(source: TreeNode, target: TreeNode, zone: DropZone, expected: String? = null) {
            var warning: String? = null
            assertNull(locations.planMove(source.id, DropTarget(target.id, zone)) { warning = it })
            assertEquals(expected, warning)
        }
        reject(root, branch, DropZone.Into)
        reject(branch, root, DropZone.Before)
        reject(branch, branch, DropZone.Into, Ui.cycle)
        reject(branch, child, DropZone.Into, Ui.cycle)
        reject(branch, last, DropZone.After, Ui.cycle)
        reject(first, branch, DropZone.Before)
        reject(branch, first, DropZone.After)
        reject(branch, first, DropZone.Into)
        reject(branch, root, DropZone.Into)
    }

    @Test fun deepestLeafIsAllowedAndFolderHeightIsCheckedForBothPickerAndDrop() {
        val chain = (MAX_TREE_DEPTH downTo 1).fold(emptyList<FolderNode>()) { children, depth ->
            listOf(FolderNode(newId(), depth.toString(), children))
        }
        val tree = root.copy(children = root.children + chain)
        val locations = tree.locationIndex()
        fun level(depth: Int) = locations.values.single { it.node is FolderNode && it.parents.size == depth && it.node.name == depth.toString() }
        val deepest = level(MAX_TREE_DEPTH)
        val above = level(MAX_TREE_DEPTH - 1)
        val valid = level(MAX_TREE_DEPTH - 2)
        val choices = MoveRules(locations.getValue(branch.id)).destinations(locations.values)
        assertTrue(valid in choices)
        assertFalse(above in choices)
        assertFalse(deepest in choices)
        assertTrue(choices.none { it.node == child || it.node == branch })
        var warning: String? = null
        assertNull(locations.planMove(branch.id, DropTarget(above.node.id, DropZone.Into)) { warning = it })
        assertEquals(Ui.depth, warning)
        val moved = tree.move(branch, valid.node, DropZone.Into)
        assertEquals(MAX_TREE_DEPTH, moved.locationIndex().getValue(child.id).parents.size)
        val withLeaf = moved.move(first, deepest.node, DropZone.Into)
        assertEquals(deepest.node.id, withLeaf.locationIndex().getValue(first.id).parents.last().id)
    }

    private fun FolderNode.move(source: TreeNode, target: TreeNode, zone: DropZone): FolderNode =
        checkNotNull(locationIndex().planMove(source.id, DropTarget(target.id, zone)) { fail(it) }).apply(this)
}
