package com.nazpass.engine

import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.nio.ByteBuffer
import java.nio.file.Files
import java.nio.file.InvalidPathException
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.security.GeneralSecurityException
import java.security.ProviderException
import java.security.SecureRandom
import java.util.Arrays
import java.util.Base64
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

internal const val AES_ALGORITHM = "AES"
internal const val AES_GCM_TRANSFORMATION = "AES/GCM/NoPadding"
internal const val SALT_FIELD = "salt"
internal const val IV_FIELD = "iv"
internal const val DATA_FIELD = "data"
internal const val VAULT_READ_ERROR = "Could not read the selected file."
internal const val VAULT_SAVE_ERROR = "Could not save the vault. Check the file and directory permissions."
internal const val INVALID_ENVELOPE_FIELDS = "Expected a vault with salt, iv and data fields."
internal const val INVALID_ENVELOPE_LENGTH = "Invalid vault salt, IV or ciphertext length."
internal const val INCORRECT_VAULT_KEY = "Incorrect vault key or damaged vault."
internal const val MISSING_VAULT_KEY = "Enter a vault key."
private const val HMAC_ALGORITHM = "HmacSHA256"
private const val FIRST_PBKDF2_BLOCK = 1
private const val BASE64_GROUP_LENGTH = 4

object VaultCrypto {
    const val PBKDF2_ITERATIONS = 600_000
    const val AES_KEY_BYTES = 32
    const val SALT_BYTES = 16
    const val IV_BYTES = 12
    const val AUTH_TAG_BYTES = 16

    private val envelopeFields = setOf(SALT_FIELD, IV_FIELD, DATA_FIELD)
    private val firstBlockIndex = ByteBuffer.allocate(Int.SIZE_BYTES).putInt(FIRST_PBKDF2_BLOCK).array()
    private val random = SecureRandom()

    fun loadVault(envelope: ByteArray, key: String): VaultData = withPassword(key) { loadVault(envelope, it) }
    fun loadVault(envelope: ByteArray, key: CharArray): VaultData = decrypt(envelope, textKey(key, INVALID_VAULT_FILE))
    fun loadVault(envelope: ByteArray, key: ByteArray): VaultData = decrypt(envelope, rawKey(key))

    /** The caller owns the stream and closes it. */
    fun loadVault(source: InputStream, key: String): VaultData = withPassword(key) { loadVault(source, it) }
    fun loadVault(source: InputStream, key: CharArray): VaultData = loadVault(read(source), key)
    fun loadVault(source: InputStream, key: ByteArray): VaultData = loadVault(read(source), key)

    internal fun loadVault(source: InputStream, key: CharArray, checkActive: () -> Unit): VaultData {
        val envelope = read(source)
        checkActive()
        return loadVault(envelope, key)
    }

    fun loadVault(file: File, key: String): VaultData = withPassword(key) { loadVault(file, it) }
    fun loadVault(file: File, key: CharArray): VaultData = loadVault(read(file), key)
    fun loadVault(file: File, key: ByteArray): VaultData = loadVault(read(file), key)

    fun saveVault(key: String, vault: VaultData): ByteArray = withPassword(key) { saveVault(it, vault) }
    fun saveVault(key: CharArray, vault: VaultData): ByteArray = encrypt(vault, textKey(key, VAULT_SAVE_ERROR))
    fun saveVault(key: ByteArray, vault: VaultData): ByteArray = encrypt(vault, rawKey(key))

    /** The caller owns the stream and closes it. */
    fun saveVault(destination: OutputStream, key: String, vault: VaultData) =
        withPassword(key) { saveVault(destination, it, vault) }

    fun saveVault(destination: OutputStream, key: CharArray, vault: VaultData) =
        write(destination, saveVault(key, vault))

    fun saveVault(destination: OutputStream, key: ByteArray, vault: VaultData) =
        write(destination, saveVault(key, vault))

    fun saveVault(file: File, key: String, vault: VaultData) = withPassword(key) { saveVault(file, it, vault) }
    fun saveVault(file: File, key: CharArray, vault: VaultData) = writeAtomically(file, saveVault(key, vault))
    fun saveVault(file: File, key: ByteArray, vault: VaultData) = writeAtomically(file, saveVault(key, vault))

    private fun decrypt(envelope: ByteArray, deriveKey: (ByteArray) -> ByteArray): VaultData {
        val fields = VaultJson.parse(envelope)
        if (fields !is Map<*, *> || fields.keys != envelopeFields) {
            throw VaultError(INVALID_ENVELOPE_FIELDS)
        }
        val salt = decodeBase64(fields[SALT_FIELD])
        val iv = decodeBase64(fields[IV_FIELD])
        val data = decodeBase64(fields[DATA_FIELD])
        if (salt.size != SALT_BYTES || iv.size != IV_BYTES || data.size < AUTH_TAG_BYTES) {
            throw VaultError(INVALID_ENVELOPE_LENGTH)
        }
        val plaintext = try {
            crypt(Cipher.DECRYPT_MODE, iv, data, salt, deriveKey)
        } catch (_: AEADBadTagException) {
            throw VaultError(INCORRECT_VAULT_KEY)
        } catch (_: GeneralSecurityException) {
            throw VaultError(INVALID_VAULT_FILE)
        } catch (_: ProviderException) {
            throw VaultError(INVALID_VAULT_FILE)
        }
        try {
            return migrateVaultObject(VaultJson.parse(plaintext))
        } finally {
            Arrays.fill(plaintext, 0)
        }
    }

    private fun encrypt(vault: VaultData, deriveKey: (ByteArray) -> ByteArray): ByteArray {
        val payload = vault.toJsonObject()
        validateVault(payload)
        val salt = ByteArray(SALT_BYTES).also(random::nextBytes)
        val iv = ByteArray(IV_BYTES).also(random::nextBytes)
        val plaintext = io(VAULT_SAVE_ERROR) { VaultJson.encode(payload) }
        val data = try {
            crypt(Cipher.ENCRYPT_MODE, iv, plaintext, salt, deriveKey)
        } catch (_: GeneralSecurityException) {
            throw VaultError(VAULT_SAVE_ERROR)
        } catch (_: ProviderException) {
            throw VaultError(VAULT_SAVE_ERROR)
        } finally {
            Arrays.fill(plaintext, 0)
        }
        val encoder = Base64.getEncoder()
        return VaultJson.encode(mapOf(SALT_FIELD to salt, IV_FIELD to iv, DATA_FIELD to data).mapValues {
            encoder.encodeToString(it.value)
        })
    }

    private fun crypt(
        operation: Int,
        iv: ByteArray,
        input: ByteArray,
        salt: ByteArray,
        deriveKey: (ByteArray) -> ByteArray,
    ): ByteArray {
        val key = deriveKey(salt)
        try {
            val cipher = Cipher.getInstance(AES_GCM_TRANSFORMATION)
            cipher.init(operation, SecretKeySpec(key, AES_ALGORITHM), GCMParameterSpec(AUTH_TAG_BYTES * Byte.SIZE_BITS, iv))
            return cipher.doFinal(input)
        } finally {
            Arrays.fill(key, 0)
        }
    }

    private fun textKey(password: CharArray, errorMessage: String): (ByteArray) -> ByteArray = { salt ->
        if (password.isEmpty()) throw VaultError(MISSING_VAULT_KEY)
        deriveUtf8Key(password, salt, PBKDF2_ITERATIONS, AES_KEY_BYTES, errorMessage)
    }

    // PBEKeySpec takes characters. A raw desktop key can contain any byte sequence.
    // AES_KEY_BYTES is one SHA-256 block, so PBKDF2 needs only block index 1.
    private fun rawKey(password: ByteArray): (ByteArray) -> ByteArray = { salt ->
        if (password.isEmpty()) throw VaultError(MISSING_VAULT_KEY)
        val mac = Mac.getInstance(HMAC_ALGORITHM)
        mac.init(SecretKeySpec(password, HMAC_ALGORITHM))
        mac.update(salt)
        val current = mac.doFinal(firstBlockIndex)
        val result = current.copyOf()
        var derived = false
        try {
            repeat(PBKDF2_ITERATIONS - 1) {
                mac.update(current)
                mac.doFinal(current, 0)
                for (i in result.indices) result[i] = (result[i].toInt() xor current[i].toInt()).toByte()
            }
            derived = true
            result
        } finally {
            Arrays.fill(current, 0)
            if (!derived) Arrays.fill(result, 0)
        }
    }

    private inline fun <T> withPassword(password: String, action: (CharArray) -> T): T {
        val chars = password.toCharArray()
        try {
            return action(chars)
        } finally {
            Arrays.fill(chars, '\u0000')
        }
    }

    private fun decodeBase64(value: Any?): ByteArray {
        if (value !is String || value.length % BASE64_GROUP_LENGTH != 0) throw VaultError(INVALID_VAULT_FILE)
        try {
            return Base64.getDecoder().decode(value)
        } catch (_: IllegalArgumentException) {
            throw VaultError(INVALID_VAULT_FILE)
        }
    }

    private fun read(file: File): ByteArray = io(VAULT_READ_ERROR) { file.inputStream().use { it.readBytes() } }

    private fun read(source: InputStream): ByteArray = io(VAULT_READ_ERROR) { source.readBytes() }

    private fun write(destination: OutputStream, envelope: ByteArray) = io(VAULT_SAVE_ERROR) {
        destination.write(envelope)
        destination.flush()
    }

    private fun writeAtomically(file: File, envelope: ByteArray) = io(VAULT_SAVE_ERROR) {
        val target = file.absoluteFile.toPath()
        val directory = target.parent ?: throw VaultError(VAULT_SAVE_ERROR)
        val temp = Files.createTempFile(directory, ".nazpass-", ".tmp")
        try {
            temp.toFile().outputStream().use { output ->
                output.write(envelope)
                output.flush()
                output.fd.sync()
            }
            Files.move(temp, target, ATOMIC_MOVE, REPLACE_EXISTING)
            Unit
        } finally {
            try {
                Files.deleteIfExists(temp)
            } catch (_: IOException) {
                // Keep the original write or rename error.
            } catch (_: SecurityException) {
                // Keep the original write or rename error.
            }
        }
    }

    private inline fun <T> io(message: String, operation: () -> T): T {
        try {
            return operation()
        } catch (_: IOException) {
            throw VaultError(message)
        } catch (_: SecurityException) {
            throw VaultError(message)
        } catch (_: InvalidPathException) {
            throw VaultError(message)
        }
    }
}
