package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.*

@Composable
internal fun AdvancedRules(
    session: VaultSession,
    data: VaultData,
    draft: EntryDraft,
    presets: List<PresetItem>,
    selected: PresetItem?,
    validSettings: Boolean,
) {
    var savingPreset by remember { mutableStateOf(false) }
    var deletingPreset by remember { mutableStateOf(false) }
    val recipe = draft.recipe
    if (draft.keepLegacy) {
        Text(Ui.version + " " + draft.versionText)
        Action(Ui.changeVersion, act = draft::changeLegacyVersion)
    } else {
        Field(Ui.version, draft.versionText, draft::version, number = true)
    }
    key(recipe.mode) {
        if (recipe.mode == PASSWORD) {
            Setting(draft, LENGTH_KEY)
            Setting(draft, START_WITH_LETTER_KEY)
            POOLS.keys.forEach { pool ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
                    Box(Modifier.weight(1f)) { Setting(draft, pool) }
                    Box(Modifier.weight(1f)) { Setting(draft, minimumKey(pool)) }
                }
            }
            Setting(draft, CUSTOM_SYMBOLS_KEY)
            Setting(draft, EXCLUDE_CHARS_KEY)
            Setting(draft, EXCLUDE_LOOKALIKES_KEY)
        } else {
            if (recipe.mode == PATTERN) Text(Ui.patternHint)
            DEFAULTS.getValue(recipe.mode).keys.forEach { Setting(draft, it) }
        }
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
        Action(Ui.savePreset, validSettings) { savingPreset = true }
        Action(Ui.deletePreset, selected != null && selected in data.presets) { deletingPreset = true }
    }
    if (savingPreset) NameSheet(Ui.savePreset, valid = { name ->
        val folded = name.caseFold()
        folded != Ui.custom.caseFold() && presets.none { it.name.caseFold() == folded }
    }, cancel = { savingPreset = false }) { name ->
        if (session.edit { it.copy(presets = it.presets + PresetItem(name, recipe.mode, recipe.config)) }) {
            draft.presetChoice = name
            savingPreset = false
        }
    }
    if (deletingPreset && selected != null) Sheet(Ui.deletePreset, { deletingPreset = false }) {
        Text(selected.name)
        Primary(Ui.delete) {
            if (session.edit { it.copy(presets = it.presets - selected) }) {
                draft.presetChoice = null
                deletingPreset = false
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
