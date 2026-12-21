package com.nazpass.ui

import androidx.compose.foundation.ScrollState
import androidx.compose.runtime.*
import com.nazpass.engine.FolderNode
import com.nazpass.engine.NoteNode
import com.nazpass.engine.ROOT_FOLDER_ID
import com.nazpass.engine.TreeNode

internal class Browser {
    val scroll = ScrollState(0)
    val expandedFolders = mutableStateSetOf(ROOT_FOLDER_ID)
    private val collapsedResults = mutableStateSetOf<String>()
    var selected by mutableStateOf<String?>(null)
    var query by mutableStateOf("")
        private set
    val filtering get() = query.isNotBlank()

    fun search(value: String) {
        query = value
        collapsedResults.clear()
    }

    fun expanded(id: String) = if (filtering) id !in collapsedResults else id in expandedFolders

    fun toggle(id: String) {
        val changes = if (filtering) collapsedResults else expandedFolders
        if (!changes.remove(id)) changes.add(id)
    }

    fun reveal(parents: List<FolderNode>) {
        parents.forEach {
            if (filtering) collapsedResults.remove(it.id) else expandedFolders.add(it.id)
        }
    }

    fun evict(node: TreeNode) {
        if (node is FolderNode) {
            expandedFolders.remove(node.id)
            collapsedResults.remove(node.id)
            node.children.forEach(::evict)
        }
    }

    fun clear() {
        selected = null
        search("")
        expandedFolders.clear()
    }
}

internal enum class WorkspaceTab(val label: String) {
    Accounts(Ui.accounts), Notepad(Ui.notes), Settings(Ui.vaultSettings)
}

internal class WorkspaceState(private val onEntryChanged: () -> Unit = {}) {
    val themeDraft = ThemeDraft()
    val accounts = Browser()
    val notes = Browser()
    val drag = TreeDrag()
    private var activeTab by mutableStateOf(WorkspaceTab.Accounts)
    private var activeEntry by mutableStateOf<EntryDraft?>(null)
    var tab: WorkspaceTab
        get() = activeTab
        set(value) {
            if (activeTab != value) {
                drag.cancel()
                clearNote()
                activeEntry?.cancelGeneration()
                editProfile(null)
            }
            activeTab = value
        }
    var entry: EntryDraft?
        get() = activeEntry
        set(value) {
            if (activeEntry !== value) {
                activeEntry?.clear()
                onEntryChanged()
            }
            activeEntry = value
        }
    var noteDraft by mutableStateOf<NoteDraft?>(null)
        private set
    var profileEditor by mutableStateOf<ProfileEditor?>(null)
        private set

    fun draftFor(note: NoteNode): NoteDraft {
        noteDraft?.takeIf { it.id == note.id }?.let { return it }
        clearNote()
        return NoteDraft(note).also { noteDraft = it }
    }

    fun select(browser: Browser, id: String?) {
        if (browser === notes && id != notes.selected) clearNote()
        browser.selected = id
    }

    private fun clearNote() {
        noteDraft?.clear()
        noteDraft = null
    }

    fun editProfile(editor: ProfileEditor?) {
        profileEditor?.clear()
        profileEditor = editor
    }

    fun clear() {
        drag.cancel()
        themeDraft.clear()
        accounts.clear()
        notes.clear()
        entry = null
        editProfile(null)
        clearNote()
    }
}
