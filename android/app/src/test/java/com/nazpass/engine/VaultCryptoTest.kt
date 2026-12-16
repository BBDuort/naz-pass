package com.nazpass.engine

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.math.BigInteger
import java.util.Base64
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class VaultCryptoTest {
    @get:Rule
    val directory = TemporaryFolder()

    private val fixture = vectors["vault_round_trip"].jsonObject()
    private val key = fixture["key1"] as String
    private val envelope = fixture["envelope"].jsonObject()
    private val expected = readVault(fixture["decrypted_vault"]).toJsonObject()
    private val encoder = Base64.getEncoder()
    private val decoder = Base64.getDecoder()

    @Test
    fun decryptsTheDesktopVaultAndWritesCompactUtf8() {
        val vault = VaultCrypto.loadVault(jsonBytes(envelope), key)
        assertEquals(expected, vault.toJsonObject())
        val encoded = VaultCrypto.saveVault(key.toCharArray(), vault)
        val text = encoded.toString(Charsets.UTF_8)
        val fields = VaultJson.parse(encoded).jsonObject()
        assertEquals(setOf(SALT_FIELD, IV_FIELD, DATA_FIELD), fields.keys)
        assertEquals("""{"salt":"${fields["salt"]}","iv":"${fields["iv"]}","data":"${fields["data"]}"}""", text)
        val plaintext = decryptIndependently(fields, key).toString(Charsets.UTF_8)
        assertTrue(plaintext.startsWith("""{"identifiers":["dev@example.test","用户-💌@example.test","café-login"]"""))
        assertTrue(plaintext.contains("À vérifier ✅\\nAndroid / Windows\\n確認済み 🔒"))
        assertEquals(expected, VaultJson.parse(plaintext))
        assertEquals(vault, VaultCrypto.loadVault(encoded, key))
    }

    @Test
    fun loadsAndReencryptsVaultsFromBothPlatformsWithWorkingKey2() {
        val fixture = vectors["recipe_vault_round_trip"].jsonObject()
        val key1 = fixture["key1"] as String
        val originalPayload = fixture["decrypted_vault"].jsonObject()
        val expected = readVault(originalPayload).toJsonObject()
        val envelopes = fixture["envelopes"].jsonObject()
        assertEquals(setOf("pc", "android"), envelopes.keys)
        for ((platform, raw) in envelopes) {
            val envelope = raw.jsonObject()
            val original = jsonBytes(envelope)
            assertEquals(platform, originalPayload, VaultJson.parse(decryptIndependently(envelope, key1)))
            val vault = VaultCrypto.loadVault(original, key1)
            assertEquals(platform, expected, vault.toJsonObject())
            assertVaultError(INCORRECT_VAULT_KEY) { VaultCrypto.loadVault(original, vault.savedKey2) }
            val accounts = vault.accounts.children.filterIsInstance<AccountNode>()
            assertEquals(DEFAULTS.keys, accounts.map { it.mode }.toSet())
            for (account in accounts) {
                assertEquals(FRAMED_DERIVATION, account.derivation)
                assertEquals(account.password, generateSecret(vault.savedKey2, account.label, account.identifier, account.version,
                    account.mode, account.config, account.derivation))
            }
            val saved = VaultCrypto.saveVault(key1, vault)
            assertFalse(original.contentEquals(saved))
            val replacement = VaultJson.parse(saved).jsonObject()
            assertEquals(setOf(SALT_FIELD, IV_FIELD, DATA_FIELD), replacement.keys)
            val plaintext = decryptIndependently(replacement, key1)
            assertArrayEquals(jsonBytes(vault.toJsonObject()), plaintext)
            assertEquals(platform, expected, VaultJson.parse(plaintext))
            assertEquals(vault, VaultCrypto.loadVault(saved, key1))
        }
    }

    @Test
    fun migratesAndResavesSharedEncryptedLegacyVaults() {
        val cases = (vectors["schema_migrations"] as List<*>).map { it.jsonObject() }
        assertEquals(setOf("flat_vault", "key2_hint", "v3_1_saved_key2"), cases.map { it[NAME_FIELD] }.toSet())
        for (case in cases) {
            val key1 = case["key1"] as String
            val source = directory.newFile(case[NAME_FIELD] as String)
            val original = jsonBytes(case["envelope"])
            source.writeBytes(original)
            val migrated = VaultCrypto.loadVault(source, key1)
            assertArrayEquals(original, source.readBytes())
            val expected = readVault(case["decrypted_vault"])
            val normalized = if (case["imported_note"] == true) {
                val note = migrated.notes.children.single() as NoteNode
                assertEquals(4, UUID.fromString(note.id).version())
                val expectedId = expected.notes.children.single().id
                migrated.copy(notes = migrated.notes.copy(children = listOf(note.copy(id = expectedId))))
            } else migrated
            assertEquals(case[NAME_FIELD].toString(), expected, normalized)
            VaultCrypto.saveVault(source, key1, migrated)
            assertEquals(migrated, VaultCrypto.loadVault(source, key1))
            val replacement = VaultJson.parse(source.readBytes()).jsonObject()
            assertEquals(migrated.toJsonObject(), VaultJson.parse(decryptIndependently(replacement, key1)))
        }
    }

    @Test
    fun rejectsWrongKeysAndTamperedCiphertextOrTag() {
        val incorrect = INCORRECT_VAULT_KEY
        assertVaultError(incorrect) { VaultCrypto.loadVault(jsonBytes(envelope), "wrong key") }
        val data = decoder.decode(envelope[DATA_FIELD] as String)
        for (index in listOf(0, data.lastIndex)) {
            val tampered = data.copyOf()
            tampered[index] = (tampered[index].toInt() xor 1).toByte()
            val changed = envelope + (DATA_FIELD to encoder.encodeToString(tampered))
            assertVaultError(incorrect) { VaultCrypto.loadVault(jsonBytes(changed), key) }
        }
    }

    @Test
    fun rejectsDuplicateFieldsBeforeAndAfterDecryption() {
        val duplicate = DUPLICATE_JSON_FIELD
        val text = jsonBytes(envelope).toString(Charsets.UTF_8)
        val outer = text.replaceFirst("{", """{"sa\u006ct":"unused",""")
        assertVaultError(duplicate) { VaultCrypto.loadVault(outer.toByteArray(), key) }
        val inner = """{"identifiers":[],"accounts":{"id":"root","\u0069d":"root"}}"""
        val encrypted = encryptIndependently(inner.toByteArray(), key)
        assertVaultError(duplicate) { VaultCrypto.loadVault(encrypted, key) }
    }

    @Test
    fun rejectsMalformedEnvelopeFieldsBase64LengthsAndJson() {
        val invalidFile = INVALID_VAULT_FILE
        val invalidLength = INVALID_ENVELOPE_LENGTH
        val wrongFields = INVALID_ENVELOPE_FIELDS
        assertVaultError(wrongFields) { VaultCrypto.loadVault(jsonBytes(envelope - IV_FIELD), key) }
        assertVaultError(wrongFields) { VaultCrypto.loadVault(jsonBytes(envelope + ("extra" to "")), key) }
        assertVaultError(wrongFields) { VaultCrypto.loadVault("[]".toByteArray(), key) }
        for (invalid in listOf("!!!!", "AA", "AAAA====", "AA= ", "AA-_", "0é==", null, 1)) {
            assertVaultError(invalidFile) { VaultCrypto.loadVault(jsonBytes(envelope + (SALT_FIELD to invalid)), key) }
        }
        assertVaultError(invalidFile) { VaultCrypto.loadVault(jsonBytes(envelope + (IV_FIELD to "${envelope[IV_FIELD]}====")), key) }
        for ((field, size) in listOf(
            SALT_FIELD to VaultCrypto.SALT_BYTES - 1,
            SALT_FIELD to VaultCrypto.SALT_BYTES + 1,
            IV_FIELD to VaultCrypto.IV_BYTES - 1,
            IV_FIELD to VaultCrypto.IV_BYTES + 1,
            DATA_FIELD to VaultCrypto.AUTH_TAG_BYTES - 1,
        )) {
            val changed = envelope + (field to encoder.encodeToString(ByteArray(size)))
            assertVaultError(invalidLength) { VaultCrypto.loadVault(jsonBytes(changed), key) }
        }
        for (badJson in listOf("{", """{"salt":NaN}""", """{"salt":""} {}""", """{"salt":"",}""")) {
            assertVaultError(invalidFile) { VaultCrypto.loadVault(badJson.toByteArray(), key) }
        }
        assertVaultError(invalidFile) { VaultCrypto.loadVault(byteArrayOf(0xc3.toByte()), key) }
        val invalidUtf8 = encryptIndependently(byteArrayOf(0xff.toByte()), key)
        assertVaultError(invalidFile) { VaultCrypto.loadVault(invalidUtf8, key) }
    }

    @Test
    fun supportsKeysThatContainArbitraryDesktopBytes() {
        val rawKey = byteArrayOf(0, -1, -2, -128, 114, 97, 119)
        val desktopEnvelope = """
            {"$SALT_FIELD":"AAECAwQFBgcICQoLDA0ODw==","$IV_FIELD":"AAECAwQFBgcICQoL","$DATA_FIELD":"VJe99Uv1UpKVqOzByql0Uzu3tPqvI72n4adMWDl/ECJiiDZ/se9p2rjC+0+4wWR1bnSsG4Y/YQk2VgAi/7Uxu/KfaRUiDkZzheGBg+V9dEr6znbYVwIEW96Z7epFCF2OxovFtxGdh1GBThj8ttS/ouEC4PEOeUaHNEeBKqRL4G6Q3Gn/P19UMzn3SE5YhHeKv2FISa2ziNF30QpLSzmFN2L/xePXeC1K10fh0pzKhsl7ETIw9NT896lYL4k9pQ4Q+iIyxKDiIn/ucgs="}
        """.trimIndent()
        assertEquals(emptyVault(), VaultCrypto.loadVault(desktopEnvelope.toByteArray(), rawKey))
        val received = VaultCrypto.saveVault(key.encodeToByteArray(), emptyVault())
        assertEquals(emptyVault(), VaultCrypto.loadVault(received, key))
    }

    @Test
    fun rejectsEmptyAndMalformedVaultKeys() {
        val message = MISSING_VAULT_KEY
        assertVaultError(message) { VaultCrypto.loadVault(jsonBytes(envelope), "") }
        assertVaultError(message) { VaultCrypto.saveVault(ByteArray(0), emptyVault()) }
        assertVaultError(INVALID_UTF8_TEXT) { VaultCrypto.saveVault(charArrayOf('\uD800'), emptyVault()) }
    }

    @Test
    fun supportsCallerOwnedStreamsAndReportsStreamErrors() {
        var outputClosed = false
        val output = object : ByteArrayOutputStream() {
            override fun close() {
                outputClosed = true
                super.close()
            }
        }
        VaultCrypto.saveVault(output, key, emptyVault())
        assertFalse(outputClosed)
        var inputClosed = false
        val input = object : ByteArrayInputStream(output.toByteArray()) {
            override fun close() {
                inputClosed = true
                super.close()
            }
        }
        assertEquals(emptyVault(), VaultCrypto.loadVault(input, key))
        assertFalse(inputClosed)
        val brokenInput = object : InputStream() {
            override fun read(): Int = throw IOException("private input path")
        }
        val brokenOutput = object : OutputStream() {
            override fun write(b: Int) = throw IOException("private output path")
        }
        assertVaultError(VAULT_READ_ERROR) { VaultCrypto.loadVault(brokenInput, key) }
        assertVaultError(SAVE_ERROR) { VaultCrypto.saveVault(brokenOutput, key, emptyVault()) }
    }

    @Test
    fun replacesFilesAtomicallyAndCleansUpFailedRenames() {
        val target = directory.newFile(VAULT_FILE_NAME)
        val original = jsonBytes(envelope)
        target.writeBytes(original)
        val invalid = emptyVault().copy(savedKey2 = UNPAIRED_SURROGATE)
        assertVaultError(INVALID_UTF8_TEXT) { VaultCrypto.saveVault(target, key, invalid) }
        val oversizedVersion = AccountNode(
            newId(), "Example", "", BigInteger.TEN.pow(MAX_DECIMAL_DIGITS), PIN, emptyMap(), VALID_TEST_PIN,
        )
        val empty = emptyVault()
        val oversizedVault = empty.copy(accounts = empty.accounts.copy(children = listOf(oversizedVersion)))
        assertVaultError(SAVE_ERROR) { VaultCrypto.saveVault(target, key, oversizedVault) }
        assertArrayEquals(original, target.readBytes())
        VaultCrypto.saveVault(target, key, emptyVault())
        assertEquals(emptyVault(), VaultCrypto.loadVault(target, key))
        val blockedTarget = directory.newFolder(BLOCKED_DIRECTORY)
        File(blockedTarget, BLOCKED_CHILD).writeText(BLOCKED_CHILD_TEXT)
        assertVaultError(SAVE_ERROR) { VaultCrypto.saveVault(blockedTarget, key, emptyVault()) }
        assertEquals(BLOCKED_CHILD_TEXT, File(blockedTarget, BLOCKED_CHILD).readText())
        assertEquals(setOf(VAULT_FILE_NAME, BLOCKED_DIRECTORY), directory.root.list()!!.toSet())
        assertVaultError(VAULT_READ_ERROR) {
            VaultCrypto.loadVault(File(directory.root, "missing"), key)
        }
        assertVaultError(SAVE_ERROR) {
            VaultCrypto.saveVault(File(directory.root, "private\u0000path"), key, emptyVault())
        }
    }

    private fun decryptIndependently(fields: JsonObject, password: String): ByteArray {
        val salt = decoder.decode(fields[SALT_FIELD] as String)
        val iv = decoder.decode(fields[IV_FIELD] as String)
        val data = decoder.decode(fields[DATA_FIELD] as String)
        return cipher(Cipher.DECRYPT_MODE, password, salt, iv).doFinal(data)
    }

    private fun encryptIndependently(plaintext: ByteArray, password: String): ByteArray {
        val salt = ByteArray(VaultCrypto.SALT_BYTES) { it.toByte() }
        val iv = ByteArray(VaultCrypto.IV_BYTES) { it.toByte() }
        val data = cipher(Cipher.ENCRYPT_MODE, password, salt, iv).doFinal(plaintext)
        return jsonBytes(mapOf(SALT_FIELD to salt, IV_FIELD to iv, DATA_FIELD to data).mapValues {
            encoder.encodeToString(it.value)
        })
    }

    private fun cipher(mode: Int, password: String, salt: ByteArray, iv: ByteArray): Cipher {
        val spec = PBEKeySpec(
            password.toCharArray(),
            salt,
            VaultCrypto.PBKDF2_ITERATIONS,
            VaultCrypto.AES_KEY_BYTES * Byte.SIZE_BITS,
        )
        val key = SecretKeyFactory.getInstance(PBKDF2_ALGORITHM).generateSecret(spec).encoded
        return Cipher.getInstance(AES_GCM_TRANSFORMATION).apply {
            init(mode, SecretKeySpec(key, AES_ALGORITHM), GCMParameterSpec(VaultCrypto.AUTH_TAG_BYTES * Byte.SIZE_BITS, iv))
        }
    }

    private companion object {
        const val SAVE_ERROR = VAULT_SAVE_ERROR
        const val VAULT_FILE_NAME = "vault.json"
        const val BLOCKED_DIRECTORY = "blocked-directory"
        const val BLOCKED_CHILD = "child.txt"
        const val BLOCKED_CHILD_TEXT = "preserve"
    }
}
