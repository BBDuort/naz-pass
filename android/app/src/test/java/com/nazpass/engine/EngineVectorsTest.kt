package com.nazpass.engine

import java.io.File
import java.security.MessageDigest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

internal typealias JsonObject = Map<String, Any?>

@Suppress("UNCHECKED_CAST")
internal fun Any?.jsonObject(): JsonObject = this as JsonObject

internal val vectors: JsonObject by lazy {
    val path = requireNotNull(System.getProperty("nazpass.vectors"))
    VaultJson.parse(File(path).readBytes()).jsonObject()
}

internal fun jsonBytes(value: Any?): ByteArray = VaultJson.encode(value)

internal fun sha256Hex(value: String): String = MessageDigest.getInstance("SHA-256")
    .digest(value.toByteArray(Charsets.UTF_8))
    .joinToString("") { (it.toInt() and 0xff).toString(16).padStart(2, '0') }

internal fun assertVaultError(message: String, action: () -> Unit) {
    assertEquals(message, assertThrows(VaultError::class.java) { action() }.message)
}

class EngineVectorsTest {
    @Test
    fun wordlistMatchesTheSharedMapping() {
        val expected = vectors["wordlist"].jsonObject()
        assertEquals(256, WORDS.size)
        assertEquals(expected["count"], WORDS.size)
        assertEquals(256, WORDS.toSet().size)
        assertTrue(WORDS.all(Regex("^[a-z]{4,7}$")::matches))
        val samples = expected["samples"].jsonObject()
        assertEquals(setOf("0", "127", "255"), samples.keys)
        for ((index, word) in samples) assertEquals(word, WORDS[index.toInt()])
        val digest = sha256Hex(WORDS.joinToString("\n"))
        assertEquals("5b766362edcd6cecf532cd3b4a118b91516118422b40e195fab3bc217083827f", digest)
        assertEquals(expected["sha256"], digest)
    }

    @Test
    fun allFingerprintVectorsMatchForStringsAndCharArrays() {
        val cases = vectors["fingerprints"] as List<*>
        assertEquals(3, cases.size)
        for (case in cases.map { it.jsonObject() }) {
            val key = case["key2"] as String
            assertEquals(case["expected_fingerprint"], fingerprint(key))
            assertEquals(case["expected_fingerprint"], fingerprint(key.toCharArray()))
        }
    }

    @Test
    fun allGeneratorAndEntropyVectorsMatch() {
        val cases = vectors["generator_vectors"] as List<*>
        assertEquals(13, cases.size)
        var legacyCount = 0
        for (case in cases.map { it.jsonObject() }) {
            val name = case["name"] as String
            val input = case["input"].jsonObject()
            assertEquals(name, case["expected_secret"], generate(input))
            assertEquals(name, case["expected_secret"], generate(input, useCharArray = true))
            val entropy = estimateEntropy(input["mode"], input["config"])
            val expectedEntropy = case["expected_entropy"].jsonObject()
            assertEquals(name, (expectedEntropy["bits"] as Number).toDouble(), entropy.bits, 1e-12)
            assertEquals(name, expectedEntropy["summary"], entropy.summary)
            val legacy = case["legacy_generate_password_input"]?.jsonObject()
            if (legacy != null) {
                legacyCount++
                assertEquals(
                    name, case["expected_secret"],
                    generatePassword(
                        legacy["key2"] as String, legacy["label"] as String, legacy["email"] as String,
                        legacy["version"] as Number, legacy["length"] as Int, legacy["rules"],
                    ),
                )
            }
        }
        assertEquals(1, legacyCount)
    }

    @Test
    fun allValidationVectorsReportTheDesktopErrors() {
        val cases = vectors["validation_errors"] as List<*>
        assertEquals(8, cases.size)
        for (case in cases.map { it.jsonObject() }) {
            val name = case["name"] as String
            val input = case["input"].jsonObject()
            val generateError = assertThrows(name, VaultError::class.java) { generate(input) }
            val entropyError = assertThrows(name, VaultError::class.java) {
                estimateEntropy(input["mode"], input["config"])
            }
            assertEquals(name, case["expected_error_type"], generateError.javaClass.simpleName)
            assertEquals(name, case["expected_generate_error"], generateError.message)
            assertEquals(name, case["expected_entropy_error"], entropyError.message)
        }
    }

    @Test
    fun incorrectJsonSettingTypesAndUnknownKeysAreRejected() {
        val invalidSettings = listOf(
            Triple("password", """{"length":true}""", "Invalid setting for length."),
            Triple("password", """{"length":16.0}""", "Invalid setting for length."),
            Triple("password", """{"upper":1}""", "Invalid setting for upper."),
            Triple("pattern", """{"pattern":null}""", "Invalid setting for pattern."),
            Triple("pin", """{"extra":true}""", "Invalid generator settings."),
            Triple("pin", "[]", "Invalid generator settings."),
            Triple("pin", """{"length":999999999999999999999}""", "PIN length must be an integer from 4 to 12."),
        )
        for ((mode, json, message) in invalidSettings) {
            val config = VaultJson.parse(json)
            assertVaultError(message) { estimateEntropy(mode, config) }
            assertVaultError(message) { generateSecret("key", "", "", 1, mode, config) }
        }
        assertVaultError("Unknown generator mode.") { estimateEntropy(1) }
        assertVaultError("Version must be a positive integer.") { generateSecret("key", "", "", true, "pin") }
        assertVaultError("Enter Key 2 to generate a password.") { generateSecret("", "", "", 1, "pin") }
        assertVaultError("Supply all four character rules.") { generatePassword("key", "", "", 1, 16, emptyMap<String, Boolean>()) }
    }

    @Test
    fun unpairedSurrogatesAreRejectedAndNulIsValidUtf8() {
        val invalid = "\uD800"
        val message = "Invalid UTF-8 text in vault."
        assertVaultError(message) { fingerprint(invalid) }
        assertVaultError(message) { fingerprint(invalid.toCharArray()) }
        assertVaultError(message) { generateSecret(invalid.toCharArray(), "", "", 1, "pin") }
        assertVaultError(message) { generateSecret("key", invalid, "", 1, "pin") }
        assertVaultError(message) { generateSecret("key", "", invalid, 1, "pin") }
        assertVaultError(message) { estimateEntropy("pattern", mapOf("custom_symbols" to invalid)) }
        assertEquals("561726", generateSecret("\u0000", "", "", 1, "pin"))
    }

    @Test
    fun widePoolsUseTheFullStreamAndPatternsUseUnicodeCodePoints() {
        val symbols = codePointString(IntArray(512) { 0x400 + it })
        val wide = generateSecret(
            "sample key 2", "fb", "a@gmail.com", 1, "password",
            mapOf("length" to 64, "upper" to false, "lower" to false, "digits" to false, "custom_symbols" to symbols),
        )
        assertEquals("c27cc8309423c54efa9adbf409b8b19c3ac5fe9a38df44dbaa28f5a14544cd95", sha256Hex(wide))
        val config = mapOf("pattern" to "🧪S☕S🔑", "custom_symbols" to "🧪☕🔑☕", "exclude_chars" to "☕")
        assertEquals("🧪🔑☕🧪🔑", generateSecret("sample key 2", "fb", "a@gmail.com", 1, "pattern", config))
        assertEquals(EntropyEstimate(2.0, "2 generated positions"), estimateEntropy("pattern", config))
        val longPattern = mapOf("pattern" to "🧪".repeat(63) + "d")
        assertEquals("1 generated positions", estimateEntropy("pattern", longPattern).summary)
    }

    @Test
    fun startingLetterReplacementPreservesReservedSlots() {
        val config = mapOf(
            "length" to 4, "lower" to false, "symbols" to false, "min_upper" to 0, "min_digits" to 3,
            "start_with_letter" to true, "exclude_chars" to UPPER.drop(1),
        )
        assertEquals("A281", generateSecret("sample key 2", "fb", "a@gmail.com", 1, "password", config))
    }

    private fun generate(input: JsonObject, useCharArray: Boolean = false): String {
        val key2 = input["key2"] as String
        return if (useCharArray) {
            generateSecret(key2.toCharArray(), input["label"], input["identifier"], input["version"], input["mode"], input["config"])
        } else {
            generateSecret(key2, input["label"], input["identifier"], input["version"], input["mode"], input["config"])
        }
    }
}
