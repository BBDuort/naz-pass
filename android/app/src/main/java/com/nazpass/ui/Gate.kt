package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.input.ImeAction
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
    val confirmFocus = remember { FocusRequester() }
    val ready = session.document != null && master.isNotEmpty() && !session.busy
    val touch = LocalTouch.current
    var blocked by remember { mutableIntStateOf(0) }
    fun submit() {
        if (!touch()) return
        if (ready) session.open(master, confirmation) else blocked++
    }
    Pane(Modifier.shake(session.errorTick + blocked).widthIn(max = formWidth).fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(inset)) {
            Surface(shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.primaryContainer) {
                Icon(Icons.Outlined.Lock, null, Modifier.padding(inset))
            }
            Text(Ui.app, Modifier.weight(1f), style = MaterialTheme.typography.headlineMedium)
            GateToggle(session.gateTheme == Preset.CleanLight.id, session::toggleGateTheme)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
            Action(Ui.open, act = browse)
            Action(Ui.create, act = create)
            if (session.hasRecentDocument) Action(Ui.forgetRecent, act = session::forgetRecent)
        }
        Pill(session.document?.name ?: Ui.noFile, accent = session.document != null)
        Field(Ui.master, master, { master = it }, secret = true, animateReveal = false,
            imeAction = if (session.creating) ImeAction.Next else ImeAction.Done,
            keyboardActions = KeyboardActions(onNext = { confirmFocus.requestFocus() }, onDone = { submit() }))
        if (session.creating) {
            Field(Ui.confirmKey, confirmation, { confirmation = it }, secret = true, animateReveal = false,
                fieldModifier = Modifier.focusRequester(confirmFocus), imeAction = ImeAction.Done,
                keyboardActions = KeyboardActions(onDone = { submit() }))
        }
        Primary(if (session.creating) Ui.createVault else Ui.unlock, ready, act = ::submit)
        if (!session.creating && session.document?.hasPersistentAccess == true) {
            val quick = session.quickUnlock
            LaunchedEffect(session.document) { quick.refresh(session.document) }
            if (quick.enabled && quick.available) {
                Action(Ui.biometricUnlock, !session.busy, act = session::unlockWithBiometrics)
            }
            quick.gateStatus?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        }
    }
}
