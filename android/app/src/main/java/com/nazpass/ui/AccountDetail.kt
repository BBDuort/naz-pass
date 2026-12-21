package com.nazpass.ui

import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.nazpass.engine.AccountNode
import com.nazpass.engine.MANUAL
import com.nazpass.engine.VaultData

@Composable
internal fun AccountDetail(
    item: AccountNode,
    data: VaultData,
    modifier: Modifier,
    clipboard: SecretClipboard,
    header: @Composable () -> Unit,
    copy: (String, String) -> Boolean,
    copyPassword: (AccountNode) -> Boolean,
    edit: () -> Unit,
    delete: () -> Unit,
) {
    val scroll = rememberScrollState()
    Surface(modifier, shape = MaterialTheme.shapes.medium, border = panelBorder(), shadowElevation = paneElevation) {
        Column {
            Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(scroll).padding(gutter),
                verticalArrangement = Arrangement.spacedBy(inset)) {
                header()
                AccountValues(item, clipboard, copy, copyPassword)
                RecipeDetails(item, data) { scroll.animateScrollTo(scroll.maxValue, motion(SECTION_MS)) }
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            Row(Modifier.fillMaxWidth().padding(horizontal = gutter, vertical = gap),
                horizontalArrangement = Arrangement.SpaceBetween) {
                Primary(Ui.edit, modifier = Modifier, act = edit)
                Action(Ui.delete, danger = true, act = delete)
            }
        }
    }
}

@Composable
private fun AccountValues(
    item: AccountNode,
    clipboard: SecretClipboard,
    copy: (String, String) -> Boolean,
    copyPassword: (AccountNode) -> Boolean,
) {
    val passwordSource = accountPasswordSource(item.id)
    if (item.identifier.isNotEmpty()) {
        DetailValue(Ui.login, item.identifier, accountUsernameSource(item.id), clipboard, copy)
    }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Field(Ui.storedPassword, item.password, {}, secret = true, readOnly = true, fieldModifier = Modifier.weight(1f))
        CopyButton(item.password, latched = clipboard.activeSource == passwordSource) { copyPassword(item) }
    }
    item.customFields.forEachIndexed { index, field ->
        DetailValue(field.key, field.value, accountFieldSource(item.id, index), clipboard, copy, revealLabel = true)
    }
    if (item.note.isNotEmpty()) {
        DetailValue(Ui.accountNote, item.note, accountNoteSource(item.id), clipboard, copy)
    }
}

@Composable
private fun RecipeDetails(item: AccountNode, data: VaultData, onOpened: suspend () -> Unit) {
    var expanded by remember(item.id) { mutableStateOf(false) }
    Disclosure(Ui.recipeDetails, expanded, { expanded = !expanded }, onOpened) {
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
private fun DetailValue(
    label: String,
    value: String,
    sourceKey: String,
    clipboard: SecretClipboard,
    copy: (String, String) -> Boolean,
    revealLabel: Boolean = false,
) {
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(gap)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(tight)) {
            val labelStyle = MaterialTheme.typography.labelMedium.copy(color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (revealLabel) RevealText(label, labelStyle) else Text(label, style = labelStyle)
            RevealText(value, MaterialTheme.typography.bodyLarge)
        }
        CopyButton(value, latched = clipboard.activeSource == sourceKey) { copy(value, sourceKey) }
    }
}
