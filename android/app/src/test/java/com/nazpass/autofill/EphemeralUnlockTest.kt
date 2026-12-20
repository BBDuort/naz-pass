package com.nazpass.autofill

import android.os.Looper
import com.nazpass.engine.*
import com.nazpass.ui.*
import com.nazpass.ui.VaultUiFixture.Companion.MASTER
import com.nazpass.ui.VaultUiFixture.Companion.WAIT_MS
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

private const val POLL_MS = 10L
private const val FIRST = 0
private const val ONE_WRITE = 1
internal val matchedAccount = AccountNode(newId(), "Personal", "alex", mode = MANUAL, config = emptyMap(),
    password = "synthetic secret", uris = listOf(DOMAIN))
internal val manualAccount = matchedAccount.copy(id = newId(), label = "Work", identifier = "jo",
    password = "synthetic manual", uris = listOf("other.example"), customFields = listOf(CustomField("Region", "Pacific")))

internal fun TestDocumentProvider.populate(settings: VaultSettings = VaultSettings()) {
    val vault = emptyVault()
    val folder = FolderNode(newId(), "Nested", listOf(manualAccount, matchedAccount))
    file.writeBytes(VaultCrypto.saveVault(
        MASTER,
        vault.copy(accounts = vault.accounts.copy(children = listOf(folder)), settings = settings),
    ))
}

@RunWith(RobolectricTestRunner::class)
class EphemeralUnlockTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val prompt = TestBiometrics()
    private val keys = TestKeys()
    private lateinit var documents: VaultDocuments
    private lateinit var session: EphemeralUnlock
    private lateinit var provider: TestDocumentProvider

    @Before fun setUp() {
        provider = TestDocumentProvider.install(app)
        provider.populate()
        documents = VaultDocuments(app)
        session = EphemeralUnlock(documents, QuickUnlockStore(app, keys), prompt, ORIGIN) { session.close() }
        session.select(TestDocumentProvider.uri)
        assertEquals(session.document, documents.recent())
    }

    @After fun tearDown() = session.close()

    private fun finishWork() {
        val deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(WAIT_MS)
        while (session.busy) {
            check(System.nanoTime() < deadline)
            Thread.sleep(POLL_MS)
            shadowOf(Looper.getMainLooper()).idle()
        }
    }

    private fun enroll() {
        session.quick.enroll(documents.recent()!!, { true }) { MASTER.toCharArray() }
        prompt.succeed()
        assertTrue(session.quick.enabled)
    }

    private fun assertCleared() {
        assertTrue(session.closed)
        assertFalse(session.unlocked)
        assertNull(session.settings)
        assertTrue(session.master.isEmpty())
        assertTrue(session.query.isEmpty())
        assertTrue(session.rows().isEmpty())
        session.choose(FIRST) { fail("A closed session delivered an account") }
    }

    @Test fun masterFailureRetryMatchAndManualSearch() {
        session.typeKey("wrong")
        session.unlock()
        assertEquals("", session.master)
        finishWork()
        assertEquals(INCORRECT_VAULT_KEY, session.error)
        assertTrue(session.rows().isEmpty())
        session.typeKey(MASTER)
        session.unlock()
        assertEquals("", session.master)
        finishWork()
        assertEquals(listOf(matchedAccount.label, manualAccount.label), session.rows().map { it.label })
        assertTrue(session.rows().first().matched)
        session.search(manualAccount.password)
        assertTrue(session.rows().isEmpty())
        for (query in listOf("WORK", "jo", "other.example", "Region", "pacific")) {
            session.search(query)
            assertEquals(manualAccount.label, session.rows().single().label)
        }
        var chosen: AccountNode? = null
        session.choose(session.rows().single().index) { chosen = it }
        assertEquals(manualAccount, chosen)
        assertCleared()
        assertTrue(provider.writeModes.isEmpty())
    }

    @Test fun authenticatedCipherOpensLatchedVaultAndDeliversOneMatch() {
        enroll()
        session.authenticate()
        assertFalse(prompt.enrolling)
        prompt.succeed()
        finishWork()
        assertTrue(session.unlocked)
        var chosen: AccountNode? = null
        session.choose(FIRST) { chosen = it }
        assertEquals(matchedAccount, chosen)
        assertCleared()
    }

    @Test fun authenticatedSaveReleasesReviewOnCloseWhileCommittedWriteFinishes() {
        session.close()
        val review = SaveReview(submission())
        session = EphemeralUnlock(documents, QuickUnlockStore(app, keys), prompt, ORIGIN, review) { session.close() }
        enroll()
        session.authenticate()
        prompt.succeed()
        finishWork()
        assertTrue(session.unlocked)
        assertEquals(matchedAccount.id, review.selected?.id)
        assertTrue(session.rows().isEmpty())
        val writing = CountDownLatch(ONE_WRITE)
        val release = CountDownLatch(ONE_WRITE)
        provider.beforeWrite = {
            writing.countDown()
            check(release.await(WAIT_MS, TimeUnit.MILLISECONDS))
        }
        try {
            session.save { fail("A closed review was delivered a result") }
            assertTrue(writing.await(WAIT_MS, TimeUnit.MILLISECONDS))
            session.close()
            assertCleared()
            assertEquals("", review.password)
            assertTrue(review.copyKey().all { it == ERASED })
        } finally {
            release.countDown()
        }
        finishWork()
        val entry = VaultCrypto.loadVault(provider.file, MASTER).accounts.locationIndex().getValue(matchedAccount.id).node
        assertEquals(matchedAccount.copy(password = SUBMITTED), entry)
        assertEquals(NoticeSeverity.Success, documents.writeNotice(documents.recent())?.severity)
    }

    @Test fun biometricCancellationKeepsPasswordFallbackAndIdleClosesPicker() {
        enroll()
        session.authenticate()
        prompt.reject(Ui.biometricCancelled)
        assertFalse(session.unlocked)
        session.typeKey(MASTER)
        session.unlock()
        finishWork()
        assertTrue(session.unlocked)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(IDLE_TIMEOUT))
        assertCleared()
    }

    @Test fun lateBiometricSuccessCannotReviveSession() {
        enroll()
        session.authenticate()
        session.close()
        prompt.succeed()
        assertTrue(prompt.cancelled)
        assertCleared()
    }

    @Test fun cancelledReadWaitingForVaultIoNeverOpensDocument() {
        var read = false
        provider.beforeNextRead = { read = true }
        runBlocking { vaultIo.lock() }
        try {
            session.typeKey(MASTER)
            session.unlock()
            assertTrue(session.busy)
            session.close()
            assertCleared()
        } finally {
            vaultIo.unlock()
        }
        finishWork()
        assertFalse(read)
        assertCleared()
    }

    @Test fun settingsLoadedOnUnlockAndClearedOnClose() {
        val custom = VaultSettings(theme = THEME_WARM_PAPER, customColors = mapOf(Token.Accent.field to "#33AA77"))
        provider.populate(custom)
        assertNull(session.settings)
        session.typeKey(MASTER)
        session.unlock()
        finishWork()
        assertEquals(custom, session.settings)
        session.close()
        assertCleared()
    }

    @Test fun emptySingleValueSelectionShowsInlineErrorWithoutClosing() {
        val emptyLogin = AccountNode(newId(), "NoLogin", "", mode = MANUAL, config = emptyMap(),
            password = "secret value", uris = listOf(DOMAIN))
        val vault = emptyVault()
        val folder = FolderNode(newId(), "Nested", listOf(emptyLogin))
        provider.file.writeBytes(VaultCrypto.saveVault(MASTER, vault.copy(accounts = vault.accounts.copy(children = listOf(folder)))))
        session.typeKey(MASTER)
        session.unlock()
        finishWork()
        assertTrue(session.unlocked)
        var delivered: AccountNode? = null
        session.choose(FIRST, FillMode.Identifier) { delivered = it }
        assertNull(delivered)
        assertFalse(session.closed)
        assertTrue(session.unlocked)
        assertEquals(Ui.emptyLoginError, session.error)
        session.clearError()
        assertNull(session.error)
        session.choose(FIRST, FillMode.Password) { delivered = it }
        assertEquals(emptyLogin, delivered)
        assertCleared()
    }
}
