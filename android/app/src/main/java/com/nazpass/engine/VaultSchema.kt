package com.nazpass.engine

import java.util.UUID

const val MAX_TREE_DEPTH = 20
internal const val ROOT_FOLDER_ID = "root"
internal const val ACCOUNTS_ROOT_NAME = "Accounts"
private const val NOTES_ROOT_NAME = "Notes"
private const val NEXT_LINE_CODE_POINT = 0x85
internal const val TYPE_FIELD = "type"
internal const val ID_FIELD = "id"
internal const val NAME_FIELD = "name"
internal const val CHILDREN_FIELD = "children"
internal const val LABEL_FIELD = "label"
internal const val IDENTIFIER_FIELD = "identifier"
private const val VERSION_FIELD = VERSION_KEY
internal const val MODE_FIELD = "mode"
internal const val CONFIG_FIELD = "config"
internal const val CUSTOM_FIELDS_FIELD = "custom_fields"
internal const val PASSWORD_FIELD = PASSWORD
internal const val NOTE_TYPE = "note"
internal const val NOTE_FIELD = NOTE_TYPE
private const val ACCOUNT_TYPE = "account"
internal const val FOLDER_TYPE = "folder"
internal const val CONTENT_FIELD = "content"
private const val IDENTIFIERS_FIELD = "identifiers"
internal const val ACCOUNTS_FIELD = "accounts"
internal const val NOTES_FIELD = "notes"
private const val PRESETS_FIELD = "presets"
internal const val KEY_FIELD = "key"
private const val VALUE_FIELD = "value"
internal const val LEGACY_EMAIL_FIELD = "email"
internal const val LEGACY_EMAILS_FIELD = "emails"
internal const val LEGACY_RULES_FIELD = "rules"
internal const val LEGACY_HINT_FIELD = "key2_hint"
internal const val SAVED_KEY2_FIELD = "saved_key2"
internal const val TREE_DEPTH_ERROR = "Folders can be nested up to $MAX_TREE_DEPTH levels."
internal const val INVALID_ITEM_ID = "Invalid item UUID."
internal const val DUPLICATE_ITEM_ID = "Duplicate item UUID."
internal const val STORED_PASSWORD_ERROR = "Stored password does not match its generator settings."
internal const val INVALID_ACCOUNT_FIELDS = "Invalid account fields."
internal const val INVALID_CUSTOM_FIELD_LIST = "Invalid custom field list."
internal const val INVALID_CUSTOM_FIELD = "Invalid custom field."
internal const val INVALID_TREE_ITEM_TYPE = "Invalid tree item type."
internal const val TREE_NAME_REQUIRED = "Folder and note names must contain text."
internal const val INVALID_VAULT_STRUCTURE = "Invalid vault structure."
internal const val PRESET_NAME_REQUIRED = "Preset names must contain text."
internal const val INVALID_LEGACY_ACCOUNT_LIST = "Invalid legacy account list."
internal const val INVALID_LEGACY_ACCOUNT_FIELDS = "Invalid legacy account fields."
internal const val INVALID_LEGACY_RULES = "Invalid legacy character rules."
internal const val IMPORTED_NOTE_NAME = "Imported Note"
private val MIN_WORD_LENGTH = WORDS.minOf(String::length)
private val MAX_WORD_LENGTH = WORDS.maxOf(String::length)
private val LOWERCASE_WORDS = WORDS.toSet()
private val CAPITALIZED_WORDS = TITLE_WORDS.toSet()
private val UUID_V4 = Regex("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}")

data class VaultData(
    val identifiers: List<String>,
    val accounts: FolderNode,
    val notes: FolderNode,
    val presets: List<PresetItem>,
    val savedKey2: String = "",
)

sealed interface TreeNode {
    val id: String
    val type: String
}

data class FolderNode(override val id: String, val name: String, val children: List<TreeNode> = emptyList()) : TreeNode {
    override val type = FOLDER_TYPE
}

sealed interface LeafNode : TreeNode

data class AccountNode(
    override val id: String,
    val label: String,
    val identifier: String,
    val version: Number,
    val mode: String,
    val config: Map<String, Any>,
    val password: String,
    val customFields: List<CustomField> = emptyList(),
    val note: String = "",
    val derivation: Int = LEGACY_DERIVATION,
    val explicitLegacyDerivation: Boolean = false,
) : LeafNode {
    override val type = ACCOUNT_TYPE
}

data class NoteNode(override val id: String, val name: String, val content: String) : LeafNode {
    override val type = NOTE_TYPE
}

data class CustomField(val key: String, val value: String)
data class PresetItem(val name: String, val mode: String, val config: Map<String, Any>)

fun emptyVault(): VaultData = VaultData(
    emptyList(), FolderNode(ROOT_FOLDER_ID, ACCOUNTS_ROOT_NAME), FolderNode(ROOT_FOLDER_ID, NOTES_ROOT_NAME), emptyList(),
)

fun newId(): String = UUID.randomUUID().toString()

fun validateVault(vault: VaultData) {
    readVault(vault.toJsonObject())
}

fun validateVault(vault: Map<*, *>) {
    readVault(vault)
}

fun migrateVault(rawJson: String): VaultData = migrateVaultObject(VaultJson.parse(rawJson))

private fun validateId(id: String, seen: MutableSet<String>) {
    if (!UUID_V4.matches(id)) throw VaultError(INVALID_ITEM_ID)
    if (!seen.add(id.lowercase())) throw VaultError(DUPLICATE_ITEM_ID)
}

internal fun nameHasText(name: String): Boolean = name.codePoints().anyMatch {
    !Character.isWhitespace(it) && !Character.isSpaceChar(it) && it != NEXT_LINE_CODE_POINT
}

private fun matchesPhrase(password: String, config: Settings): Boolean {
    val phrase = if (config.bool(APPEND_NUMBER_KEY)) {
        val suffixStart = password.length - PASSPHRASE_SUFFIX_DIGITS
        if (suffixStart < 0 || password.substring(suffixStart).any { it !in DIGITS }) return false
        password.substring(0, suffixStart)
    } else {
        password
    }
    val words = if (config.bool(CAPITALIZE_KEY)) CAPITALIZED_WORDS else LOWERCASE_WORDS
    val separator = config.string(SEPARATOR_KEY)
    // Words are ASCII. UTF-16 offsets are safe here because separators are matched in full.
    // Try every possible word boundary when a separator is empty or occurs inside a word.
    var positions = setOf(0)
    repeat(config.int(WORD_COUNT_KEY)) { index ->
        val prefix = if (index == 0) "" else separator
        positions = buildSet {
            for (position in positions) {
                if (!phrase.startsWith(prefix, position)) continue
                val start = position + prefix.length
                for (length in MIN_WORD_LENGTH..minOf(MAX_WORD_LENGTH, phrase.length - start)) {
                    val end = start + length
                    if (phrase.substring(start, end) in words) add(end)
                }
            }
        }
    }
    return phrase.length in positions
}

private fun matchesPassword(password: String, mode: String, config: Settings): Boolean {
    if (mode == PHRASE) return matchesPhrase(password, config)
    val points = codePoints(password)
    if (mode == PATTERN) {
        val pattern = codePoints(config.string(PATTERN_KEY))
        val pools = patternPools(config, pattern)
        return points.size == pattern.size && points.indices.all { i ->
            pools[pattern[i]]?.let { points[i] in it } ?: (points[i] == pattern[i])
        }
    }
    if (!config.hasLength(points.size)) return false
    if (mode == PIN) {
        return points.all { it in DIGIT_POINTS } &&
            (!config.bool(NO_REPEATS_KEY) || (1 until points.size).all { points[it] != points[it - 1] })
    }
    val pools = passwordPools(config)
    val alphabet = alphabet(pools).toSet()
    return points.all { it in alphabet } &&
        (!config.bool(START_WITH_LETTER_KEY) || points[0] in LETTER_POINTS) &&
        pools.all { (name, pool) -> points.count { it in pool } >= config.int(minimumKey(name)) }
}

private val ACCOUNT_FIELDS = setOf(
    TYPE_FIELD, ID_FIELD, LABEL_FIELD, IDENTIFIER_FIELD, VERSION_FIELD, MODE_FIELD, CONFIG_FIELD, CUSTOM_FIELDS_FIELD,
    PASSWORD_FIELD, NOTE_FIELD,
)
private val FOLDER_FIELDS = setOf(TYPE_FIELD, ID_FIELD, NAME_FIELD, CHILDREN_FIELD)
private val NOTE_FIELDS = setOf(TYPE_FIELD, ID_FIELD, NAME_FIELD, CONTENT_FIELD)
private val VAULT_FIELDS = setOf(IDENTIFIERS_FIELD, ACCOUNTS_FIELD, NOTES_FIELD, PRESETS_FIELD)
private val PRESET_FIELDS = setOf(NAME_FIELD, MODE_FIELD, CONFIG_FIELD)
private val CUSTOM_FIELDS = setOf(KEY_FIELD, VALUE_FIELD)
private val LEGACY_VAULT_FIELDS = setOf(LEGACY_EMAILS_FIELD, ACCOUNTS_FIELD, NOTES_FIELD)
private val LEGACY_ACCOUNT_FIELDS = setOf(
    ID_FIELD, LABEL_FIELD, LEGACY_EMAIL_FIELD, VERSION_FIELD, LENGTH_KEY, LEGACY_RULES_FIELD, PASSWORD_FIELD,
)

// Generator validation has already checked every key and value.
private fun validatedConfig(raw: Any?): Map<String, Any> {
    return (raw as Map<*, *>).entries.associate { (key, value) -> key as String to requireNotNull(value) }
}

private fun readAccount(raw: Map<*, *>, id: String, migrate: Boolean): AccountNode {
    val node = if (migrate) {
        val note = if (NOTE_FIELD in raw) raw[NOTE_FIELD] else raw.getOrDefault(LEGACY_HINT_FIELD, "")
        (raw - LEGACY_HINT_FIELD) + (NOTE_FIELD to note)
    } else {
        raw
    }
    if (node.keys - DERIVATION_FIELD != ACCOUNT_FIELDS) throw VaultError(INVALID_ACCOUNT_FIELDS)
    val derivation = if (DERIVATION_FIELD in node) derivationFormat(node[DERIVATION_FIELD]) else LEGACY_DERIVATION
    val label = text(node[LABEL_FIELD])
    val identifier = text(node[IDENTIFIER_FIELD])
    val password = text(node[PASSWORD_FIELD])
    val note = text(node[NOTE_FIELD])
    val version = checkedVersion(node[VERSION_FIELD])
    val mode = node[MODE_FIELD]
    val rawConfig = node[CONFIG_FIELD]
    val config = settings(mode, rawConfig)
    if (!matchesPassword(password, mode as String, config)) {
        throw VaultError(STORED_PASSWORD_ERROR)
    }
    val fields = (node[CUSTOM_FIELDS_FIELD] as? List<*>) ?: throw VaultError(INVALID_CUSTOM_FIELD_LIST)
    val customFields = fields.map { field ->
        if (field !is Map<*, *> || field.keys != CUSTOM_FIELDS) throw VaultError(INVALID_CUSTOM_FIELD)
        CustomField(text(field[KEY_FIELD]), text(field[VALUE_FIELD]))
    }
    val explicitLegacyDerivation = derivation == LEGACY_DERIVATION && DERIVATION_FIELD in node
    return AccountNode(id, label, identifier, version, mode, validatedConfig(rawConfig), password, customFields, note,
        derivation, explicitLegacyDerivation)
}

private fun readTree(raw: Any?, title: String, seen: MutableSet<String>, migrate: Boolean, depth: Int = 0): TreeNode {
    val node = (raw as? Map<*, *>) ?: throw VaultError("Invalid tree item.")
    val id = if (depth == 0) {
        if (node[ID_FIELD] != ROOT_FOLDER_ID || node[TYPE_FIELD] != FOLDER_TYPE || node[NAME_FIELD] != title) {
            throw VaultError("Invalid $title root.")
        }
        ROOT_FOLDER_ID
    } else {
        text(node[ID_FIELD]).also { validateId(it, seen) }
    }
    return when {
        node[TYPE_FIELD] == ACCOUNT_TYPE && title == ACCOUNTS_ROOT_NAME -> readAccount(node, id, migrate)
        node[TYPE_FIELD] == NOTE_TYPE && title == NOTES_ROOT_NAME -> {
            if (node.keys != NOTE_FIELDS) throw VaultError("Invalid note fields.")
            val content = text(node[CONTENT_FIELD])
            NoteNode(id, treeName(node[NAME_FIELD]), content)
        }
        node[TYPE_FIELD] == FOLDER_TYPE -> {
            if (depth > MAX_TREE_DEPTH) throw VaultError(TREE_DEPTH_ERROR)
            val children = node[CHILDREN_FIELD]
            if (node.keys != FOLDER_FIELDS || children !is List<*>) throw VaultError("Invalid folder fields.")
            val items = children.map { readTree(it, title, seen, migrate, depth + 1) }
            FolderNode(id, treeName(node[NAME_FIELD]), items)
        }
        else -> throw VaultError(INVALID_TREE_ITEM_TYPE)
    }
}

private fun treeName(value: Any?): String {
    val name = text(value)
    if (!nameHasText(name)) throw VaultError(TREE_NAME_REQUIRED)
    return name
}

internal fun readVault(raw: Any?, migrate: Boolean = false): VaultData {
    val vault = raw as? Map<*, *>
    if (vault == null || vault.keys - SAVED_KEY2_FIELD != VAULT_FIELDS) throw VaultError(INVALID_VAULT_STRUCTURE)
    val savedKey2 = text(if (SAVED_KEY2_FIELD in vault) vault[SAVED_KEY2_FIELD] else "")
    val accounts = readTree(vault[ACCOUNTS_FIELD], ACCOUNTS_ROOT_NAME, mutableSetOf(), migrate) as FolderNode
    val notes = readTree(vault[NOTES_FIELD], NOTES_ROOT_NAME, mutableSetOf(), migrate) as FolderNode
    val identifiers = vault[IDENTIFIERS_FIELD]
    val presets = vault[PRESETS_FIELD]
    if (identifiers !is List<*> || presets !is List<*>) throw VaultError("Invalid identifiers or presets list.")
    val identifierList = identifiers.map(::text)
    val presetItems = presets.map { preset ->
        if (preset !is Map<*, *> || preset.keys != PRESET_FIELDS) throw VaultError("Invalid preset fields.")
        val name = text(preset[NAME_FIELD])
        if (!nameHasText(name)) throw VaultError(PRESET_NAME_REQUIRED)
        val mode = preset[MODE_FIELD]
        val config = preset[CONFIG_FIELD]
        estimateEntropy(mode, config)
        PresetItem(name, mode as String, validatedConfig(config))
    }
    return VaultData(identifierList, accounts, notes, presetItems, savedKey2)
}

internal fun migrateVaultObject(raw: Any?): VaultData {
    if (raw is Map<*, *> && raw.keys == LEGACY_VAULT_FIELDS) return readVault(migrateFlatVault(raw))
    return readVault(raw, migrate = true)
}

private fun migrateFlatVault(vault: Map<*, *>): Map<String, Any?> {
    val legacyAccounts = (vault[ACCOUNTS_FIELD] as? List<*>) ?: throw VaultError(INVALID_LEGACY_ACCOUNT_LIST)
    val accounts = legacyAccounts.map { account ->
        if (account !is Map<*, *> || account.keys != LEGACY_ACCOUNT_FIELDS) {
            throw VaultError(INVALID_LEGACY_ACCOUNT_FIELDS)
        }
        val rules = account[LEGACY_RULES_FIELD]
        if (rules !is Map<*, *> || rules.keys != POOLS.keys) throw VaultError(INVALID_LEGACY_RULES)
        mapOf(
            ID_FIELD to account[ID_FIELD], TYPE_FIELD to ACCOUNT_TYPE, LABEL_FIELD to account[LABEL_FIELD],
            IDENTIFIER_FIELD to account[LEGACY_EMAIL_FIELD], VERSION_FIELD to account[VERSION_FIELD], MODE_FIELD to PASSWORD,
            CONFIG_FIELD to (DEFAULTS.getValue(PASSWORD) + rules + (LENGTH_KEY to account[LENGTH_KEY])),
            CUSTOM_FIELDS_FIELD to emptyList<Any>(), PASSWORD_FIELD to account[PASSWORD_FIELD], NOTE_FIELD to "",
        )
    }
    val empty = emptyVault()
    val legacyNotes = vault[NOTES_FIELD]
    val notes = if (legacyNotes is String) {
        val items = if (legacyNotes.isEmpty()) emptyList() else listOf(NoteNode(newId(), IMPORTED_NOTE_NAME, legacyNotes))
        empty.notes.copy(children = items).toJsonObject()
    } else {
        legacyNotes
    }
    return mapOf(
        IDENTIFIERS_FIELD to vault[LEGACY_EMAILS_FIELD],
        ACCOUNTS_FIELD to (empty.accounts.toJsonObject() + (CHILDREN_FIELD to accounts)),
        NOTES_FIELD to notes,
        PRESETS_FIELD to emptyList<Any>(),
        SAVED_KEY2_FIELD to "",
    )
}

internal fun VaultData.toJsonObject(): Map<String, Any> = mapOf(
    IDENTIFIERS_FIELD to identifiers,
    ACCOUNTS_FIELD to accounts.toJsonObject(),
    NOTES_FIELD to notes.toJsonObject(),
    PRESETS_FIELD to presets.map { mapOf(NAME_FIELD to it.name, MODE_FIELD to it.mode, CONFIG_FIELD to it.config) },
    SAVED_KEY2_FIELD to savedKey2,
)

private fun TreeNode.toJsonObject(depth: Int = 0): Map<String, Any> = when (this) {
    is FolderNode -> {
        if (depth > MAX_TREE_DEPTH) throw VaultError(TREE_DEPTH_ERROR)
        mapOf(ID_FIELD to id, NAME_FIELD to name, TYPE_FIELD to type, CHILDREN_FIELD to children.map { it.toJsonObject(depth + 1) })
    }
    is NoteNode -> mapOf(ID_FIELD to id, NAME_FIELD to name, TYPE_FIELD to type, CONTENT_FIELD to content)
    is AccountNode -> buildMap {
        putAll(mapOf(
            ID_FIELD to id, TYPE_FIELD to type, LABEL_FIELD to label, IDENTIFIER_FIELD to identifier,
            VERSION_FIELD to version, MODE_FIELD to mode, CONFIG_FIELD to config,
            CUSTOM_FIELDS_FIELD to customFields.map { mapOf(KEY_FIELD to it.key, VALUE_FIELD to it.value) },
            PASSWORD_FIELD to password, NOTE_FIELD to note,
        ))
        if (derivation != LEGACY_DERIVATION || explicitLegacyDerivation) put(DERIVATION_FIELD, derivation)
    }
}
