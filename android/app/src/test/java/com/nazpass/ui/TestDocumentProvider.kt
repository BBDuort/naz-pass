package com.nazpass.ui

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.content.pm.ProviderInfo
import android.database.MatrixCursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import com.nazpass.engine.VaultData
import org.robolectric.shadows.ShadowContentResolver
import java.io.File
import java.io.IOException

internal class TestDocumentProvider(val file: File) : ContentProvider() {
    var truncateRejection: RuntimeException? = null
    var ignoreTruncation = false
    var beforeWrite: (() -> Unit)? = null
    var beforeNextRead: (() -> Unit)? = null
    var afterNextWrite: (() -> Unit)? = null
    val writeModes = mutableListOf<String>()

    override fun onCreate() = true
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?,
                       selectionArgs: Array<out String>?, sortOrder: String?) =
        MatrixCursor(arrayOf(OpenableColumns.SIZE, OpenableColumns.DISPLAY_NAME)).apply {
            addRow(arrayOf(file.length(), file.name))
        }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode == READ_MODE) {
            val beforeRead = beforeNextRead
            beforeNextRead = null
            beforeRead?.invoke()
        }
        if (mode == READ_MODE && writeModes.isNotEmpty()) {
            val afterWrite = afterNextWrite
            afterNextWrite = null
            afterWrite?.invoke()
        }
        if (mode != READ_MODE) {
            writeModes += mode
            beforeWrite?.invoke()
        }
        if (mode == TRUNCATE_WRITE_MODE) truncateRejection?.let { throw it }
        val actualMode = if (mode == TRUNCATE_WRITE_MODE && ignoreTruncation) WRITE_MODE else mode
        return ParcelFileDescriptor.open(file, ParcelFileDescriptor.parseMode(actualMode))
    }

    override fun getType(uri: Uri) = VaultDocuments.JSON
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?) = 0

    fun interruptStagedWrite(context: Context, documents: VaultDocuments, document: Document, key: CharArray, data: VaultData) {
        var stagedFile: File? = null
        var stagedBytes = byteArrayOf()
        try {
            documents.write(document, key, data, false, beforeCommit = {
                val journal = context.noBackupFilesDir.listFiles().orEmpty().single { it.extension == "pending" }
                stagedFile = journal
                stagedBytes = journal.readBytes()
                throw InterruptedTestWrite()
            }) {}
            error("Expected interruption at the commit boundary")
        } catch (_: InterruptedTestWrite) {
            requireNotNull(stagedFile).writeBytes(stagedBytes)
            file.writeBytes(byteArrayOf())
        }
    }

    companion object {
        private const val AUTHORITY = "com.nazpass.test.documents"
        private const val READ_MODE = "r"
        val uri: Uri = Uri.parse("content://$AUTHORITY/document/test")
        fun install(context: Context): TestDocumentProvider {
            val file = File.createTempFile("vault-", ".json", context.cacheDir)
            val provider = TestDocumentProvider(file)
            provider.attachInfo(context, ProviderInfo().apply { authority = AUTHORITY })
            ShadowContentResolver.registerProviderInternal(AUTHORITY, provider)
            return provider
        }
    }
}

private class InterruptedTestWrite : IOException()
