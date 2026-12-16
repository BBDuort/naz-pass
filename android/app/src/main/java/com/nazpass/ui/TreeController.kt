package com.nazpass.ui

import com.nazpass.engine.*

internal class TreeController(private val session: VaultSession) {
    private val nav = session.navigation
    private val tab = nav.tab
    val notes = tab == WorkspaceTab.Notepad
    val browser = if (notes) nav.notes else nav.accounts
    private val active get() = session.navigation === nav && nav.tab == tab && !session.busy
    private val VaultData.root get() = if (this@TreeController.notes) notes else accounts

    fun select(id: String?) {
        if (active && browser.selected != id && session.commitNote()) nav.select(browser, id)
    }

    fun search(value: String) {
        if (!active || browser.query == value) return
        val current = session.vault?.root?.locationIndex()?.get(browser.selected)
        if (current != null && !current.matches(value, nav.noteDraft)) {
            if (!session.commitNote()) return
            nav.select(browser, null)
        }
        browser.search(value)
    }

    private fun change(update: (FolderNode) -> FolderNode): Boolean {
        if (!active || !session.commitNote()) return false
        return session.edit {
            if (notes) it.copy(notes = update(it.notes)) else it.copy(accounts = update(it.accounts))
        }
    }

    private fun refresh(reveal: String? = null) {
        val locations = session.vault?.root?.locationIndex() ?: return
        val selected = locations[browser.selected]
        if (selected == null || !selected.matches(browser.query)) nav.select(browser, null)
        locations[reveal]?.let { browser.reveal(it.parents) }
    }

    fun create(parent: String, node: TreeNode): Boolean {
        val location = session.vault?.root?.locationIndex()?.get(parent) ?: return false
        if (node is FolderNode && location.parents.size >= MAX_TREE_DEPTH) {
            session.warn(Ui.depth)
            return false
        }
        if (!change { it.put(parent, node) }) return false
        browser.search("")
        refresh(node.id)
        if (node is LeafNode) nav.select(browser, node.id)
        return true
    }

    fun saveEntry(draft: EntryDraft) {
        if (nav.entry !== draft || !draft.canSave) return
        val entry = draft.entry()
        if (draft.original == null) {
            if (!create(draft.parent, entry)) return
        } else {
            if (!change { it.replace(entry) }) return
            browser.search("")
            refresh(entry.id)
            nav.select(browser, entry.id)
        }
        nav.entry = null
    }

    fun rename(id: String, name: String): Boolean {
        if (!change { it.rename(id, name) }) return false
        refresh()
        return true
    }

    fun delete(node: TreeNode): Boolean {
        if (!change { it.remove(node.id) }) return false
        browser.evict(node)
        refresh()
        return true
    }

    fun move(id: String, target: DropTarget, selectMoved: Boolean = false): Boolean {
        if (!active) return false
        val locations = session.vault?.root?.locationIndex() ?: return false
        val move = locations.planMove(id, target, session::warn) ?: return false
        if (!change(move::apply)) return false
        if (selectMoved && locations.getValue(id).node is LeafNode) nav.select(browser, id)
        refresh(id)
        return true
    }
}
