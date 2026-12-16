package com.nazpass.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.input.key.*
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.nazpass.engine.*

private enum class AccountShortcut { Search, NewEntry }

@Composable
internal fun Workspace(session: VaultSession, data: VaultData, modifier: Modifier, requestLock: () -> Unit) {
    val nav = session.navigation
    val touch = LocalTouch.current
    val wide = LocalConfiguration.current.screenWidthDp.dp >= tabletWidth
    val workspaceFocus = remember { FocusRequester() }
    val searchFocus = remember { FocusRequester() }
    var focusSearch by remember { mutableStateOf(false) }
    var searchFocused by remember(nav.tab) { mutableStateOf(false) }
    var pendingShortcut by remember { mutableStateOf<AccountShortcut?>(null) }
    fun switch(tab: WorkspaceTab): Boolean {
        if (nav.tab == tab) return true
        if (!session.commitNote()) return false
        if (nav.tab == WorkspaceTab.Notepad && nav.notes.filtering) {
            val note = session.vault?.notes?.locationIndex()?.get(nav.notes.selected)
            if (note != null && !note.matches(nav.notes.query)) nav.select(nav.notes, null)
        }
        nav.tab = tab
        return true
    }
    fun openAccounts(shortcut: AccountShortcut) {
        if (!switch(WorkspaceTab.Accounts)) return
        when (shortcut) {
            AccountShortcut.Search -> {
                nav.entry = null
                if (!wide) nav.select(nav.accounts, null)
                focusSearch = true
            }
            AccountShortcut.NewEntry -> nav.entry = EntryDraft(null, ROOT_FOLDER_ID, data.key2Profiles)
        }
    }
    fun requestAccountShortcut(shortcut: AccountShortcut) {
        nav.entry?.cancelGeneration()
        if (nav.entry?.changed == true) pendingShortcut = shortcut else openAccounts(shortcut)
    }
    fun search() {
        if (nav.tab != WorkspaceTab.Notepad) requestAccountShortcut(AccountShortcut.Search)
        else if (wide || session.commitNote()) {
            if (!wide) nav.select(nav.notes, null)
            focusSearch = true
        }
    }
    val selection = if (nav.tab == WorkspaceTab.Notepad) nav.notes.selected else nav.accounts.selected
    LaunchedEffect(nav.tab, nav.entry, selection) {
        if (!wide && selection != null) searchFocused = false
        if (!focusSearch && !searchFocused) workspaceFocus.requestFocus()
    }
    LaunchedEffect(focusSearch) {
        if (focusSearch) {
            searchFocus.requestFocus()
            focusSearch = false
        }
    }
    Column(modifier.fillMaxWidth().onPreviewKeyEvent { event ->
        val down = event.type == KeyEventType.KeyDown
        if (down && !touch()) return@onPreviewKeyEvent true
        if (!event.isCtrlPressed || event.isAltPressed || event.isMetaPressed) return@onPreviewKeyEvent false
        val history = nav.tab == WorkspaceTab.Notepad && nav.notes.selected != null && !searchFocused
        val action: () -> Unit = when {
            history && event.key == Key.Z -> ({ session.stepNote(event.isShiftPressed) })
            event.isShiftPressed -> return@onPreviewKeyEvent false
            history && event.key == Key.Y -> ({ session.stepNote(true) })
            event.key == Key.S -> session::save
            event.key == Key.L -> requestLock
            event.key == Key.F -> ::search
            event.key == Key.N -> ({ requestAccountShortcut(AccountShortcut.NewEntry) })
            else -> return@onPreviewKeyEvent false
        }
        if (down && event.nativeKeyEvent.repeatCount == 0 && !session.busy) action()
        true
    }.focusRequester(workspaceFocus).focusable(), verticalArrangement = Arrangement.spacedBy(gap)) {
        var rotating by remember { mutableStateOf(false) }
        WorkspaceBar(session, requestLock) { rotating = true }
        if (rotating) Rotation(session) { rotating = false }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(tight)) {
            WorkspaceTab.entries.forEach { tab ->
                SectionTab(tab.label, nav.tab == tab, Modifier.weight(1f)) { switch(tab) }
            }
        }
        key(nav.tab) {
            if (nav.tab == WorkspaceTab.Settings) {
                BackHandler { if (touch()) switch(WorkspaceTab.Accounts) }
                Settings(session, data) { rotating = true }
            } else Explorer(session, data, wide, searchFocus, { searchFocused = it }, requestLock)
        }
    }
    pendingShortcut?.let { shortcut ->
        Sheet(Ui.discardChanges, { pendingShortcut = null }) {
            Primary(Ui.discard) {
                pendingShortcut = null
                openAccounts(shortcut)
            }
        }
    }
}

@Composable
private fun Explorer(session: VaultSession, data: VaultData, wide: Boolean, searchFocus: FocusRequester,
                     searchFocused: (Boolean) -> Unit, requestLock: () -> Unit) {
    val nav = session.navigation
    val touch = LocalTouch.current
    val tree = remember(nav, nav.tab) { TreeController(session) }
    val browser = tree.browser
    val root = if (tree.notes) data.notes else data.accounts
    val locations = remember(root) { root.locationIndex() }
    val selected = locations[browser.selected]
    val draft = nav.entry.takeUnless { tree.notes }
    var operation by remember { mutableStateOf<Operation?>(null) }
    var discard by remember { mutableStateOf(false) }
    fun menu(id: String) {
        operation = Operation(TreeAction.Menu, id)
    }
    fun back() {
        draft?.cancelGeneration()
        when {
            draft?.changed == true -> discard = true
            draft != null -> nav.entry = null
            selected != null -> tree.select(null)
            browser.query.isNotEmpty() -> tree.search("")
            else -> requestLock()
        }
    }
    BackHandler { if (touch()) back() }
    if (draft != null) key(draft) {
        Editor(session, data, draft, ::back) { tree.saveEntry(draft) }
    } else Row(Modifier.fillMaxSize(), horizontalArrangement = Arrangement.spacedBy(gap)) {
        if (wide || selected == null) {
            DestinationEntrance { entrance ->
                val size = if (wide) Modifier.width(paneWidth).fillMaxHeight() else Modifier.fillMaxSize()
                ExplorerTree(size.then(entrance), session, tree, root, searchFocus, searchFocused, { folder ->
                    when {
                        folder -> operation = Operation(TreeAction.CreateFolder, root.id)
                        tree.notes -> operation = Operation(TreeAction.CreateNote, root.id)
                        else -> nav.entry = EntryDraft(null, root.id, data.key2Profiles)
                    }
                }, ::menu)
            }
        }
        if (wide || selected != null) key(selected?.node?.id) {
            DestinationEntrance { entrance ->
                Pane(Modifier.weight(1f).fillMaxHeight().then(entrance)) {
                    val item = selected?.node as? LeafNode
                    if (selected == null || item == null) EmptyState(Ui.selectItem) else {
                        Action(Ui.back, act = ::back)
                        Text(selected.parents.joinToString(Ui.pathSeparator) { it.name }, style = MaterialTheme.typography.labelMedium)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.weight(1f)) {
                                RevealText(item.title, MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.SemiBold))
                            }
                            IconButton({ if (touch()) menu(item.id) }) { Icon(Icons.Outlined.MoreHoriz, Ui.itemActions) }
                        }
                        when (item) {
                            is NoteNode -> NoteEditor(session, item)
                            is AccountNode -> AccountDetail(item, data, session::copy)
                        }
                    }
                }
            }
        }
    }
    operation?.let { TreeActions(session, tree, locations, it) { next -> operation = next } }
    if (discard) Sheet(Ui.discardChanges, { discard = false }) {
        Primary(Ui.discard) {
            nav.entry = null
            discard = false
        }
    }
}

@Composable
private fun NoteEditor(session: VaultSession, note: NoteNode) {
    val nav = session.navigation
    val draft = nav.noteDraft?.takeIf { it.id == note.id }
    Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.undo, draft?.canUndo == true) { session.stepNote(false) }
        Action(Ui.redo, draft?.canRedo == true) { session.stepNote(true) }
    }
    Field(Ui.noteText, draft?.text ?: note.content, { text ->
        if (nav.tab == WorkspaceTab.Notepad && nav.notes.selected == note.id) session.typeNote(note, text)
    }, multiline = true, revealOnOpen = true, revealInterrupted = draft != null)
}
