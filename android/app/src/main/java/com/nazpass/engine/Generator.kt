package com.nazpass.engine

import java.math.BigInteger
import java.nio.CharBuffer
import java.security.MessageDigest
import java.util.Arrays
import java.util.Collections
import kotlin.math.log2

internal const val PASSWORD = "password"
internal const val PATTERN = "pattern"
internal const val PHRASE = "passphrase"
internal const val PIN = "pin"
const val MANUAL = "manual"
internal const val MANUAL_GENERATION_ERROR = "Manual passwords cannot be generated."
private const val MANUAL_ENTROPY_BITS = 0.0
private const val MANUAL_SUMMARY = "Manual password. Entropy unavailable."
internal const val DEFAULT_VERSION = 1
internal const val LENGTH_KEY = "length"
internal const val UPPER_KEY = "upper"
internal const val LOWER_KEY = "lower"
internal const val DIGITS_KEY = "digits"
internal const val SYMBOLS_KEY = "symbols"
internal const val CUSTOM_SYMBOLS_KEY = "custom_symbols"
internal const val EXCLUDE_CHARS_KEY = "exclude_chars"
internal const val EXCLUDE_LOOKALIKES_KEY = "exclude_lookalikes"
internal const val START_WITH_LETTER_KEY = "start_with_letter"
internal const val PATTERN_KEY = PATTERN
internal const val WORD_COUNT_KEY = "word_count"
internal const val SEPARATOR_KEY = "separator"
internal const val CAPITALIZE_KEY = "capitalize"
internal const val APPEND_NUMBER_KEY = "append_number"
internal const val NO_REPEATS_KEY = "no_repeats"
internal const val VERSION_KEY = "version"
internal const val WORD_COUNT_LABEL = "Word count"
internal const val DEFAULT_PASSWORD_LENGTH = 24
internal const val STANDARD_PASSWORD_LENGTH = 16
internal const val DEFAULT_PIN_LENGTH = 6
private const val PASSWORD_LENGTH_LIMIT = "password_length"
private const val PATTERN_LENGTH_LIMIT = "pattern_length"
private const val PIN_LENGTH_LIMIT = "pin_length"
internal const val MIN_POOL_LIMIT = "min_pool"
private const val MIN_POOL_PREFIX = "min_"
private const val MIN_PASSWORD_LENGTH = 4
private const val MAX_GENERATOR_LENGTH = 64
private const val MIN_WORD_COUNT = 3
private const val MAX_WORD_COUNT = 12
private const val MIN_PIN_LENGTH = 4
private const val MAX_PIN_LENGTH = 12
private const val MAX_EDITABLE_VERSION = 999
private const val DEFAULT_WORD_COUNT = 4
private const val DEFAULT_POOL_MINIMUM = 1
private const val DEFAULT_PATTERN = "Ulll-dddd-Slll"
private const val DASH = "-"
internal const val DERIVATION_FIELD = "derivation"
const val LEGACY_DERIVATION = 1
const val FRAMED_DERIVATION = 2
private const val DERIVATION_DOMAIN = "NazPass recipe v2\u0000"
private const val UNSIGNED_BYTE_MASK = 0xff
private const val HEX_DIGIT_MASK = 0xf
private const val BITS_PER_HEX_DIGIT = 4
private const val HEX_DIGITS_PER_BYTE = Byte.SIZE_BITS / BITS_PER_HEX_DIGIT
private const val HEX_DIGITS = "0123456789abcdef"

val LIMITS: Map<String, IntRange> = Collections.unmodifiableMap(
    mapOf(
        PASSWORD_LENGTH_LIMIT to MIN_PASSWORD_LENGTH..MAX_GENERATOR_LENGTH,
        MIN_POOL_LIMIT to 0..MAX_GENERATOR_LENGTH,
        PATTERN_LENGTH_LIMIT to 1..MAX_GENERATOR_LENGTH,
        WORD_COUNT_KEY to MIN_WORD_COUNT..MAX_WORD_COUNT,
        PIN_LENGTH_LIMIT to MIN_PIN_LENGTH..MAX_PIN_LENGTH,
        VERSION_KEY to DEFAULT_VERSION..MAX_EDITABLE_VERSION,
    ),
)
const val UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
const val LOWER = "abcdefghijklmnopqrstuvwxyz"
const val LETTERS = UPPER + LOWER
const val DIGITS = "0123456789"
const val SYMBOLS = "!@#$%^&*_-+=?"
val POOLS: Map<String, String> = Collections.unmodifiableMap(
    mapOf(UPPER_KEY to UPPER, LOWER_KEY to LOWER, DIGITS_KEY to DIGITS, SYMBOLS_KEY to SYMBOLS),
)
const val LOOKALIKE_CHARACTERS = "0O1lI|"
private const val PBKDF2_ITERATIONS = 100_000
private const val PBKDF2_BLOCK_BYTES = 32
private const val MIN_STREAM_BYTES = 128
private const val FINGERPRINT_LENGTH = 4
internal const val PASSPHRASE_SUFFIX_DIGITS = 2
private const val PASSPHRASE_SUFFIX_RANGE = 100
internal const val UNKNOWN_GENERATOR_MODE = "Unknown generator mode."
internal const val INVALID_GENERATOR_SETTINGS = "Invalid generator settings."
internal const val INVALID_VERSION = "Version must be a positive integer."
internal const val MISSING_GENERATOR_KEY = "Enter Key 2 to generate a password."
internal const val MISSING_CHARACTER_RULES = "Supply all four character rules."

val DEFAULTS: Map<String, Map<String, Any>> = Collections.unmodifiableMap(
    mapOf(
        PASSWORD to (
            mapOf(LENGTH_KEY to STANDARD_PASSWORD_LENGTH) + POOLS.keys.associateWith { true } +
                mapOf(
                    CUSTOM_SYMBOLS_KEY to SYMBOLS, EXCLUDE_CHARS_KEY to "",
                    EXCLUDE_LOOKALIKES_KEY to false, START_WITH_LETTER_KEY to false,
                ) + POOLS.keys.associate { minimumKey(it) to DEFAULT_POOL_MINIMUM }
            ),
        PATTERN to mapOf(
            PATTERN_KEY to DEFAULT_PATTERN, CUSTOM_SYMBOLS_KEY to SYMBOLS,
            EXCLUDE_CHARS_KEY to "", EXCLUDE_LOOKALIKES_KEY to false,
        ),
        PHRASE to mapOf(WORD_COUNT_KEY to DEFAULT_WORD_COUNT, SEPARATOR_KEY to DASH, CAPITALIZE_KEY to true, APPEND_NUMBER_KEY to true),
        PIN to mapOf(LENGTH_KEY to DEFAULT_PIN_LENGTH, NO_REPEATS_KEY to false),
    ).mapValues { Collections.unmodifiableMap(it.value) },
)
val TOKENS: Map<Int, String> = Collections.unmodifiableMap(
    mapOf('U'.code to UPPER_KEY, 'l'.code to LOWER_KEY, 'd'.code to DIGITS_KEY, 'S'.code to SYMBOLS_KEY),
)

internal val LETTER_POINTS: Set<Int> = codePoints(LETTERS).toSet()
internal val DIGIT_POINTS: Set<Int> = codePoints(DIGITS).toSet()
internal val TITLE_WORDS: List<String> = WORDS.map { it.replaceFirstChar(Char::uppercaseChar) }

internal fun minimumKey(pool: String): String = MIN_POOL_PREFIX + pool

data class EntropyEstimate(val bits: Double, val summary: String)

internal class Settings(private val values: Map<String, Any>) {
    fun int(name: String): Int = (values.getValue(name) as Number).toInt()
    fun string(name: String): String = values.getValue(name) as String
    fun bool(name: String): Boolean = values.getValue(name) as Boolean
    fun hasLength(length: Int): Boolean = exactInteger(values.getValue(LENGTH_KEY)) == length.toBigInteger()

    fun checkInteger(name: String, range: String, label: String) {
        checkInteger(values.getValue(name), LIMITS.getValue(range), label)
    }
}

internal fun checkInteger(value: Any?, range: IntRange, label: String) {
    val number = exactInteger(value)
    if (number == null || number < range.first.toBigInteger() || number > range.last.toBigInteger()) {
        throw VaultError("$label must be an integer from ${range.first} to ${range.last}.")
    }
}

internal fun checkedVersion(value: Any?): Number {
    val number = exactInteger(value)
    if (number == null || number.signum() < 1) throw VaultError(INVALID_VERSION)
    return value as Number
}

internal fun settings(mode: Any?, config: Any?): Settings {
    val defaults = if (mode == MANUAL) emptyMap() else (mode as? String)?.let(DEFAULTS::get)
        ?: throw VaultError(UNKNOWN_GENERATOR_MODE)
    if (config !is Map<*, *>) throw VaultError(INVALID_GENERATOR_SETTINGS)
    val values = defaults.mapValues { (name, default) ->
        val value = if (config.containsKey(name)) config[name] else default
        val valid = when (default) {
            is String -> value is String
            is Boolean -> value is Boolean
            else -> exactInteger(value) != null
        }
        if (!valid || value == null) throw VaultError("Invalid setting for $name.")
        if (value is String) validateUtf8(value)
        value
    }
    return Settings(values).apply {
        when (mode) {
            PIN -> checkInteger(LENGTH_KEY, PIN_LENGTH_LIMIT, "PIN length")
            PHRASE -> checkInteger(WORD_COUNT_KEY, WORD_COUNT_KEY, WORD_COUNT_LABEL)
        }
    }
}

private fun filteredPools(config: Settings, active: Iterable<String>): Map<String, IntArray> {
    val excluded = codePoints(config.string(EXCLUDE_CHARS_KEY)).toMutableSet()
    if (config.bool(EXCLUDE_LOOKALIKES_KEY)) excluded.addAll(codePoints(LOOKALIKE_CHARACTERS).asIterable())
    return active.associateWith { name ->
        val source = if (name == SYMBOLS_KEY) config.string(CUSTOM_SYMBOLS_KEY) else POOLS.getValue(name)
        val pool = codePoints(source).filterTo(LinkedHashSet()) { it !in excluded }.toIntArray()
        if (pool.isEmpty()) throw VaultError("The $name pool is empty after exclusions.")
        pool
    }
}

internal fun passwordPools(config: Settings): Map<String, IntArray> {
    config.checkInteger(LENGTH_KEY, PASSWORD_LENGTH_LIMIT, "Password length")
    val pools = filteredPools(config, POOLS.keys.filter(config::bool))
    if (pools.isEmpty()) throw VaultError("Enable at least one character pool.")
    for (name in POOLS.keys) config.checkInteger(minimumKey(name), MIN_POOL_LIMIT, "Minimum $name")
    val reserved = pools.keys.sumOf { config.int(minimumKey(it)) }
    val length = config.int(LENGTH_KEY)
    if (reserved > length) throw VaultError("The active minimum counts exceed the password length.")
    if (config.bool(START_WITH_LETTER_KEY)) {
        if (UPPER_KEY !in pools && LOWER_KEY !in pools) {
            throw VaultError("Enable a letter pool to start with a letter.")
        }
        if (reserved == length && pools.none { (name, pool) ->
                config.int(minimumKey(name)) > 0 && pool.any { it in LETTER_POINTS }
            }
        ) {
            throw VaultError("Leave room in the minimum counts for a starting letter.")
        }
    }
    return pools
}

internal fun patternPools(config: Settings, pattern: IntArray): Map<Int, IntArray> {
    val active = pattern.asIterable().mapNotNull(TOKENS::get).toSet()
    checkInteger(pattern.size, LIMITS.getValue(PATTERN_LENGTH_LIMIT), "Pattern length")
    if (active.isEmpty()) throw VaultError("Use at least one generator token in the pattern.")
    val pools = filteredPools(config, active)
    return TOKENS.filterValues { it in pools }.mapValues { pools.getValue(it.value) }
}

internal fun alphabet(pools: Map<String, IntArray>): IntArray {
    val characters = LinkedHashSet<Int>()
    for (pool in pools.values) characters.addAll(pool.asIterable())
    return characters.toIntArray()
}

fun estimateEntropy(mode: Any?, config: Any? = emptyMap<String, Any>()): EntropyEstimate {
    val c = settings(mode, config)
    return when (mode) {
        MANUAL -> EntropyEstimate(MANUAL_ENTROPY_BITS, MANUAL_SUMMARY)
        PASSWORD -> {
            val size = alphabet(passwordPools(c)).size
            EntropyEstimate(c.int(LENGTH_KEY) * log2(size.toDouble()), "$size characters in pool")
        }
        PATTERN -> {
            val pattern = codePoints(c.string(PATTERN_KEY))
            val pools = patternPools(c, pattern)
            val positions = pattern.asIterable().mapNotNull(pools::get)
            EntropyEstimate(positions.sumOf { log2(it.size.toDouble()) }, "${positions.size} generated positions")
        }
        PHRASE -> {
            val bits = c.int(WORD_COUNT_KEY) * log2(WORDS.size.toDouble())
            val summary = "${WORDS.size} words"
            if (c.bool(APPEND_NUMBER_KEY)) {
                EntropyEstimate(bits + log2(PASSPHRASE_SUFFIX_RANGE.toDouble()), "$summary + $PASSPHRASE_SUFFIX_DIGITS digits")
            } else {
                EntropyEstimate(bits, summary)
            }
        }
        else -> {
            val noRepeats = c.bool(NO_REPEATS_KEY)
            val count = DIGITS.length
            val following = if (noRepeats) count - 1 else count
            val suffix = if (noRepeats) ", no adjacent repeats" else ""
            EntropyEstimate(
                log2(count.toDouble()) + (c.int(LENGTH_KEY) - 1) * log2(following.toDouble()),
                "$count digits$suffix",
            )
        }
    }
}

private fun width(size: Int): Int =
    maxOf(1, (Int.SIZE_BITS - Integer.numberOfLeadingZeros(size - 1) + Byte.SIZE_BITS - 1) / Byte.SIZE_BITS)

private class ByteStream(private val bytes: ByteArray) {
    private var position = 0

    fun nextUnsignedByte(): Int = bytes[position++].toInt() and UNSIGNED_BYTE_MASK

    fun draw(pool: IntArray): Int {
        val byteCount = width(pool.size)
        if (byteCount == 1) return pool[nextUnsignedByte() % pool.size]
        val sample = ByteArray(byteCount) { nextUnsignedByte().toByte() }
        try {
            return pool[BigInteger(1, sample).mod(pool.size.toBigInteger()).toInt()]
        } finally {
            Arrays.fill(sample, 0)
        }
    }
}

private fun password(config: Settings, pools: Map<String, IntArray>, alphabet: IntArray, stream: ByteStream): String {
    val length = config.int(LENGTH_KEY)
    val slots = buildList {
        for ((name, pool) in pools) repeat(config.int(minimumKey(name))) { add(pool) }
        repeat(length - size) { add(alphabet) }
    }
    val points = IntArray(length) { stream.draw(slots[it]) }
    val startWithLetter = config.bool(START_WITH_LETTER_KEY)
    if (startWithLetter && points.none { it in LETTER_POINTS }) {
        val position = slots.indexOfFirst { pool -> pool.any { it in LETTER_POINTS } }
        points[position] = stream.draw(slots[position].filter { it in LETTER_POINTS }.toIntArray())
    }
    for (i in points.lastIndex downTo 1) {
        val j = stream.nextUnsignedByte() % (i + 1)
        val original = points[i]
        points[i] = points[j]
        points[j] = original
    }
    if (startWithLetter && points[0] !in LETTER_POINTS) {
        val firstLetter = points.indexOfFirst { it in LETTER_POINTS }
        val original = points[0]
        points[0] = points[firstLetter]
        points[firstLetter] = original
    }
    return codePointString(points)
}

fun fingerprint(key2: String): String {
    val chars = key2.toCharArray()
    try {
        return fingerprint(chars)
    } finally {
        Arrays.fill(chars, '\u0000')
    }
}

fun fingerprint(key2: CharArray): String {
    if (key2.isEmpty()) return DASH.repeat(FINGERPRINT_LENGTH)
    val bytes = utf8(CharBuffer.wrap(key2))
    try {
        val digest = MessageDigest.getInstance(SHA_256).digest(bytes)
        return buildString(FINGERPRINT_LENGTH) {
            for (i in 0 until FINGERPRINT_LENGTH) {
                val byte = digest[i / HEX_DIGITS_PER_BYTE].toInt() and UNSIGNED_BYTE_MASK
                val digit = if (i % HEX_DIGITS_PER_BYTE == 0) byte ushr BITS_PER_HEX_DIGIT else byte and HEX_DIGIT_MASK
                append(HEX_DIGITS[digit])
            }
        }
    } finally {
        Arrays.fill(bytes, 0)
    }
}

internal fun derivationFormat(value: Any?): Int {
    val number = exactInteger(value)
    if (number == LEGACY_DERIVATION.toBigInteger()) return LEGACY_DERIVATION
    if (number == FRAMED_DERIVATION.toBigInteger()) return FRAMED_DERIVATION
    throw VaultError("Unknown password derivation format.")
}

private fun recipeSalt(label: String, identifier: String, version: Number, derivation: Int): ByteArray {
    if (derivationFormat(derivation) == LEGACY_DERIVATION) return utf8("$label|$identifier|v$version")
    return listOf(label, identifier, version.toString()).map(::utf8)
        .fold(utf8(DERIVATION_DOMAIN)) { salt, field -> salt + utf8(field.size.toString() + ":") + field }
}

fun generateSecret(
    key2: String,
    label: Any?,
    identifier: Any?,
    version: Any?,
    mode: Any?,
    config: Any? = emptyMap<String, Any>(),
    derivation: Int = LEGACY_DERIVATION,
): String {
    val chars = key2.toCharArray()
    try {
        return generateSecret(chars, label, identifier, version, mode, config, derivation)
    } finally {
        Arrays.fill(chars, '\u0000')
    }
}

fun generateSecret(
    key2: CharArray,
    label: Any?,
    identifier: Any?,
    version: Any?,
    mode: Any?,
    config: Any? = emptyMap<String, Any>(),
    derivation: Int = LEGACY_DERIVATION,
): String {
    if (mode == MANUAL) throw VaultError(MANUAL_GENERATION_ERROR)
    if (key2.isEmpty()) throw VaultError(MISSING_GENERATOR_KEY)
    val labelText = text(label)
    val identifierText = text(identifier)
    val versionNumber = checkedVersion(version)
    val c = settings(mode, config)
    fun withStream(required: Int, render: (ByteStream) -> String): String {
        val salt = recipeSalt(labelText, identifierText, versionNumber, derivation)
        val blocks = (required + PBKDF2_BLOCK_BYTES - 1) / PBKDF2_BLOCK_BYTES
        val length = maxOf(MIN_STREAM_BYTES, blocks * PBKDF2_BLOCK_BYTES)
        val bytes = deriveUtf8Key(key2, salt, PBKDF2_ITERATIONS, length, "Could not generate a password.")
        try {
            return render(ByteStream(bytes))
        } finally {
            Arrays.fill(bytes, 0)
        }
    }

    return when (mode) {
        PASSWORD -> {
            val pools = passwordPools(c)
            val alphabet = alphabet(pools)
            val length = c.int(LENGTH_KEY)
            val startingDraw = if (c.bool(START_WITH_LETTER_KEY)) width(LETTER_POINTS.size) else 0
            withStream(length * width(alphabet.size) + length - 1 + startingDraw) {
                password(c, pools, alphabet, it)
            }
        }
        PATTERN -> {
            val pattern = codePoints(c.string(PATTERN_KEY))
            val pools = patternPools(c, pattern)
            val required = pattern.sumOf { pools[it]?.let { pool -> width(pool.size) } ?: 0 }
            withStream(required) { stream ->
                codePointString(IntArray(pattern.size) { i ->
                    val token = pattern[i]
                    pools[token]?.let(stream::draw) ?: token
                })
            }
        }
        PHRASE -> {
            val count = c.int(WORD_COUNT_KEY)
            val appendNumber = c.bool(APPEND_NUMBER_KEY)
            val words = if (c.bool(CAPITALIZE_KEY)) TITLE_WORDS else WORDS
            withStream(count + if (appendNumber) 1 else 0) { stream ->
                val phrase = List(count) { words[stream.nextUnsignedByte()] }.joinToString(c.string(SEPARATOR_KEY))
                if (appendNumber) {
                    phrase + (stream.nextUnsignedByte() % PASSPHRASE_SUFFIX_RANGE)
                        .toString().padStart(PASSPHRASE_SUFFIX_DIGITS, '0')
                } else {
                    phrase
                }
            }
        }
        else -> {
            val count = c.int(LENGTH_KEY)
            val digits = codePoints(DIGITS)
            val noRepeats = c.bool(NO_REPEATS_KEY)
            withStream(count) { stream ->
                val points = IntArray(count)
                for (i in points.indices) {
                    val pool = if (i > 0 && noRepeats) digits.filter { it != points[i - 1] }.toIntArray() else digits
                    points[i] = stream.draw(pool)
                }
                codePointString(points)
            }
        }
    }
}

fun generatePassword(key2: String, label: String, email: String, version: Number, length: Int, rules: Any?): String {
    if (rules !is Map<*, *> || rules.keys != POOLS.keys) throw VaultError(MISSING_CHARACTER_RULES)
    return generateSecret(key2, label, email, version, PASSWORD, mapOf(LENGTH_KEY to length) + rules)
}
