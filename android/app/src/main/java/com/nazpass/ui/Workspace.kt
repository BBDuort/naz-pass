package com.nazpass.ui

import androidx.compose.foundation.ScrollState
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.ui.draw.rotate
import androidx.compose.foundation.combinedClickable
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.automirrored.outlined.DriveFileMove
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Article
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.key.*
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.nazpass.engine.*

private const val TAB_ACCOUNTS = 0
private val paneWidth = 320.dp
private val tabletWidth = 720.dp

internal class Browser {
    val scrollPositions = mutableMapOf<String, ScrollState>()
    var returnFolder: String? = null
    val expandedFolders = mutableStateMapOf<String, Boolean>()
    var folder by mutableStateOf(ROOT_FOLDER_ID)
    var selected by mutableStateOf<String?>(null)
    var query by mutableStateOf("")
}

internal class NoteDraft(val original: NoteNode) {
    var text by mutableStateOf(original.content)
    val changed by derivedStateOf(structuralEqualityPolicy()) { text != original.content }
}

internal class WorkspaceState {
    val accounts = Browser()
    val notes = Browser()
    var notepad by mutableStateOf(false)
    var entry by mutableStateOf<EntryDraft?>(null)
    var noteDraft by mutableStateOf<NoteDraft?>(null)
}

private sealed interface Operation {
    data class Create(val folder: Boolean) : Operation
    data class Rename(val title: String, val renamed: (String) -> TreeNode) : Operation
    data class Move(val target: Located) : Operation
    data class Delete(val target: Located) : Operation
}

private enum class AccountShortcut { Search, NewEntry }

@Composable
internal fun Workspace(session: VaultSession, data: VaultData, modifier: Modifier, requestLock: () -> Unit, theme: () -> Unit) {
    val nav = session.navigation
    val touch = LocalTouch.current
    val workspaceFocus = remember { FocusRequester() }
    val searchFocus = remember { FocusRequester() }
    var focusSearch by remember { mutableStateOf(false) }
    var pendingShortcut by remember { mutableStateOf<AccountShortcut?>(null) }
    fun openAccounts(shortcut: AccountShortcut) {
        if (!session.commitNote()) return
        val browser = nav.accounts
        nav.notepad = false
        when (shortcut) {
            AccountShortcut.Search -> {
                nav.entry = null
                browser.selected = null
                browser.returnFolder = null
                focusSearch = true
            }
            AccountShortcut.NewEntry -> nav.entry = EntryDraft(null, browser.folder)
        }
    }
    fun requestAccountShortcut(shortcut: AccountShortcut) {
        if (nav.entry?.changed == true) pendingShortcut = shortcut else openAccounts(shortcut)
    }
    LaunchedEffect(Unit) { workspaceFocus.requestFocus() }
    LaunchedEffect(focusSearch) {
        if (focusSearch) {
            searchFocus.requestFocus()
            focusSearch = false
        }
    }
    Column(modifier.fillMaxWidth().onPreviewKeyEvent { event ->
        val down = event.type == KeyEventType.KeyDown
        if (down && !touch()) return@onPreviewKeyEvent true
        if (!event.isCtrlPressed || event.isAltPressed || event.isMetaPressed || event.isShiftPressed) {
            return@onPreviewKeyEvent false
        }
        val action: () -> Unit = when (event.key) {
            Key.S -> session::save
            Key.L -> requestLock
            Key.F -> ({ requestAccountShortcut(AccountShortcut.Search) })
            Key.N -> ({ requestAccountShortcut(AccountShortcut.NewEntry) })
            else -> return@onPreviewKeyEvent false
        }
        if (down && event.nativeKeyEvent.repeatCount == 0 && !session.busy) action()
        true
    }.focusRequester(workspaceFocus).focusable(), verticalArrangement = Arrangement.spacedBy(gap)) {
        WorkspaceBar(session, requestLock, theme)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(tight)) {
            listOf(Ui.accounts, Ui.notes).forEachIndexed { index, title ->
                val notes = index != TAB_ACCOUNTS
                SectionTab(title, nav.notepad == notes, Modifier.weight(1f)) {
                    if (nav.notepad != notes && session.commitNote()) nav.notepad = notes
                }
            }
        }
        key(nav.notepad) { Explorer(session, data, nav, searchFocus, requestLock) }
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
private fun Explorer(session: VaultSession, data: VaultData, nav: WorkspaceState, searchFocus: FocusRequester, requestLock: () -> Unit) {
    val touch = LocalTouch.current
    val notes = nav.notepad
    val browser = if (notes) nav.notes else nav.accounts
    val root = if (notes) data.notes else data.accounts
    val byId = remember(root) { root.locationIndex() }
    val locations = byId.values
    val here = byId[browser.folder] ?: byId.getValue(ROOT_FOLDER_ID)
    val folder = here.node as FolderNode
    val selected = byId[browser.selected]
    val draft = nav.entry.takeUnless { notes }
    var op by remember { mutableStateOf<Operation?>(null) }
    var menuId by remember { mutableStateOf<String?>(null) }
    var discard by remember { mutableStateOf(false) }
    fun update(change: (FolderNode) -> FolderNode) = session.edit {
        if (notes) it.copy(notes = change(it.notes)) else it.copy(accounts = change(it.accounts))
    }
    fun navigate(folderId: String = browser.folder, selection: String? = null) {
        if (session.commitNote()) {
            val destination = if (selection == null && selected != null && folderId == browser.folder)
                browser.returnFolder ?: folderId else folderId
            browser.returnFolder = if (selection != null) browser.returnFolder ?: browser.folder else null
            browser.folder = if (destination in byId) destination else ROOT_FOLDER_ID
            browser.selected = selection
        }
    }
    fun back() {
        when {
            draft?.changed == true -> discard = true
            draft != null -> nav.entry = null
            selected != null -> navigate()
            browser.query.isNotEmpty() -> browser.query = ""
            here.parents.isNotEmpty() -> navigate(here.parents.last().id)
            else -> requestLock()
        }
    }
    BackHandler { if (touch()) back() }
    if (draft != null) key(draft) {
        Editor(session, data, draft, ::back) {
            if (nav.entry !== draft || !draft.canSave) return@Editor
            val entry = draft.entry()
            if (update { if (draft.original == null) it.put(draft.parent, entry) else it.replace(entry) }) {
                browser.folder = draft.parent
                browser.selected = entry.id
                browser.query = ""
                nav.entry = null
            }
        }
    } else Box(Modifier.fillMaxSize()) {
        val wide = LocalConfiguration.current.screenWidthDp.dp >= tabletWidth
        Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
            if (wide || selected == null) key(folder.id) {
                DestinationEntrance { entrance ->
                    val size = if (wide) Modifier.width(paneWidth).fillMaxHeight() else Modifier.fillMaxSize()
                    Pane(size.then(entrance), scroll = browser.scrollPositions.getOrPut(folder.id) { ScrollState(0) }) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.weight(1f)) { Heading(folder.name) }
                            if (here.parents.isNotEmpty()) {
                                IconButton({ if (touch()) menuId = folder.id }) { Icon(Icons.Outlined.MoreHoriz, Ui.itemActions) }
                            }
                            CreateMenu(notes, here.parents.size < MAX_TREE_DEPTH, {
                                if (session.commitNote()) {
                                    if (notes) op = Operation.Create(folder = false) else nav.entry = EntryDraft(null, folder.id)
                                }
                            }, { if (session.commitNote()) op = Operation.Create(folder = true) })
                        }
                        if (here.parents.isNotEmpty()) {
                            Text(here.path, style = MaterialTheme.typography.labelMedium)
                            Action(Ui.back) { navigate(here.parents.last().id) }
                        }
                        if (!notes) Field(Ui.search, browser.query, { browser.query = it }, fieldModifier = Modifier.focusRequester(searchFocus))
                        if (here.parents.size == MAX_TREE_DEPTH) Text(Ui.depth)
                        val searching = browser.query.isNotBlank()
                        if (searching) {
                            val query = browser.query.caseFold()
                            val results = locations.mapNotNull { item ->
                                val account = item.node as? AccountNode ?: return@mapNotNull null
                                if (account.matchesFoldedQuery(query)) item to account else null
                            }
                            if (results.isEmpty()) EmptyState(Ui.noResults)
                            results.forEach { (item, account) ->
                                key(account.id) {
                                    TreeRow(account, selected?.node?.id == account.id, item.path, session::copy, { menuId = it.id }) {
                                        navigate(item.parents.last().id, account.id)
                                    }
                                }
                            }
                        } else {
                            if (folder.children.isEmpty()) EmptyState(if (notes) Ui.emptyNotes else Ui.emptyAccounts)
                            FolderChildren(folder, browser, session::copy, { menuId = it.id }) { parent, node ->
                                if (node is FolderNode) navigate(node.id) else navigate(parent.id, node.id)
                            }
                        }
                    }
                }
            }
            if (wide || selected != null) key(selected?.node?.id) {
                DestinationEntrance { entrance ->
                    Pane(Modifier.weight(1f).fillMaxHeight().then(entrance)) {
                        val item = selected?.node as? LeafNode
                        if (selected == null || item == null) EmptyState(Ui.selectItem) else {
                            Action(Ui.back) { navigate() }
                            Text(selected.parents.joinToString(Ui.pathSeparator) { it.name }, style = MaterialTheme.typography.labelMedium)
                            ActionHeading(item.title) { menuId = item.id }
                            when (item) {
                                is NoteNode -> NoteEditor(nav, item)
                                is AccountNode -> AccountDetail(item, data.presets, session::copy)
                            }
                        }
                    }
                }
            }
        }
    }
    val menuItem = byId[menuId]
    if (menuItem != null) Sheet(menuItem.node.title, { menuId = null }, revealTitle = menuItem.node !is FolderNode) {
        fun choose(action: (Located) -> Unit) {
            if (session.commitNote()) {
                menuId = null
                val current = if (notes) session.vault?.notes else session.vault?.accounts
                action(current?.locationIndex()?.get(menuItem.node.id) ?: menuItem)
            }
        }
        when (val node = menuItem.node) {
            is AccountNode -> ItemAction(Ui.edit, Icons.Outlined.Edit) {
                choose { nav.entry = EntryDraft(node, menuItem.parents.last().id) }
            }
            is FolderNode -> ItemAction(Ui.rename, Icons.Outlined.Edit) {
                choose { op = Operation.Rename(node.name) { node.copy(name = it) } }
            }
            is NoteNode -> ItemAction(Ui.rename, Icons.Outlined.Edit) {
                choose { item ->
                    val note = item.node as NoteNode
                    op = Operation.Rename(note.name) { note.copy(name = it) }
                }
            }
        }
        ItemAction(Ui.move, Icons.AutoMirrored.Outlined.DriveFileMove) {
            choose { op = Operation.Move(it) }
        }
        ItemAction(Ui.delete, Icons.Outlined.DeleteOutline, destructive = true) {
            choose { op = Operation.Delete(it) }
        }
    }
    when (val operation = op) {
        is Operation.Create -> {
            val addFolder = operation.folder
            NameSheet(if (addFolder) Ui.newFolder else Ui.newNote, cancel = { op = null }) { name ->
                val item = if (addFolder) FolderNode(newId(), name) else NoteNode(newId(), name, "")
                update { it.put(folder.id, item) }
                browser.query = ""
                if (addFolder) { browser.folder = item.id; browser.selected = null } else browser.selected = item.id
                op = null
            }
        }
        is Operation.Rename -> NameSheet(Ui.rename, operation.title, cancel = { op = null }) { name ->
            update { it.replace(operation.renamed(name)) }
            op = null
        }
        is Operation.Delete -> Sheet(Ui.deleteItem, { op = null }) {
            val target = operation.target
            RevealText(target.path, MaterialTheme.typography.bodyLarge)
            Primary(Ui.delete) {
                update { it.remove(target.node.id) }
                browser.selected = null
                browser.folder = target.parents.last().id
                op = null
            }
        }
        is Operation.Move -> Sheet(Ui.move, { op = null }) {
            val target = operation.target
            val parent = target.parents.last()
            val index = parent.children.indexOf(target.node)
            fun reorder(newIndex: Int) {
                val items = parent.children.toMutableList()
                items.add(newIndex, items.removeAt(index))
                update { it.replace(parent.copy(children = items)) }
                op = null
            }
            Row {
                Action(Ui.earlier, index > 0) { reorder(index - 1) }
                Action(Ui.later, index < parent.children.lastIndex) { reorder(index + 1) }
            }
            val destinations = remember(byId, target) { locations.destinations(target) }
            if (destinations.isEmpty()) Text(Ui.noDestination)
            destinations.forEach { destination ->
                Action(destination.path) {
                    update { it.remove(target.node.id).put(destination.node.id, target.node) }
                    browser.selected = target.node.id.takeUnless { target.node is FolderNode }
                    browser.folder = if (target.node is FolderNode) target.node.id else destination.node.id
                    op = null
                }
            }
        }
        null -> Unit
    }
    if (discard) Sheet(Ui.discardChanges, { discard = false }) {
        Primary(Ui.discard) { nav.entry = null; discard = false }
    }
}

@Composable
private fun NoteEditor(nav: WorkspaceState, note: NoteNode) {
    val draft = nav.noteDraft
    Field(Ui.noteText, draft?.text ?: note.content, { text ->
        if (nav.notepad && nav.notes.selected == note.id) {
            val current = nav.noteDraft ?: NoteDraft(note).also { nav.noteDraft = it }
            current.text = text
        }
    }, multiline = true, revealOnOpen = true)
}

@Composable
private fun ItemAction(label: String, icon: ImageVector, destructive: Boolean = false, choose: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    Surface(onClick = { if (touch()) choose() }, modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.small, color = colors.surfaceContainer,
        contentColor = if (destructive) colors.error else colors.onSurface) {
        Row(Modifier.heightIn(min = touchTarget).padding(horizontal = inset),
            horizontalArrangement = Arrangement.spacedBy(inset), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null)
            Text(label, style = MaterialTheme.typography.labelLarge)
        }
    }
}

@Composable
private fun ActionHeading(title: String, actions: () -> Unit) {
    val touch = LocalTouch.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.weight(1f)) { RevealText(title, MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.SemiBold)) }
        IconButton({ if (touch()) actions() }) { Icon(Icons.Outlined.MoreHoriz, Ui.itemActions) }
    }
}

private fun Modifier.itemGestures(hold: (() -> Unit)?, open: () -> Unit): Modifier =
    if (hold == null) clickable(onClick = open)
    else combinedClickable(onLongClickLabel = Ui.itemActions, onLongClick = hold, onClick = open)

@Composable
private fun CreateMenu(notes: Boolean, allowFolder: Boolean, createItem: () -> Unit, createFolder: () -> Unit) {
    val touch = LocalTouch.current
    var expanded by remember { mutableStateOf(false) }
    val angle by animateFloatAsState(if (expanded) 45f else 0f, label = "createMenu")
    Box {
        FilledIconButton({ if (touch()) expanded = !expanded }) {
            Icon(Icons.Outlined.Add, Ui.addItem, Modifier.rotate(angle))
        }
        DropdownMenu(expanded, { if (touch()) expanded = false }, Modifier.trackTouch(touch)) {
            DropdownMenuItem({ Text(if (notes) Ui.newNote else Ui.newEntry) }, {
                if (touch()) { expanded = false; createItem() }
            })
            DropdownMenuItem({ Text(Ui.newFolder) }, {
                if (touch()) { expanded = false; createFolder() }
            }, enabled = allowFolder)
        }
    }
}

@Composable
private fun EmptyState(label: String) {
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small,
        color = MaterialTheme.colorScheme.surfaceContainer, border = panelBorder()) {
        Text(label, Modifier.padding(gutter), color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun FolderChildren(folder: FolderNode, browser: Browser, copy: (String) -> Unit,
                           hold: ((TreeNode) -> Unit)?, open: (FolderNode, TreeNode) -> Unit) {
    folder.children.forEach { node ->
        key(node.id) {
            if (node is FolderNode) {
                val expanded = browser.expandedFolders[node.id] == true
                val touch = LocalTouch.current
                val colors = MaterialTheme.colorScheme
                Column {
                    Surface(shape = MaterialTheme.shapes.small, color = colors.surfaceContainerHigh, border = panelBorder()) {
                        Row(Modifier.fillMaxWidth().itemGestures(hold?.let { { if (touch()) it(node) } }) { if (touch()) open(folder, node) }
                            .heightIn(min = touchTarget).padding(start = inset, end = tight),
                            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
                            Icon(if (expanded) Icons.Outlined.FolderOpen else Icons.Outlined.Folder, null, tint = colors.primary)
                            Column(Modifier.weight(1f).padding(vertical = gap)) {
                                Text(node.name, style = MaterialTheme.typography.titleSmall)
                                Text(Ui.itemCount(node.children.size), style = MaterialTheme.typography.labelSmall,
                                    color = colors.onSurfaceVariant)
                            }
                            if (node.children.isNotEmpty()) {
                                val angle by animateFloatAsState(if (expanded) 180f else 0f, label = "folderChevron")
                                IconButton({
                                    if (touch()) {
                                        if (expanded) browser.expandedFolders.remove(node.id)
                                        else browser.expandedFolders[node.id] = true
                                    }
                                }) {
                                    Icon(Icons.Outlined.ExpandMore, Ui.folderDisclosure(node.name, expanded), Modifier.rotate(angle))
                                }
                            }
                        }
                    }
                    AnimatedVisibility(expanded && node.children.isNotEmpty(), enter = expandVertically(), exit = shrinkVertically()) {
                        Column(Modifier.fillMaxWidth().padding(start = gap, top = gap), verticalArrangement = Arrangement.spacedBy(gap)) {
                            FolderChildren(node, browser, copy, hold, open)
                        }
                    }
                }
            } else if (node is LeafNode) {
                TreeRow(node, browser.selected == node.id, null, copy, hold) { open(folder, node) }
            }
        }
    }
}

@Composable
private fun TreeRow(node: LeafNode, selected: Boolean, path: String?, copy: (String) -> Unit, hold: ((TreeNode) -> Unit)? = null, go: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val shape = MaterialTheme.shapes.small
    Row(Modifier.fillMaxWidth().clip(shape).background(if (selected) colors.primaryContainer else colors.surfaceContainer)
        .border(panelBorder(), shape).itemGestures(hold?.let { { if (touch()) it(node) } }) { if (touch()) go() }
        .heightIn(min = touchTarget).padding(horizontal = inset, vertical = gap),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Icon(when (node) {
            is NoteNode -> Icons.AutoMirrored.Outlined.Article
            is AccountNode -> Icons.Outlined.Key
        }, null, tint = MaterialTheme.colorScheme.primary)
        Column(Modifier.weight(1f)) {
            RevealText(node.title, MaterialTheme.typography.titleSmall)
            val subtitle = path ?: (node as? AccountNode)?.identifier
            if (!subtitle.isNullOrEmpty()) RevealText(subtitle, MaterialTheme.typography.bodySmall.copy(color = colors.onSurfaceVariant),
                maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        if (node is AccountNode) IconButton({ if (touch()) copy(node.password) }) { Icon(Icons.Outlined.ContentCopy, Ui.copy) }
    }
}

@Composable
private fun AccountDetail(item: AccountNode, presets: List<PresetItem>, copy: (String) -> Unit) {
    val recipe = remember(item) { item.toRecipe() }
    val preset = (builtins + presets).firstOrNull { it.matches(recipe) }?.name ?: Ui.custom
    val config = recipe.config
    val (length, pools) = remember(recipe.mode, config) {
        when (recipe.mode) {
            PATTERN -> {
                val pattern = codePoints(config.getValue(PATTERN_KEY) as String)
                Ui.characters(pattern.size) to pattern.asSequence().mapNotNull(TOKENS::get).distinct().toList()
            }
            PHRASE -> Ui.words(config.getValue(WORD_COUNT_KEY)) to
                listOfNotNull(Ui.wordPool, DIGITS_KEY.takeIf { config[APPEND_NUMBER_KEY] == true })
            PIN -> Ui.characters(config.getValue(LENGTH_KEY)) to listOf(DIGITS_KEY)
            else -> Ui.characters(config.getValue(LENGTH_KEY)) to POOLS.keys.filter { config[it] == true }
        }
    }
    val poolSummary = Ui.poolSummary(pools)
    val (entropy, summary) = remember(recipe.mode, config) {
        try {
            val estimate = estimateEntropy(recipe.mode, config)
            Ui.estimatedBits(estimate.bits) to estimate.summary
        } catch (error: VaultError) {
            Ui.noEntropy to error.message.orEmpty()
        }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap), verticalArrangement = Arrangement.spacedBy(gap)) {
        Pill(Ui.versionBadge(recipe.version))
        Pill(modes.getValue(recipe.mode))
        listOf(preset, length, poolSummary, entropy).forEach { Pill(it, accent = false) }
    }
    if (summary.isNotEmpty()) Text(summary, style = MaterialTheme.typography.bodySmall)
    if (item.identifier.isNotEmpty()) DetailValue(Ui.login, item.identifier, copy)
    Field(Ui.password, item.password, {}, secret = true, readOnly = true)
    Action(Ui.copy) { copy(item.password) }
    item.customFields.forEach { DetailValue(it.key, it.value, copy, revealLabel = true) }
    if (item.note.isNotEmpty()) DetailValue(Ui.accountNote, item.note, copy)
}

@Composable
private fun DetailValue(label: String, value: String, copy: (String) -> Unit, revealLabel: Boolean = false) {
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
            val labelStyle = MaterialTheme.typography.labelMedium.copy(color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (revealLabel) RevealText(label, labelStyle) else Text(label, style = labelStyle)
            RevealText(value, MaterialTheme.typography.bodyLarge)
        }
        Action(Ui.copy) { copy(value) }
    }
}
