package com.nazpass.autofill

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.LocalSaveableStateRegistry
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import com.nazpass.ui.*

@Composable
internal fun AutofillPicker(
    form: FillForm,
    session: EphemeralUnlock,
    browse: () -> Unit,
    cancel: () -> Unit,
    choose: (Int, FillMode) -> Unit,
) {
    AutofillScreen(session, Ui.accounts, cancel) {
        Destination(form)
        if (session.unlocked) Choices(form, session, choose) else UnlockForm(session, browse)
    }
}

@Composable
internal fun AutofillScreen(
    session: EphemeralUnlock,
    title: String,
    cancel: () -> Unit,
    content: @Composable ColumnScope.() -> Unit,
) {
    if (session.closed) return
    VaultTheme(settings = session.settings, gateTheme = session.gateTheme) {
        CompositionLocalProvider(
            LocalSaveableStateRegistry provides null,
            LocalTouch provides session::touch,
            LocalScreenshotProtection provides true,
        ) {
            ClipboardWrites(allowed = { false }) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
                    Column(Modifier.widthIn(max = formWidth).fillMaxSize()
                        .trackTouch(session::touch).padding(inset), verticalArrangement = Arrangement.spacedBy(gap)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(if (session.unlocked) title else Ui.unlockNazPass, Modifier.weight(1f),
                                style = MaterialTheme.typography.titleLarge)
                            Action(Ui.cancel, act = cancel)
                        }
                        content()
                    }
                }
            }
        }
    }
}

@Composable
private fun Destination(form: FillForm) {
    Text(form.target ?: form.requester, style = MaterialTheme.typography.titleMedium)
    if (form.target == null) Text(Ui.unverifiedOrigin, color = MaterialTheme.colorScheme.error)
    if (form.target?.startsWith("http://") == true) Text(Ui.insecureOrigin, color = MaterialTheme.colorScheme.error)
    Text(when {
        form.manual -> Ui.fillManual
        form.fields.size > 1 -> Ui.fillBoth
        Credential.Password in form.fields.values -> Ui.fillPassword
        else -> Ui.fillLogin
    }, style = MaterialTheme.typography.bodySmall)
}

@Composable
internal fun UnlockForm(session: EphemeralUnlock, browse: (() -> Unit)? = null) {
    val quick = session.quick
    val ready = !session.busy && !quick.prompting
    Pane(Modifier.fillMaxWidth()) {
        if (browse != null) Action(Ui.open, ready, act = browse)
        val document = session.document ?: return@Pane Text(session.error ?: Ui.noFile)
        Pill(document.name)
        Field(Ui.master, session.master, session::typeKey, secret = true, animateReveal = false, enabled = ready,
            imeAction = ImeAction.Done, keyboardActions = KeyboardActions(onDone = { session.unlock() }))
        Primary(Ui.unlock, ready && session.master.isNotEmpty(), act = session::unlock)
        if (document.hasPersistentAccess && quick.enabled && quick.available) {
            Action(Ui.biometricUnlock, ready, act = session::authenticate)
        }
        quick.gateStatus?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        session.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        if (session.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    }
}

private fun FillMode.label() = when (this) {
    FillMode.Both -> Ui.fillModeBoth
    FillMode.Identifier -> Ui.fillModeLogin
    FillMode.Password -> Ui.fillModePassword
}

@Composable
private fun Choices(form: FillForm, session: EphemeralUnlock, choose: (Int, FillMode) -> Unit) {
    var mode by remember(form) { mutableStateOf(form.defaultMode()) }
    val touch = LocalTouch.current
    val modes = form.availableModes()
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(gap),
    ) {
        for (option in modes) {
            FilterChip(
                selected = mode == option,
                onClick = {
                    if (touch()) {
                        mode = option
                        session.clearError()
                    }
                },
                label = { Text(option.label()) },
            )
        }
    }
    session.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    Field(Ui.search, session.query, session::search)
    val (matches, others) = session.rows().partition { it.matched }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(gap)) {
        if (matches.isNotEmpty()) item { Heading(Ui.autofillMatches) }
        items(matches, key = { it.index }) { AccountChoice(it) { index -> choose(index, mode) } }
        if (others.isNotEmpty() && matches.isNotEmpty()) item { Heading(Ui.otherAccounts) }
        items(others, key = { it.index }) { AccountChoice(it) { index -> choose(index, mode) } }
        if (others.isEmpty() && matches.isEmpty()) item { Text(Ui.noResults) }
    }
}

@Composable
private fun AccountChoice(row: AccountRow, choose: (Int) -> Unit) {
    ListItem(
        headlineContent = { Text(row.label) },
        supportingContent = { Text(row.identifier) },
        modifier = Modifier.clickable { choose(row.index) },
    )
}
