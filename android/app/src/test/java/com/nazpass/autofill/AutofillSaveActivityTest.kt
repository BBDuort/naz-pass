package com.nazpass.autofill

import android.app.Activity
import android.content.Intent
import android.os.Looper
import android.view.WindowManager.LayoutParams.FLAG_SECURE
import androidx.compose.runtime.State
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.fragment.app.DialogFragment
import com.nazpass.engine.*
import com.nazpass.ui.*
import com.nazpass.ui.VaultUiFixture.Companion.MASTER
import com.nazpass.ui.VaultUiFixture.Companion.WAIT_MS
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.util.ReflectionHelpers.getField
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AutofillSaveActivityTest {
    @get:Rule val ui = createEmptyComposeRule()
    private val app get() = RuntimeEnvironment.getApplication()
    private lateinit var controller: ActivityController<AutofillSaveActivity>
    private val activity get() = controller.get()
    private lateinit var session: EphemeralUnlock
    private lateinit var review: SaveReview
    private lateinit var provider: TestDocumentProvider
    private lateinit var key: CharArray
    private lateinit var captured: CharArray

    private fun intent(token: String?) = Intent(app, AutofillSaveActivity::class.java).putExtra(SAVE_TOKEN, token)

    private fun start(vault: VaultData = vaultWith(), recent: Boolean = true) {
        provider = TestDocumentProvider.install(app)
        provider.file.writeBytes(VaultCrypto.saveVault(MASTER, vault))
        val documents = VaultDocuments(app)
        if (recent) documents.remember(documents.select(TestDocumentProvider.uri))
        val token = SaveHandoff.offer(submission())
        controller = Robolectric.buildActivity(AutofillSaveActivity::class.java, intent(token)).setup()
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        if (!recent) {
            val request = shadowOf(activity).nextStartedActivityForResult.intent
            assertEquals(Intent.ACTION_OPEN_DOCUMENT, request.action)
            controller.pause().stop()
            assertFalse(activity.isFinishing)
            controller.restart().start().resume()
            shadowOf(activity).receiveResult(request, Activity.RESULT_OK, Intent().setData(TestDocumentProvider.uri))
            assertEquals(TestDocumentProvider.uri, documents.recent()?.uri)
        }
        assertNull(SaveHandoff.claim(token))
        session = getField(activity, "session")
        review = session.review!!
        val input = getField<SecretInput>(review, "secret")
        captured = getField<State<CharArray>>(input, "buffer\$delegate").value
        assertEquals(SUBMITTED, captured.concatToString())
        ui.onNodeWithContentDescription(Ui.manualPassword).assertDoesNotExist()
        ui.onNodeWithText(Ui.generatedWarning).assertDoesNotExist()
    }

    @After fun stop() {
        if (::controller.isInitialized) controller.close()
    }

    private fun click(label: String) {
        ui.onNode(hasText(label) and hasClickAction()).performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun finishWork() {
        ui.waitUntil(WAIT_MS) {
            shadowOf(Looper.getMainLooper()).idle()
            !session.busy
        }
        ui.waitForIdle()
    }

    private fun unlock() {
        ui.onNodeWithContentDescription(Ui.master).performTextReplacement(MASTER)
        ui.onNodeWithText(Ui.unlock).performScrollTo().assertIsDisplayed().performClick()
        finishWork()
        assertTrue(session.unlocked)
        key = getField(review, "key")
        assertEquals(MASTER, key.concatToString())
        assertTrue(session.master.isEmpty())
        ui.onNodeWithContentDescription(Ui.show).assertExists()
    }

    private fun assertCleared() {
        assertTrue(activity.isFinishing)
        assertTrue(session.closed)
        assertFalse(session.unlocked)
        assertTrue(session.master.isEmpty())
        assertNull(getField<OpenedVault?>(review, "opened"))
        assertTrue(review.matches.isEmpty())
        assertNull(review.selected)
        assertTrue(review.identifier.isEmpty())
        assertTrue(review.password.isEmpty())
        assertTrue(captured.all { it == ERASED })
        if (::key.isInitialized) assertTrue(key.all { it == ERASED })
    }

    @Test fun missingInvalidAndReplayedTokensFinishBeforeUnlock() {
        val used = SaveHandoff.offer(submission())
        SaveHandoff.claim(used)!!.clear()
        for (token in listOf(null, "invalid", used)) {
            Robolectric.buildActivity(AutofillSaveActivity::class.java, intent(token)).create().use {
                assertTrue(it.get().isFinishing)
                assertTrue(it.get().window.attributes.flags and FLAG_SECURE != 0)
                assertNull(getField<EphemeralUnlock?>(it.get(), "session"))
            }
        }
    }

    @Test fun firstUsePickerAndManualModeWriteAreSerializedAndVerified() {
        start(recent = false)
        unlock()
        assertEquals(DOMAIN, review.label)
        assertEquals(USERNAME, review.identifier)
        assertEquals(ORIGIN, review.target)
        ui.onNodeWithContentDescription(Ui.label).performTextReplacement("New login")
        var verified = false
        provider.afterNextWrite = { verified = vaultIo.isLocked }
        runBlocking { vaultIo.lock() }
        try {
            click(Ui.save)
            assertTrue(session.busy)
            assertTrue(provider.writeModes.isEmpty())
        } finally {
            vaultIo.unlock()
        }
        finishWork()
        assertCleared()
        assertTrue(verified)
        assertEquals(listOf(TRUNCATE_WRITE_MODE), provider.writeModes)
        val saved = VaultCrypto.loadVault(provider.file, MASTER)
        assertFalse(saved.settings.autoSave)
        val entry = saved.autoSaved()
        assertEquals(MANUAL, entry.mode)
        assertEquals("New login", entry.label)
        assertEquals(USERNAME, entry.identifier)
        assertEquals(SUBMITTED, entry.password)
        assertEquals(listOf(ORIGIN), entry.uris)
    }

    @Config(qualifiers = "w320dp-h280dp")
    @Test fun compactReviewScrollsPastOriginAndMatchesToSave() {
        val manual = matchedAccount.copy(id = newId(), label = "Work")
        start(vaultWith(generated, manual))
        ui.onNodeWithText(ORIGIN).assert(hasAnyAncestor(hasScrollAction()))
        unlock()
        val save = ui.onNode(hasText(Ui.save) and hasClickAction())
        save.assertIsNotDisplayed()
        for (field in listOf(Ui.label, Ui.login, Ui.manualPassword, Ui.uri)) {
            ui.onNodeWithContentDescription(field).performScrollTo().assertIsDisplayed()
        }
        val uri = ui.onNodeWithContentDescription(Ui.uri)
        uri.performTextReplacement("https://other.org")
        ui.onNodeWithText(Ui.saveOriginRequired).performScrollTo().assertIsDisplayed()
        save.assertIsNotEnabled()
        uri.performScrollTo().performTextReplacement(ORIGIN)
        ui.onNodeWithText(Ui.generatedWarning).performScrollTo().assertIsDisplayed()
        ui.onNodeWithText(Ui.convertGenerated(generated.label)).performScrollTo().assertIsDisplayed()
        ui.onNodeWithText(Ui.updateManual(manual.label)).performScrollTo().assertIsDisplayed()
        save.performScrollTo().assertIsDisplayed().assertIsEnabled()
        ui.onNode(hasText(ORIGIN) and !hasSetTextAction()).assertIsNotDisplayed()
        save.performClick()
        finishWork()
        assertCleared()
        assertEquals(listOf(TRUNCATE_WRITE_MODE), provider.writeModes)
        assertEquals(SUBMITTED, VaultCrypto.loadVault(provider.file, MASTER).autoSaved().password)
    }

    @Test fun generatedConversionNeedsASecondActionAndCanBeCancelled() {
        start(vaultWith(generated))
        unlock()
        ui.onNodeWithText(Ui.generatedWarning).assertExists()
        ui.onNodeWithText(Ui.saveNewManual).assertIsSelected()
        click(Ui.convertGenerated(generated.label))
        click(Ui.save)
        ui.onNodeWithText(Ui.confirmConversion).assertExists()
        ui.onNode(isDialog()).assertExists()
        ui.onNode(hasText(Ui.cancel) and hasAnyAncestor(isDialog())).performClick()
        assertTrue(review.needsConfirmation)
        assertTrue(provider.writeModes.isEmpty())
        click(Ui.save)
        click(Ui.confirmConversion)
        finishWork()
        assertCleared()
        val saved = VaultCrypto.loadVault(provider.file, MASTER)
        val entry = saved.accounts.locationIndex().getValue(generated.id).node as AccountNode
        assertEquals(MANUAL, entry.mode)
        assertEquals(SUBMITTED, entry.password)
    }

    @Test fun externalChangeRefusesWriteAndKeepsReviewUntilCancel() {
        start(vaultWith(matchedAccount))
        unlock()
        ui.onNodeWithText(Ui.updateManual(matchedAccount.label)).assertIsSelected()
        val external = VaultCrypto.saveVault(MASTER, vaultWith(manualAccount))
        provider.file.writeBytes(external)
        click(Ui.save)
        finishWork()
        ui.onNodeWithText(Ui.documentChanged).assertExists()
        assertEquals(SUBMITTED, review.password)
        assertEquals(matchedAccount.id, review.selected?.id)
        assertTrue(provider.writeModes.isEmpty())
        assertArrayEquals(external, provider.file.readBytes())
        click(Ui.cancel)
        assertCleared()
    }

    @Test fun corruptReadBackRestoresOriginalAndCanRetryManualUpdate() {
        start(vaultWith(matchedAccount))
        unlock()
        val original = provider.file.readBytes()
        provider.afterNextWrite = { provider.file.writeBytes(byteArrayOf()) }
        click(Ui.save)
        finishWork()
        assertEquals(Ui.documentSizeMismatch, session.error)
        assertArrayEquals(original, provider.file.readBytes())
        assertEquals(SUBMITTED, review.password)
        click(Ui.save)
        finishWork()
        assertCleared()
        val saved = VaultCrypto.loadVault(provider.file, MASTER)
        assertEquals(matchedAccount.copy(password = SUBMITTED), saved.accounts.locationIndex().getValue(matchedAccount.id).node)
    }

    @Test fun stopCancelsQueuedWriteAndErasesLiveInputsImmediately() {
        start()
        unlock()
        runBlocking { vaultIo.lock() }
        try {
            click(Ui.save)
            controller.pause().stop()
            assertCleared()
        } finally {
            vaultIo.unlock()
        }
        finishWork()
        assertTrue(provider.writeModes.isEmpty())
    }

    @Test fun idleExpiryDropsReviewAndDialogWindowsAreSecure() {
        start()
        unlock()
        val dialog = DialogFragment()
        dialog.showNow(activity.supportFragmentManager, "test")
        assertTrue(dialog.requireDialog().window!!.attributes.flags and FLAG_SECURE != 0)
        dialog.dismissNow()
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(IDLE_TIMEOUT))
        assertCleared()
    }

    @Test fun backWhileLockedErasesMasterAndSubmission() {
        start()
        session.typeKey(MASTER)
        activity.onBackPressedDispatcher.onBackPressed()
        assertCleared()
    }

    @Test fun unlockedSaveReviewAppliesVaultThemeAndKeepsFlagSecure() {
        val custom = VaultSettings(
            theme = THEME_WARM_PAPER,
            customColors = mapOf(Token.Accent.field to "#3366AA"),
            protectScreenshots = false,
            autoSave = false,
        )
        start(vaultWith().copy(settings = custom))
        assertNull(session.settings)
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        unlock()
        assertEquals(custom, session.settings)
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        click(Ui.cancel)
        assertCleared()
    }
}
