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
import androidx.compose.material.icons.outlined.DriveFileMove
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Article
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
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

private enum class Operation { Folder, Note, Edit, Rename, Move, Delete }

@Composable
internal fun Workspace(session: VaultSession, data: VaultData, modifier: Modifier, requestLock: () -> Unit) {
    val nav = session.navigation
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(gap)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(tight)) {
            listOf(Ui.accounts, Ui.notes).forEachIndexed { index, title ->
                val notes = index != TAB_ACCOUNTS
                SectionTab(title, nav.notepad == notes, Modifier.weight(1f)) {
                    if (nav.notepad != notes && session.commitNote()) nav.notepad = notes
                }
            }
        }
        key(nav.notepad) { Explorer(session, data, nav, requestLock) }
    }
}

@Composable
private fun Explorer(session: VaultSession, data: VaultData, nav: WorkspaceState, requestLock: () -> Unit) {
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
    var operationId by remember { mutableStateOf<String?>(null) }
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
    fun operate(operation: Operation) {
        if (session.commitNote()) {
            operationId = null
            op = operation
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
    if (draft != null) {
        Editor(session, data, draft, ::back) {
            val entry = draft.entry()
            update { if (draft.original == null) it.put(draft.parent, entry) else it.replace(entry) }
            browser.folder = draft.parent
            browser.selected = entry.id
            browser.query = ""
            nav.entry = null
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
                                if (notes) operate(Operation.Note) else if (session.commitNote()) nav.entry = EntryDraft(null, folder.id)
                            }, { operate(Operation.Folder) })
                        }
                        if (here.parents.isNotEmpty()) {
                            Text(here.path, style = MaterialTheme.typography.labelMedium)
                            Action(Ui.back) { navigate(here.parents.last().id) }
                        }
                        if (!notes) Field(Ui.search, browser.query, { browser.query = it })
                        if (here.parents.size == MAX_TREE_DEPTH) Text(Ui.depth)
                        val searching = browser.query.isNotBlank()
                        if (searching) {
                            val results = locations.filter { (it.node as? AccountNode)?.matches(browser.query) == true }
                            if (results.isEmpty()) EmptyState(Ui.noResults)
                            results.forEach { item ->
                                key(item.node.id) {
                                    TreeRow(item.node, selected?.node?.id == item.node.id, item.path, session::copy, { menuId = it.id }) {
                                        navigate(item.parents.last().id, item.node.id)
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
                        if (selected == null) EmptyState(Ui.selectItem) else {
                            Action(Ui.back) { navigate() }
                            Text(selected.parents.joinToString(Ui.pathSeparator) { it.name }, style = MaterialTheme.typography.labelMedium)
                            ActionHeading(selected.node.title) { menuId = selected.node.id }
                            when (val item = selected.node) {
                                is NoteNode -> NoteEditor(nav, item)
                                is AccountNode -> {
                                    AccountDetail(item, data.presets, session::copy)
                                }
                                is FolderNode -> Unit
                            }
                        }
                    }
                }
            }
        }
    }
    val menuItem = byId[menuId]
    if (menuItem != null) Sheet(menuItem.node.title, { menuId = null }, revealTitle = menuItem.node !is FolderNode) {
        ItemActionList(menuItem.node is AccountNode) { operation ->
            if (session.commitNote()) {
                operationId = menuItem.node.id
                menuId = null
                if (operation == Operation.Edit && menuItem.node is AccountNode) {
                    nav.entry = EntryDraft(menuItem.node, menuItem.parents.last().id)
                } else op = operation
            }
        }
    }
    val target = byId[operationId] ?: selected ?: here
    when (op) {
        Operation.Folder, Operation.Note -> {
            val addFolder = op == Operation.Folder
            NameSheet(if (addFolder) Ui.newFolder else Ui.newNote, cancel = { op = null }) { name ->
                val item = if (addFolder) FolderNode(newId(), name) else NoteNode(newId(), name, "")
                update { it.put(folder.id, item) }
                browser.query = ""
                if (addFolder) { browser.folder = item.id; browser.selected = null } else browser.selected = item.id
                op = null
            }
        }
        Operation.Rename -> NameSheet(Ui.rename, target.node.title, cancel = { op = null }) { name ->
            val item = when (val node = target.node) {
                is FolderNode -> node.copy(name = name)
                is NoteNode -> node.copy(name = name)
                is AccountNode -> node
            }
            update { it.replace(item) }
            op = null
        }
        Operation.Delete -> Sheet(Ui.deleteItem, { op = null }) {
            RevealText(target.path, MaterialTheme.typography.bodyLarge)
            Primary(Ui.delete) {
                update { it.remove(target.node.id) }
                browser.selected = null
                browser.folder = target.parents.last().id
                op = null
            }
        }
        Operation.Move -> Sheet(Ui.move, { op = null }) {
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
        Operation.Edit, null -> Unit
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
private fun ItemActionList(account: Boolean, choose: (Operation) -> Unit) {
    val touch = LocalTouch.current
    listOf(
        Triple(if (account) Operation.Edit else Operation.Rename, if (account) Ui.edit else Ui.rename, Icons.Outlined.Edit),
        Triple(Operation.Move, Ui.move, Icons.Outlined.DriveFileMove),
        Triple(Operation.Delete, Ui.delete, Icons.Outlined.DeleteOutline),
    ).forEach { (operation, label, icon) ->
        Surface(onClick = { if (touch()) choose(operation) }, modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceContainer,
            contentColor = if (operation == Operation.Delete) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface) {
            Row(Modifier.heightIn(min = touchTarget).padding(horizontal = inset),
                horizontalArrangement = Arrangement.spacedBy(inset), verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, null)
                Text(label, style = MaterialTheme.typography.labelLarge)
            }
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
            } else {
                TreeRow(node, browser.selected == node.id, null, copy, hold) { open(folder, node) }
            }
        }
    }
}

@Composable
private fun TreeRow(node: TreeNode, selected: Boolean, path: String?, copy: (String) -> Unit, hold: ((TreeNode) -> Unit)? = null, go: () -> Unit) {
    val touch = LocalTouch.current
    val colors = MaterialTheme.colorScheme
    val shape = MaterialTheme.shapes.small
    Row(Modifier.fillMaxWidth().clip(shape).background(if (selected) colors.primaryContainer else colors.surfaceContainer)
        .border(panelBorder(), shape).itemGestures(hold?.let { { if (touch()) it(node) } }) { if (touch()) go() }
        .heightIn(min = touchTarget).padding(horizontal = inset, vertical = gap),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Icon(when (node) {
            is FolderNode -> Icons.Outlined.Folder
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
