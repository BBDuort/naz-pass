package com.nazpass.engine

import com.fasterxml.jackson.core.JsonFactory
import com.fasterxml.jackson.core.JsonGenerator
import com.fasterxml.jackson.core.JsonParser
import com.fasterxml.jackson.core.JsonToken
import com.fasterxml.jackson.core.StreamReadConstraints
import com.fasterxml.jackson.core.StreamReadFeature
import com.fasterxml.jackson.core.json.JsonWriteFeature
import java.io.IOException
import java.io.StringWriter
import java.math.BigInteger
import java.nio.charset.CharacterCodingException

internal const val DUPLICATE_JSON_FIELD = "Duplicate JSON field in vault."
internal const val MAX_DECIMAL_DIGITS = 4_300

internal object VaultJson {
    private data class JsonFraction(val token: String) : Number() {
        override fun toByte() = toInt().toByte()
        override fun toShort() = toInt().toShort()
        override fun toInt() = toDouble().toInt()
        override fun toLong() = toDouble().toLong()
        override fun toDouble() = token.toDouble()
        override fun toFloat() = token.toFloat()
    }

    private val factory = JsonFactory.builder()
        .disable(StreamReadFeature.INCLUDE_SOURCE_IN_LOCATION)
        .disable(JsonFactory.Feature.INTERN_FIELD_NAMES)
        .disable(JsonFactory.Feature.CANONICALIZE_FIELD_NAMES)
        .disable(JsonWriteFeature.WRITE_HEX_UPPER_CASE)
        .streamReadConstraints(
            StreamReadConstraints.builder()
                .maxStringLength(Int.MAX_VALUE)
                .maxNameLength(Int.MAX_VALUE)
                .maxNumberLength(MAX_DECIMAL_DIGITS)
                .build(),
        )
        .build()

    fun parse(bytes: ByteArray): Any? {
        val text = try {
            decodeUtf8(bytes)
        } catch (_: CharacterCodingException) {
            invalidJson()
        }
        return parse(text)
    }

    fun parse(text: String): Any? {
        try {
            return factory.createParser(text).use { parser ->
                parser.nextToken()
                val value = readValue(parser)
                if (parser.nextToken() != null) invalidJson()
                value
            }
        } catch (_: IOException) {
            invalidJson()
        } catch (_: NumberFormatException) {
            invalidJson()
        }
    }

    fun encode(value: Any?): ByteArray {
        val writer = StringWriter()
        try {
            factory.createGenerator(writer).use { writeValue(it, value) }
            return utf8(writer.buffer)
        } finally {
            val buffer = writer.buffer
            for (i in 0 until buffer.length) buffer.setCharAt(i, ERASED_CHAR)
            buffer.setLength(0)
        }
    }

    private fun readValue(parser: JsonParser): Any? = when (parser.currentToken()) {
        JsonToken.START_OBJECT -> {
            val fields = linkedMapOf<String, Any?>()
            while (parser.nextToken() == JsonToken.FIELD_NAME) {
                val name = parser.currentName()
                if (fields.containsKey(name)) throw VaultError(DUPLICATE_JSON_FIELD)
                parser.nextToken()
                fields[name] = readValue(parser)
            }
            if (parser.currentToken() != JsonToken.END_OBJECT) invalidJson()
            fields
        }
        JsonToken.START_ARRAY -> buildList {
            while (parser.nextToken() != JsonToken.END_ARRAY) add(readValue(parser))
        }
        JsonToken.VALUE_STRING -> parser.text
        JsonToken.VALUE_NUMBER_INT -> parser.numberValue
        JsonToken.VALUE_NUMBER_FLOAT -> {
            val token = parser.text
            token.toDouble().takeIf { it.toString() == token } ?: JsonFraction(token)
        }
        JsonToken.VALUE_TRUE -> true
        JsonToken.VALUE_FALSE -> false
        JsonToken.VALUE_NULL -> null
        else -> invalidJson()
    }

    private fun writeValue(writer: JsonGenerator, value: Any?) {
        when (value) {
            is Map<*, *> -> {
                writer.writeStartObject()
                for ((name, field) in value) {
                    writer.writeFieldName(text(name))
                    writeValue(writer, field)
                }
                writer.writeEndObject()
            }
            is List<*> -> {
                writer.writeStartArray()
                for (item in value) writeValue(writer, item)
                writer.writeEndArray()
            }
            is String -> writer.writeString(value)
            is BigInteger -> {
                val digits = value.toString()
                val signLength = if (value.signum() < 0) 1 else 0
                if (digits.length - signLength > MAX_DECIMAL_DIGITS) throw IOException()
                writer.writeNumber(digits)
            }
            is Byte, is Short, is Int, is Long -> writer.writeNumber((value as Number).toLong())
            is JsonFraction -> writer.writeNumber(value.token)
            is Double -> if (value.isFinite()) writer.writeNumber(value) else invalidJson()
            is Boolean -> writer.writeBoolean(value)
            null -> writer.writeNull()
            else -> invalidJson()
        }
    }

    fun validate(value: Any?) {
        when (value) {
            is Map<*, *> -> value.forEach { (key, item) ->
                text(key)
                validate(item)
            }
            is List<*> -> value.forEach(::validate)
            is String -> validateUtf8(value)
            is Double -> if (!value.isFinite()) invalidJson()
            is Byte, is Short, is Int, is Long, is BigInteger, is JsonFraction, is Boolean, null -> Unit
            else -> invalidJson()
        }
    }

    private fun invalidJson(): Nothing = throw VaultError(INVALID_VAULT_FILE)
}
