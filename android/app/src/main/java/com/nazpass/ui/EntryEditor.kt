package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.CustomField
import com.nazpass.engine.DEFAULTS
import com.nazpass.engine.CUSTOM_SYMBOLS_KEY
import com.nazpass.engine.EXCLUDE_CHARS_KEY
import com.nazpass.engine.EXCLUDE_LOOKALIKES_KEY
import com.nazpass.engine.LENGTH_KEY
import com.nazpass.engine.PASSWORD
import com.nazpass.engine.PATTERN
import com.nazpass.engine.POOLS
import com.nazpass.engine.PresetItem
import com.nazpass.engine.START_WITH_LETTER_KEY
import com.nazpass.engine.VaultData
import com.nazpass.engine.minimumKey

@Composable
internal fun Editor(session: VaultSession, data: VaultData, draft: EntryDraft, back: () -> Unit, save: () -> Unit) {
    DestinationEntrance { entrance ->
        Column(Modifier.fillMaxSize().then(entrance), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(gap)) {
            Row(Modifier.widthIn(max = formWidth).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(tight), verticalAlignment = Alignment.CenterVertically) {
                Action(Ui.back, act = back)
                SectionTab(Ui.details, !draft.rules, Modifier.weight(1f)) { draft.rules = false }
                SectionTab(Ui.rules, draft.rules, Modifier.weight(1f)) { draft.rules = true }
            }
            key(draft.rules) {
                Pane(Modifier.weight(1f).widthIn(max = formWidth).fillMaxWidth().editorSectionEntrance()) {
                    if (draft.rules) Generator(session, data, draft) else Details(session, data, draft)
                }
            }
            Surface(Modifier.widthIn(max = formWidth), shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
                Column(Modifier.fillMaxWidth().padding(gap), verticalArrangement = Arrangement.spacedBy(tight)) {
                    if (!draft.rules) draft.numericError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                    Primary(Ui.saveEntry, draft.canSave, save)
                }
            }
        }
    }
}

@Composable
private fun EditorGroup(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small, border = panelBorder(),
        color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.padding(inset), verticalArrangement = Arrangement.spacedBy(gap), content = content)
    }
}

@Composable
private fun Details(session: VaultSession, data: VaultData, draft: EntryDraft) {
    val recipe = draft.recipe
    Heading(if (draft.original == null) Ui.newEntry else Ui.edit)
    Field(Ui.label, recipe.label, { draft.recipe = recipe.copy(label = it) }, revealOnOpen = true)
    Field(Ui.login, recipe.login, { draft.recipe = recipe.copy(login = it) }, revealOnOpen = true)
    if (data.identifiers.isNotEmpty()) Choice(Ui.logins, Ui.logins, data.identifiers, revealOptions = true) {
        draft.recipe = recipe.copy(login = data.identifiers[it])
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.addLogin, recipe.login.isNotBlank() && recipe.login !in data.identifiers) {
            session.edit { it.copy(identifiers = it.identifiers + recipe.login) }
        }
        Action(Ui.removeLogin, recipe.login in data.identifiers) {
            session.edit { it.copy(identifiers = it.identifiers - recipe.login) }
        }
    }
    HorizontalDivider()
    if (draft.keepLegacy) {
        Text(Ui.version + " " + draft.versionText)
        Action(Ui.changeVersion) { draft.keepLegacy = false; draft.version(versionRange.last.toString()) }
    } else {
        Field(Ui.version, draft.versionText, draft::version, number = true)
        draft.versionError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
    Field(Ui.accountNote, draft.note, { draft.note = it }, multiline = true, revealOnOpen = true)
    draft.fields.forEachIndexed { index, field ->
        fun change(value: CustomField) {
            draft.fields = draft.fields.toMutableList().apply { set(index, value) }
        }
        EditorGroup {
            Field(Ui.fieldName, field.key, { change(field.copy(key = it)) }, revealOnOpen = true)
            Field(Ui.fieldValue, field.value, { change(field.copy(value = it)) }, revealOnOpen = true)
            Action(Ui.removeField) { draft.fields = draft.fields.filterIndexed { position, _ -> position != index } }
        }
    }
    Action(Ui.addField) { draft.fields = draft.fields + CustomField("", "") }
}

@Composable
private fun Generator(session: VaultSession, data: VaultData, draft: EntryDraft) {
    val recipe = draft.recipe
    var expanded by remember { mutableStateOf(false) }
    var savingPreset by remember { mutableStateOf(false) }
    var deletingPreset by remember { mutableStateOf(false) }
    val presets = remember(data.presets) { builtins + data.presets }
    val presentation = remember(recipe.mode, recipe.config, presets, draft.presetChoice) {
        describeRecipe(recipe.mode, recipe.config, presets, draft.presetChoice)
    }
    val selected = presentation.preset
    val numericError = draft.numericError
    EditorGroup {
        Field(Ui.key2, session.generatorText(), { session.changeGeneratorKey(it); draft.keyChanged() }, secret = true)
        Pill(Ui.fingerprint(session.keyFingerprint()))
        Toggle(Ui.remember, session.rememberKey, session::rememberGeneratorKey)
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(inset), verticalArrangement = Arrangement.spacedBy(gap)) {
        Choice(Ui.mode, modes.getOrDefault(recipe.mode, "Manual"), modes.values.toList()) { draft.use(modes.keys.elementAt(it)) }
        Choice(Ui.preset, selected?.name ?: Ui.custom, presets.map { it.name }) { index ->
            val preset = presets[index]
            draft.use(preset.mode, preset.config)
            draft.presetChoice = preset.name
        }
    }
    Action(Ui.settings) { expanded = !expanded }
    if (expanded) key(recipe.mode) { GeneratorSettings(draft) }
    val validSettings = presentation.estimate != null && numericError == null
    Text(numericError ?: presentation.editorEntropy,
        color = if (validSettings) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.savePreset, validSettings) { savingPreset = true }
        Action(Ui.deletePreset, selected != null && selected in data.presets) { deletingPreset = true }
    }
    HorizontalDivider()
    Primary(Ui.generate, validSettings && draft.versionValid && session.generatorText().isNotEmpty()) {
        val revision = session.keyRevision
        val derivation = draft.generationDerivation
        session.generate(recipe, derivation) { secret ->
            if (draft.recipe == recipe && session.keyRevision == revision) draft.generated(secret, derivation)
        }
    }
    if (draft.password.isNotEmpty()) {
        val canCopy = { session.navigation.entry === draft && draft.canSave }
        ClipboardWrites(canCopy) {
            Field(Ui.password, draft.password, {}, secret = true, readOnly = true)
        }
        Action(Ui.copy, canCopy()) { if (canCopy()) session.copy(draft.password) }
    }
    if (savingPreset) NameSheet(Ui.savePreset, valid = { name ->
        val folded = name.caseFold()
        folded != Ui.custom.caseFold() && presets.none { it.name.caseFold() == folded }
    }, cancel = { savingPreset = false }) { name ->
        session.edit { it.copy(presets = it.presets + PresetItem(name, recipe.mode, recipe.config)) }
        draft.presetChoice = name
        savingPreset = false
    }
    if (deletingPreset && selected != null) Sheet(Ui.deletePreset, { deletingPreset = false }) {
        Text(selected.name)
        Primary(Ui.delete) {
            session.edit { it.copy(presets = it.presets - selected) }
            draft.presetChoice = null
            deletingPreset = false
        }
    }
}

@Composable
private fun GeneratorSettings(draft: EntryDraft) {
    val mode = draft.recipe.mode
    if (mode != PASSWORD) {
        EditorGroup(Modifier.editorSectionEntrance()) {
            if (mode == PATTERN) Text(Ui.patternHint)
            DEFAULTS[mode].orEmpty().keys.forEach { Setting(draft, it) }
        }
        return
    }
    var showSymbols by remember { mutableStateOf(false) }
    Row(horizontalArrangement = Arrangement.spacedBy(tight)) {
        SectionTab(Ui.lengthAndPools, !showSymbols, Modifier.weight(1f)) { showSymbols = false }
        SectionTab(Ui.symbolsAndExclusions, showSymbols, Modifier.weight(1f)) { showSymbols = true }
    }
    key(showSymbols) {
        EditorGroup(Modifier.editorSectionEntrance()) {
            if (showSymbols) {
                Setting(draft, CUSTOM_SYMBOLS_KEY)
                Setting(draft, EXCLUDE_CHARS_KEY)
                Setting(draft, EXCLUDE_LOOKALIKES_KEY)
            } else {
                Setting(draft, LENGTH_KEY)
                Setting(draft, START_WITH_LETTER_KEY)
                POOLS.keys.forEach { pool ->
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
                        Box(Modifier.weight(1f)) { Setting(draft, pool) }
                        Box(Modifier.weight(1f)) { Setting(draft, minimumKey(pool)) }
                    }
                }
            }
        }
    }
}

@Composable
private fun Setting(draft: EntryDraft, name: String) {
    val label = settingLabels.getValue(name)
    when (val value = draft.recipe.config.getValue(name)) {
        is Boolean -> Toggle(label, value) { draft.changeSetting(name, it) }
        is Number -> Field(label, draft.numberText(name), { draft.editNumber(name, it) },
            number = true, enabled = draft.settingEnabled(name))
        is String -> Field(label, value, { draft.changeSetting(name, it) })
    }
}
