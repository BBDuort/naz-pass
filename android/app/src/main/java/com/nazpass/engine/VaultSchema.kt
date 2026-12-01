package com.nazpass.engine

import java.util.UUID

const val MAX_TREE_DEPTH = 20
private val MIN_WORD_LENGTH = WORDS.minOf(String::length)
private val MAX_WORD_LENGTH = WORDS.maxOf(String::length)
private val LOWERCASE_WORDS = WORDS.toSet()
private val CAPITALIZED_WORDS = TITLE_WORDS.toSet()
private val UUID_V4 = Regex("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")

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
    override val type = "folder"
}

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
) : TreeNode {
    override val type = "account"
}

data class NoteNode(override val id: String, val name: String, val content: String) : TreeNode {
    override val type = "note"
}

data class CustomField(val key: String, val value: String)
data class PresetItem(val name: String, val mode: String, val config: Map<String, Any>)

fun emptyVault(): VaultData = VaultData(emptyList(), FolderNode("root", "Accounts"), FolderNode("root", "Notes"), emptyList())

fun newId(): String = UUID.randomUUID().toString()

fun validateVault(vault: VaultData) {
    readVault(vault.toJsonObject())
}

fun validateVault(vault: Map<*, *>) {
    readVault(vault)
}

fun migrateVault(rawJson: String): VaultData = migrateVaultObject(VaultJson.parse(rawJson))

private fun validateId(id: String, seen: MutableSet<String>) {
    if (!UUID_V4.matches(id)) throw VaultError("Invalid item UUID.")
    if (!seen.add(id)) throw VaultError("Duplicate item UUID.")
}

private fun nameHasText(name: String): Boolean = name.codePoints().anyMatch {
    !Character.isWhitespace(it) && !Character.isSpaceChar(it) && it != 0x85
}

private fun matchesPhrase(password: String, config: Settings): Boolean {
    val phrase = if (config.bool("append_number")) {
        val suffixStart = password.length - PASSPHRASE_SUFFIX_DIGITS
        if (suffixStart < 0 || password.substring(suffixStart).any { it !in DIGITS }) return false
        password.substring(0, suffixStart)
    } else {
        password
    }
    val words = if (config.bool("capitalize")) CAPITALIZED_WORDS else LOWERCASE_WORDS
    val separator = config.string("separator")
    // Words are ASCII. UTF-16 offsets are safe here because separators are matched in full.
    // Try every possible word boundary when a separator is empty or occurs inside a word.
    var positions = setOf(0)
    repeat(config.int("word_count")) { index ->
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
    if (mode == "passphrase") return matchesPhrase(password, config)
    val points = codePoints(password)
    if (mode == "pattern") {
        val pattern = codePoints(config.string("pattern"))
        val pools = patternPools(config, pattern)
        return points.size == pattern.size && points.indices.all { i ->
            pools[pattern[i]]?.let { points[i] in it } ?: (points[i] == pattern[i])
        }
    }
    if (!config.hasLength(points.size)) return false
    if (mode == "pin") {
        return points.all { it in DIGIT_POINTS } &&
            (!config.bool("no_repeats") || (1 until points.size).all { points[it] != points[it - 1] })
    }
    val pools = passwordPools(config)
    val alphabet = alphabet(pools).toSet()
    return points.all { it in alphabet } &&
        (!config.bool("start_with_letter") || points[0] in LETTER_POINTS) &&
        pools.all { (name, pool) -> points.count { it in pool } >= config.int("min_$name") }
}

private val ACCOUNT_FIELDS = setOf(
    "type", "id", "label", "identifier", "version", "mode", "config", "custom_fields", "password", "note",
)
private val FOLDER_FIELDS = setOf("type", "id", "name", "children")
private val NOTE_FIELDS = setOf("type", "id", "name", "content")
private val VAULT_FIELDS = setOf("identifiers", "accounts", "notes", "presets")
private val PRESET_FIELDS = setOf("name", "mode", "config")
private val CUSTOM_FIELDS = setOf("key", "value")
private val LEGACY_VAULT_FIELDS = setOf("emails", "accounts", "notes")
private val LEGACY_ACCOUNT_FIELDS = setOf("id", "label", "email", "version", "length", "rules", "password")

// Generator validation has already checked every key and value.
private fun validatedConfig(raw: Any?): Map<String, Any> {
    @Suppress("UNCHECKED_CAST")
    return (raw as Map<String, Any>).toMap()
}

private fun readAccount(raw: Map<*, *>, id: String, migrate: Boolean): AccountNode {
    val node = if (migrate) {
        val note = if ("note" in raw) raw["note"] else raw.getOrDefault("key2_hint", "")
        (raw - "key2_hint") + ("note" to note)
    } else {
        raw
    }
    if (node.keys != ACCOUNT_FIELDS) throw VaultError("Invalid account fields.")
    val label = text(node["label"])
    val identifier = text(node["identifier"])
    val password = text(node["password"])
    val note = text(node["note"])
    val version = checkedVersion(node["version"])
    val mode = node["mode"]
    val rawConfig = node["config"]
    val config = settings(mode, rawConfig)
    if (!matchesPassword(password, mode as String, config)) {
        throw VaultError("Stored password does not match its generator settings.")
    }
    val fields = (node["custom_fields"] as? List<*>) ?: throw VaultError("Invalid custom field list.")
    val customFields = fields.map { field ->
        if (field !is Map<*, *> || field.keys != CUSTOM_FIELDS) throw VaultError("Invalid custom field.")
        CustomField(text(field["key"]), text(field["value"]))
    }
    return AccountNode(id, label, identifier, version, mode, validatedConfig(rawConfig), password, customFields, note)
}

private fun readTree(raw: Any?, title: String, seen: MutableSet<String>, migrate: Boolean, depth: Int = 0): TreeNode {
    val node = (raw as? Map<*, *>) ?: throw VaultError("Invalid tree item.")
    val id = if (depth == 0) {
        if (node["id"] != "root" || node["type"] != "folder" || node["name"] != title) {
            throw VaultError("Invalid $title root.")
        }
        "root"
    } else {
        text(node["id"]).also { validateId(it, seen) }
    }
    return when {
        node["type"] == "account" && title == "Accounts" -> readAccount(node, id, migrate)
        node["type"] == "note" && title == "Notes" -> {
            if (node.keys != NOTE_FIELDS) throw VaultError("Invalid note fields.")
            val content = text(node["content"])
            NoteNode(id, treeName(node["name"]), content)
        }
        node["type"] == "folder" -> {
            if (depth > MAX_TREE_DEPTH) throw VaultError("Folders can be nested up to $MAX_TREE_DEPTH levels.")
            val children = node["children"]
            if (node.keys != FOLDER_FIELDS || children !is List<*>) throw VaultError("Invalid folder fields.")
            val items = children.map { readTree(it, title, seen, migrate, depth + 1) }
            FolderNode(id, treeName(node["name"]), items)
        }
        else -> throw VaultError("Invalid tree item type.")
    }
}

private fun treeName(value: Any?): String {
    val name = text(value)
    if (!nameHasText(name)) throw VaultError("Folder and note names must contain text.")
    return name
}

internal fun readVault(raw: Any?, migrate: Boolean = false): VaultData {
    val vault = raw as? Map<*, *>
    if (vault == null || vault.keys - "saved_key2" != VAULT_FIELDS) throw VaultError("Invalid vault structure.")
    val savedKey2 = text(if ("saved_key2" in vault) vault["saved_key2"] else "")
    val accounts = readTree(vault["accounts"], "Accounts", mutableSetOf(), migrate) as FolderNode
    val notes = readTree(vault["notes"], "Notes", mutableSetOf(), migrate) as FolderNode
    val identifiers = vault["identifiers"]
    val presets = vault["presets"]
    if (identifiers !is List<*> || presets !is List<*>) throw VaultError("Invalid identifiers or presets list.")
    val identifierList = identifiers.map(::text)
    val presetItems = presets.map { preset ->
        if (preset !is Map<*, *> || preset.keys != PRESET_FIELDS) throw VaultError("Invalid preset fields.")
        val name = text(preset["name"])
        if (!nameHasText(name)) throw VaultError("Preset names must contain text.")
        val mode = preset["mode"]
        val config = preset["config"]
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
    val legacyAccounts = (vault["accounts"] as? List<*>) ?: throw VaultError("Invalid legacy account list.")
    val accounts = legacyAccounts.map { account ->
        if (account !is Map<*, *> || account.keys != LEGACY_ACCOUNT_FIELDS) {
            throw VaultError("Invalid legacy account fields.")
        }
        val rules = account["rules"]
        if (rules !is Map<*, *> || rules.keys != POOLS.keys) throw VaultError("Invalid legacy character rules.")
        mapOf(
            "id" to account["id"], "type" to "account", "label" to account["label"],
            "identifier" to account["email"], "version" to account["version"], "mode" to "password",
            "config" to (DEFAULTS.getValue("password") + rules + ("length" to account["length"])),
            "custom_fields" to emptyList<Any>(), "password" to account["password"], "note" to "",
        )
    }
    val empty = emptyVault()
    val legacyNotes = vault["notes"]
    val notes = if (legacyNotes is String) {
        val items = if (legacyNotes.isEmpty()) emptyList() else listOf(NoteNode(newId(), "Imported Note", legacyNotes))
        empty.notes.copy(children = items).toJsonObject()
    } else {
        legacyNotes
    }
    return mapOf(
        "identifiers" to vault["emails"],
        "accounts" to (empty.accounts.toJsonObject() + ("children" to accounts)),
        "notes" to notes,
        "presets" to emptyList<Any>(),
        "saved_key2" to "",
    )
}

internal fun VaultData.toJsonObject(): Map<String, Any> = mapOf(
    "identifiers" to identifiers,
    "accounts" to accounts.toJsonObject(),
    "notes" to notes.toJsonObject(),
    "presets" to presets.map { mapOf("name" to it.name, "mode" to it.mode, "config" to it.config) },
    "saved_key2" to savedKey2,
)

private fun TreeNode.toJsonObject(depth: Int = 0): Map<String, Any> = when (this) {
    is FolderNode -> {
        if (depth > MAX_TREE_DEPTH) throw VaultError("Folders can be nested up to $MAX_TREE_DEPTH levels.")
        mapOf("id" to id, "name" to name, "type" to type, "children" to children.map { it.toJsonObject(depth + 1) })
    }
    is NoteNode -> mapOf("id" to id, "name" to name, "type" to type, "content" to content)
    is AccountNode -> mapOf(
        "id" to id, "type" to type, "label" to label, "identifier" to identifier,
        "version" to version, "mode" to mode, "config" to config,
        "custom_fields" to customFields.map { mapOf("key" to it.key, "value" to it.value) },
        "password" to password, "note" to note,
    )
}
