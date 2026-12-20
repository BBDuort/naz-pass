package com.nazpass.autofill

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import com.nazpass.engine.MANUAL
import com.nazpass.ui.*

@Composable
internal fun SaveScreen(session: EphemeralUnlock, review: SaveReview, finish: () -> Unit) {
    AutofillScreen(session, Ui.reviewSave, finish) {
        val body = Modifier.fillMaxWidth().weight(1f, fill = false)
        if (!session.unlocked) {
            BoxWithConstraints(body) {
                val viewportHeight = maxHeight
                Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(gap)) {
                    SaveOrigin(review.origin)
                    Box(Modifier.heightIn(max = viewportHeight)) { UnlockForm(session) }
                }
            }
        } else {
            Pane(body) {
                val ready = !session.busy
                SaveOrigin(review.origin)
                Field(Ui.label, review.label, review::editLabel, enabled = ready)
                Field(Ui.login, review.identifier, review::editIdentifier, enabled = ready)
                Field(Ui.manualPassword, review.password, review::editPassword, secret = true,
                    animateReveal = false, enabled = ready)
                Field(Ui.uri, review.target, review::editTarget, enabled = ready)
                SaveOptions(review, ready)
                (review.validation ?: session.error)?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                if (session.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                SaveButton(review, ready) { session.save(finish) }
            }
        }
    }
}

@Composable
private fun SaveOrigin(origin: String) {
    Text(origin, style = MaterialTheme.typography.titleMedium)
    if (origin.startsWith("http://")) Text(Ui.insecureOrigin, color = MaterialTheme.colorScheme.error)
}

@Composable
private fun SaveOptions(review: SaveReview, enabled: Boolean) {
    if (review.matches.any { it.mode != MANUAL }) Text(Ui.generatedWarning, color = MaterialTheme.colorScheme.error)
    if (review.matches.isEmpty()) return Text(Ui.saveNewManual)
    SaveOption(Ui.saveNewManual, review.selected == null, enabled) { review.select(null) }
    for (account in review.matches) {
        val label = if (account.mode == MANUAL) Ui.updateManual(account.label) else Ui.convertGenerated(account.label)
        SaveOption(label, review.selected === account, enabled) { review.select(account) }
    }
}

@Composable
private fun SaveOption(label: String, selected: Boolean, enabled: Boolean, select: () -> Unit) {
    val touch = LocalTouch.current
    Row(Modifier.fillMaxWidth().selectable(selected, enabled, Role.RadioButton) { if (touch()) select() },
        verticalAlignment = Alignment.CenterVertically) {
        RadioButton(selected, onClick = null, enabled = enabled)
        Text(label)
    }
}

@Composable
private fun SaveButton(review: SaveReview, enabled: Boolean, save: () -> Unit) {
    val account = review.selected
    var confirming by remember(account) { mutableStateOf(false) }
    Primary(Ui.save, enabled && review.validation == null) {
        if (review.needsConfirmation) confirming = true else save()
    }
    if (confirming && account != null) {
        Sheet(Ui.confirmGenerated(account.label), { confirming = false }) {
            Text(Ui.generatedWarning)
            Action(Ui.confirmConversion, danger = true) {
                confirming = false
                review.confirmConversion(account.id)
                save()
            }
        }
    }
}
