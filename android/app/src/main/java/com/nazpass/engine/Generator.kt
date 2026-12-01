package com.nazpass.engine

import java.math.BigInteger
import java.nio.CharBuffer
import java.security.MessageDigest
import java.util.Arrays
import java.util.Collections
import kotlin.math.log2

val LIMITS: Map<String, IntRange> = Collections.unmodifiableMap(
    mapOf(
        "password_length" to 4..64, "min_pool" to 0..64, "pattern_length" to 1..64,
        "word_count" to 3..12, "pin_length" to 4..12, "version" to 1..999,
    ),
)
const val UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
const val LOWER = "abcdefghijklmnopqrstuvwxyz"
const val LETTERS = UPPER + LOWER
const val DIGITS = "0123456789"
const val SYMBOLS = "!@#$%^&*_-+=?"
val POOLS: Map<String, String> = Collections.unmodifiableMap(
    mapOf("upper" to UPPER, "lower" to LOWER, "digits" to DIGITS, "symbols" to SYMBOLS),
)
const val LOOKALIKE_CHARACTERS = "0O1lI|"
const val PBKDF2_ITERATIONS = 100_000
const val PBKDF2_BLOCK_BYTES = 32
const val MIN_STREAM_BYTES = 128
const val BITS_PER_BYTE = 8
const val FINGERPRINT_LENGTH = 4
const val PASSPHRASE_SUFFIX_DIGITS = 2
const val PASSPHRASE_SUFFIX_RANGE = 100

val DEFAULTS: Map<String, Map<String, Any>> = Collections.unmodifiableMap(
    mapOf(
        "password" to (
            mapOf("length" to 16) + POOLS.keys.associateWith { true } +
                mapOf(
                    "custom_symbols" to SYMBOLS, "exclude_chars" to "",
                    "exclude_lookalikes" to false, "start_with_letter" to false,
                ) + POOLS.keys.associate { "min_$it" to 1 }
            ),
        "pattern" to mapOf(
            "pattern" to "Ulll-dddd-Slll", "custom_symbols" to SYMBOLS,
            "exclude_chars" to "", "exclude_lookalikes" to false,
        ),
        "passphrase" to mapOf("word_count" to 4, "separator" to "-", "capitalize" to true, "append_number" to true),
        "pin" to mapOf("length" to 6, "no_repeats" to false),
    ).mapValues { Collections.unmodifiableMap(it.value) },
)
val TOKENS: Map<Int, String> = Collections.unmodifiableMap(
    mapOf('U'.code to "upper", 'l'.code to "lower", 'd'.code to "digits", 'S'.code to "symbols"),
)

internal val LETTER_POINTS: Set<Int> = codePoints(LETTERS).toSet()
internal val DIGIT_POINTS: Set<Int> = codePoints(DIGITS).toSet()
internal val TITLE_WORDS: List<String> = WORDS.map { it.replaceFirstChar(Char::uppercaseChar) }

data class EntropyEstimate(val bits: Double, val summary: String)

internal class Settings(private val values: Map<String, Any>) {
    fun int(name: String): Int = (values.getValue(name) as Number).toInt()
    fun string(name: String): String = values.getValue(name) as String
    fun bool(name: String): Boolean = values.getValue(name) as Boolean
    fun hasLength(length: Int): Boolean = exactInteger(values.getValue("length")) == length.toBigInteger()

    fun checkInteger(name: String, range: String, label: String) {
        checkInteger(values.getValue(name), LIMITS.getValue(range), label)
    }
}

private fun checkInteger(value: Any?, range: IntRange, label: String) {
    val number = exactInteger(value)
    if (number == null || number < range.first.toBigInteger() || number > range.last.toBigInteger()) {
        throw VaultError("$label must be an integer from ${range.first} to ${range.last}.")
    }
}

internal fun checkedVersion(value: Any?): Number {
    val number = exactInteger(value)
    // Existing vault recipes can exceed the editable version range.
    if (number == null || number.signum() < 1) throw VaultError("Version must be a positive integer.")
    return value as Number
}

internal fun settings(mode: Any?, config: Any?): Settings {
    val defaults = (mode as? String)?.let(DEFAULTS::get) ?: throw VaultError("Unknown generator mode.")
    if (config !is Map<*, *> || config.keys.any { it !in defaults }) {
        throw VaultError("Invalid generator settings.")
    }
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
            "pin" -> checkInteger("length", "pin_length", "PIN length")
            "passphrase" -> checkInteger("word_count", "word_count", "Word count")
        }
    }
}

private fun filteredPools(config: Settings, active: Iterable<String>): Map<String, IntArray> {
    val excluded = codePoints(config.string("exclude_chars")).toMutableSet()
    if (config.bool("exclude_lookalikes")) excluded.addAll(codePoints(LOOKALIKE_CHARACTERS).asIterable())
    return active.associateWith { name ->
        val source = if (name == "symbols") config.string("custom_symbols") else POOLS.getValue(name)
        val pool = codePoints(source).filterTo(LinkedHashSet()) { it !in excluded }.toIntArray()
        if (pool.isEmpty()) throw VaultError("The $name pool is empty after exclusions.")
        pool
    }
}

internal fun passwordPools(config: Settings): Map<String, IntArray> {
    config.checkInteger("length", "password_length", "Password length")
    val pools = filteredPools(config, POOLS.keys.filter(config::bool))
    if (pools.isEmpty()) throw VaultError("Enable at least one character pool.")
    for (name in POOLS.keys) config.checkInteger("min_$name", "min_pool", "Minimum $name")
    val reserved = pools.keys.sumOf { config.int("min_$it") }
    val length = config.int("length")
    if (reserved > length) throw VaultError("The active minimum counts exceed the password length.")
    if (config.bool("start_with_letter")) {
        if ("upper" !in pools && "lower" !in pools) {
            throw VaultError("Enable a letter pool to start with a letter.")
        }
        if (reserved == length && pools.none { (name, pool) ->
                config.int("min_$name") > 0 && pool.any { it in LETTER_POINTS }
            }
        ) {
            throw VaultError("Leave room in the minimum counts for a starting letter.")
        }
    }
    return pools
}

internal fun patternPools(config: Settings, pattern: IntArray): Map<Int, IntArray> {
    val active = pattern.asIterable().mapNotNull(TOKENS::get).toSet()
    checkInteger(pattern.size, LIMITS.getValue("pattern_length"), "Pattern length")
    if (active.isEmpty()) throw VaultError("Use at least one generator token in the pattern.")
    val pools = filteredPools(config, active)
    return TOKENS.filterValues { it in pools }.mapValues { pools.getValue(it.value) }
}

internal fun alphabet(pools: Map<String, IntArray>): IntArray {
    val characters = LinkedHashSet<Int>()
    for (pool in pools.values) characters.addAll(pool.asIterable())
    return characters.toIntArray()
}

/** Ideal pool-size estimate. Password minima and byte-mapping bias are outside the estimate. */
fun estimateEntropy(mode: Any?, config: Any? = emptyMap<String, Any>()): EntropyEstimate {
    val c = settings(mode, config)
    return when (mode) {
        "password" -> {
            val size = alphabet(passwordPools(c)).size
            EntropyEstimate(c.int("length") * log2(size.toDouble()), "$size characters in pool")
        }
        "pattern" -> {
            val pattern = codePoints(c.string("pattern"))
            val pools = patternPools(c, pattern)
            val positions = pattern.asIterable().mapNotNull(pools::get)
            EntropyEstimate(positions.sumOf { log2(it.size.toDouble()) }, "${positions.size} generated positions")
        }
        "passphrase" -> {
            val bits = c.int("word_count") * log2(WORDS.size.toDouble())
            val summary = "${WORDS.size} words"
            if (c.bool("append_number")) {
                EntropyEstimate(bits + log2(PASSPHRASE_SUFFIX_RANGE.toDouble()), "$summary + $PASSPHRASE_SUFFIX_DIGITS digits")
            } else {
                EntropyEstimate(bits, summary)
            }
        }
        else -> {
            val noRepeats = c.bool("no_repeats")
            val count = DIGITS.length
            val following = if (noRepeats) count - 1 else count
            val suffix = if (noRepeats) ", no adjacent repeats" else ""
            EntropyEstimate(
                log2(count.toDouble()) + (c.int("length") - 1) * log2(following.toDouble()),
                "$count digits$suffix",
            )
        }
    }
}

private fun width(size: Int): Int =
    maxOf(1, (Int.SIZE_BITS - Integer.numberOfLeadingZeros(size - 1) + BITS_PER_BYTE - 1) / BITS_PER_BYTE)

private class ByteStream(private val bytes: ByteArray) {
    private var position = 0

    fun nextUnsignedByte(): Int = bytes[position++].toInt() and 0xff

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
    val length = config.int("length")
    val slots = buildList {
        for ((name, pool) in pools) repeat(config.int("min_$name")) { add(pool) }
        repeat(length - size) { add(alphabet) }
    }
    val points = IntArray(length) { stream.draw(slots[it]) }
    val startWithLetter = config.bool("start_with_letter")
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
    if (key2.isEmpty()) return "-".repeat(FINGERPRINT_LENGTH)
    val bytes = utf8(CharBuffer.wrap(key2))
    try {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return buildString(FINGERPRINT_LENGTH) {
            for (i in 0 until FINGERPRINT_LENGTH) {
                val byte = digest[i / 2].toInt() and 0xff
                append("0123456789abcdef"[if (i % 2 == 0) byte ushr 4 else byte and 0xf])
            }
        }
    } finally {
        Arrays.fill(bytes, 0)
    }
}

fun generateSecret(
    key2: String,
    label: Any?,
    identifier: Any?,
    version: Any?,
    mode: Any?,
    config: Any? = emptyMap<String, Any>(),
): String {
    val chars = key2.toCharArray()
    try {
        return generateSecret(chars, label, identifier, version, mode, config)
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
): String {
    if (key2.isEmpty()) throw VaultError("Enter Key 2 to generate a password.")
    val labelText = text(label)
    val identifierText = text(identifier)
    val versionNumber = checkedVersion(version)
    val c = settings(mode, config)
    fun withStream(required: Int, render: (ByteStream) -> String): String {
        val salt = utf8("$labelText|$identifierText|v$versionNumber")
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
        "password" -> {
            val pools = passwordPools(c)
            val alphabet = alphabet(pools)
            val length = c.int("length")
            val startingDraw = if (c.bool("start_with_letter")) width(LETTER_POINTS.size) else 0
            withStream(length * width(alphabet.size) + length - 1 + startingDraw) {
                password(c, pools, alphabet, it)
            }
        }
        "pattern" -> {
            val pattern = codePoints(c.string("pattern"))
            val pools = patternPools(c, pattern)
            val required = pattern.sumOf { pools[it]?.let { pool -> width(pool.size) } ?: 0 }
            withStream(required) { stream ->
                codePointString(IntArray(pattern.size) { i ->
                    val token = pattern[i]
                    pools[token]?.let(stream::draw) ?: token
                })
            }
        }
        "passphrase" -> {
            val count = c.int("word_count")
            val appendNumber = c.bool("append_number")
            val words = if (c.bool("capitalize")) TITLE_WORDS else WORDS
            withStream(count + if (appendNumber) 1 else 0) { stream ->
                val phrase = List(count) { words[stream.nextUnsignedByte()] }.joinToString(c.string("separator"))
                if (appendNumber) {
                    phrase + (stream.nextUnsignedByte() % PASSPHRASE_SUFFIX_RANGE)
                        .toString().padStart(PASSPHRASE_SUFFIX_DIGITS, '0')
                } else {
                    phrase
                }
            }
        }
        else -> {
            val count = c.int("length")
            val digits = codePoints(DIGITS)
            val noRepeats = c.bool("no_repeats")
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

/** Original public API for standard passwords. */
fun generatePassword(key2: String, label: String, email: String, version: Number, length: Int, rules: Any?): String {
    if (rules !is Map<*, *> || rules.keys != POOLS.keys) throw VaultError("Supply all four character rules.")
    return generateSecret(key2, label, email, version, "password", mapOf("length" to length) + rules)
}
