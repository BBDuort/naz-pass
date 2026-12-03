package com.nazpass.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Contrast
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy

@Composable
internal fun NazPass(session: VaultSession) {
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { session.select(it, false) }
    val create = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(VaultDocuments.JSON)) {
        session.select(it, true)
    }
    val systemDark = isSystemInDarkTheme()
    var dark by remember { mutableStateOf(systemDark) }
    VaultTheme(dark) {
        PrivateContent(session) {
            key(session.generation) {
                Column(Modifier.fillMaxSize().padding(gap), verticalArrangement = Arrangement.spacedBy(gap)) {
                    val data = session.vault
                    if (data == null) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) { ThemeSwitch { dark = !dark } }
                        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                            Gate(session, { open.launch(arrayOf(ALL_FILES)) }, { create.launch(VaultDocuments.DEFAULT_NAME) })
                        }
                    } else {
                        var confirmLock by remember { mutableStateOf(false) }
                        val requestLock = { confirmLock = true }
                        WorkspaceBar(session, requestLock) { dark = !dark }
                        Workspace(session, data, Modifier.weight(1f), requestLock)
                        if (confirmLock) Sheet(Ui.lockConfirmation, { confirmLock = false }) {
                            if (session.dirty || session.navigation.noteDraft?.changed == true ||
                                session.navigation.entry?.changed == true) Text(Ui.lockDiscardsChanges)
                            Primary(Ui.lock, act = session::lock)
                        }
                    }
                    if (session.notice.isNotEmpty()) Text(session.notice, Modifier.padding(horizontal = gap))
                    if (session.clipboard.seconds > 0) {
                        Surface(shape = MaterialTheme.shapes.small, border = panelBorder(), color = MaterialTheme.colorScheme.primaryContainer) {
                            Row(Modifier.fillMaxWidth().padding(horizontal = inset, vertical = tight), horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
                                Icon(Icons.Outlined.Timer, null)
                                Text(Ui.expires(session.clipboard.seconds), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                                Action(Ui.clear, act = session.clipboard::clear)
                            }
                        }
                    }
                }
                if (session.busy) Dialog({}, properties = DialogProperties(dismissOnBackPress = false,
                    dismissOnClickOutside = false, securePolicy = SecureFlagPolicy.SecureOn)) {
                    Surface(shape = MaterialTheme.shapes.large) { CircularProgressIndicator(Modifier.padding(gutter)) }
                }
            }
        }
    }
}

private const val ALL_FILES = "*/*"

@Composable
private fun ThemeSwitch(toggle: () -> Unit) {
    val touch = LocalTouch.current
    IconButton({ if (touch()) toggle() }) { Icon(Icons.Outlined.Contrast, Ui.theme) }
}

@Composable
private fun Gate(session: VaultSession, browse: () -> Unit, create: () -> Unit) {
    var master by remember { mutableStateOf("") }
    var confirmation by remember { mutableStateOf("") }
    Pane(Modifier.widthIn(max = formWidth).fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(inset)) {
            Surface(shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.primaryContainer) {
                Icon(Icons.Outlined.Lock, null, Modifier.padding(inset))
            }
            Text(Ui.app, style = MaterialTheme.typography.headlineMedium)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
            Action(Ui.open, act = browse)
            Action(Ui.create, act = create)
        }
        Pill(session.document?.name ?: Ui.noFile, accent = session.document != null)
        Field(Ui.master, master, { master = it }, secret = true)
        if (session.creating) Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true)
        Primary(if (session.creating) Ui.createVault else Ui.unlock, session.document != null && master.isNotEmpty()) {
            session.open(master, confirmation)
        }
    }
}

@Composable
private fun WorkspaceBar(session: VaultSession, requestLock: () -> Unit, theme: () -> Unit) {
    var options by remember { mutableStateOf(false) }
    var rotating by remember { mutableStateOf(false) }
    val touch = LocalTouch.current
    val nav = session.navigation
    val unsaved = session.dirty || nav.noteDraft?.changed == true
    Surface(shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
        Row(Modifier.fillMaxWidth().padding(start = inset, end = tight, top = tight, bottom = tight),
            horizontalArrangement = Arrangement.spacedBy(tight), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
                Text(session.document?.name ?: Ui.app, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Pill(when {
                    unsaved -> Ui.unsaved
                    nav.entry?.changed == true -> Ui.draft
                    else -> Ui.saved
                }, accent = unsaved || nav.entry?.changed == true)
            }
            Action(Ui.save, act = session::save)
            Action(Ui.lock) { requestLock() }
            Box {
                IconButton({ if (touch()) options = true }) { Icon(Icons.Outlined.MoreVert, Ui.options) }
                DropdownMenu(options, { if (touch()) options = false }, Modifier.trackTouch(touch)) {
                    DropdownMenuItem({ Text(Ui.rotate) }, {
                        if (touch()) {
                            options = false
                            rotating = true
                        }
                    })
                    DropdownMenuItem({ Text(Ui.theme) }, {
                        if (touch()) {
                            options = false
                            theme()
                        }
                    })
                }
            }
        }
    }
    if (rotating) Rotation(session) { rotating = false }
}

@Composable
private fun Rotation(session: VaultSession, close: () -> Unit) {
    var current by remember { mutableStateOf("") }
    var replacement by remember { mutableStateOf("") }
    var confirmation by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    Sheet(Ui.rotate, close) {
        Field(Ui.currentKey, current, { current = it }, secret = true)
        Field(Ui.newKey, replacement, { replacement = it }, secret = true)
        Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true)
        if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
        Primary(Ui.rotate) {
            val validationError = session.rotate(current, replacement, confirmation)
            if (validationError == null) close() else error = validationError
        }
    }
}
