package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.AccountNode
import com.nazpass.engine.MANUAL
import com.nazpass.engine.VaultData

@Composable
internal fun AccountDetail(item: AccountNode, data: VaultData, copy: (String) -> Unit) {
    var expanded by remember(item.id) { mutableStateOf(false) }
    if (item.identifier.isNotEmpty()) DetailValue(Ui.login, item.identifier, copy)
    Field(Ui.storedPassword, item.password, {}, secret = true, readOnly = true)
    Action(Ui.copy) { copy(item.password) }
    item.customFields.forEach { DetailValue(it.key, it.value, copy, revealLabel = true) }
    if (item.note.isNotEmpty()) DetailValue(Ui.accountNote, item.note, copy)
    Disclosure(Ui.recipeDetails, expanded, { expanded = !expanded }) {
        val presentation = remember(item.mode, item.config, data.presets) {
            describeRecipe(item.mode, settingsFor(item.mode, item.config), builtins + data.presets)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(gap), verticalArrangement = Arrangement.spacedBy(gap)) {
            Pill(Ui.versionBadge(item.version))
            Pill(modes.getValue(item.mode))
            if (item.mode != MANUAL) {
                Pill(presentation.preset?.name ?: Ui.custom, accent = false)
                Pill(presentation.length, accent = false)
                Pill(presentation.pools, accent = false)
                Pill(Ui.sourceDetail(item.sourceLabel(data.key2Profiles)), accent = false)
            }
            Pill(presentation.detailEntropy, accent = false)
        }
        if (item.mode != MANUAL && presentation.summary.isNotEmpty()) {
            Text(presentation.summary, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun DetailValue(label: String, value: String, copy: (String) -> Unit, revealLabel: Boolean = false) {
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
            val labelStyle = MaterialTheme.typography.labelMedium.copy(color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (revealLabel) RevealText(label, labelStyle) else Text(label, style = labelStyle)
            RevealText(value, MaterialTheme.typography.bodyLarge)
        }
        Action(Ui.copy) { copy(value) }
    }
}
