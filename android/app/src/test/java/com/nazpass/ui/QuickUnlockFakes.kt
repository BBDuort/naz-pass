package com.nazpass.ui

import android.security.keystore.KeyPermanentlyInvalidatedException
import com.nazpass.engine.AES_ALGORITHM
import com.nazpass.engine.AES_GCM_TRANSFORMATION
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal class TestKeys : QuickUnlockKeys {
    private var key: SecretKey? = null
    var invalidated = false
    var deleteFails = false

    override fun exists() = key != null

    override fun create(): Cipher {
        key = KeyGenerator.getInstance(AES_ALGORITHM).apply { init(WRAP_KEY_BITS) }.generateKey()
        return Cipher.getInstance(AES_GCM_TRANSFORMATION).apply { init(Cipher.ENCRYPT_MODE, key) }
    }

    override fun decrypt(iv: ByteArray): Cipher {
        if (invalidated) throw KeyPermanentlyInvalidatedException()
        return Cipher.getInstance(AES_GCM_TRANSFORMATION).apply {
            init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(WRAP_TAG_BITS, iv))
        }
    }

    override fun delete() {
        check(!deleteFails)
        key = null
    }
}

internal class TestBiometrics : BiometricHost {
    var problem: String? = null
    var enrolling = false
    var cancelled = false
    lateinit var cipher: Cipher
    lateinit var callback: BiometricResult

    override fun unavailable() = problem

    override fun authenticate(cipher: Cipher, enrolling: Boolean, result: BiometricResult) {
        this.cipher = cipher
        this.enrolling = enrolling
        callback = result
        cancelled = false
    }

    override fun cancel() {
        cancelled = true
    }

    fun succeed() = callback(cipher, null)

    fun reject(message: String) = callback(null, message)
}
