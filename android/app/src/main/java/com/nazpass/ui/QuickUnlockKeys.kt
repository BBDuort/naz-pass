package com.nazpass.ui

import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyInfo
import android.security.keystore.KeyProperties
import com.nazpass.engine.AES_ALGORITHM
import com.nazpass.engine.AES_GCM_TRANSFORMATION
import com.nazpass.engine.VaultCrypto
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec

private const val PROVIDER = "AndroidKeyStore"
private const val ALIAS = "nazpass.quick_unlock"
private const val PER_USE = 0
private const val LEGACY_PER_USE = -1
internal const val WRAP_KEY_BITS = VaultCrypto.AES_KEY_BYTES * Byte.SIZE_BITS
internal const val WRAP_TAG_BITS = VaultCrypto.AUTH_TAG_BYTES * Byte.SIZE_BITS

internal interface QuickUnlockKeys {
    fun exists(): Boolean
    fun create(): Cipher
    fun decrypt(iv: ByteArray): Cipher
    fun delete()
}

internal class HardwareKeys : QuickUnlockKeys {
    private val store by lazy { KeyStore.getInstance(PROVIDER).apply { load(null) } }

    override fun exists() = store.containsAlias(ALIAS)

    override fun delete() = store.deleteEntry(ALIAS)

    @Suppress("DEPRECATION")
    internal fun specification(): KeyGenParameterSpec {
        val spec = KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setKeySize(WRAP_KEY_BITS)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setUserAuthenticationRequired(true)
            .setInvalidatedByBiometricEnrollment(true)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            spec.setUserAuthenticationParameters(PER_USE, KeyProperties.AUTH_BIOMETRIC_STRONG)
        } else {
            spec.setUserAuthenticationValidityDurationSeconds(LEGACY_PER_USE)
        }
        return spec.build()
    }

    override fun create(): Cipher {
        val key = KeyGenerator.getInstance(AES_ALGORITHM, PROVIDER).run {
            init(specification())
            generateKey()
        }
        return cipher(key).apply { init(Cipher.ENCRYPT_MODE, key) }
    }

    override fun decrypt(iv: ByteArray): Cipher {
        val key = store.getKey(ALIAS, null) as SecretKey
        return cipher(key).apply { init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(WRAP_TAG_BITS, iv)) }
    }

    @Suppress("DEPRECATION")
    private fun cipher(key: SecretKey): Cipher {
        val info = SecretKeyFactory.getInstance(AES_ALGORITHM, PROVIDER)
            .getKeySpec(key, KeyInfo::class.java) as KeyInfo
        val hardware = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            info.securityLevel == KeyProperties.SECURITY_LEVEL_TRUSTED_ENVIRONMENT ||
                info.securityLevel == KeyProperties.SECURITY_LEVEL_STRONGBOX
        } else info.isInsideSecureHardware
        check(hardware && info.isUserAuthenticationRequired && info.isUserAuthenticationRequirementEnforcedBySecureHardware)
        check(info.userAuthenticationValidityDurationSeconds in LEGACY_PER_USE..PER_USE)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            check(info.userAuthenticationType == KeyProperties.AUTH_BIOMETRIC_STRONG)
        }
        return Cipher.getInstance(AES_GCM_TRANSFORMATION)
    }
}
