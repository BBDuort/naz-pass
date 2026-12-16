package com.nazpass.ui

import androidx.compose.foundation.ScrollState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.structuralEqualityPolicy
import com.nazpass.engine.FolderNode
import com.nazpass.engine.NoteNode
import com.nazpass.engine.ROOT_FOLDER_ID
import com.nazpass.engine.TreeNode

internal class Browser {
    val scrollPositions = mutableMapOf<String, ScrollState>()
    val expandedFolders = mutableStateMapOf<String, Boolean>()
    var folder by mutableStateOf(ROOT_FOLDER_ID)
        private set
    var selected by mutableStateOf<String?>(null)
        private set
    var returnFolder: String? = null
        private set
    var query by mutableStateOf("")

    fun transition(folderId: String, selectedId: String? = null, returnFolderId: String? = null) {
        folder = folderId
        selected = selectedId
        returnFolder = returnFolderId
    }

    fun evict(node: TreeNode) {
        scrollPositions.remove(node.id)
        expandedFolders.remove(node.id)
        if (node is FolderNode) node.children.forEach(::evict)
    }
}

internal class NoteDraft(val original: NoteNode) {
    var text by mutableStateOf(original.content)
    val changed by derivedStateOf(structuralEqualityPolicy()) { text != original.content }
}

internal enum class WorkspaceTab(val label: String) {
    Accounts(Ui.accounts), Notepad(Ui.notes), Settings(Ui.vaultSettings)
}

internal class WorkspaceState {
    val accounts = Browser()
    val notes = Browser()
    private var activeTab by mutableStateOf(WorkspaceTab.Accounts)
    private var activeEntry by mutableStateOf<EntryDraft?>(null)
    var tab: WorkspaceTab
        get() = activeTab
        set(value) {
            if (activeTab != value) {
                activeEntry?.cancelGeneration()
                editProfile(null)
            }
            activeTab = value
        }
    var entry: EntryDraft?
        get() = activeEntry
        set(value) {
            if (activeEntry !== value) activeEntry?.clear()
            activeEntry = value
        }
    var noteDraft by mutableStateOf<NoteDraft?>(null)
    var profileEditor by mutableStateOf<ProfileEditor?>(null)
        private set

    fun editProfile(editor: ProfileEditor?) {
        profileEditor?.clear()
        profileEditor = editor
    }

    fun clear() {
        entry = null
        editProfile(null)
        noteDraft = null
    }
}
