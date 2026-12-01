package com.nazpass.ui

import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import com.nazpass.engine.VaultCrypto
import com.nazpass.engine.VaultData
import java.io.IOException
import java.io.OutputStream

internal const val TRUNCATE_WRITE_MODE = "rwt"
internal const val WRITE_MODE = "w"
private const val STREAM_EOF = -1
private const val JSON_PADDING: Byte = 0x20

internal data class Document(val uri: Uri, val name: String)

internal class VaultDocuments(context: Context) {
    private val resolver = context.contentResolver
    private val preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    fun recent(): Document? = preferences.getString(URI, null)?.let {
        Document(Uri.parse(it), preferences.getString(NAME, null) ?: DEFAULT_NAME)
    }

    fun remember(document: Document) {
        preferences.edit().putString(URI, document.uri.toString()).putString(NAME, document.name).apply()
    }

    fun select(uri: Uri): Document {
        require(uri.scheme == ContentResolver.SCHEME_CONTENT)
        try {
            resolver.takePersistableUriPermission(uri, GRANTS)
        } catch (_: SecurityException) {
        }
        val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
            val column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (column >= 0 && cursor.moveToFirst()) cursor.getString(column) else null
        }
        return Document(uri, name ?: DEFAULT_NAME)
    }

    private fun input(uri: Uri) = resolver.openInputStream(uri) ?: throw IOException()

    fun read(document: Document, key: CharArray) = input(document.uri).use { VaultCrypto.loadVault(it, key) }

    private fun output(uri: Uri): DocumentOutput {
        try {
            return DocumentOutput(resolver.openOutputStream(uri, TRUNCATE_WRITE_MODE) ?: throw IOException(), false)
        } catch (_: IllegalArgumentException) {
        } catch (_: UnsupportedOperationException) {
        }
        return DocumentOutput(resolver.openOutputStream(uri, WRITE_MODE) ?: throw IOException(), true)
    }

    fun write(document: Document, key: CharArray, data: VaultData, creating: Boolean, checkActive: () -> Unit) {
        val encrypted = VaultCrypto.saveVault(key, data)
        checkActive()
        val original = input(document.uri).use {
            if (creating) {
                check(it.read() == STREAM_EOF) { Ui.chooseEmpty }
                byteArrayOf()
            } else it.readBytes()
        }
        checkActive()
        val destination = output(document.uri)
        try {
            destination.write(encrypted, original.size)
        } catch (failure: IOException) {
            if (original.isNotEmpty()) {
                try {
                    output(document.uri).write(original, encrypted.size)
                } catch (restoreFailure: Exception) {
                    failure.addSuppressed(restoreFailure)
                }
            }
            throw failure
        }
    }

    companion object {
        const val DEFAULT_NAME = "vault.json"
        const val JSON = "application/json"
        private const val GRANTS = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        private const val PREFERENCES = "recent_vault"
        private const val URI = "uri"
        private const val NAME = "display_name"
    }
}

private class DocumentOutput(private val stream: OutputStream, private val mayRetainTail: Boolean) {
    fun write(bytes: ByteArray, previousSize: Int) = stream.use { output ->
        output.write(bytes)
        if (mayRetainTail && bytes.size < previousSize) {
            var remaining = previousSize - bytes.size
            val padding = ByteArray(minOf(remaining, DEFAULT_BUFFER_SIZE)) { JSON_PADDING }
            while (remaining > 0) {
                val count = minOf(remaining, padding.size)
                output.write(padding, 0, count)
                remaining -= count
            }
        }
    }
}
