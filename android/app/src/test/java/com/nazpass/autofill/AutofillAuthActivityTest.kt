package com.nazpass.autofill

import android.app.Activity
import android.app.assist.AssistStructure
import android.content.Intent
import android.os.Looper
import android.service.autofill.Dataset
import android.view.WindowManager.LayoutParams.FLAG_SECURE
import android.view.autofill.AutofillManager
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.core.content.IntentCompat
import com.nazpass.engine.*
import com.nazpass.ui.*
import com.nazpass.ui.VaultUiFixture.Companion.MASTER
import com.nazpass.ui.VaultUiFixture.Companion.WAIT_MS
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

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AutofillAuthActivityTest {
    @get:Rule val ui = createEmptyComposeRule()
    private val app get() = RuntimeEnvironment.getApplication()
    private lateinit var controller: ActivityController<AutofillAuthActivity>
    private val activity get() = controller.get()
    private lateinit var session: EphemeralUnlock

    private fun start(
        structure: AssistStructure,
        recent: Boolean = true,
        manual: Boolean = false,
        settings: VaultSettings = VaultSettings(),
    ) {
        TestDocumentProvider.install(app).populate(settings)
        val documents = VaultDocuments(app)
        if (recent) documents.remember(documents.select(TestDocumentProvider.uri))
        val intent = Intent(app, AutofillAuthActivity::class.java).putExtra(AutofillManager.EXTRA_ASSIST_STRUCTURE, structure)
        if (manual) intent.putExtra(EXTRA_MANUAL_REQUEST, true)
        controller = Robolectric.buildActivity(AutofillAuthActivity::class.java, intent).setup()
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        session = getField(activity, "session")
    }

    @After fun stop() {
        if (::controller.isInitialized) controller.close()
    }

    private fun click(label: String) {
        ui.onNode(hasText(label) and hasClickAction()).performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun unlock() {
        ui.onNodeWithContentDescription(Ui.master).performTextReplacement(MASTER)
        click(Ui.unlock)
        ui.waitUntil(WAIT_MS) {
            shadowOf(Looper.getMainLooper()).idle()
            !session.busy
        }
        assertTrue(session.unlocked)
        ui.onNodeWithText(manualAccount.password).assertDoesNotExist()
    }

    private fun result(): Dataset {
        assertTrue(activity.isFinishing)
        assertTrue(session.closed)
        assertTrue(session.rows().isEmpty())
        assertEquals(Activity.RESULT_OK, shadowOf(activity).resultCode)
        val intent = shadowOf(activity).resultIntent!!
        assertTrue(intent.getBooleanExtra(AutofillManager.EXTRA_AUTHENTICATION_RESULT_EPHEMERAL_DATASET, false))
        val dataset = IntentCompat.getParcelableExtra(intent, AutofillManager.EXTRA_AUTHENTICATION_RESULT, Dataset::class.java)!!
        assertEquals(Ui.app, dataset.menuTitle())
        return dataset
    }

    @Test fun matchedSelectionReturnsOnlyRequestedFieldsAndFinishes() {
        val login = node(LOGIN, DOMAIN)
        val password = node(PASSWORD, DOMAIN)
        start(structure(CHROME, login, password))
        ui.onNodeWithText(ORIGIN).assertExists()
        ui.onNodeWithText(matchedAccount.label).assertDoesNotExist()
        unlock()
        ui.onNodeWithText(Ui.autofillMatches).assertExists()
        click(matchedAccount.label)
        assertEquals(mapOf(login.autofillId to matchedAccount.identifier, password.autofillId to matchedAccount.password),
            result().values())
    }

    @Test fun unverifiedManualSelectionCannotFillAnotherOrigin() {
        val focus = node(PASSWORD, DOMAIN) { setFocused(true) }
        start(structure(CHROME, node(LOGIN, "other.example"), focus))
        ui.onNodeWithText(Ui.unverifiedOrigin).assertExists()
        unlock()
        ui.onNodeWithText(Ui.autofillMatches).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.search).performTextReplacement("Pacific")
        ui.onNodeWithText(matchedAccount.label).assertDoesNotExist()
        click(manualAccount.label)
        assertEquals(mapOf(focus.autofillId to manualAccount.password), result().values())
    }

    @Test fun backDropsUnlockedStateWithoutPayload() {
        start(structure(NATIVE, node(PASSWORD)))
        unlock()
        ui.runOnIdle { activity.onBackPressedDispatcher.onBackPressed() }
        assertEquals(Activity.RESULT_CANCELED, shadowOf(activity).resultCode)
        assertNull(shadowOf(activity).resultIntent)
        assertTrue(session.closed)
        assertTrue(session.rows().isEmpty())
    }

    @Test fun firstUseOpensDocumentPickerAndCancelClearsInput() {
        start(structure(NATIVE, node(PASSWORD)), recent = false)
        ui.onNodeWithContentDescription(Ui.master).assertDoesNotExist()
        click(Ui.open)
        val request = shadowOf(activity).nextStartedActivityForResult.intent
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, request.action)
        ui.runOnIdle {
            shadowOf(activity).receiveResult(request, Activity.RESULT_OK, Intent().setData(TestDocumentProvider.uri))
        }
        assertEquals(TestDocumentProvider.uri, VaultDocuments(app).recent()?.uri)
        ui.onNodeWithContentDescription(Ui.master).performTextReplacement(MASTER)
        click(Ui.cancel)
        assertTrue(session.master.isEmpty())
        assertTrue(session.closed)
        assertEquals(Activity.RESULT_CANCELED, shadowOf(activity).resultCode)
    }

    @Test fun backgroundingThePickerCancelsImmediately() {
        start(structure(NATIVE, node(LOGIN)))
        unlock()
        controller.pause().stop()
        assertTrue(session.closed)
        assertTrue(session.rows().isEmpty())
        assertEquals(Activity.RESULT_CANCELED, shadowOf(activity).resultCode)
    }

    @Test fun unlockedPickerAppliesVaultThemeWhileKeepingGateAndFlagSecure() {
        val custom = VaultSettings(
            theme = THEME_WARM_PAPER,
            customColors = mapOf(Token.Accent.field to "#228855"),
            protectScreenshots = false,
        )
        start(structure(CHROME, node(LOGIN, DOMAIN), node(PASSWORD, DOMAIN)), settings = custom)
        assertNull(session.settings)
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        unlock()
        assertEquals(custom, session.settings)
        assertTrue(activity.window.attributes.flags and FLAG_SECURE != 0)
        ui.onNodeWithText(Ui.fillModeBoth).assertIsSelected()
        ui.onNodeWithText(Ui.fillModeLogin).assertExists()
        ui.onNodeWithText(Ui.fillModePassword).assertExists()
    }

    @Test fun fillModeChipSelectsOnlyLoginOnTwoFieldForm() {
        val login = node(LOGIN, DOMAIN)
        val password = node(PASSWORD, DOMAIN)
        start(structure(CHROME, login, password))
        unlock()
        ui.onNodeWithText(Ui.fillModeLogin).performClick()
        click(matchedAccount.label)
        assertEquals(mapOf(login.autofillId to matchedAccount.identifier), result().values())
    }

    @Test fun manualFallbackShowsOnlySingleValueModesAndFillsChosenValue() {
        val focused = node { setHint("Portal code"); setFocused(true) }
        start(structure(NATIVE, focused), manual = true)
        ui.onNodeWithText(Ui.fillManual).assertExists()
        unlock()
        ui.onNodeWithText(Ui.fillModeBoth).assertDoesNotExist()
        ui.onNodeWithText(Ui.fillModeLogin).assertIsSelected()
        ui.onNodeWithText(Ui.fillModePassword).performClick()
        click(matchedAccount.label)
        assertEquals(mapOf(focused.autofillId to matchedAccount.password), result().values())
    }

    @Test fun emptySingleValueChoiceShowsInlineErrorWithoutClosingPicker() {
        val emptyLogin = AccountNode(newId(), "NoLogin", "", mode = MANUAL, config = emptyMap(),
            password = "synthetic-password", uris = listOf(DOMAIN))
        val vault = emptyVault()
        val folder = FolderNode(newId(), "Nested", listOf(emptyLogin))
        val provider = TestDocumentProvider.install(app)
        provider.file.writeBytes(VaultCrypto.saveVault(MASTER, vault.copy(accounts = vault.accounts.copy(children = listOf(folder)))))
        val documents = VaultDocuments(app)
        documents.remember(documents.select(TestDocumentProvider.uri))
        val login = node(LOGIN, DOMAIN)
        val password = node(PASSWORD, DOMAIN)
        val intent = Intent(app, AutofillAuthActivity::class.java)
            .putExtra(AutofillManager.EXTRA_ASSIST_STRUCTURE, structure(CHROME, login, password))
        controller = Robolectric.buildActivity(AutofillAuthActivity::class.java, intent).setup()
        session = getField(activity, "session")
        unlock()
        ui.onNodeWithText(Ui.fillModeLogin).performClick()
        click(emptyLogin.label)
        assertFalse(session.closed)
        assertTrue(session.unlocked)
        ui.onNodeWithText(Ui.emptyLoginError).assertExists()
        ui.onNodeWithText(Ui.fillModePassword).performClick()
        ui.onNodeWithText(Ui.emptyLoginError).assertDoesNotExist()
        click(emptyLogin.label)
        assertEquals(mapOf(password.autofillId to emptyLogin.password), result().values())
    }
}
