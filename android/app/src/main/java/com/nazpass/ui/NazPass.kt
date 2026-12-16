package com.nazpass.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import com.nazpass.engine.DEFAULT_PROTECT_SCREENSHOTS

internal val LocalScreenshotProtection = staticCompositionLocalOf { DEFAULT_PROTECT_SCREENSHOTS }

@Composable
internal fun NazPass(session: VaultSession) {
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { session.select(it, false) }
    val create = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(VaultDocuments.JSON)) {
        session.select(it, true)
    }
    CompositionLocalProvider(LocalScreenshotProtection provides session.protectScreenshots) {
        key(session.generation) {
            VaultTheme(session.vault?.settings, session.gateTheme) {
                PrivateContent(session) {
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
                        SessionBanners(session)
                    }
                    val securePolicy = if (LocalScreenshotProtection.current) SecureFlagPolicy.SecureOn else SecureFlagPolicy.SecureOff
                    if (session.busy) Dialog({}, properties = DialogProperties(dismissOnBackPress = false,
                        dismissOnClickOutside = false, securePolicy = securePolicy)) {
                        Surface(shape = MaterialTheme.shapes.large) { CircularProgressIndicator(Modifier.padding(gutter)) }
                    }
                }
            }
        }
    }
}

private const val ALL_FILES = "*/*"

@Composable
internal fun WorkspaceBar(session: VaultSession, requestLock: () -> Unit, rotate: () -> Unit) {
    var options by remember { mutableStateOf(false) }
    val touch = LocalTouch.current
    Surface(shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
        Row(Modifier.fillMaxWidth().padding(start = inset, end = tight, top = tight, bottom = tight),
            horizontalArrangement = Arrangement.spacedBy(tight), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
                Text(session.document?.name ?: Ui.app, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                SaveStatus(session)
            }
            if (session.vault?.settings?.autoSave == false) Primary(Ui.save, modifier = Modifier, act = session::save)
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
    var errorTick by remember { mutableIntStateOf(0) }
    Sheet(Ui.rotate, close) {
        Field(Ui.currentKey, current, { current = it }, secret = true)
        Field(Ui.newKey, replacement, { replacement = it }, secret = true)
        Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true)
        if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
        Primary(Ui.rotate, session.canRotate, Modifier.fillMaxWidth().shake(errorTick)) {
            val validationError = session.rotate(current, replacement, confirmation)
            if (validationError == null) close() else {
                error = validationError
                errorTick++
            }
        }
    }
}
