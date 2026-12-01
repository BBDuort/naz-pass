package com.nazpass.engine

import java.math.BigInteger
import java.util.UUID
import org.junit.Assert.assertEquals
import org.junit.Test

class VaultSchemaTest {
    @Test
    fun putsNotesInsideDepthTwentyFoldersAndRejectsDepthTwentyOne() {
        fun atDepth(depth: Int): VaultData {
            val vault = emptyVault()
            var node: TreeNode = NoteNode(newId(), "Note", "content")
            repeat(depth) { node = FolderNode(newId(), "Folder", listOf(node)) }
            return vault.copy(notes = vault.notes.copy(children = listOf(node)))
        }
        val allowed = atDepth(20)
        validateVault(allowed)
        assertEquals(allowed, migrateVault(jsonBytes(allowed.toJsonObject()).decodeToString()))
        val tooDeep = atDepth(21)
        assertVaultError("Folders can be nested up to 20 levels.") { validateVault(tooDeep) }

        var node: JsonObject = mapOf("id" to newId(), "type" to "note", "name" to "Note", "content" to "content")
        repeat(21) { node = mapOf("id" to newId(), "type" to "folder", "name" to "Folder", "children" to listOf(node)) }
        val root = emptyVault().toJsonObject().getValue("notes").jsonObject() + ("children" to listOf(node))
        val raw = emptyVault().toJsonObject() + ("notes" to root)
        assertVaultError("Folders can be nested up to 20 levels.") { migrateVault(jsonBytes(raw).decodeToString()) }
    }

    @Test
    fun validatesEmptyAndOverlappingPassphraseSeparators() {
        val shortest = WORDS.minBy(String::length).replaceFirstChar(Char::uppercaseChar)
        val longest = WORDS.maxBy(String::length).replaceFirstChar(Char::uppercaseChar)
        val noSeparator = account(
            "passphrase", mapOf("word_count" to 3, "separator" to ""), "$shortest$longest${shortest}04",
        )
        validateVault(vaultWith(noSeparator))
        val overlapping = account(
            "passphrase",
            mapOf("word_count" to 3, "separator" to "r", "capitalize" to false, "append_number" to false),
            listOf("clover", "reed", "dove").joinToString("r"),
        )
        validateVault(vaultWith(overlapping))
        val emojiSeparator = overlapping.copy(
            config = overlapping.config + ("separator" to "🔑"), password = "clover🔑reed🔑dove",
        )
        validateVault(vaultWith(emojiSeparator))
        assertVaultError(PASSWORD_ERROR) { validateVault(vaultWith(noSeparator.copy(password = "${shortest}04"))) }
        assertVaultError(PASSWORD_ERROR) { validateVault(vaultWith(overlapping.copy(password = "cloverrreedrdovex"))) }
    }

    @Test
    fun validatesAccountRecipesWithUnicodeAndLargeVersions() {
        val version = BigInteger("100000000000000000000000001")
        val pattern = account("pattern", mapOf("pattern" to "🔑S", "custom_symbols" to "🧪"), "🔑🧪").copy(version = version)
        val vault = vaultWith(pattern)
        validateVault(vault)
        assertEquals(vault, migrateVault(jsonBytes(vault.toJsonObject()).decodeToString()))
        assertVaultError(PASSWORD_ERROR) { validateVault(vaultWith(pattern.copy(password = "🔑☕"))) }
        assertVaultError(PASSWORD_ERROR) {
            validateVault(vaultWith(account("pin", mapOf("no_repeats" to true), "113456")))
        }
        assertVaultError(PASSWORD_ERROR) {
            validateVault(vaultWith(account("password", mapOf("length" to 4), "AB1!")))
        }
        assertVaultError(PASSWORD_ERROR) {
            validateVault(vaultWith(account("password", mapOf("length" to 4_294_967_300L), "AB1!")))
        }
    }

    @Test
    fun enforcesTreeRootsNamesAndLowercaseRfcVersionFourIdentifiers() {
        val id = "abcdef00-0000-4000-8000-000000000001"
        val valid = account("pin", emptyMap(), "123456").copy(id = id)
        val vault = vaultWith(valid)
        val generatedId = UUID.fromString(newId())
        assertEquals(4, generatedId.version())
        assertEquals(2, generatedId.variant())
        assertEquals(generatedId.toString().lowercase(), generatedId.toString())
        assertVaultError("Invalid Accounts root.") {
            validateVault(vault.copy(accounts = vault.accounts.copy(name = "accounts")))
        }
        assertVaultError("Invalid Notes root.") {
            validateVault(vault.copy(notes = vault.notes.copy(id = id)))
        }
        for (invalid in listOf(id.uppercase(), id.replace("-4", "-5"), id.replace("-8", "-c"), id.dropLast(1))) {
            assertVaultError("Invalid item UUID.") { validateVault(vaultWith(valid.copy(id = invalid))) }
        }
        assertVaultError("Duplicate item UUID.") {
            validateVault(vaultWith(valid, FolderNode(id, "Duplicate")))
        }
        val sameIdOtherTree = vault.copy(notes = vault.notes.copy(children = listOf(NoteNode(id, "Note", ""))))
        validateVault(sameIdOtherTree)
        assertVaultError("Folder and note names must contain text.") {
            validateVault(vault.copy(notes = vault.notes.copy(children = listOf(NoteNode(id, " \u0085\u00a0", "")))))
        }
        assertVaultError("Preset names must contain text.") {
            validateVault(vault.copy(presets = listOf(PresetItem("\u2007", "pin", emptyMap()))))
        }
        assertVaultError("Invalid tree item type.") {
            validateVault(vault.copy(notes = vault.notes.copy(children = listOf(valid))))
        }
    }

    @Test
    fun rejectsUnknownFieldsAndMalformedVaultText() {
        val vault = vaultWith(account("pin", emptyMap(), "123456"))
        val raw = vault.toJsonObject()
        assertVaultError("Invalid vault structure.") { validateVault(raw + ("extra" to "")) }
        assertVaultError("Invalid text field in vault.") { validateVault(raw + ("saved_key2" to null)) }
        assertVaultError("Invalid UTF-8 text in vault.") { validateVault(vault.copy(identifiers = listOf("\uD800"))) }
        val accounts = raw["accounts"].jsonObject()
        val entry = (accounts["children"] as List<*>).single().jsonObject()
        fun validateEntry(fields: JsonObject) {
            validateVault(raw + ("accounts" to (accounts + ("children" to listOf(fields)))))
        }
        assertVaultError("Invalid account fields.") { validateEntry(entry + ("other" to "")) }
        assertVaultError("Invalid custom field list.") { validateEntry(entry + ("custom_fields" to "bad")) }
        assertVaultError("Invalid custom field.") {
            validateEntry(entry + ("custom_fields" to listOf(mapOf("key" to ""))))
        }
        assertVaultError("Invalid UTF-8 text in vault.") {
            migrateVault(
                """{"identifiers":[],"accounts":{"id":"root","name":"Accounts","type":"folder","children":[]},"notes":{"id":"root","name":"Notes","type":"folder","children":[]},"presets":[],"saved_key2":"\ud800"}""",
            )
        }
    }

    @Test
    fun migratesPreviousTreeAccountsAndPrefersExistingNotes() {
        val vault = vaultWith(account("pin", emptyMap(), "123456"))
        val raw = vault.toJsonObject()
        val accounts = raw["accounts"].jsonObject()
        val base = (accounts["children"] as List<*>).single().jsonObject() - "note"
        val folder = mapOf(
            "id" to newId(), "type" to "folder", "name" to "Older accounts",
            "children" to listOf(
                base,
                base + mapOf("id" to newId(), "key2_hint" to "Recovery email 🔑"),
                base + mapOf("id" to newId(), "key2_hint" to 4, "note" to "Keep current note"),
            ),
        )
        val previous = (raw - "saved_key2") + ("accounts" to (accounts + ("children" to listOf(folder))))
        assertVaultError("Invalid account fields.") { validateVault(previous) }
        val migrated = migrateVault(jsonBytes(previous).decodeToString())
        assertEquals("", migrated.savedKey2)
        val children = (migrated.accounts.children.single() as FolderNode).children
        assertEquals(listOf("", "Recovery email 🔑", "Keep current note"), children.map { (it as AccountNode).note })
        validateVault(migrated)
    }

    @Test
    fun migratesLegacyFlatVaultsAndRetainsExistingRecipeVersions() {
        val oldAccount = mapOf(
            "id" to newId(), "label" to "fb", "email" to "a@gmail.com", "version" to 1001, "length" to 16,
            "rules" to POOLS.keys.associateWith { true }, "password" to "LIr!LjptMS+ENK0H",
        )
        val legacy = mapOf("emails" to listOf("a@gmail.com"), "notes" to "original note", "accounts" to listOf(oldAccount))
        val migrated = migrateVault(jsonBytes(legacy).decodeToString())
        assertEquals(listOf("a@gmail.com"), migrated.identifiers)
        assertEquals("", migrated.savedKey2)
        val note = migrated.notes.children.single() as NoteNode
        assertEquals("Imported Note", note.name)
        assertEquals("original note", note.content)
        val account = migrated.accounts.children.single() as AccountNode
        assertEquals(oldAccount["id"], account.id)
        assertEquals(oldAccount["email"], account.identifier)
        assertEquals(1001, account.version)
        assertEquals(DEFAULTS["password"], account.config)
        assertEquals(oldAccount["password"], account.password)
        assertEquals("", account.note)
        assertEquals(emptyList<CustomField>(), account.customFields)
        assertEquals(account.password, generateSecret("sample key 2", account.label, account.identifier, account.version, account.mode, account.config))
        validateVault(migrated)

        val existingNoteTree = migrated.toJsonObject()["notes"]
        assertEquals(
            migrated, migrateVault(jsonBytes(legacy + ("notes" to existingNoteTree)).decodeToString()),
        )
        assertVaultError("Invalid legacy account list.") { migrateVault(jsonBytes(legacy + ("accounts" to 0)).decodeToString()) }
        assertVaultError("Invalid legacy account fields.") {
            migrateVault(jsonBytes(legacy + ("accounts" to listOf(oldAccount - "email"))).decodeToString())
        }
        assertVaultError("Invalid legacy character rules.") {
            migrateVault(jsonBytes(legacy + ("accounts" to listOf(oldAccount + ("rules" to emptyMap<String, Boolean>())))).decodeToString())
        }
    }

    private fun account(mode: String, config: Map<String, Any>, password: String): AccountNode =
        AccountNode(newId(), "Example", "", 1, mode, config, password)

    private fun vaultWith(vararg children: TreeNode): VaultData {
        val vault = emptyVault()
        return vault.copy(accounts = vault.accounts.copy(children = children.toList()))
    }

    private companion object {
        const val PASSWORD_ERROR = "Stored password does not match its generator settings."
    }
}
