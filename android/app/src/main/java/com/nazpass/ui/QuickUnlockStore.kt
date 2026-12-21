package com.nazpass.ui

import android.content.Context
import android.util.AtomicFile
import com.nazpass.engine.VaultCrypto
import com.nazpass.engine.utf8
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.File
import java.io.FileNotFoundException
import java.nio.ByteBuffer
import java.nio.CharBuffer
import javax.crypto.Cipher

internal const val QUICK_UNLOCK_FILE = "quick-unlock"
private const val MAX_WRAPPED_BYTES = 1_048_576
private const val ERASED_BYTE: Byte = 0

internal class QuickUnlockStore(context: Context, private val keys: QuickUnlockKeys = HardwareKeys()) {
    private val file = AtomicFile(File(context.noBackupFilesDir, QUICK_UNLOCK_FILE))

    private class Record(val iv: ByteArray, val ciphertext: ByteArray)

    fun clear(): Boolean {
        val removed = runCatching {
            file.delete()
            !file.baseFile.exists()
        }.getOrDefault(false)
        val deleted = runCatching {
            keys.delete()
            !keys.exists()
        }.getOrDefault(false)
        return removed && deleted
    }

    private fun read(document: Document?): Record? {
        val input = try {
            file.openRead()
        } catch (_: FileNotFoundException) {
            check(!file.baseFile.exists())
            return null
        }
        return DataInputStream(input).use { data ->
            require(document != null && document.hasPersistentAccess && data.readUTF() == document.uri.toString())
            val iv = ByteArray(VaultCrypto.IV_BYTES)
            data.readFully(iv)
            val length = data.readInt()
            require(length > VaultCrypto.AUTH_TAG_BYTES && length <= MAX_WRAPPED_BYTES && length == data.available())
            Record(iv, ByteArray(length).also { data.readFully(it) })
        }
    }

    fun enabled(document: Document?): Boolean {
        if (read(document) == null) return false
        check(keys.exists())
        return true
    }

    fun prepare(document: Document, enrolling: Boolean): Cipher {
        require(document.hasPersistentAccess)
        return if (enrolling) keys.create() else keys.decrypt(checkNotNull(read(document)).iv)
    }

    fun wrap(document: Document, cipher: Cipher, master: CharArray, valid: () -> Boolean) {
        require(document.hasPersistentAccess && master.isNotEmpty())
        val uri = document.uri.toString()
        cipher.updateAAD(utf8(uri))
        val encrypted = withMasterBytes(master) { cipher.doFinal(it) }
        val iv = cipher.iv
        require(iv.size == VaultCrypto.IV_BYTES && encrypted.size <= MAX_WRAPPED_BYTES)
        check(valid())
        val output = file.startWrite()
        try {
            val data = DataOutputStream(output)
            data.writeUTF(uri)
            data.write(iv)
            data.writeInt(encrypted.size)
            data.write(encrypted)
            data.flush()
            output.fd.sync()
            check(valid())
            file.finishWrite(output)
        } catch (failure: Exception) {
            file.failWrite(output)
            throw failure
        }
        check(read(document)?.ciphertext?.contentEquals(encrypted) == true)
    }

    fun unwrap(document: Document, cipher: Cipher, open: (CharArray) -> Unit) {
        val record = checkNotNull(read(document))
        require(record.iv.contentEquals(cipher.iv))
        cipher.updateAAD(utf8(document.uri.toString()))
        withDecodedMaster(cipher.doFinal(record.ciphertext), open)
    }
}

internal fun <T> withMasterBytes(master: CharArray, use: (ByteArray) -> T): T {
    val bytes = utf8(CharBuffer.wrap(master))
    return try {
        use(bytes)
    } finally {
        bytes.fill(ERASED_BYTE)
    }
}

internal fun withDecodedMaster(bytes: ByteArray, open: (CharArray) -> Unit) {
    try {
        val buffer = CharBuffer.allocate(bytes.size)
        try {
            val decoder = Charsets.UTF_8.newDecoder()
            val decoded = decoder.decode(ByteBuffer.wrap(bytes), buffer, true)
            if (decoded.isError) decoded.throwException()
            check(decoded.isUnderflow && decoder.flush(buffer).isUnderflow && buffer.position() > 0)
            val master = buffer.array().copyOf(buffer.position())
            try {
                open(master)
            } finally {
                master.fill(ERASED)
            }
        } finally {
            buffer.array().fill(ERASED)
        }
    } finally {
        bytes.fill(ERASED_BYTE)
    }
}
