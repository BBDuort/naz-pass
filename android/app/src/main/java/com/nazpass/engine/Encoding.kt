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
        throw VaultError("Invalid UTF-8 text in vault.")
    } finally {
        Arrays.fill(buffer.array(), 0)
    }
}

internal fun decodeUtf8(bytes: ByteArray): String = UTF_8.newDecoder()
    .onMalformedInput(CodingErrorAction.REPORT)
    .onUnmappableCharacter(CodingErrorAction.REPORT)
    .decode(ByteBuffer.wrap(bytes))
    .toString()

internal fun text(value: Any?): String {
    if (value !is String) throw VaultError("Invalid text field in vault.")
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
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
    } catch (_: GeneralSecurityException) {
        throw VaultError(errorMessage)
    } catch (_: ProviderException) {
        throw VaultError(errorMessage)
    } finally {
        spec.clearPassword()
    }
}
