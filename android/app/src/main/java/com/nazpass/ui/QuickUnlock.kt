package com.nazpass.ui

import android.security.keystore.KeyPermanentlyInvalidatedException
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import javax.crypto.Cipher

internal class QuickUnlock(private val store: QuickUnlockStore) {
    private var host: BiometricHost? = null
    private var pending by mutableStateOf<Cipher?>(null)
    private var unavailable by mutableStateOf<String?>(Ui.biometricUnavailable)
    private var message by mutableStateOf<String?>(null)
    var enabled by mutableStateOf(false)
        private set
    val prompting get() = pending != null
    val available get() = unavailable == null && !prompting
    val status get() = if (cleanupFailed) message else unavailable ?: message
    val gateStatus get() = if (enabled) status else message
    val cleanupFailed get() = message == Ui.biometricCleanupFailed

    fun attach(next: BiometricHost, document: Document?) {
        if (host !== next) cancel()
        host = next
        refresh(document)
    }

    fun detach(previous: BiometricHost) {
        if (host !== previous) return
        cancel()
        host = null
        unavailable = Ui.biometricUnavailable
    }

    fun refresh(document: Document?) {
        if (prompting) return
        val previous = unavailable
        unavailable = try {
            val current = host
            if (current == null) Ui.biometricUnavailable else current.unavailable()
        } catch (_: Exception) {
            Ui.biometricUnavailable
        }
        if (previous != unavailable && !cleanupFailed) message = null
        try {
            val present = store.enabled(document)
            if (enabled && !present) return disable(Ui.biometricReset)
            enabled = present && !cleanupFailed
            if (enabled && unavailable == Ui.biometricEnrollment) disable(unavailable)
        } catch (_: Exception) {
            disable(Ui.biometricReset)
        }
    }

    private fun cancelPrompt() {
        if (!prompting) return
        pending = null
        runCatching { host?.cancel() }
    }

    fun cancel() {
        if (!prompting) return
        cancelPrompt()
        if (!enabled) disable()
    }

    fun disable(reason: String? = null) {
        cancelPrompt()
        enabled = false
        message = if (store.clear()) reason else Ui.biometricCleanupFailed
    }

    fun enroll(document: Document, valid: () -> Boolean, master: () -> CharArray) {
        start(document, true, valid) { cipher ->
            store.wrap(document, cipher, master(), valid)
            check(valid())
            enabled = true
        }
    }

    fun unlock(document: Document, valid: () -> Boolean, open: (CharArray) -> Unit) {
        start(document, false, valid) { cipher -> store.unwrap(document, cipher, open) }
    }

    private fun start(document: Document, enrolling: Boolean, valid: () -> Boolean, use: (Cipher) -> Unit) {
        val active = host ?: return
        if (prompting || !document.hasPersistentAccess || !valid()) return
        refresh(document)
        if (!available || enabled == enrolling || cleanupFailed) return
        message = null
        val requested = try {
            store.prepare(document, enrolling)
        } catch (_: Exception) {
            disable(if (enrolling) Ui.biometricUnavailable else Ui.biometricReset)
            return
        }
        pending = requested
        try {
            active.authenticate(requested, enrolling) { authenticated, error ->
                if (pending !== requested) return@authenticate
                pending = null
                if (!valid()) {
                    if (enrolling) disable()
                    return@authenticate
                }
                if (error != null || authenticated !== requested) {
                    val reason = error ?: Ui.biometricCancelled
                    if (enrolling || reason == Ui.biometricEnrollment) disable(reason) else message = reason
                    return@authenticate
                }
                try {
                    use(authenticated)
                } catch (_: Exception) {
                    disable(if (enrolling) Ui.biometricUnavailable else Ui.biometricReset)
                }
            }
        } catch (_: KeyPermanentlyInvalidatedException) {
            disable(Ui.biometricReset)
        } catch (_: Exception) {
            cancel()
            if (!cleanupFailed) message = Ui.biometricUnavailable
        }
    }
}
