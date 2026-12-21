package com.nazpass.ui

import android.net.Uri
import android.os.Looper
import com.nazpass.engine.VaultCrypto
import com.nazpass.engine.emptyVault
import com.nazpass.ui.VaultUiFixture.Companion.MASTER
import com.nazpass.ui.VaultUiFixture.Companion.WAIT_MS
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.shadows.ShadowSystemClock
import java.io.File
import java.io.IOException
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

@RunWith(RobolectricTestRunner::class)
class QuickUnlockSessionTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val record get() = File(app.noBackupFilesDir, QUICK_UNLOCK_FILE)
    private val keys = TestKeys()
    private val prompt = TestBiometrics()
    private lateinit var provider: TestDocumentProvider
    private lateinit var session: VaultSession

    @Before fun setup() {
        provider = TestDocumentProvider.install(app)
        session = VaultSession(app, QuickUnlockStore(app, keys))
        session.quickUnlock.attach(prompt, session.document)
        session.select(TestDocumentProvider.uri, true)
        session.open(MASTER, MASTER)
        finishWork()
        assertNotNull(session.vault)
    }

    @After fun close() {
        session.lock()
        finishWork()
    }

    private fun finishWork() {
        val deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(WAIT_MS)
        while (session.busy || session.saving) {
            check(System.nanoTime() < deadline)
            Thread.sleep(POLL_MS)
            shadowOf(Looper.getMainLooper()).idle()
        }
    }

    private fun enroll() {
        session.enrollBiometrics()
        prompt.succeed()
        assertTrue(session.quickUnlock.enabled)
        assertTrue(record.exists())
        assertTrue(keys.exists())
    }

    private fun assertCleared() {
        assertFalse(session.quickUnlock.enabled)
        assertFalse(record.exists())
        assertFalse(keys.exists())
    }

    @Test fun forgetRecentDeletesBothPartsAndDiscardsPendingUnlock() {
        enroll()
        session.lock()
        session.unlockWithBiometrics()
        assertFalse(prompt.enrolling)
        session.forgetRecent()
        prompt.succeed()
        assertTrue(prompt.cancelled)
        assertNull(session.document)
        assertNull(session.vault)
        assertFalse(session.busy)
        assertCleared()
    }

    @Test fun sameSelectionSurvivesButSwitchWipesBeforeOpening() {
        enroll()
        session.lock()
        session.select(TestDocumentProvider.uri, false)
        assertTrue(session.quickUnlock.enabled)
        session.select(Uri.withAppendedPath(TestDocumentProvider.uri, "other"), false)
        assertCleared()
    }

    @Test fun failedRotationPreservesEnrollmentAndVerifiedRotationDeletesIt() {
        enroll()
        provider.beforeWrite = { throw IOException() }
        assertNull(session.rotate(MASTER, NEXT, NEXT))
        finishWork()
        assertTrue(session.quickUnlock.enabled)
        provider.beforeWrite = null
        assertNull(session.rotate(MASTER, NEXT, NEXT))
        finishWork()
        assertEquals(Ui.rotated, session.notice?.message)
        assertCleared()
        assertEquals(session.vault, VaultCrypto.loadVault(provider.file, NEXT))
    }

    @Test fun committedRotationAfterLockClearsRecordAndKeepsWriteNotice() {
        enroll()
        val committing = CountDownLatch(ONE_WRITE)
        val finish = CountDownLatch(ONE_WRITE)
        provider.beforeWrite = {
            committing.countDown()
            check(finish.await(WAIT_MS, TimeUnit.MILLISECONDS))
        }
        try {
            assertNull(session.rotate(MASTER, NEXT, NEXT))
            assertTrue(committing.await(WAIT_MS, TimeUnit.MILLISECONDS))
            session.lock()
            assertNull(session.vault)
            assertTrue(session.protectScreenshots)
            assertTrue(session.busy)
            assertTrue(record.exists())
        } finally {
            finish.countDown()
        }
        finishWork()
        assertCleared()
        assertEquals(Ui.lockedRotated, VaultDocuments(app).writeNotice(session.document)?.message)
        assertEquals(emptyVault(), VaultCrypto.loadVault(provider.file, NEXT))
    }

    @Test fun expiryBeforeTimerDispatchRejectsEnrollmentAtTheCallback() {
        session.enrollBiometrics()
        ShadowSystemClock.advanceBy(Duration.ofMillis(IDLE_TIMEOUT))
        prompt.succeed()
        assertNull(session.vault)
        assertEquals(Ui.timedOut, session.notice?.message)
        assertCleared()
    }

    @Test fun expiredGenerationCannotEnrollAfterReopeningSameVault() {
        session.enrollBiometrics()
        session.lock()
        assertTrue(prompt.cancelled)
        session.open(MASTER, "")
        finishWork()
        prompt.succeed()
        assertNotNull(session.vault)
        assertCleared()
    }

    @Test fun rotationCancelsPendingEnrollmentAndIgnoresDelayedSuccess() {
        session.enrollBiometrics()
        assertNull(session.rotate(MASTER, NEXT, NEXT))
        finishWork()
        prompt.succeed()
        assertEquals(Ui.rotated, session.notice?.message)
        assertCleared()
    }

    @Test fun staleKeyAfterExternalRotationIsClearedAndPasswordStillWorks() {
        enroll()
        session.lock()
        VaultCrypto.saveVault(provider.file, NEXT, emptyVault())
        session.unlockWithBiometrics()
        prompt.succeed()
        finishWork()
        assertNull(session.vault)
        assertCleared()
        session.open(NEXT, "")
        finishWork()
        assertNotNull(session.vault)
    }

    private companion object {
        const val NEXT = "replacement test key"
        const val ONE_WRITE = 1
        const val POLL_MS = 10L
    }
}
