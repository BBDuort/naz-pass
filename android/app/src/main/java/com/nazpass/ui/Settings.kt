package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.CLIPBOARD_CLEAR_SECONDS_RANGE
import com.nazpass.engine.IDLE_LOCK_MINUTES_RANGE
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultSettings

@Composable
internal fun Settings(session: VaultSession, data: VaultData, rotate: () -> Unit) {
    val settings = data.settings
    fun update(change: VaultSettings.() -> VaultSettings) {
        session.edit { it.copy(settings = it.settings.change()) }
    }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Pane(Modifier.widthIn(max = formWidth).fillMaxWidth()) {
            Heading(Ui.appearance)
            ThemeStudio(session, settings)
            Toggle(Ui.revealAnimation, settings.revealAnimation) { update { copy(revealAnimation = it) } }
            HorizontalDivider()
            Heading(Ui.savingSection)
            Toggle(Ui.autoSave, settings.autoSave) { update { copy(autoSave = it) } }
            Hint(if (settings.autoSave) Ui.automaticHint else Ui.manualHint)
            HorizontalDivider()
            Heading(Ui.timers)
            TimerField(Ui.idle, settings.idleLockMinutes, IDLE_LOCK_MINUTES_RANGE) {
                update { copy(idleLockMinutes = it) }
            }
            TimerField(Ui.clipboard, settings.clipboardClearSeconds, CLIPBOARD_CLEAR_SECONDS_RANGE) {
                update { copy(clipboardClearSeconds = it) }
            }
            HorizontalDivider()
            Key2Profiles(session, data)
            HorizontalDivider()
            Heading(Ui.security)
            Toggle(Ui.protectScreenshots, settings.protectScreenshots) { update { copy(protectScreenshots = it) } }
            Toggle(Ui.confirmPasswordCopy, settings.confirmPasswordCopy) { update { copy(confirmPasswordCopy = it) } }
            if (session.document?.hasPersistentAccess == true) {
                val quick = session.quickUnlock
                Hint(Ui.quickUnlockHint)
                if (quick.enabled || quick.cleanupFailed) {
                    Action(Ui.disableQuickUnlock) { quick.disable() }
                } else {
                    Action(Ui.enableQuickUnlock, quick.available && !session.busy, act = session::enrollBiometrics)
                }
                quick.status?.let { Hint(it) }
            }
            Action(Ui.rotate, session.canRotate, act = rotate)
            Hint(Ui.settingsStoredInVault)
        }
    }
}

@Composable
private fun TimerField(label: String, value: Int, range: IntRange, update: (Int) -> Unit) {
    var input by remember(value) { mutableStateOf(value.toString()) }
    Field(label, input, { text ->
        input = text
        text.toIntOrNull()?.takeIf { it in range }?.let(update)
    }, number = true)
    if (input.toIntOrNull() !in range) Hint(Ui.timerRange(range), error = true)
}

@Composable
private fun Hint(message: String, error: Boolean = false) {
    val colors = MaterialTheme.colorScheme
    Text(message, style = MaterialTheme.typography.bodySmall, color = if (error) colors.error else colors.onSurfaceVariant)
}
