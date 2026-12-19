package com.nazpass.engine

import java.util.UUID

data class VaultData(
    val identifiers: List<String>,
    val accounts: FolderNode,
    val notes: FolderNode,
    val presets: List<PresetItem>,
    val settings: VaultSettings = VaultSettings(),
    val key2Profiles: List<Key2Profile> = emptyList(),
    val extras: Map<String, Any?> = emptyMap(),
) {
    val savedKey2: String get() = defaultProfile?.key.orEmpty()

    fun copy(savedKey2: String): VaultData = withSavedKey2(savedKey2)
}

sealed interface TreeNode {
    val id: String
    val type: String
}

data class FolderNode(
    override val id: String,
    val name: String,
    val children: List<TreeNode> = emptyList(),
    val extras: Map<String, Any?> = emptyMap(),
) : TreeNode {
    override val type = FOLDER_TYPE
}

sealed interface LeafNode : TreeNode

data class AccountNode(
    override val id: String,
    val label: String,
    val identifier: String,
    val version: Number = DEFAULT_VERSION,
    val mode: String,
    val config: Map<String, Any?>,
    val password: String,
    val customFields: List<CustomField> = emptyList(),
    val note: String = "",
    val derivation: Int = LEGACY_DERIVATION,
    val explicitLegacyDerivation: Boolean = false,
    val key2ProfileId: String = "",
    val customKey2: String = "",
    val extras: Map<String, Any?> = emptyMap(),
    val uris: List<String> = emptyList(),
) : LeafNode {
    override val type = ACCOUNT_TYPE
}

data class NoteNode(
    override val id: String,
    val name: String,
    val content: String,
    val extras: Map<String, Any?> = emptyMap(),
) : LeafNode {
    override val type = NOTE_TYPE
}

data class CustomField(val key: String, val value: String, val extras: Map<String, Any?> = emptyMap())
data class PresetItem(
    val name: String,
    val mode: String,
    val config: Map<String, Any?>,
    val extras: Map<String, Any?> = emptyMap(),
)

fun emptyVault(): VaultData = VaultData(
    emptyList(), FolderNode(ROOT_FOLDER_ID, ACCOUNTS_ROOT_NAME), FolderNode(ROOT_FOLDER_ID, NOTES_ROOT_NAME), emptyList(),
)

fun newId(): String = UUID.randomUUID().toString()

internal fun Map<String, Any?>.withExtras(
    extras: Map<String, Any?>,
    reserved: Set<String> = keys,
): Map<String, Any?> {
    if (extras.keys.any { it in reserved }) throw VaultError(DUPLICATE_JSON_FIELD)
    return if (extras.isEmpty()) this else this + extras
}

internal fun VaultData.toJsonObject(): Map<String, Any?> = mapOf(
    IDENTIFIERS_FIELD to identifiers,
    ACCOUNTS_FIELD to accounts.toJsonObject(),
    NOTES_FIELD to notes.toJsonObject(),
    PRESETS_FIELD to presets.map {
        mapOf(NAME_FIELD to it.name, MODE_FIELD to it.mode, CONFIG_FIELD to it.config).withExtras(it.extras)
    },
    SETTINGS_FIELD to settings.toJsonObject(),
    KEY2_PROFILES_FIELD to key2Profiles.map { it.toJsonObject() },
).withExtras(extras, VAULT_KEYS)

internal fun TreeNode.toJsonObject(depth: Int = 0): Map<String, Any?> = when (this) {
    is FolderNode -> {
        if (depth > MAX_TREE_DEPTH) throw VaultError(TREE_DEPTH_ERROR)
        mapOf(
            ID_FIELD to id, NAME_FIELD to name, TYPE_FIELD to type,
            CHILDREN_FIELD to children.map { it.toJsonObject(depth + 1) },
        ).withExtras(extras)
    }
    is NoteNode -> mapOf(ID_FIELD to id, NAME_FIELD to name, TYPE_FIELD to type, CONTENT_FIELD to content).withExtras(extras)
    is AccountNode -> buildMap {
        putAll(mapOf(
            ID_FIELD to id, TYPE_FIELD to type, LABEL_FIELD to label, IDENTIFIER_FIELD to identifier,
            VERSION_FIELD to version, MODE_FIELD to mode, CONFIG_FIELD to config,
            CUSTOM_FIELDS_FIELD to customFields.map { mapOf(KEY_FIELD to it.key, VALUE_FIELD to it.value).withExtras(it.extras) },
            PASSWORD_FIELD to password, NOTE_FIELD to note,
        ))
        if (derivation != LEGACY_DERIVATION || explicitLegacyDerivation) put(DERIVATION_FIELD, derivation)
        if (key2ProfileId.isNotEmpty()) put(KEY2_PROFILE_ID_FIELD, key2ProfileId)
        if (customKey2.isNotEmpty()) put(CUSTOM_KEY2_FIELD, customKey2)
        if (uris.isNotEmpty()) put(URIS_FIELD, uris)
    }.withExtras(extras, ACCOUNT_KEYS)
}
