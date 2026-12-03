package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.CustomField
import com.nazpass.engine.DEFAULTS
import com.nazpass.engine.PATTERN
import com.nazpass.engine.PresetItem
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import com.nazpass.engine.estimateEntropy

@Composable
internal fun Editor(session: VaultSession, data: VaultData, draft: EntryDraft, back: () -> Unit, save: () -> Unit) {
    val numericInputs = remember(draft, draft.settingsRevision) { mutableStateMapOf<String, String>() }
    DestinationEntrance { entrance ->
        Column(Modifier.fillMaxSize().then(entrance), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(gap)) {
            Row(Modifier.widthIn(max = formWidth).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(tight), verticalAlignment = Alignment.CenterVertically) {
                Action(Ui.back, act = back)
                SectionTab(Ui.details, !draft.rules, Modifier.weight(1f)) { draft.rules = false }
                SectionTab(Ui.rules, draft.rules, Modifier.weight(1f)) { draft.rules = true }
            }
            key(draft.rules) {
                Pane(Modifier.weight(1f).widthIn(max = formWidth).fillMaxWidth()) {
                    if (draft.rules) Generator(session, data, draft, numericInputs) else Details(session, data, draft)
                }
            }
            Surface(Modifier.widthIn(max = formWidth), shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
                Box(Modifier.fillMaxWidth().padding(gap)) {
                    Primary(Ui.saveEntry, draft.canSave && numericInputs.values.all { it.toIntOrNull() != null }, save)
                }
            }
        }
    }
}

@Composable
private fun EditorGroup(content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small, border = panelBorder(),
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
        Action(Ui.addLogin, recipe.login.isNotEmpty() && recipe.login !in data.identifiers) {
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
    } else Field(Ui.version, draft.versionText, draft::version, number = true)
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
private fun Generator(session: VaultSession, data: VaultData, draft: EntryDraft, numericInputs: MutableMap<String, String>) {
    val recipe = draft.recipe
    var expanded by remember { mutableStateOf(false) }
    var savingPreset by remember { mutableStateOf(false) }
    var deletingPreset by remember { mutableStateOf(false) }
    val presets = builtins + data.presets
    val selected = presets.firstOrNull { it.name == draft.presetChoice && it.matches(recipe) }
        ?: presets.firstOrNull { it.matches(recipe) }
    val invalidNumber = numericInputs.entries.firstOrNull { it.value.toIntOrNull() == null }?.key
    val estimate = remember(recipe.mode, recipe.config) {
        try {
            estimateEntropy(recipe.mode, recipe.config).let { true to Ui.entropy(it.bits, it.summary) }
        } catch (error: VaultError) {
            false to error.message.orEmpty()
        }
    }
    EditorGroup {
        Field(Ui.key2, session.generatorText(), { session.changeGeneratorKey(it); draft.keyChanged() }, secret = true)
        Pill(Ui.fingerprint(session.keyFingerprint()))
        Toggle(Ui.remember, session.rememberKey, session::rememberGeneratorKey)
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(inset), verticalArrangement = Arrangement.spacedBy(gap)) {
        Choice(Ui.mode, modes.getValue(recipe.mode), modes.values.toList()) { draft.use(modes.keys.elementAt(it)) }
        Choice(Ui.preset, selected?.name ?: Ui.custom, presets.map { it.name }) { index ->
            val preset = presets[index]
            draft.use(preset.mode, preset.config)
            draft.presetChoice = preset.name
        }
    }
    Action(Ui.settings) { expanded = !expanded }
    if (expanded) {
        if (recipe.mode == PATTERN) Text(Ui.patternHint)
        DEFAULTS.getValue(recipe.mode).forEach { (name, default) ->
            key(draft, draft.settingsRevision, name) {
                val value = recipe.config.getValue(name)
                val label = settingLabels.getValue(name)
                fun set(updated: Any) {
                    val current = draft.recipe
                    draft.recipe = current.copy(config = current.config + (name to updated))
                }
                when (default) {
                    is Boolean -> Toggle(label, value as Boolean, ::set)
                    is Number -> NumericSetting(label, numericInputs[name] ?: value.toString()) { input ->
                        numericInputs[name] = input
                        input.toIntOrNull()?.let(::set)
                    }
                    else -> Field(label, value.toString(), ::set)
                }
            }
        }
    }
    val validSettings = estimate.first && invalidNumber == null
    if (invalidNumber == null || !expanded) {
        val feedback = invalidNumber?.let { Ui.invalidNumericInput(settingLabels.getValue(it)) } ?: estimate.second
        Text(feedback, color = if (validSettings) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
    }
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
        Field(Ui.password, draft.password, {}, secret = true, readOnly = true)
        Action(Ui.copy, draft.canSave) { session.copy(draft.password) }
    }
    if (savingPreset) NameSheet(Ui.savePreset, valid = { name ->
        !name.equals(Ui.custom, true) && presets.none { it.name.equals(name, true) }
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
private fun NumericSetting(label: String, input: String, change: (String) -> Unit) {
    Field(label, input, change, number = true)
    if (input.toIntOrNull() == null) Text(Ui.invalidNumericInput(label), color = MaterialTheme.colorScheme.error)
}
