package com.nazpass.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import com.nazpass.engine.*

internal class ProfileEditor(profile: Key2Profile?) {
    val id = profile?.id
    var name by mutableStateOf(profile?.name.orEmpty())
    val key = SecretInput(profile?.key.orEmpty())
    private val trimmed get() = name.trim { !nameHasText(it.toString()) }
    val valid get() = nameHasText(name) && Charsets.UTF_8.newEncoder().canEncode(name) &&
        keyFingerprint(key.text) != null

    fun applyTo(data: VaultData): VaultData {
        check(valid)
        val profiles = if (id == null) {
            data.key2Profiles + Key2Profile(newId(), trimmed, key.text)
        } else data.key2Profiles.map {
            if (it.id == id) it.copy(name = trimmed, key = key.text) else it
        }
        return data.copy(key2Profiles = profiles)
    }

    fun clear() {
        key.clear()
        name = ""
    }
}

private fun FolderNode.profileCounts(): Map<String, Int> = buildMap {
    fun visit(folder: FolderNode) {
        folder.children.forEach { node ->
            when (node) {
                is FolderNode -> visit(node)
                is AccountNode -> if (node.key2ProfileId.isNotEmpty()) {
                    val id = node.key2ProfileId.lowercase()
                    put(id, getOrDefault(id, 0).inc())
                }
                is NoteNode -> Unit
            }
        }
    }
    visit(this@profileCounts)
}

@Composable
internal fun Key2Profiles(session: VaultSession, data: VaultData) {
    val nav = session.navigation
    val counts = remember(data.accounts) { data.accounts.profileCounts() }
    var deleting by remember { mutableStateOf<String?>(null) }
    Heading(Ui.key2Profiles)
    Action(Ui.addProfile) { nav.editProfile(ProfileEditor(null)) }
    data.key2Profiles.forEach { profile ->
        key(profile.id) {
            val count = counts.getOrDefault(profile.id.lowercase(), 0)
            Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.small,
                color = MaterialTheme.colorScheme.surfaceContainer, border = panelBorder()) {
                Column(Modifier.padding(inset), verticalArrangement = Arrangement.spacedBy(gap)) {
                    Text(profile.name, style = MaterialTheme.typography.titleMedium)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap), verticalArrangement = Arrangement.spacedBy(tight)) {
                        Pill(Ui.fingerprint(remember(profile.key) { fingerprint(profile.key) }))
                        Pill(Ui.accountCount(count), accent = false)
                    }
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(gap)) {
                        Action(Ui.editProfile) { nav.editProfile(ProfileEditor(profile)) }
                        Action(Ui.deleteProfile, danger = true) { deleting = profile.id }
                    }
                }
            }
            if (deleting == profile.id) Sheet(Ui.deleteProfile, { deleting = null }) {
                Text(Ui.deleteProfilePrompt, style = MaterialTheme.typography.bodyMedium)
                RevealText(profile.name, MaterialTheme.typography.bodyLarge)
                if (count > 0) Text(Ui.detachWarning(count))
                Primary(Ui.delete) {
                    if (session.edit { it.deleteKey2Profile(profile.id) }) deleting = null
                }
            }
        }
    }
    nav.profileEditor?.let { editor ->
        key(editor) {
            Sheet(if (editor.id == null) Ui.addProfile else Ui.editProfile, { nav.editProfile(null) }) {
                Field(Ui.profileName, editor.name, { editor.name = it })
                Field(Ui.key2, editor.key.text, editor.key::replace, secret = true)
                Pill(Ui.fingerprint(keyFingerprint(editor.key.text) ?: Ui.invalidKey))
                Primary(Ui.saveProfile, editor.valid) {
                    if (session.edit(editor::applyTo)) nav.editProfile(null)
                }
            }
        }
    }
}
