package com.nazpass.ui

import android.os.Looper
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import com.nazpass.ui.VaultUiFixture.Companion.MASTER
import com.nazpass.ui.VaultUiFixture.Companion.WAIT_MS
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.shadow.api.Shadow

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp", shadows = [DocumentPermissionShadow::class])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class QuickUnlockUiTest {
    @get:Rule val ui = createComposeRule()
    private val app get() = RuntimeEnvironment.getApplication()
    private val keys = TestKeys()
    private val prompt = TestBiometrics()
    private lateinit var session: VaultSession

    @Before fun setup() {
        TestDocumentProvider.install(app)
        session = VaultSession(app, QuickUnlockStore(app, keys))
        session.quickUnlock.attach(prompt, session.document)
        ui.setContent { NazPass(session) }
    }

    @After fun close() {
        ui.runOnIdle { session.lock() }
    }

    private fun click(text: String) {
        ui.onNode(hasText(text) and hasClickAction()).performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun finishWork() {
        ui.waitUntil(WAIT_MS) {
            shadowOf(Looper.getMainLooper()).idle()
            !session.busy && !session.saving
        }
        ui.waitForIdle()
    }

    private fun settings() {
        ui.runOnIdle { session.select(TestDocumentProvider.uri, true) }
        ui.onNodeWithText(Ui.biometricUnlock).assertDoesNotExist()
        ui.runOnIdle { session.open(MASTER, MASTER) }
        finishWork()
        click(Ui.vaultSettings)
    }

    private fun enableAndLock() {
        settings()
        click(Ui.enableQuickUnlock)
        assertTrue(prompt.enrolling)
        ui.runOnIdle { prompt.succeed() }
        ui.onNodeWithText(Ui.disableQuickUnlock).assertIsEnabled()
        click(Ui.lock)
        ui.onNodeWithContentDescription(Ui.master).assertIsEnabled()
        ui.onNodeWithText(Ui.biometricUnlock).assertIsEnabled()
    }

    @Test fun enableBiometricUnlockAndDisableThroughSettings() {
        enableAndLock()
        click(Ui.biometricUnlock)
        assertFalse(prompt.enrolling)
        ui.runOnIdle { prompt.succeed() }
        finishWork()
        assertNotNull(session.vault)
        click(Ui.vaultSettings)
        click(Ui.disableQuickUnlock)
        assertFalse(keys.exists())
        ui.onNodeWithText(Ui.enableQuickUnlock).assertIsEnabled()
        click(Ui.lock)
        ui.onNodeWithText(Ui.biometricUnlock).assertDoesNotExist()
    }

    @Test fun cancelledPromptAndUnavailableHardwareKeepPasswordUsable() {
        enableAndLock()
        click(Ui.biometricUnlock)
        ui.runOnIdle { prompt.reject(Ui.biometricCancelled) }
        ui.onNodeWithText(Ui.biometricCancelled).assertExists()
        ui.runOnIdle {
            prompt.problem = Ui.biometricUnavailable
            session.quickUnlock.refresh(session.document)
        }
        ui.onNodeWithText(Ui.biometricUnavailable).assertExists()
        ui.onNodeWithText(Ui.biometricUnlock).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.master).performTextReplacement(MASTER)
        click(Ui.unlock)
        finishWork()
        assertNotNull(session.vault)
        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.disableQuickUnlock).assertIsEnabled()
    }

    @Test fun unenrolledDeviceExplainsDisabledAction() {
        prompt.problem = Ui.biometricEnrollment
        settings()
        ui.onNodeWithText(Ui.enableQuickUnlock).assertIsNotEnabled()
        ui.onNodeWithText(Ui.biometricEnrollment).assertExists()
    }

    @Test fun temporaryDocumentHasNoEnrollmentAction() {
        Shadow.extract<DocumentPermissionShadow>(app.contentResolver).deniedUri = TestDocumentProvider.uri
        settings()
        ui.onNodeWithText(Ui.enableQuickUnlock).assertDoesNotExist()
        ui.onNodeWithText(Ui.disableQuickUnlock).assertDoesNotExist()
        ui.onNodeWithText(Ui.rotate).assertExists()
    }
}
