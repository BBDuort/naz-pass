package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.*

@Composable
internal fun Editor(session: VaultSession, data: VaultData, draft: EntryDraft, back: () -> Unit, save: () -> Unit) {
    val recipe = draft.recipe
    val presets = remember(data.presets) { builtins + data.presets }
    val presentation = remember(recipe.mode, recipe.config, presets, draft.presetChoice) {
        describeRecipe(recipe.mode, recipe.config, presets, draft.presetChoice)
    }
    val estimate = presentation.estimate?.takeIf { draft.numericError == null }
    val validSettings = estimate != null
    val keyText = if (draft.manual) "" else draft.keys.resolved
    val fingerprint = remember(draft.manual, keyText) { if (draft.manual) null else keyFingerprint(keyText) }
    val canGenerate = !draft.generating && validSettings && draft.versionValid &&
        fingerprint != null && keyText.isNotEmpty()
    val needsGeneration = draft.needsGeneration
    val width = Modifier.widthIn(max = formWidth).fillMaxWidth()
    DisposableEffect(draft) { onDispose { draft.cancelGeneration() } }
    Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(gap)) {
        Row(width, horizontalArrangement = Arrangement.spacedBy(inset), verticalAlignment = Alignment.CenterVertically) {
            Action(Ui.back, act = back)
            Heading(if (draft.original == null) Ui.newEntry else Ui.edit)
        }
        Pane(Modifier.weight(1f).then(width)) {
            Identity(session, data, draft)
            Choice(Ui.mode, modes.getValue(recipe.mode), modes.values.toList()) { draft.use(modes.keys.elementAt(it)) }
            if (!draft.manual) {
                Key2Selector(draft.keys, fingerprint)
                Choice(Ui.preset, presentation.preset?.name ?: Ui.custom, presets.map { it.name }) { index ->
                    val preset = presets[index]
                    draft.use(preset.mode, preset.config)
                    draft.presetChoice = preset.name
                }
                Text(draft.versionError ?: draft.numericError ?: presentation.editorEntropy,
                    color = if (validSettings && draft.versionValid) MaterialTheme.colorScheme.onSurfaceVariant
                        else MaterialTheme.colorScheme.error)
                EntropyGauge(estimate?.takeIf { draft.versionValid }?.bits ?: 0.0)
            }
            PasswordBlock(session, draft)
            if (!draft.manual) {
                Disclosure(Ui.advancedRules, draft.advanced, { draft.advanced = !draft.advanced }) {
                    AdvancedRules(session, data, draft, presets, presentation.preset, validSettings)
                }
            }
            Disclosure(Ui.extraDetails, draft.extra, { draft.extra = !draft.extra }) { ExtraDetails(draft) }
        }
        Surface(width, shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
            Row(Modifier.fillMaxWidth().padding(gap).shake(session.errorTick),
                horizontalArrangement = Arrangement.spacedBy(gap), verticalAlignment = Alignment.CenterVertically) {
                if (!draft.manual) Action(if (draft.generating) Ui.generating else Ui.generate, canGenerate) {
                    session.generate(draft, draft.keys.resolved.toCharArray())
                }
                if (needsGeneration) Primary(Ui.generateAndSave, canGenerate && draft.validUris, Modifier.weight(1f)) {
                    session.generate(draft, draft.keys.resolved.toCharArray(), save)
                } else Primary(Ui.saveEntry, !draft.generating && draft.canSave, Modifier.weight(1f), save)
            }
        }
    }
}

@Composable
private fun PasswordBlock(session: VaultSession, draft: EntryDraft) {
    val allowed = { session.navigation.entry === draft && session.navigation.tab == WorkspaceTab.Accounts && draft.canCopy }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        key(draft.recipe.mode, if (draft.manual) null else draft.password) {
            ClipboardWrites(allowed) {
                Field(if (draft.manual) Ui.manualPassword else Ui.password, draft.password, draft::editManual,
                    secret = true, readOnly = !draft.manual, fieldModifier = Modifier.weight(1f))
            }
            CopyButton(draft.password, allowed()) { allowed() && session.copy(draft.password) }
        }
    }
}

@Composable
private fun Key2Selector(keys: Key2Source, fingerprint: String?) {
    val options = keys.options
    Choice(Ui.key2Source, keys.title(keys.selected), options.map(keys::title)) { keys.select(options[it]) }
    if (keys.selected !is KeySource.Profile) key(keys.selected) {
        Field(Ui.key2, keys.resolved, keys::input, secret = true)
    }
    Pill(Ui.fingerprint(fingerprint ?: Ui.invalidKey))
}

@Composable
private fun EditorGroup(content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small, border = panelBorder(),
        color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.padding(inset), verticalArrangement = Arrangement.spacedBy(gap), content = content)
    }
}

@Composable
private fun Identity(session: VaultSession, data: VaultData, draft: EntryDraft) {
    val recipe = draft.recipe
    Field(Ui.label, recipe.label, { draft.recipe = draft.recipe.copy(label = it) }, revealOnOpen = true)
    Field(Ui.login, recipe.login, { draft.recipe = draft.recipe.copy(login = it) }, revealOnOpen = true)
    if (data.identifiers.isNotEmpty()) Choice(Ui.logins, Ui.logins, data.identifiers, revealOptions = true) {
        draft.recipe = draft.recipe.copy(login = data.identifiers[it])
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.addLogin, recipe.login.isNotBlank() && recipe.login !in data.identifiers) {
            session.edit { it.copy(identifiers = it.identifiers + recipe.login) }
        }
        Action(Ui.removeLogin, recipe.login in data.identifiers) {
            session.edit { it.copy(identifiers = it.identifiers - recipe.login) }
        }
    }
}

@Composable
private fun ExtraDetails(draft: EntryDraft) {
    Text(Ui.uriExample, style = MaterialTheme.typography.bodySmall)
    draft.uris.forEachIndexed { index, uri ->
        EditorGroup {
            Field(Ui.uri, uri, { value ->
                draft.uris = draft.uris.toMutableList().apply { set(index, value) }
            }, revealOnOpen = true)
            Action(Ui.removeUri) { draft.uris = draft.uris.filterIndexed { position, _ -> position != index } }
        }
    }
    if (!draft.validUris) Text(Ui.uriRequired, color = MaterialTheme.colorScheme.error)
    Action(Ui.addUri) { draft.uris = draft.uris + "" }
    Field(Ui.accountNote, draft.note, { draft.note = it }, multiline = true, revealOnOpen = true)
    Text(Ui.customFields, style = MaterialTheme.typography.titleSmall)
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
