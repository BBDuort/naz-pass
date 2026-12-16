package com.nazpass.engine

import java.math.BigInteger
import java.nio.ByteBuffer
import java.nio.CharBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.CodingErrorAction
import java.nio.charset.StandardCharsets.UTF_8
import java.security.GeneralSecurityException
import java.security.ProviderException
import java.util.Arrays
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

internal const val SHA_256 = "SHA-256"
internal const val PBKDF2_ALGORITHM = "PBKDF2WithHmacSHA256"
internal const val INVALID_UTF8_TEXT = "Invalid UTF-8 text in vault."
internal const val INVALID_TEXT_FIELD = "Invalid text field in vault."
internal const val ERASED_CHAR = '\u0000'

internal inline fun <T> withChars(text: String, action: (CharArray) -> T): T {
    val chars = text.toCharArray()
    try {
        return action(chars)
    } finally {
        Arrays.fill(chars, ERASED_CHAR)
    }
}

internal fun utf8(text: CharSequence): ByteArray {
    val encoder = UTF_8.newEncoder()
        .onMalformedInput(CodingErrorAction.REPORT)
        .onUnmappableCharacter(CodingErrorAction.REPORT)
    val buffer = ByteBuffer.allocate(Math.multiplyExact(text.length, encoder.maxBytesPerChar().toInt()))
    try {
        val result = encoder.encode(CharBuffer.wrap(text), buffer, true)
        if (result.isError) result.throwException()
        val flushed = encoder.flush(buffer)
        if (flushed.isError) flushed.throwException()
        return buffer.array().copyOf(buffer.position())
    } catch (_: CharacterCodingException) {
        throw VaultError(INVALID_UTF8_TEXT)
    } finally {
        Arrays.fill(buffer.array(), 0)
    }
}

internal fun decodeUtf8(bytes: ByteArray): String {
    val decoded = UTF_8.newDecoder()
        .onMalformedInput(CodingErrorAction.REPORT)
        .onUnmappableCharacter(CodingErrorAction.REPORT)
        .decode(ByteBuffer.wrap(bytes))
    return try {
        decoded.toString()
    } finally {
        if (decoded.hasArray()) Arrays.fill(decoded.array(), ERASED_CHAR)
    }
}

internal fun text(value: Any?): String {
    if (value !is String) throw VaultError(INVALID_TEXT_FIELD)
    validateUtf8(value)
    return value
}

internal fun validateUtf8(text: CharSequence) {
    Arrays.fill(utf8(text), 0)
}

internal fun exactInteger(value: Any?): BigInteger? = when (value) {
    is BigInteger -> value
    is Byte, is Short, is Int, is Long -> BigInteger.valueOf((value as Number).toLong())
    else -> null
}

internal fun codePoints(text: String): IntArray = text.codePoints().toArray()

internal fun codePointString(points: IntArray): String = String(points, 0, points.size)

internal fun deriveUtf8Key(
    password: CharArray,
    salt: ByteArray,
    iterations: Int,
    length: Int,
    errorMessage: String,
): ByteArray {
    validateUtf8(CharBuffer.wrap(password))
    val spec = PBEKeySpec(password, salt, iterations, length * Byte.SIZE_BITS)
    try {
        return SecretKeyFactory.getInstance(PBKDF2_ALGORITHM).generateSecret(spec).encoded
    } catch (_: GeneralSecurityException) {
        throw VaultError(errorMessage)
    } catch (_: ProviderException) {
        throw VaultError(errorMessage)
    } finally {
        spec.clearPassword()
    }
}
