package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import com.nazpass.engine.CLIPBOARD_CLEAR_SECONDS_RANGE
import com.nazpass.engine.IDLE_LOCK_MINUTES_RANGE
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultJson
import com.nazpass.engine.VaultSettings

private const val COLOR_EDITOR_ROWS = 3

@Composable
internal fun Settings(session: VaultSession, data: VaultData, rotate: () -> Unit) {
    val settings = data.settings
    fun update(change: VaultSettings.() -> VaultSettings) {
        session.edit { it.copy(settings = it.settings.change()) }
    }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        Pane(Modifier.widthIn(max = formWidth).fillMaxWidth()) {
            Heading(Ui.appearance)
            Choice(Ui.theme, Preset.display(settings.theme).title, Preset.entries.map { it.title }) { index ->
                update { copy(theme = Preset.entries[index].id) }
            }
            ColorEditor(settings.customColors) { update { copy(customColors = it) } }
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
            Action(Ui.rotate, session.canRotate, act = rotate)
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
private fun ColorEditor(current: Map<String, String>, apply: (Map<String, String>) -> Unit) {
    val initial = remember(current) { VaultJson.encode(current).decodeToString() }
    var json by remember(current) { mutableStateOf(initial) }
    val input = remember(json) { parseColors(json) }
    val touch = LocalTouch.current
    OutlinedTextField(json, { if (touch()) json = it },
        modifier = Modifier.fillMaxWidth().semantics { contentDescription = Ui.colorJson },
        textStyle = MaterialTheme.typography.bodyMedium.copy(fontFamily = FontFamily.Monospace),
        label = { Text(Ui.colorJson) }, minLines = COLOR_EDITOR_ROWS, isError = input.colors == null,
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false))
    Hint(input.feedback, error = input.colors == null)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.applyColors, input.colors != null && input.colors != current) { input.colors?.let(apply) }
        Action(Ui.resetColors, current.isNotEmpty() || json != initial) {
            json = initial
            apply(emptyMap())
        }
    }
    Hint(Ui.colorHint)
}

@Composable
private fun Hint(message: String, error: Boolean = false) {
    val colors = MaterialTheme.colorScheme
    Text(message, style = MaterialTheme.typography.bodySmall, color = if (error) colors.error else colors.onSurfaceVariant)
}
