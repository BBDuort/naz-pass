package com.nazpass.ui

import android.net.Uri
import android.security.keystore.KeyProperties
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG
import com.nazpass.engine.AES_GCM_TRANSFORMATION
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import java.io.File
import java.nio.charset.CharacterCodingException
import javax.crypto.Cipher

@RunWith(RobolectricTestRunner::class)
class QuickUnlockStoreTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val file get() = File(app.noBackupFilesDir, QUICK_UNLOCK_FILE)
    private val keys = TestKeys()
    private val prompt = TestBiometrics()
    private val document = Document(TestDocumentProvider.uri, "test", true)
    private val other = document.copy(uri = Uri.parse(document.uri.toString().replace("test", "next")))
    private val master = "vault 🔒 e\u0301 キー".toCharArray()
    private lateinit var quick: QuickUnlock

    @Before fun setup() {
        quick = QuickUnlock(QuickUnlockStore(app, keys))
        quick.attach(prompt, document)
        assertFalse(quick.enabled)
    }

    private fun enroll() {
        quick.enroll(document, { true }) { master }
        assertTrue(prompt.enrolling)
        assertFalse(file.exists())
        prompt.succeed()
        assertTrue(quick.enabled)
        assertTrue(file.exists())
        assertTrue(keys.exists())
    }

    private fun assertCleared() {
        assertFalse(quick.enabled)
        assertFalse(file.exists())
        assertFalse(keys.exists())
    }

    @Test fun platformKeyAndBothPromptsRequirePerUseStrongBiometrics() {
        val spec = HardwareKeys().specification()
        assertEquals(WRAP_KEY_BITS, spec.keySize)
        assertEquals(KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT, spec.purposes)
        assertEquals(listOf(KeyProperties.BLOCK_MODE_GCM), spec.blockModes.toList())
        assertEquals(listOf(KeyProperties.ENCRYPTION_PADDING_NONE), spec.encryptionPaddings.toList())
        assertTrue(spec.isUserAuthenticationRequired)
        assertTrue(spec.isInvalidatedByBiometricEnrollment)
        assertEquals(KeyProperties.AUTH_BIOMETRIC_STRONG, spec.userAuthenticationType)
        assertEquals(0, spec.userAuthenticationValidityDurationSeconds)
        assertEquals(BIOMETRIC_STRONG, quickUnlockPrompt(true).allowedAuthenticators)
        assertEquals(BIOMETRIC_STRONG, quickUnlockPrompt(false).allowedAuthenticators)
    }

    @Test fun freshControllerUnwrapsOnlyOnceAndErasesTemporaryChars() {
        enroll()
        assertFalse(file.readBytes().decodeToString().contains(String(master)))
        val restored = QuickUnlock(QuickUnlockStore(app, keys))
        restored.attach(prompt, document)
        assertTrue(restored.enabled)
        var opened: CharArray? = null
        restored.unlock(document, { true }) {
            assertNull(opened)
            assertArrayEquals(master, it)
            opened = it
        }
        assertFalse(prompt.enrolling)
        assertNull(opened)
        prompt.succeed()
        prompt.succeed()
        assertArrayEquals(CharArray(master.size), opened)
    }

    @Test fun clearsUtf8AndCharBuffersEvenOnFailure() {
        lateinit var encoded: ByteArray
        assertThrows(IllegalStateException::class.java) {
            withMasterBytes(master) {
                encoded = it
                error("cipher failed")
            }
        }
        assertArrayEquals(ByteArray(encoded.size), encoded)
        val bytes = String(master).encodeToByteArray()
        lateinit var decoded: CharArray
        assertThrows(IllegalStateException::class.java) {
            withDecodedMaster(bytes) {
                decoded = it
                error("open failed")
            }
        }
        assertArrayEquals(ByteArray(bytes.size), bytes)
        assertArrayEquals(CharArray(master.size), decoded)
        val malformed = byteArrayOf(0xFF.toByte())
        assertThrows(CharacterCodingException::class.java) { withDecodedMaster(malformed) { fail() } }
        assertArrayEquals(ByteArray(malformed.size), malformed)
    }

    @Test fun temporaryAccessCannotCreateOrReuseAnEnrollment() {
        val temporary = document.copy(hasPersistentAccess = false)
        quick.enroll(temporary, { true }) { throw AssertionError("unexpected master access") }
        assertCleared()
        enroll()
        quick.refresh(temporary)
        assertCleared()
    }

    @Test fun anotherUriRejectsAndDeletesTheRecord() {
        enroll()
        quick.refresh(other)
        assertCleared()
        assertEquals(Ui.biometricReset, quick.status)
    }

    @Test fun changingStoredUriCannotRebindAuthenticatedCiphertext() {
        enroll()
        java.io.RandomAccessFile(file, "rw").use { it.writeUTF(other.uri.toString()) }
        quick.refresh(other)
        assertTrue(quick.enabled)
        quick.unlock(other, { true }) { fail() }
        prompt.succeed()
        assertCleared()
    }

    @Test fun malformedRecordAndMissingAliasFailClosed() {
        enroll()
        file.writeBytes(file.readBytes().dropLast(1).toByteArray())
        quick.refresh(document)
        assertCleared()
        enroll()
        keys.delete()
        quick.refresh(document)
        assertCleared()
    }

    @Test fun invalidatedKeyAndBadTagResetBothParts() {
        enroll()
        keys.invalidated = true
        quick.unlock(document, { true }) { fail() }
        assertCleared()
        assertEquals(Ui.biometricReset, quick.status)
        keys.invalidated = false
        enroll()
        file.writeBytes(file.readBytes().apply { this[lastIndex] = last().inc() })
        quick.unlock(document, { true }) { fail() }
        prompt.succeed()
        assertCleared()
        assertEquals(Ui.biometricReset, quick.status)
    }

    @Test fun mismatchedCipherOrCancelledEnrollmentNeverReadsMaster() {
        quick.enroll(document, { true }) { throw AssertionError("unexpected master access") }
        prompt.callback(Cipher.getInstance(AES_GCM_TRANSFORMATION), null)
        assertCleared()
        quick.enroll(document, { true }) { throw AssertionError("unexpected master access") }
        prompt.reject(Ui.biometricCancelled)
        assertCleared()
        assertEquals(Ui.biometricCancelled, quick.status)
    }

    @Test fun lockoutOrTemporaryOutagePreservesEnrollmentButRemovalClearsIt() {
        enroll()
        quick.unlock(document, { true }) { fail() }
        prompt.reject(Ui.biometricLockout)
        assertEquals(Ui.biometricLockout, quick.gateStatus)
        prompt.problem = Ui.biometricUnavailable
        quick.refresh(document)
        assertFalse(quick.available)
        assertTrue(quick.enabled)
        prompt.problem = Ui.biometricEnrollment
        quick.refresh(document)
        assertCleared()
        assertEquals(Ui.biometricEnrollment, quick.gateStatus)
    }

    @Test fun failedAliasDeletionStillDeletesFileAndAllowsRetry() {
        enroll()
        keys.deleteFails = true
        quick.disable()
        assertFalse(file.exists())
        assertTrue(quick.cleanupFailed)
        keys.deleteFails = false
        quick.disable()
        assertCleared()
    }

    @Test fun disappearingRecordRemovesTheRemainingAlias() {
        enroll()
        assertTrue(file.delete())
        quick.refresh(document)
        assertCleared()
    }

    @Test fun detachedHostCannotCompleteEnrollmentAfterReplacement() {
        quick.enroll(document, { true }) { throw AssertionError("unexpected master access") }
        quick.detach(prompt)
        quick.attach(TestBiometrics(), document)
        prompt.succeed()
        assertTrue(prompt.cancelled)
        assertCleared()
    }
}
