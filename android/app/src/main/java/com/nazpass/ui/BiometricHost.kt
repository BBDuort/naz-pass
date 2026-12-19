package com.nazpass.ui

import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import androidx.biometric.BiometricPrompt
import androidx.fragment.app.FragmentActivity
import javax.crypto.Cipher

internal typealias BiometricResult = (Cipher?, String?) -> Unit

internal interface BiometricHost {
    fun unavailable(): String?
    fun authenticate(cipher: Cipher, enrolling: Boolean, result: BiometricResult)
    fun cancel()
}

internal class AndroidBiometricHost(activity: FragmentActivity) : BiometricHost {
    private val manager = BiometricManager.from(activity)
    private var completion: BiometricResult? = null
    private val prompt = BiometricPrompt(activity, object : BiometricPrompt.AuthenticationCallback() {
        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
            finish(result.cryptoObject?.cipher, null)
        }

        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
            val message = when (errorCode) {
                BiometricPrompt.ERROR_NEGATIVE_BUTTON, BiometricPrompt.ERROR_USER_CANCELED,
                BiometricPrompt.ERROR_CANCELED -> Ui.biometricCancelled
                BiometricPrompt.ERROR_LOCKOUT, BiometricPrompt.ERROR_LOCKOUT_PERMANENT -> Ui.biometricLockout
                BiometricPrompt.ERROR_NO_BIOMETRICS -> Ui.biometricEnrollment
                else -> Ui.biometricUnavailable
            }
            finish(null, message)
        }
    })

    private fun finish(cipher: Cipher?, message: String?) {
        val result = completion
        completion = null
        result?.invoke(cipher, message)
    }

    override fun unavailable() = when (manager.canAuthenticate(BIOMETRIC_STRONG)) {
        BiometricManager.BIOMETRIC_SUCCESS -> null
        BiometricManager.BIOMETRIC_ERROR_NONE_ENROLLED -> Ui.biometricEnrollment
        else -> Ui.biometricUnavailable
    }

    override fun authenticate(cipher: Cipher, enrolling: Boolean, result: BiometricResult) {
        completion = result
        prompt.authenticate(quickUnlockPrompt(enrolling), BiometricPrompt.CryptoObject(cipher))
    }

    override fun cancel() {
        completion = null
        prompt.cancelAuthentication()
    }
}

internal fun quickUnlockPrompt(enrolling: Boolean) = BiometricPrompt.PromptInfo.Builder()
    .setTitle(if (enrolling) Ui.enableQuickUnlock else Ui.biometricUnlock)
    .setAllowedAuthenticators(BIOMETRIC_STRONG)
    .setNegativeButtonText(if (enrolling) Ui.cancel else Ui.useMaster)
    .build()
