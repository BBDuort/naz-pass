package com.nazpass.engine

import java.io.File
import java.security.MessageDigest
import java.util.HexFormat
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

internal typealias JsonObject = Map<String, Any?>

internal const val SAMPLE_GENERATOR_KEY = "sample key 2"
internal const val SAMPLE_LABEL = "fb"
internal const val SAMPLE_IDENTIFIER = "a@gmail.com"
internal const val UNPAIRED_SURROGATE = "\uD800"
internal const val INITIAL_VERSION = 1
internal const val TEST_TUBE = "🧪"
private const val TEST_KEY = "key"
private const val VECTOR_INPUT_FIELD = "input"
private const val EXPECTED_SECRET_FIELD = "expected_secret"
private const val EXPECTED_FINGERPRINT_FIELD = "expected_fingerprint"
private const val GENERATOR_KEY_FIELD = "key2"
private const val WORDLIST_SIZE = 256
private const val FINGERPRINT_VECTOR_COUNT = 3
private const val VALIDATION_VECTOR_COUNT = 9
private const val ENTROPY_TOLERANCE = 1e-12
private const val INVALID_LENGTH_TYPE = "Invalid setting for length."
private const val WIDE_POOL_SIZE = 512
private const val WIDE_POOL_FIRST_CODE_POINT = 0x400
private const val MAX_PASSWORD_LENGTH = 64
private const val RESERVED_PASSWORD_LENGTH = 4
private const val RESERVED_DIGITS = 3
private const val GENERATED_POSITIONS = 2
private const val WORDLIST_MIDPOINT_SAMPLE = 127

@Suppress("UNCHECKED_CAST")
internal fun Any?.jsonObject(): JsonObject = this as JsonObject

internal val vectors: JsonObject by lazy {
    val path = requireNotNull(System.getProperty("nazpass.vectors"))
    VaultJson.parse(File(path).readBytes()).jsonObject()
}

internal fun jsonBytes(value: Any?): ByteArray = VaultJson.encode(value)

private fun sha256Hex(value: String): String = HexFormat.of().formatHex(
    MessageDigest.getInstance(SHA_256).digest(value.toByteArray(Charsets.UTF_8)),
)

internal fun assertVaultError(message: String, action: () -> Unit) {
    assertEquals(message, assertThrows(VaultError::class.java) { action() }.message)
}

class EngineVectorsTest {
    @Test
    fun wordlistMatchesTheSharedMapping() {
        val expected = vectors["wordlist"].jsonObject()
        assertEquals(WORDLIST_SIZE, WORDS.size)
        assertEquals(expected["count"], WORDS.size)
        assertEquals(WORDLIST_SIZE, WORDS.toSet().size)
        assertTrue(WORDS.all(Regex("^[a-z]{4,7}$")::matches))
        val samples = expected["samples"].jsonObject()
        assertEquals(setOf(0, WORDLIST_MIDPOINT_SAMPLE, WORDLIST_SIZE - 1).map(Int::toString).toSet(), samples.keys)
        for ((index, word) in samples) assertEquals(word, WORDS[index.toInt()])
        val digest = sha256Hex(WORDS.joinToString("\n"))
        assertEquals("5b766362edcd6cecf532cd3b4a118b91516118422b40e195fab3bc217083827f", digest)
        assertEquals(expected["sha256"], digest)
    }

    @Test
    fun allFingerprintVectorsMatchForStringsAndCharArrays() {
        val cases = vectors["fingerprints"] as List<*>
        assertEquals(FINGERPRINT_VECTOR_COUNT, cases.size)
        for (case in cases.map { it.jsonObject() }) {
            val key = case[GENERATOR_KEY_FIELD] as String
            assertEquals(case[EXPECTED_FINGERPRINT_FIELD], fingerprint(key))
            assertEquals(case[EXPECTED_FINGERPRINT_FIELD], fingerprint(key.toCharArray()))
        }
    }

    @Test
    fun allGeneratorAndEntropyVectorsMatch() {
        val cases = vectors["generator_vectors"] as List<*>
        val covered = mutableSetOf<Pair<String, Int>>()
        var legacyCount = 0
        for (case in cases.map { it.jsonObject() }) {
            val name = case[NAME_FIELD] as String
            val input = case[VECTOR_INPUT_FIELD].jsonObject()
            covered.add((input[MODE_FIELD] as String) to vectorDerivation(input))
            assertEquals(name, case[EXPECTED_SECRET_FIELD], generate(input))
            assertEquals(name, case[EXPECTED_SECRET_FIELD], generate(input, useCharArray = true))
            val entropy = estimateEntropy(input[MODE_FIELD], input[CONFIG_FIELD])
            val expectedEntropy = case["expected_entropy"].jsonObject()
            assertEquals(name, (expectedEntropy["bits"] as Number).toDouble(), entropy.bits, ENTROPY_TOLERANCE)
            assertEquals(name, expectedEntropy["summary"], entropy.summary)
            val legacy = case["legacy_generate_password_input"]?.jsonObject()
            if (legacy != null) {
                legacyCount++
                assertEquals(
                    name, case[EXPECTED_SECRET_FIELD],
                    generatePassword(
                        legacy[GENERATOR_KEY_FIELD] as String, legacy[LABEL_FIELD] as String, legacy[LEGACY_EMAIL_FIELD] as String,
                        legacy[VERSION_KEY] as Number, legacy[LENGTH_KEY] as Int, legacy[LEGACY_RULES_FIELD],
                    ),
                )
            }
        }
        assertEquals(DEFAULTS.keys.flatMap { mode -> listOf(mode to LEGACY_DERIVATION, mode to FRAMED_DERIVATION) }.toSet(), covered)
        assertEquals(1, legacyCount)
    }

    @Test
    fun changingAnInactiveMinimumDoesNotChangeTheOutputOrEstimate() {
        val input = (vectors["generator_vectors"] as List<*>).map { it.jsonObject() }
            .single { it[NAME_FIELD] == "password_inactive_minimum" }.getValue(VECTOR_INPUT_FIELD).jsonObject()
        val original = input[CONFIG_FIELD].jsonObject()
        val reset = original - minimumKey(UPPER_KEY)
        assertEquals(generate(input), generate(input + (CONFIG_FIELD to reset)))
        assertEquals(estimateEntropy(PASSWORD, original), estimateEntropy(PASSWORD, reset))
    }

    @Test
    fun allValidationVectorsReportTheDesktopErrors() {
        val cases = vectors["validation_errors"] as List<*>
        assertEquals(VALIDATION_VECTOR_COUNT, cases.size)
        for (case in cases.map { it.jsonObject() }) {
            val name = case[NAME_FIELD] as String
            val input = case[VECTOR_INPUT_FIELD].jsonObject()
            val generateError = assertThrows(name, VaultError::class.java) { generate(input) }
            val entropyError = assertThrows(name, VaultError::class.java) {
                estimateEntropy(input[MODE_FIELD], input[CONFIG_FIELD])
            }
            assertEquals(name, case["expected_error_type"], generateError.javaClass.simpleName)
            assertEquals(name, case["expected_generate_error"], generateError.message)
            assertEquals(name, case["expected_entropy_error"], entropyError.message)
        }
    }

    @Test
    fun incorrectJsonSettingTypesAreRejectedAndExtensionsAreIgnored() {
        val invalidSettings = listOf(
            Triple(PASSWORD, """{"$LENGTH_KEY":true}""", INVALID_LENGTH_TYPE),
            Triple(PASSWORD, """{"$LENGTH_KEY":$STANDARD_PASSWORD_LENGTH.0}""", INVALID_LENGTH_TYPE),
            Triple(PASSWORD, """{"$UPPER_KEY":1}""", "Invalid setting for upper."),
            Triple(PATTERN, """{"$PATTERN_KEY":null}""", "Invalid setting for pattern."),
            Triple(PIN, "[]", INVALID_GENERATOR_SETTINGS),
            Triple(PIN, """{"$LENGTH_KEY":999999999999999999999}""", "PIN length must be an integer from 4 to 12."),
        )
        for ((mode, json, message) in invalidSettings) {
            val config = VaultJson.parse(json)
            assertVaultError(message) { estimateEntropy(mode, config) }
            assertVaultError(message) { generateSecret(TEST_KEY, "", "", INITIAL_VERSION, mode, config) }
        }
        val extended = mapOf("extra" to listOf(null, true))
        assertEquals(estimateEntropy(PIN), estimateEntropy(PIN, extended))
        assertEquals(generateSecret(TEST_KEY, "", "", INITIAL_VERSION, PIN),
            generateSecret(TEST_KEY, "", "", INITIAL_VERSION, PIN, extended))
        assertVaultError(UNKNOWN_GENERATOR_MODE) { estimateEntropy(1) }
        assertVaultError(INVALID_VERSION) { generateSecret(TEST_KEY, "", "", true, PIN) }
        assertVaultError(MISSING_GENERATOR_KEY) { generateSecret("", "", "", INITIAL_VERSION, PIN) }
        assertVaultError(MISSING_CHARACTER_RULES) {
            generatePassword(TEST_KEY, "", "", INITIAL_VERSION, STANDARD_PASSWORD_LENGTH, emptyMap<String, Boolean>())
        }
    }

    @Test
    fun unpairedSurrogatesAreRejectedAndNulIsValidUtf8() {
        val invalid = UNPAIRED_SURROGATE
        val message = INVALID_UTF8_TEXT
        assertVaultError(message) { fingerprint(invalid) }
        assertVaultError(message) { fingerprint(invalid.toCharArray()) }
        assertVaultError(message) { generateSecret(invalid.toCharArray(), "", "", INITIAL_VERSION, PIN) }
        assertVaultError(message) { generateSecret(TEST_KEY, invalid, "", INITIAL_VERSION, PIN) }
        assertVaultError(message) { generateSecret(TEST_KEY, "", invalid, INITIAL_VERSION, PIN) }
        assertVaultError(message) { estimateEntropy(PATTERN, mapOf(CUSTOM_SYMBOLS_KEY to invalid)) }
        assertEquals("561726", generateSecret("\u0000", "", "", INITIAL_VERSION, PIN))
    }

    @Test
    fun widePoolsUseTheFullStreamAndPatternsUseUnicodeCodePoints() {
        val symbols = codePointString(IntArray(WIDE_POOL_SIZE) { WIDE_POOL_FIRST_CODE_POINT + it })
        val wide = generateSecret(
            SAMPLE_GENERATOR_KEY, SAMPLE_LABEL, SAMPLE_IDENTIFIER, INITIAL_VERSION, PASSWORD,
            mapOf(LENGTH_KEY to MAX_PASSWORD_LENGTH, UPPER_KEY to false, LOWER_KEY to false, DIGITS_KEY to false, CUSTOM_SYMBOLS_KEY to symbols),
        )
        assertEquals("c27cc8309423c54efa9adbf409b8b19c3ac5fe9a38df44dbaa28f5a14544cd95", sha256Hex(wide))
        val config = mapOf(PATTERN_KEY to "🧪S☕S🔑", CUSTOM_SYMBOLS_KEY to "🧪☕🔑☕", EXCLUDE_CHARS_KEY to "☕")
        assertEquals("🧪🔑☕🧪🔑", generateSecret(SAMPLE_GENERATOR_KEY, SAMPLE_LABEL, SAMPLE_IDENTIFIER, INITIAL_VERSION, PATTERN, config))
        assertEquals(
            EntropyEstimate(GENERATED_POSITIONS.toDouble(), "$GENERATED_POSITIONS generated positions"),
            estimateEntropy(PATTERN, config),
        )
        val longPattern = mapOf(PATTERN_KEY to TEST_TUBE.repeat(MAX_PASSWORD_LENGTH - 1) + 'd')
        assertEquals("1 generated positions", estimateEntropy(PATTERN, longPattern).summary)
    }

    @Test
    fun startingLetterReplacementPreservesReservedSlots() {
        val config = mapOf(
            LENGTH_KEY to RESERVED_PASSWORD_LENGTH, LOWER_KEY to false, SYMBOLS_KEY to false,
            minimumKey(UPPER_KEY) to 0, minimumKey(DIGITS_KEY) to RESERVED_DIGITS,
            START_WITH_LETTER_KEY to true, EXCLUDE_CHARS_KEY to UPPER.drop(1),
        )
        assertEquals("A281", generateSecret(SAMPLE_GENERATOR_KEY, SAMPLE_LABEL, SAMPLE_IDENTIFIER, INITIAL_VERSION, PASSWORD, config))
    }

    @Test
    fun framedRecipeSeparatesFieldsAndMatchesTheDesktop() {
        val label = "Café|鍵"
        val identifier = "用户-💌@example.test"
        val legacy = generateSecret(SAMPLE_GENERATOR_KEY, label, identifier, INITIAL_VERSION, PASSWORD)
        val legacyCollision = generateSecret(SAMPLE_GENERATOR_KEY, "Café", "鍵|" + identifier, INITIAL_VERSION, PASSWORD)
        assertEquals(legacy, legacyCollision)
        val framed = generateSecret(SAMPLE_GENERATOR_KEY, label, identifier, INITIAL_VERSION, PASSWORD, derivation = FRAMED_DERIVATION)
        val separate = generateSecret(SAMPLE_GENERATOR_KEY, "Café", "鍵|" + identifier, INITIAL_VERSION, PASSWORD, derivation = FRAMED_DERIVATION)
        assertEquals("L7ZRRyHG-jLkBYyF", framed)
        assertNotEquals(framed, separate)
    }

    private fun generate(input: JsonObject, useCharArray: Boolean = false): String {
        val key2 = input[GENERATOR_KEY_FIELD] as String
        val derivation = vectorDerivation(input)
        return if (useCharArray) {
            generateSecret(key2.toCharArray(), input[LABEL_FIELD], input[IDENTIFIER_FIELD], input[VERSION_KEY], input[MODE_FIELD],
                input[CONFIG_FIELD], derivation)
        } else {
            generateSecret(key2, input[LABEL_FIELD], input[IDENTIFIER_FIELD], input[VERSION_KEY], input[MODE_FIELD],
                input[CONFIG_FIELD], derivation)
        }
    }

    private fun vectorDerivation(input: JsonObject) = input[DERIVATION_FIELD] as? Int ?: LEGACY_DERIVATION
}
