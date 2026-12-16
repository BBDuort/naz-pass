package com.nazpass.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy

@Composable
internal fun NazPass(session: VaultSession) {
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { session.select(it, false) }
    val create = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(VaultDocuments.JSON)) {
        session.select(it, true)
    }
    VaultTheme(session.vault?.settings) {
        PrivateContent(session) {
            key(session.generation) {
                Column(Modifier.fillMaxSize().padding(gap), verticalArrangement = Arrangement.spacedBy(gap)) {
                    val data = session.vault
                    if (data == null) {
                        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                            Gate(session, { open.launch(arrayOf(ALL_FILES)) }, { create.launch(VaultDocuments.DEFAULT_NAME) })
                        }
                    } else {
                        var confirmLock by remember { mutableStateOf(false) }
                        val requestLock = { session.requestLock { confirmLock = true } }
                        Workspace(session, data, Modifier.weight(1f), requestLock)
                        if (confirmLock) Sheet(Ui.lockConfirmation, { confirmLock = false }) {
                            Text(Ui.lockDiscardsChanges)
                            Primary(Ui.lock, act = session::lock)
                        }
                    }
                    session.notice?.let {
                        NoticeBanner(it, paused = session.savePaused && data?.settings?.autoSave == true)
                    }
                    if (session.clipboard.seconds > 0 || session.clipboard.showExpired) ClipboardCountdown(session.clipboard)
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
private fun NoticeBanner(notice: SessionNotice, paused: Boolean) {
    val colors = MaterialTheme.colorScheme
    val palette = LocalPalette.current
    val (content, icon) = when (notice.severity) {
        NoticeSeverity.Info -> colors.onSurface to Icons.Outlined.Info
        NoticeSeverity.Warning -> palette[Token.Warning] to Icons.Outlined.WarningAmber
        NoticeSeverity.Error -> palette[Token.Danger] to Icons.Outlined.ErrorOutline
        NoticeSeverity.Success -> palette[Token.Success] to Icons.Outlined.CheckCircle
    }
    Surface(Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite },
        shape = MaterialTheme.shapes.small, color = colors.surface, contentColor = content) {
        Row(Modifier.padding(inset), horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, notice.severity.name)
            Column(verticalArrangement = Arrangement.spacedBy(tight)) {
                Text(notice.message, style = MaterialTheme.typography.bodyMedium)
                if (paused) Text(Ui.pausedHint, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun ClipboardCountdown(clipboard: SecretClipboard) {
    val colors = MaterialTheme.colorScheme
    Surface(shape = MaterialTheme.shapes.small, border = panelBorder(),
        color = colors.primaryContainer, contentColor = colors.onPrimaryContainer) {
        Column(Modifier.fillMaxWidth().padding(horizontal = inset, vertical = gap)) {
            Row(horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.Timer, null)
                Text(Ui.expires(clipboard.seconds), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                if (clipboard.seconds > 0) Action(Ui.clear, act = clipboard::clear)
            }
            LinearProgressIndicator(progress = { clipboard.seconds.toFloat() / clipboard.timeoutSeconds }, modifier = Modifier.fillMaxWidth())
        }
    }
}

@Composable
internal fun WorkspaceBar(session: VaultSession, requestLock: () -> Unit, rotate: () -> Unit) {
    var options by remember { mutableStateOf(false) }
    val touch = LocalTouch.current
    val palette = LocalPalette.current
    val (status, color) = when {
        session.saving -> Ui.saving to palette[Token.Accent]
        session.savePaused -> Ui.unsaved to palette[Token.Danger]
        session.dirty || session.navigation.noteDraft?.changed == true -> Ui.unsaved to palette[Token.Warning]
        session.navigation.entry?.changed == true -> Ui.draft to palette[Token.Warning]
        else -> Ui.saved to palette[Token.Success]
    }
    Surface(shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
        Row(Modifier.fillMaxWidth().padding(start = inset, end = tight, top = tight, bottom = tight),
            horizontalArrangement = Arrangement.spacedBy(tight), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
                Text(session.document?.name ?: Ui.app, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Surface(shape = MaterialTheme.shapes.extraSmall, color = palette[Token.SurfaceAlt], contentColor = color) {
                    Text(status, Modifier.padding(horizontal = gap, vertical = tight), style = MaterialTheme.typography.labelMedium)
                }
            }
            if (session.vault?.settings?.autoSave == false) Action(Ui.save, act = session::save)
            Action(Ui.lock) { requestLock() }
            Box {
                IconButton({ if (touch()) options = true }) { Icon(Icons.Outlined.MoreVert, Ui.options) }
                DropdownMenu(options, { if (touch()) options = false }, Modifier.trackTouch(touch)) {
                    DropdownMenuItem({ Text(Ui.saveVault) }, {
                        if (touch()) {
                            options = false
                            session.save()
                        }
                    })
                    DropdownMenuItem({ Text(Ui.rotate) }, {
                        if (touch()) {
                            options = false
                            rotate()
                        }
                    }, enabled = session.canRotate)
                }
            }
        }
    }
}

@Composable
internal fun Rotation(session: VaultSession, close: () -> Unit) {
    var current by remember { mutableStateOf("") }
    var replacement by remember { mutableStateOf("") }
    var confirmation by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    Sheet(Ui.rotate, close) {
        Field(Ui.currentKey, current, { current = it }, secret = true)
        Field(Ui.newKey, replacement, { replacement = it }, secret = true)
        Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true)
        if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
        Primary(Ui.rotate, session.canRotate) {
            val validationError = session.rotate(current, replacement, confirmation)
            if (validationError == null) close() else error = validationError
        }
    }
}
