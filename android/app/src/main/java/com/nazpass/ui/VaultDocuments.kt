package com.nazpass.ui

import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.util.AtomicFile
import com.nazpass.engine.SHA_256
import com.nazpass.engine.THEME_CARBON
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.VaultCrypto
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.security.MessageDigest
import java.io.IOException
import java.io.OutputStream

internal const val TRUNCATE_WRITE_MODE = "rwt"
internal const val WRITE_MODE = "w"
private const val STREAM_EOF = -1
private const val BUFFER_START = 0
private const val ZERO_BYTE: Byte = 0
private const val JSON_PADDING: Byte = 0x20
private const val MIN_ENVELOPE_SIZE = 0

internal data class Document(val uri: Uri, val name: String, val hasPersistentAccess: Boolean)

internal data class OpenedVault(val data: VaultData, val revision: ByteArray, val recovered: Boolean = false)

internal class RestoredDocumentWrite(val revision: ByteArray, failure: Exception) :
    VaultError(if (failure is VaultError) failure.message.orEmpty() else Ui.fileError) {
    init { initCause(failure) }
}

internal class UnverifiedDocumentWrite(failure: Exception) : VaultError(Ui.documentRestoreFailed) {
    init { initCause(failure) }
}

internal class VaultDocuments(context: Context) {
    private val resolver = context.contentResolver
    private val recoveryDirectory = context.noBackupFilesDir
    private val preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    fun gateTheme(): String {
        val stored = preferences.getString(GATE_THEME, THEME_CARBON)
        return if (stored in GATE_THEMES) stored!! else THEME_CARBON
    }

    fun saveGateTheme(theme: String): String {
        val normalized = if (theme in GATE_THEMES) theme else THEME_CARBON
        preferences.edit().putString(GATE_THEME, normalized).apply()
        return normalized
    }

    fun hasRecent() = preferences.contains(URI)

    fun recent(): Document? {
        val uri = preferences.getString(URI, null)?.let(Uri::parse) ?: return null
        if (resolver.persistedUriPermissions.none { it.uri == uri && it.isReadPermission && it.isWritePermission }) return null
        return Document(uri, preferences.getString(NAME, null) ?: DEFAULT_NAME, true)
    }

    fun remember(document: Document) {
        if (!document.hasPersistentAccess) return
        preferences.edit().putString(URI, document.uri.toString()).putString(NAME, document.name).apply()
    }

    fun forgetRecent(): Uri? {
        val uri = preferences.getString(URI, null)?.let(Uri::parse)
        preferences.edit().remove(URI).remove(NAME).apply()
        if (uri != null) {
            try {
                resolver.releasePersistableUriPermission(uri, GRANTS)
            } catch (_: SecurityException) {
            }
        }
        return uri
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

    fun read(document: Document, key: CharArray, checkActive: () -> Unit = {}) =
        readRevision(document, key, checkActive).data

    fun readRevision(document: Document, key: CharArray, checkActive: () -> Unit): OpenedVault {
        val contents = input(document.uri).use { it.readBytes() }
        checkActive()
        val revision = digest(contents)
        val recovery = journal(document.uri)
        val data = try {
            VaultCrypto.loadVault(contents, key)
        } catch (failure: VaultError) {
            val staged = readRecovery(recovery) ?: throw failure
            if (contents.contentEquals(staged.original) || staged.matchesReplacement(contents) ||
                staged.original.isEmpty() || !staged.looksInterrupted(contents)) throw failure
            return OpenedVault(VaultCrypto.loadVault(staged.original, key), revision, recovered = true)
        }
        try {
            recovery.delete()
        } catch (_: SecurityException) {
        }
        return OpenedVault(data, revision)
    }

    fun writeNotice(document: Document?): SessionNotice? {
        if (document == null || preferences.getString(ROTATION_URI, null) != document.uri.toString()) return null
        val message = preferences.getString(ROTATION_NOTICE, null) ?: return null
        val severity = NoticeSeverity.entries.firstOrNull { it.name == preferences.getString(ROTATION_SEVERITY, null) }
            ?: when (message) {
                Ui.lockedRotated, Ui.timedOutRotated -> NoticeSeverity.Success
                else -> NoticeSeverity.Error
            }
        return SessionNotice(message, severity)
    }

    fun recordWriteNotice(document: Document, notice: SessionNotice) {
        preferences.edit().putString(ROTATION_URI, document.uri.toString()).putString(ROTATION_NOTICE, notice.message)
            .putString(ROTATION_SEVERITY, notice.severity.name).commit()
    }

    fun clearWriteNotice(document: Document) {
        if (writeNotice(document) != null) {
            preferences.edit().remove(ROTATION_URI).remove(ROTATION_NOTICE).remove(ROTATION_SEVERITY).apply()
        }
    }

    private fun output(uri: Uri): DocumentOutput {
        try {
            return DocumentOutput(resolver.openOutputStream(uri, TRUNCATE_WRITE_MODE) ?: throw IOException(), false)
        } catch (_: IllegalArgumentException) {
        } catch (_: UnsupportedOperationException) {
        }
        return DocumentOutput(resolver.openOutputStream(uri, WRITE_MODE) ?: throw IOException(), true)
    }

    fun write(
        document: Document,
        key: CharArray,
        data: VaultData,
        creating: Boolean,
        expectedRevision: ByteArray? = null,
        beforeCommit: () -> Unit = {},
        checkActive: () -> Unit,
    ): ByteArray {
        checkActive()
        val encrypted = VaultCrypto.saveVault(key, data)
        checkActive()
        val contents = input(document.uri).use {
            if (creating) {
                check(it.read() == STREAM_EOF) { Ui.chooseEmpty }
                byteArrayOf()
            } else it.readBytes()
        }
        if (expectedRevision != null && !digest(contents).contentEquals(expectedRevision)) throw VaultError(Ui.documentChanged)
        val recovery = journal(document.uri)
        val pending = readRecovery(recovery)
        val original = if (pending != null && pending.looksInterrupted(contents) && !pending.matchesReplacement(contents)) {
            pending.original
        } else contents
        checkActive()
        stage(recovery, PendingWrite(original, encrypted))
        try {
            val current = input(document.uri).use { it.readBytes() }
            if (!current.contentEquals(contents)) throw VaultError(Ui.documentChanged)
            checkActive()
            beforeCommit()
        } catch (failure: Exception) {
            if (pending == null) recovery.delete() else stage(recovery, pending)
            throw failure
        }
        try {
            val revision = verify(document.uri, encrypted, output(document.uri).write(encrypted, contents.size))
            recovery.delete()
            return revision
        } catch (failure: Exception) {
            val restoredRevision = try {
                val actual = input(document.uri).use { it.readBytes() }
                val restored = if (!actual.contentEquals(original)) {
                    verify(document.uri, original, output(document.uri).write(original, actual.size))
                } else digest(actual)
                recovery.delete()
                restored
            } catch (restoreFailure: Exception) {
                failure.addSuppressed(restoreFailure)
                throw UnverifiedDocumentWrite(failure)
            }
            if (!restoredRevision.contentEquals(digest(contents))) throw RestoredDocumentWrite(restoredRevision, failure)
            throw failure
        }
    }

    private fun verify(uri: Uri, expected: ByteArray, expectedSize: Int): ByteArray {
        val actual = input(uri).use { it.readBytes() }
        if (actual.size != expectedSize) throw VaultError(Ui.documentSizeMismatch)
        if (!actual.indices.all { actual[it] == expected.getOrElse(it) { JSON_PADDING } }) {
            throw VaultError(Ui.documentContentMismatch)
        }
        return digest(actual)
    }

    private fun digest(bytes: ByteArray): ByteArray = MessageDigest.getInstance(SHA_256).digest(bytes)

    private fun journal(uri: Uri): AtomicFile {
        val name = android.util.Base64.encodeToString(digest(uri.toString().encodeToByteArray()), RECOVERY_NAME_FLAGS)
        return AtomicFile(File(recoveryDirectory, "vault-$name.pending"))
    }

    private fun stage(file: AtomicFile, pending: PendingWrite) {
        val output = file.startWrite()
        try {
            val data = DataOutputStream(output)
            data.writeInt(pending.original.size)
            data.write(pending.original)
            data.write(pending.replacement)
            data.flush()
            output.fd.sync()
            file.finishWrite(output)
        } catch (failure: Exception) {
            file.failWrite(output)
            throw failure
        }
    }

    private fun readRecovery(file: AtomicFile): PendingWrite? {
        return try {
            file.openRead().use { stream ->
                val data = DataInputStream(stream)
                val size = data.readInt()
                if (size < MIN_ENVELOPE_SIZE || size > stream.available()) throw IOException()
                val original = ByteArray(size)
                data.readFully(original)
                val replacement = data.readBytes()
                if (replacement.isEmpty()) throw IOException()
                PendingWrite(original, replacement)
            }
        } catch (_: IOException) {
            null
        } catch (_: SecurityException) {
            null
        }
    }

    companion object {
        const val DEFAULT_NAME = "vault.json"
        const val JSON = "application/json"
        private const val GRANTS = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        private const val PREFERENCES = "recent_vault"
        private const val URI = "uri"
        private const val NAME = "display_name"
        private const val ROTATION_URI = "rotation_uri"
        private const val ROTATION_NOTICE = "rotation_notice"
        private const val ROTATION_SEVERITY = "rotation_severity"
        private const val GATE_THEME = "gate_theme"
        private val GATE_THEMES = setOf(THEME_CARBON, THEME_CLEAN_LIGHT)
        private const val RECOVERY_NAME_FLAGS = android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP
    }
}

private class PendingWrite(val original: ByteArray, val replacement: ByteArray) {
    fun matchesReplacement(actual: ByteArray): Boolean =
        actual.size >= replacement.size && actual.indices.all { actual[it] == replacement.getOrElse(it) { JSON_PADDING } }

    fun looksInterrupted(actual: ByteArray): Boolean =
        actual.isEmpty() || actual.indices.all { index ->
            actual[index] == replacement.getOrElse(index) { JSON_PADDING } ||
                (index < original.size && actual[index] == original[index]) || actual[index] == ZERO_BYTE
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
