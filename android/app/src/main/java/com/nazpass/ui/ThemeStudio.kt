package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import com.nazpass.engine.*
import kotlinx.coroutines.delay

private const val COLOR_EDITOR_ROWS = 13
private enum class ThemeAction { Save, Rename, Delete }

@Composable
internal fun ThemeStudio(session: VaultSession, settings: VaultSettings) {
    val touch = LocalTouch.current
    val draft = session.navigation.themeDraft
    val active = settings.activeTheme()
    val canonical = remember(settings) { colorJson(settings.editorColors()) }
    val json = draft.text ?: canonical
    val input = draft.input ?: remember(canonical) { parseColors(canonical) }
    val valid = input.colors != null
    val edited = remember(settings, draft.input) { draft.input?.colors?.let(settings::withColors) ?: settings }
    var picker by remember { mutableStateOf<Token?>(null) }
    var action by remember { mutableStateOf<ThemeAction?>(null) }
    var saved by remember { mutableIntStateOf(0) }

    fun commit(next: VaultSettings): Boolean {
        val changed = session.edit { it.copy(settings = next) }
        if (changed) draft.clear()
        return changed
    }

    fun select(id: String, themes: List<CustomTheme> = settings.customThemes) =
        commit(settings.copy(theme = id, customThemes = themes, customColors = emptyMap()))

    fun replace(theme: CustomTheme, colors: Map<String, String>) =
        commit(edited.copy(customThemes = settings.customThemes.map { if (it.id == theme.id) theme else it },
            customColors = colors))

    val pending = draft.input
    LaunchedEffect(draft.text) {
        if (pending?.colors != null) {
            delay(COLOR_DEBOUNCE_MS)
            if (pending === draft.input) draft.apply(session)
        }
    }
    ThemeSelector(settings) { select(it) }
    SwatchStrip(valid, picker) { picker = it }
    OutlinedTextField(json, { if (touch()) draft.edit(it) },
        modifier = Modifier.fillMaxWidth().semantics { contentDescription = Ui.colorJson },
        textStyle = MaterialTheme.typography.bodyMedium.copy(fontFamily = FontFamily.Monospace),
        label = { Text(Ui.colorJson) }, minLines = COLOR_EDITOR_ROWS, maxLines = COLOR_EDITOR_ROWS,
        isError = !valid, keyboardOptions = KeyboardOptions(autoCorrectEnabled = false))
    Text(input.feedback, style = MaterialTheme.typography.bodySmall,
        color = if (valid) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        FeedbackButton(Ui.saveTheme, Ui.saved, valid, primary = true, confirmation = saved) {
            action = ThemeAction.Save
            false
        }
        FeedbackButton(Ui.updateTheme, Ui.saved, valid && active != null && edited.customColors.isNotEmpty()) {
            active != null && replace(active.copy(colors = active.colors + edited.editorColors()), emptyMap())
        }
        if (active != null) {
            Action(Ui.rename, valid) { action = ThemeAction.Rename }
            Action(Ui.delete, danger = true) { action = ThemeAction.Delete }
        }
        val copyText = remember(edited) { colorJson(edited.editorColors()) }
        var lastCopyText by remember { mutableStateOf(copyText) }
        LaunchedEffect(copyText) {
            if (copyText != lastCopyText) {
                lastCopyText = copyText
                session.clipboard.clearSource(THEME_JSON_SOURCE)
            }
        }
        val copyLatched = valid && session.clipboard.activeSource == THEME_JSON_SOURCE
        CopyButton(copyText, valid, Ui.copyJson, latched = copyLatched) { session.copy(copyText, THEME_JSON_SOURCE) }
        val clean = remember(settings) { colorJson(settings.baseColors()) }
        Action(Ui.resetColors, settings.customColors.isNotEmpty() || json != clean) { select(settings.theme) }
    }
    picker?.let { token ->
        ColorPickerSheet(token, edited.resolvedColors().getValue(token.field), { picker = null }) { value ->
            commit(edited.withColors(edited.customColors + (token.field to value)))
            picker = null
        }
    }
    val close = { action = null }
    when (action) {
        ThemeAction.Save -> NameSheet(Ui.saveTheme, nextCustomThemeName(settings.customThemes), cancel = close) { name ->
            val theme = CustomTheme(newId(), name, edited.editorColors())
            if (select(theme.id, settings.customThemes + theme)) saved++
            close()
        }
        ThemeAction.Rename -> if (active != null) NameSheet(Ui.rename, active.name, cancel = close) { name ->
            replace(active.copy(name = name), edited.customColors)
            close()
        }
        ThemeAction.Delete -> if (active != null) Sheet(Ui.deleteTheme, close) {
            Text(active.name)
            Action(Ui.delete, danger = true) {
                select(THEME_CARBON, settings.customThemes - active)
                close()
            }
        }
        null -> Unit
    }
}
