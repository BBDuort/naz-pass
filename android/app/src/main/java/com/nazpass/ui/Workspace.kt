package com.nazpass.ui

import androidx.activity.compose.BackHandler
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
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.nazpass.engine.*

private const val TAB_ACCOUNTS = 0
private val paneWidth = 320.dp
private val tabletWidth = 720.dp
private val poolLabels = mapOf(UPPER_KEY to "A–Z", LOWER_KEY to "a–z", DIGITS_KEY to "0–9", SYMBOLS_KEY to "#")

internal class Browser {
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

private enum class Operation { Folder, Note, Rename, Move, Delete }

@Composable
internal fun Workspace(session: VaultSession, data: VaultData, modifier: Modifier) {
    val nav = session.navigation
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(gap)) {
        Row(Modifier.fillMaxWidth()) {
            listOf(Ui.accounts, Ui.notes).forEachIndexed { index, title ->
                val notes = index != TAB_ACCOUNTS
                Tab(nav.notepad == notes, {
                    if (nav.notepad != notes && session.commitNote()) nav.notepad = notes
                }, Modifier.weight(1f), text = { Text(title) })
            }
        }
        key(nav.notepad) { Explorer(session, data, nav) }
    }
}

@Composable
private fun Explorer(session: VaultSession, data: VaultData, nav: WorkspaceState) {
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
    var discard by remember { mutableStateOf(false) }
    fun update(change: (FolderNode) -> FolderNode) = session.edit {
        if (notes) it.copy(notes = change(it.notes)) else it.copy(accounts = change(it.accounts))
    }
    fun navigate(folderId: String = browser.folder, selection: String? = null) {
        if (session.commitNote()) {
            browser.folder = folderId
            browser.selected = selection
        }
    }
    fun operate(operation: Operation, fromFolder: Boolean = false) {
        if (session.commitNote()) {
            if (fromFolder) browser.selected = null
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
        }
    }
    BackHandler(draft != null || selected != null || here.parents.isNotEmpty() || browser.query.isNotEmpty()) { back() }
    if (draft != null) {
        Editor(session, data, draft, ::back) {
            val entry = draft.entry()
            update { if (draft.original == null) it.put(draft.parent, entry) else it.replace(entry) }
            browser.folder = draft.parent
            browser.selected = entry.id
            browser.query = ""
            nav.entry = null
        }
    } else BoxWithConstraints(Modifier.fillMaxSize()) {
        val wide = maxWidth >= tabletWidth
        Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
            if (wide || selected == null) Pane(if (wide) Modifier.width(paneWidth).fillMaxHeight() else Modifier.fillMaxSize()) {
                Heading(folder.name)
                if (here.parents.isNotEmpty()) {
                    Text(here.path, style = MaterialTheme.typography.labelMedium)
                    Action(Ui.up) { navigate(here.parents.last().id) }
                }
                if (!notes) Field(Ui.search, browser.query, { browser.query = it })
                FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
                    Action(if (notes) Ui.newNote else Ui.newEntry) {
                        if (notes) operate(Operation.Note) else nav.entry = EntryDraft(null, folder.id)
                    }
                    Action(Ui.newFolder, here.parents.size < MAX_TREE_DEPTH) { operate(Operation.Folder) }
                }
                if (here.parents.size == MAX_TREE_DEPTH) Text(Ui.depth)
                if (here.parents.isNotEmpty()) ItemActions { operate(it, fromFolder = true) }
                val searching = browser.query.isNotBlank()
                val rows = if (searching) locations.filter { (it.node as? AccountNode)?.matches(browser.query) == true }
                    else folder.children.map { byId.getValue(it.id) }
                if (rows.isEmpty()) Text(if (searching) Ui.noResults else Ui.empty)
                rows.forEach { item ->
                    TreeRow(item.node, if (searching) item.path else null, session::copy) {
                        if (item.node is FolderNode) {
                            navigate(item.node.id)
                        } else {
                            navigate(item.parents.last().id, item.node.id)
                        }
                    }
                }
            }
            if (wide || selected != null) key(selected?.node?.id) {
                Pane(Modifier.weight(1f).fillMaxHeight()) {
                    if (selected == null) Text(Ui.selectItem) else {
                        Action(Ui.back) { navigate() }
                        Text(selected.parents.joinToString(Ui.pathSeparator) { it.name }, style = MaterialTheme.typography.labelMedium)
                        Heading(selected.node.title)
                        when (val item = selected.node) {
                            is NoteNode -> NoteEditor(nav, item)
                            is AccountNode -> {
                                AccountDetail(item, data.presets, session::copy)
                                Primary(Ui.edit) { nav.entry = EntryDraft(item, folder.id) }
                            }
                            is FolderNode -> Unit
                        }
                        ItemActions(rename = selected.node !is AccountNode) { operate(it) }
                    }
                }
            }
        }
    }
    val target = selected ?: here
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
            Text(target.path)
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
    }, multiline = true)
}

@Composable
private fun ItemActions(rename: Boolean = true, action: (Operation) -> Unit) {
    FlowRow {
        if (rename) Action(Ui.rename) { action(Operation.Rename) }
        Action(Ui.move) { action(Operation.Move) }
        Action(Ui.delete) { action(Operation.Delete) }
    }
}

@Composable
private fun TreeRow(node: TreeNode, path: String?, copy: (String) -> Unit, go: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = go).padding(vertical = gap),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Icon(when (node) {
            is FolderNode -> Icons.Outlined.Folder
            is NoteNode -> Icons.AutoMirrored.Outlined.Article
            is AccountNode -> Icons.Outlined.Key
        }, null, tint = MaterialTheme.colorScheme.primary)
        Column(Modifier.weight(1f)) {
            Text(node.title)
            val subtitle = path ?: (node as? AccountNode)?.identifier
            if (!subtitle.isNullOrEmpty()) Text(subtitle, style = MaterialTheme.typography.bodySmall)
        }
        if (node is AccountNode) IconButton({ copy(node.password) }) { Icon(Icons.Outlined.ContentCopy, Ui.copy) }
    }
    HorizontalDivider()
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
                "${pattern.size} characters" to pattern.asSequence().mapNotNull(TOKENS::get).distinct().toList()
            }
            PHRASE -> "${config.getValue(WORD_COUNT_KEY)} words" to
                listOfNotNull("Words", DIGITS_KEY.takeIf { config[APPEND_NUMBER_KEY] == true })
            PIN -> "${config.getValue(LENGTH_KEY)} characters" to listOf(DIGITS_KEY)
            else -> "${config.getValue(LENGTH_KEY)} characters" to POOLS.keys.filter { config[it] == true }
        }
    }
    val poolSummary = pools.joinToString(" · ") { poolLabels[it] ?: it }.ifEmpty { "No character pools" }
    val (entropy, summary) = remember(recipe.mode, config) {
        try {
            val estimate = estimateEntropy(recipe.mode, config)
            "≈ %.1f bits".format(estimate.bits) to estimate.summary
        } catch (error: VaultError) {
            "Entropy unavailable" to error.message.orEmpty()
        }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap), verticalArrangement = Arrangement.spacedBy(gap)) {
        listOf("v${recipe.version}", modes.getValue(recipe.mode), preset, length, poolSummary, entropy).forEach { label ->
            Surface(shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceVariant) {
                Text(label, Modifier.padding(gap), style = MaterialTheme.typography.labelLarge)
            }
        }
    }
    if (summary.isNotEmpty()) Text(summary, style = MaterialTheme.typography.bodySmall)
    if (item.identifier.isNotEmpty()) DetailValue(Ui.login, item.identifier, copy)
    Field(Ui.password, item.password, {}, secret = true, readOnly = true)
    Action(Ui.copy) { copy(item.password) }
    item.customFields.forEach { DetailValue(it.key, it.value, copy) }
    if (item.note.isNotEmpty()) DetailValue(Ui.accountNote, item.note, copy)
}

@Composable
private fun DetailValue(label: String, value: String, copy: (String) -> Unit) {
    Text(label, style = MaterialTheme.typography.labelMedium)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(value, Modifier.weight(1f))
        Action(Ui.copy) { copy(value) }
    }
}
