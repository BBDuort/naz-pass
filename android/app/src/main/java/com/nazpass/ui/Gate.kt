package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier

@Composable
internal fun Gate(session: VaultSession, browse: () -> Unit, create: () -> Unit) {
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
            if (session.hasRecentDocument) Action(Ui.forgetRecent, act = session::forgetRecent)
        }
        Pill(session.document?.name ?: Ui.noFile, accent = session.document != null)
        Field(Ui.master, master, { master = it }, secret = true)
        if (session.creating) Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true)
        Primary(if (session.creating) Ui.createVault else Ui.unlock, session.document != null && master.isNotEmpty()) {
            session.open(master, confirmation)
        }
    }
}
