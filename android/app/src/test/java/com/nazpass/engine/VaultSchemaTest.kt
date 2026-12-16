package com.nazpass.engine

import java.math.BigInteger
import java.util.UUID
import org.junit.Assert.assertEquals
import org.junit.Test

internal const val VALID_TEST_PIN = "123456"
private const val NOTE_NAME = "Note"
private const val NOTE_CONTENT = "Sample content"
private const val FOLDER_NAME = "Folder"
private const val TEST_ACCOUNT_LABEL = "Sample account"
private const val OVERLAPPING_SEPARATOR = "r"
private const val PHRASE_WORDS = 3
private const val PHRASE_SUFFIX = "04"
private const val PASSWORD_WITHOUT_LOWERCASE = "AB1!"
private const val SHORT_PASSWORD_LENGTH = 4
private const val WRAPPING_PASSWORD_LENGTH = 4_294_967_300L
private const val UUID_RANDOM_VERSION = 4
private const val UUID_RFC_VARIANT = 2
private const val EXPECTED_MAX_DEPTH = 20
private const val CURRENT_NOTE = "Keep current note"
private const val LEGACY_NOTE_HINT = "Recovery email 🔑"
private const val FLAT_NOTE = "original note"
private const val LEGACY_VERSION = 1_001
private const val INVALID_LEGACY_HINT = 4

class VaultSchemaTest {
    @Test
    fun preservesExplicitAndImplicitLegacyDerivationInEncryptedVaults() {
        val base = account(PIN, emptyMap(), VALID_TEST_PIN)
        val empty = vaultWith(base).toJsonObject()
        val accounts = empty[ACCOUNTS_FIELD].jsonObject()
        val rawAccount = (accounts[CHILDREN_FIELD] as List<*>).single().jsonObject()
        for ((label, fixture) in vectors["legacy_derivation_serialization"].jsonObject()) {
            val raw = rawAccount + fixture.jsonObject()
            val rawVault = empty + (ACCOUNTS_FIELD to (accounts + (CHILDREN_FIELD to listOf(raw))))
            val vault = migrateVault(jsonBytes(rawVault).decodeToString())
            val reloaded = VaultCrypto.loadVault(VaultCrypto.saveVault("fixture key", vault), "fixture key")
            val savedFolder = reloaded.toJsonObject()[ACCOUNTS_FIELD].jsonObject()
            assertEquals(label, raw, (savedFolder[CHILDREN_FIELD] as List<*>).single())
        }
    }

    @Test
    fun putsNotesInsideDepthTwentyFoldersAndRejectsDepthTwentyOne() {
        fun atDepth(depth: Int): VaultData {
            val vault = emptyVault()
            var node: TreeNode = NoteNode(newId(), NOTE_NAME, NOTE_CONTENT)
            repeat(depth) { node = FolderNode(newId(), FOLDER_NAME, listOf(node)) }
            return vault.copy(notes = vault.notes.copy(children = listOf(node)))
        }
        val allowed = atDepth(EXPECTED_MAX_DEPTH)
        validateVault(allowed)
        assertEquals(allowed, migrateVault(jsonBytes(allowed.toJsonObject()).decodeToString()))
        val rejectedDepth = EXPECTED_MAX_DEPTH + 1
        val tooDeep = atDepth(rejectedDepth)
        assertVaultError(TREE_DEPTH_ERROR) { validateVault(tooDeep) }

        var node: JsonObject = mapOf(ID_FIELD to newId(), TYPE_FIELD to NOTE_TYPE, NAME_FIELD to NOTE_NAME, CONTENT_FIELD to NOTE_CONTENT)
        repeat(rejectedDepth) {
            node = mapOf(ID_FIELD to newId(), TYPE_FIELD to FOLDER_TYPE, NAME_FIELD to FOLDER_NAME, CHILDREN_FIELD to listOf(node))
        }
        val root = emptyVault().toJsonObject().getValue(NOTES_FIELD).jsonObject() + (CHILDREN_FIELD to listOf(node))
        val raw = emptyVault().toJsonObject() + (NOTES_FIELD to root)
        assertVaultError(TREE_DEPTH_ERROR) { migrateVault(jsonBytes(raw).decodeToString()) }
    }

    @Test
    fun validatesEmptyAndOverlappingPassphraseSeparators() {
        val shortest = WORDS.minBy(String::length).replaceFirstChar(Char::uppercaseChar)
        val longest = WORDS.maxBy(String::length).replaceFirstChar(Char::uppercaseChar)
        val noSeparator = account(
            PHRASE, mapOf(WORD_COUNT_KEY to PHRASE_WORDS, SEPARATOR_KEY to ""), "$shortest$longest$shortest$PHRASE_SUFFIX",
        )
        validateVault(vaultWith(noSeparator))
        val overlapping = account(
            PHRASE,
            mapOf(WORD_COUNT_KEY to PHRASE_WORDS, SEPARATOR_KEY to OVERLAPPING_SEPARATOR, CAPITALIZE_KEY to false, APPEND_NUMBER_KEY to false),
            listOf("clover", "reed", "dove").joinToString(OVERLAPPING_SEPARATOR),
        )
        validateVault(vaultWith(overlapping))
        val emojiSeparator = overlapping.copy(
            config = overlapping.config + (SEPARATOR_KEY to "🔑"), password = "clover🔑reed🔑dove",
        )
        validateVault(vaultWith(emojiSeparator))
        assertVaultError(STORED_PASSWORD_ERROR) { validateVault(vaultWith(noSeparator.copy(password = shortest + PHRASE_SUFFIX))) }
        assertVaultError(STORED_PASSWORD_ERROR) { validateVault(vaultWith(overlapping.copy(password = "cloverrreedrdovex"))) }
    }

    @Test
    fun validatesAccountRecipesWithUnicodeAndLargeVersions() {
        val version = BigInteger("100000000000000000000000001")
        val pattern = account(PATTERN, mapOf(PATTERN_KEY to "🔑S", CUSTOM_SYMBOLS_KEY to TEST_TUBE), "🔑🧪").copy(version = version)
        val vault = vaultWith(pattern)
        validateVault(vault)
        assertEquals(vault, migrateVault(jsonBytes(vault.toJsonObject()).decodeToString()))
        assertVaultError(STORED_PASSWORD_ERROR) { validateVault(vaultWith(pattern.copy(password = "🔑☕"))) }
        assertVaultError(STORED_PASSWORD_ERROR) {
            validateVault(vaultWith(account(PIN, mapOf(NO_REPEATS_KEY to true), "113456")))
        }
        assertVaultError(STORED_PASSWORD_ERROR) {
            validateVault(vaultWith(account(PASSWORD, mapOf(LENGTH_KEY to SHORT_PASSWORD_LENGTH), PASSWORD_WITHOUT_LOWERCASE)))
        }
        assertVaultError(STORED_PASSWORD_ERROR) {
            validateVault(vaultWith(account(PASSWORD, mapOf(LENGTH_KEY to WRAPPING_PASSWORD_LENGTH), PASSWORD_WITHOUT_LOWERCASE)))
        }
    }

    @Test
    fun enforcesTreeRootsNamesAndLowercaseRfcVersionFourIdentifiers() {
        val id = "abcdef00-0000-4000-8000-000000000001"
        val valid = account(PIN, emptyMap(), VALID_TEST_PIN).copy(id = id)
        val vault = vaultWith(valid)
        val generatedId = UUID.fromString(newId())
        assertEquals(UUID_RANDOM_VERSION, generatedId.version())
        assertEquals(UUID_RFC_VARIANT, generatedId.variant())
        assertEquals(generatedId.toString().lowercase(), generatedId.toString())
        assertVaultError("Invalid Accounts root.") {
            validateVault(vault.copy(accounts = vault.accounts.copy(name = ACCOUNTS_FIELD)))
        }
        assertVaultError("Invalid Notes root.") {
            validateVault(vault.copy(notes = vault.notes.copy(id = id)))
        }
        validateVault(vaultWith(valid.copy(id = id.uppercase())))
        for (invalid in listOf(id.replace("-4", "-5"), id.replace("-8", "-c"), id.dropLast(1))) {
            assertVaultError(INVALID_ITEM_ID) { validateVault(vaultWith(valid.copy(id = invalid))) }
        }
        assertVaultError(DUPLICATE_ITEM_ID) {
            validateVault(vaultWith(valid, FolderNode(id.uppercase(), "Duplicate")))
        }
        val sameIdOtherTree = vault.copy(notes = vault.notes.copy(children = listOf(NoteNode(id, NOTE_NAME, ""))))
        validateVault(sameIdOtherTree)
        assertVaultError(TREE_NAME_REQUIRED) {
            validateVault(vault.copy(notes = vault.notes.copy(children = listOf(NoteNode(id, " \u0085\u00a0", "")))))
        }
        assertVaultError(PRESET_NAME_REQUIRED) {
            validateVault(vault.copy(presets = listOf(PresetItem("\u2007", PIN, emptyMap()))))
        }
        assertVaultError(INVALID_TREE_ITEM_TYPE) {
            validateVault(vault.copy(notes = vault.notes.copy(children = listOf(valid))))
        }
    }

    @Test
    fun preservesUnknownFieldsAndRejectsMalformedVaultText() {
        val vault = vaultWith(account(PIN, emptyMap(), VALID_TEST_PIN))
        val raw = vault.toJsonObject()
        val extended = raw + ("unrecognized" to listOf(null, true))
        assertEquals(extended, readVault(extended).toJsonObject())
        assertVaultError(INVALID_TEXT_FIELD) { validateVault(raw + (SAVED_KEY2_FIELD to null)) }
        assertVaultError(INVALID_UTF8_TEXT) { validateVault(vault.copy(identifiers = listOf(UNPAIRED_SURROGATE))) }
        val accounts = raw[ACCOUNTS_FIELD].jsonObject()
        val entry = (accounts[CHILDREN_FIELD] as List<*>).single().jsonObject()
        fun validateEntry(fields: JsonObject) {
            validateVault(raw + (ACCOUNTS_FIELD to (accounts + (CHILDREN_FIELD to listOf(fields)))))
        }
        validateEntry(entry + ("other" to ""))
        assertVaultError(INVALID_CUSTOM_FIELD_LIST) { validateEntry(entry + (CUSTOM_FIELDS_FIELD to "bad")) }
        assertVaultError(INVALID_CUSTOM_FIELD) {
            validateEntry(entry + (CUSTOM_FIELDS_FIELD to listOf(mapOf(KEY_FIELD to ""))))
        }
        assertVaultError(INVALID_UTF8_TEXT) {
            migrateVault(
                """{"identifiers":[],"accounts":{"id":"root","name":"Accounts","type":"folder","children":[]},"notes":{"id":"root","name":"Notes","type":"folder","children":[]},"presets":[],"saved_key2":"\ud800"}""",
            )
        }
    }

    @Test
    fun migratesPreviousTreeAccountsAndPrefersExistingNotes() {
        val vault = vaultWith(account(PIN, emptyMap(), VALID_TEST_PIN))
        val raw = vault.toJsonObject()
        val accounts = raw[ACCOUNTS_FIELD].jsonObject()
        val base = (accounts[CHILDREN_FIELD] as List<*>).single().jsonObject() - NOTE_FIELD
        val folder = mapOf(
            ID_FIELD to newId(), TYPE_FIELD to FOLDER_TYPE, NAME_FIELD to "Older accounts",
            CHILDREN_FIELD to listOf(
                base,
                base + mapOf(ID_FIELD to newId(), LEGACY_HINT_FIELD to LEGACY_NOTE_HINT),
                base + mapOf(ID_FIELD to newId(), LEGACY_HINT_FIELD to INVALID_LEGACY_HINT, NOTE_FIELD to CURRENT_NOTE),
            ),
        )
        val previous = (raw - SETTINGS_FIELD - KEY2_PROFILES_FIELD) + (ACCOUNTS_FIELD to (accounts + (CHILDREN_FIELD to listOf(folder))))
        assertVaultError(INVALID_ACCOUNT_FIELDS) { validateVault(previous) }
        val migrated = migrateVault(jsonBytes(previous).decodeToString())
        assertEquals("", migrated.savedKey2)
        val children = (migrated.accounts.children.single() as FolderNode).children
        assertEquals(listOf("", LEGACY_NOTE_HINT, CURRENT_NOTE), children.map { (it as AccountNode).note })
        validateVault(migrated)
    }

    @Test
    fun migratesLegacyFlatVaultsAndRetainsExistingRecipeVersions() {
        val oldAccount = mapOf(
            ID_FIELD to newId(), LABEL_FIELD to SAMPLE_LABEL, LEGACY_EMAIL_FIELD to SAMPLE_IDENTIFIER,
            VERSION_KEY to LEGACY_VERSION, LENGTH_KEY to STANDARD_PASSWORD_LENGTH,
            LEGACY_RULES_FIELD to POOLS.keys.associateWith { true }, PASSWORD_FIELD to "LIr!LjptMS+ENK0H",
        )
        val legacy = mapOf(LEGACY_EMAILS_FIELD to listOf(SAMPLE_IDENTIFIER), NOTES_FIELD to FLAT_NOTE, ACCOUNTS_FIELD to listOf(oldAccount))
        val migrated = migrateVault(jsonBytes(legacy).decodeToString())
        assertEquals(listOf(SAMPLE_IDENTIFIER), migrated.identifiers)
        assertEquals("", migrated.savedKey2)
        val note = migrated.notes.children.single() as NoteNode
        assertEquals(IMPORTED_NOTE_NAME, note.name)
        assertEquals(FLAT_NOTE, note.content)
        val account = migrated.accounts.children.single() as AccountNode
        assertEquals(oldAccount[ID_FIELD], account.id)
        assertEquals(oldAccount[LEGACY_EMAIL_FIELD], account.identifier)
        assertEquals(LEGACY_VERSION, account.version)
        assertEquals(DEFAULTS[PASSWORD], account.config)
        assertEquals(oldAccount[PASSWORD_FIELD], account.password)
        assertEquals("", account.note)
        assertEquals(emptyList<CustomField>(), account.customFields)
        assertEquals(account.password, generateSecret(SAMPLE_GENERATOR_KEY, account.label, account.identifier, account.version, account.mode, account.config))
        validateVault(migrated)

        val existingNoteTree = migrated.toJsonObject()[NOTES_FIELD]
        assertEquals(
            migrated, migrateVault(jsonBytes(legacy + (NOTES_FIELD to existingNoteTree)).decodeToString()),
        )
        assertVaultError(INVALID_LEGACY_ACCOUNT_LIST) { migrateVault(jsonBytes(legacy + (ACCOUNTS_FIELD to 0)).decodeToString()) }
        assertVaultError(INVALID_LEGACY_ACCOUNT_FIELDS) {
            migrateVault(jsonBytes(legacy + (ACCOUNTS_FIELD to listOf(oldAccount - LEGACY_EMAIL_FIELD))).decodeToString())
        }
        assertVaultError(INVALID_LEGACY_RULES) {
            migrateVault(jsonBytes(legacy + (ACCOUNTS_FIELD to listOf(oldAccount + (LEGACY_RULES_FIELD to emptyMap<String, Boolean>())))).decodeToString())
        }
    }

    private fun account(mode: String, config: Map<String, Any>, password: String): AccountNode =
        AccountNode(newId(), TEST_ACCOUNT_LABEL, "", INITIAL_VERSION, mode, config, password)

    private fun vaultWith(vararg children: TreeNode): VaultData {
        val vault = emptyVault()
        return vault.copy(accounts = vault.accounts.copy(children = children.toList()))
    }

}
