package com.nazpass.ui

import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import com.nazpass.engine.VaultCrypto
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import java.io.IOException
import java.io.OutputStream

internal const val TRUNCATE_WRITE_MODE = "rwt"
internal const val WRITE_MODE = "w"
private const val STREAM_EOF = -1
private const val BUFFER_START = 0
private const val JSON_PADDING: Byte = 0x20

internal data class Document(val uri: Uri, val name: String, val hasPersistentAccess: Boolean)

internal class VaultDocuments(context: Context) {
    private val resolver = context.contentResolver
    private val preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    fun recent(): Document? {
        val uri = preferences.getString(URI, null)?.let(Uri::parse) ?: return null
        if (resolver.persistedUriPermissions.none { it.uri == uri && it.isReadPermission && it.isWritePermission }) return null
        return Document(uri, preferences.getString(NAME, null) ?: DEFAULT_NAME, true)
    }

    fun remember(document: Document) {
        if (!document.hasPersistentAccess) return
        preferences.edit().putString(URI, document.uri.toString()).putString(NAME, document.name).apply()
    }

    fun select(uri: Uri): Document {
        require(uri.scheme == ContentResolver.SCHEME_CONTENT)
        val hasPersistentAccess = try {
            resolver.takePersistableUriPermission(uri, GRANTS)
            true
        } catch (_: SecurityException) {
            false
        }
        val name = resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
            val column = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if (column >= 0 && cursor.moveToFirst()) cursor.getString(column) else null
        }
        return Document(uri, name ?: DEFAULT_NAME, hasPersistentAccess)
    }

    private fun input(uri: Uri) = resolver.openInputStream(uri) ?: throw IOException()

    fun read(document: Document, key: CharArray, checkActive: () -> Unit = {}) = input(document.uri).use {
        checkActive()
        VaultCrypto.loadVault(it, key, checkActive)
    }

    private fun output(uri: Uri): DocumentOutput {
        try {
            return DocumentOutput(resolver.openOutputStream(uri, TRUNCATE_WRITE_MODE) ?: throw IOException(), false)
        } catch (_: IllegalArgumentException) {
        } catch (_: UnsupportedOperationException) {
        }
        return DocumentOutput(resolver.openOutputStream(uri, WRITE_MODE) ?: throw IOException(), true)
    }

    fun write(document: Document, key: CharArray, data: VaultData, creating: Boolean, checkActive: () -> Unit) {
        checkActive()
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
            verifySize(document.uri, destination.write(encrypted, original.size))
        } catch (failure: Exception) {
            try {
                val failedSize = if (original.isEmpty()) original.size else encrypted.size
                verifySize(document.uri, output(document.uri).write(original, failedSize))
            } catch (restoreFailure: Exception) {
                failure.addSuppressed(restoreFailure)
                throw VaultError(Ui.documentRestoreFailed).apply { initCause(failure) }
            }
            throw failure
        }
    }

    private fun verifySize(uri: Uri, expectedSize: Int) {
        input(uri).use { source ->
            val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
            var remaining = expectedSize
            while (remaining > BUFFER_START) {
                val count = source.read(buffer, BUFFER_START, minOf(remaining, buffer.size))
                if (count == STREAM_EOF) throw VaultError(Ui.documentSizeMismatch)
                remaining -= count
            }
            if (source.read() != STREAM_EOF) throw VaultError(Ui.documentSizeMismatch)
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
    fun write(bytes: ByteArray, previousSize: Int): Int {
        val expectedSize = if (mayRetainTail) maxOf(bytes.size, previousSize) else bytes.size
        stream.use { output ->
            output.write(bytes)
            var remaining = expectedSize - bytes.size
            if (remaining > BUFFER_START) {
                val padding = ByteArray(minOf(remaining, DEFAULT_BUFFER_SIZE)) { JSON_PADDING }
                while (remaining > BUFFER_START) {
                    val count = minOf(remaining, padding.size)
                    output.write(padding, BUFFER_START, count)
                    remaining -= count
                }
            }
        }
        return expectedSize
    }
}
