package com.nazpass.ui

import android.app.Activity
import android.app.Application
import android.content.ClipData
import android.content.ClipDescription
import android.content.Intent
import android.os.Bundle
import android.os.Looper
import android.os.Parcel
import android.view.WindowManager
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.lifecycle.ViewModelProvider
import androidx.test.platform.app.InstrumentationRegistry
import com.nazpass.MainActivity
import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NazPassUiTest {
    @get:Rule val ui = createAndroidComposeRule<MainActivity>()
    private lateinit var provider: TestDocumentProvider
    private val file: File get() = provider.file
    private lateinit var session: VaultSession

    @Before fun setup() {
        provider = TestDocumentProvider.install(ui.activity)
        session = ViewModelProvider(ui.activity)[VaultSession::class.java]
    }

    private fun click(label: String) {
        val matches = ui.onAllNodes(hasText(label) and hasClickAction())
        if (matches.fetchSemanticsNodes().isEmpty()) {
            val menu = when (label) {
                Ui.newFolder, Ui.newEntry, Ui.newNote -> Ui.addItem
                Ui.rename, Ui.delete, Ui.edit, Ui.move -> Ui.itemActions
                else -> null
            }
            if (menu != null) ui.onAllNodesWithContentDescription(menu).onLast().performClick()
        }
        val button = matches.onLast()
        button.performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun type(label: String, value: String) {
        ui.onNode(hasSetTextAction() and hasContentDescription(label)).performTextReplacement(value)
    }

    private fun button(label: String) = ui.onAllNodes(hasText(label) and hasClickAction()).onLast()

    @OptIn(ExperimentalTestApi::class)
    private fun shortcut(key: Key) {
        ui.onRoot().performKeyInput { withKeyDown(Key.CtrlLeft) { pressKey(key) } }
    }

    private fun finishWork() {
        ui.waitUntil(WAIT_MS) {
            shadowOf(Looper.getMainLooper()).idle()
            !session.busy && !session.saving
        }
        ui.waitForIdle()
    }

    private fun pick(create: Boolean) {
        click(if (create) Ui.create else Ui.open)
        ui.runOnIdle {
            val shadow = shadowOf(ui.activity)
            val request = shadow.nextStartedActivityForResult
            assertEquals(if (create) Intent.ACTION_CREATE_DOCUMENT else Intent.ACTION_OPEN_DOCUMENT, request.intent.action)
            shadow.receiveResult(request.intent, Activity.RESULT_OK, Intent().setData(TestDocumentProvider.uri))
        }
        ui.onNodeWithText(file.name).assertExists()
    }

    private fun manualVault() = emptyVault().copy(settings = VaultSettings(autoSave = false))

    private fun open(data: VaultData = emptyVault()) {
        file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), data) }
        pick(false)
        unlock(MASTER)
        button(Ui.lock).assertExists()
    }

    private fun unlock(key: String) {
        type(Ui.master, key)
        click(Ui.unlock)
        finishWork()
    }

    private fun name(action: String, value: String) {
        click(action)
        type(Ui.name, value)
        click(action)
    }

    private fun advance(millis: Long) {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(millis))
        ui.waitForIdle()
    }

    @Test fun createUnlockAndRotateThroughDocumentPicker() {
        assertTrue(ui.activity.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE != 0)
        pick(true)
        type(Ui.master, MASTER)
        type(Ui.confirmKey, "different")
        click(Ui.createVault)
        ui.onNodeWithText(Ui.mismatch).assertExists()
        ui.onNodeWithContentDescription(NoticeSeverity.Warning.name).assertExists()
        assertEquals(0L, file.length())
        type(Ui.confirmKey, MASTER)
        click(Ui.createVault)
        finishWork()
        assertEquals(emptyVault(), VaultCrypto.loadVault(file, MASTER.toCharArray()))
        ui.onNodeWithContentDescription(Ui.options).performClick()
        click(Ui.rotate)
        type(Ui.currentKey, "wrong")
        type(Ui.newKey, REPLACEMENT)
        type(Ui.confirmKey, REPLACEMENT)
        click(Ui.rotate)
        ui.onAllNodesWithText(Ui.wrongKey).onLast().assertExists()
        type(Ui.currentKey, MASTER)
        click(Ui.rotate)
        finishWork()
        ui.onNodeWithText(Ui.rotated).assertExists()
        click(Ui.lock)
        ui.onNodeWithText(Ui.lockConfirmation).assertDoesNotExist()
        unlock(MASTER)
        assertNull(session.vault)
        unlock(REPLACEMENT)
        button(Ui.lock).assertExists()
    }

    @Test fun gateSubmitsWithNextAndDoneAndAlwaysReturnsToNeutralDefaults() {
        ui.onNodeWithContentDescription(Ui.theme).assertDoesNotExist()
        pick(true)
        val master = ui.onNodeWithContentDescription(Ui.master)
        val confirm = ui.onNodeWithContentDescription(Ui.confirmKey)
        master.assert(hasImeAction(ImeAction.Next)).performTextReplacement(MASTER)
        master.performImeAction()
        confirm.assertIsFocused().assert(hasImeAction(ImeAction.Done))
        confirm.performTextReplacement(MASTER)
        confirm.performImeAction()
        finishWork()
        assertNotNull(session.vault)
        ui.runOnIdle {
            session.edit { it.copy(settings = it.settings.copy(theme = THEME_WARM_PAPER,
                idleLockMinutes = IDLE_LOCK_MINUTES_RANGE.last, clipboardClearSeconds = CLIPBOARD_CLEAR_SECONDS_RANGE.last)) }
        }
        finishWork()
        click(Ui.lock)
        assertNull(session.vault)
        assertEquals(DEFAULT_IDLE_MINUTES, session.idleMinutes)
        assertEquals(CLIP_SECONDS, session.clipboard.timeoutSeconds)
        ui.onNodeWithContentDescription(Ui.theme).assertDoesNotExist()
        master.assert(hasImeAction(ImeAction.Done)).performTextReplacement(MASTER)
        master.performImeAction()
        finishWork()
        assertEquals(THEME_WARM_PAPER, session.vault!!.settings.theme)
        assertEquals(IDLE_LOCK_MINUTES_RANGE.last, session.idleMinutes)
        assertEquals(CLIPBOARD_CLEAR_SECONDS_RANGE.last, session.clipboard.timeoutSeconds)
    }

    @Test fun settingsPreserveUnknownFieldsValidateAndResetOverridesAndSwitchSaveModes() {
        val extensions = mapOf("future" to "value")
        val initial = VaultSettings(theme = "unknown", extras = extensions)
        open(emptyVault().copy(settings = initial))
        button(Ui.save).assertDoesNotExist()
        click(Ui.vaultSettings)
        button(Preset.MidnightSlate.title).assertExists()
        click(Ui.autoSave)
        button(Ui.save).assertIsEnabled()
        ui.onNodeWithText(Ui.unsaved).assertExists()
        assertTrue(provider.writeModes.isEmpty())
        type(Ui.colorJson, """{"accent":true}""")
        button(Ui.applyColors).assertIsNotEnabled()
        val overrides = mapOf("accent" to "#abcdef", "future" to "#abc")
        type(Ui.colorJson, VaultJson.encode(overrides).decodeToString())
        ui.onNodeWithText(Ui.colorFeedback(SINGLE_ITEM)).assertExists()
        click(Ui.applyColors)
        button(Ui.applyColors).assertIsNotEnabled()
        assertEquals(initial.copy(autoSave = false, customColors = overrides), session.vault!!.settings)
        click(Ui.save)
        finishWork()
        assertEquals(session.vault, VaultCrypto.loadVault(file, MASTER))
        click(Ui.resetColors)
        assertTrue(session.vault!!.settings.customColors.isEmpty())
        for (preset in Preset.entries) {
            click(Preset.display(session.vault!!.settings.theme).title)
            click(preset.title)
            assertEquals(preset.id, session.vault!!.settings.theme)
        }
        type(Ui.idle, INTEGER_OVERFLOW)
        type(Ui.clipboard, INTEGER_OVERFLOW)
        assertEquals(DEFAULT_IDLE_MINUTES, session.idleMinutes)
        assertEquals(CLIP_SECONDS, session.clipboard.timeoutSeconds)
        type(Ui.idle, IDLE_LOCK_MINUTES_RANGE.first.toString())
        type(Ui.clipboard, CLIPBOARD_CLEAR_SECONDS_RANGE.first.toString())
        assertEquals(IDLE_LOCK_MINUTES_RANGE.first, session.idleMinutes)
        assertEquals(CLIPBOARD_CLEAR_SECONDS_RANGE.first, session.clipboard.timeoutSeconds)
        click(Ui.rotate)
        ui.onNodeWithContentDescription(Ui.currentKey).assertExists()
        click(Ui.cancel)
        click(Ui.autoSave)
        finishWork()
        assertEquals(extensions, session.vault!!.settings.extras)
        assertEquals(session.vault, VaultCrypto.loadVault(file, MASTER))
        button(Ui.save).assertDoesNotExist()
        ui.onNodeWithText(Ui.saved).assertExists()
    }

    @Test fun backgroundSaveLeavesTabsAndLockUsableAndDisablesRotation() {
        open()
        val writing = CountDownLatch(SINGLE_ITEM)
        val finish = CountDownLatch(SINGLE_ITEM)
        provider.beforeWrite = {
            writing.countDown()
            check(finish.await(WAIT_MS, TimeUnit.MILLISECONDS))
        }
        try {
            ui.runOnIdle { session.edit { it.copy(identifiers = listOf(LOGIN)) } }
            assertTrue(writing.await(WAIT_MS, TimeUnit.MILLISECONDS))
            ui.onNodeWithText(Ui.saving).assertExists()
            ui.onNode(isDialog()).assertDoesNotExist()
            click(Ui.vaultSettings)
            button(Ui.rotate).assertIsNotEnabled()
            ui.onNodeWithContentDescription(Ui.options).performClick()
            button(Ui.rotate).assertIsNotEnabled()
            click(Ui.saveVault)
            click(Ui.lock)
            assertNotNull(session.vault)
        } finally {
            finish.countDown()
        }
        finishWork()
        assertNull(session.vault)
        assertEquals(SINGLE_ITEM, provider.writeModes.size)
        assertEquals(listOf(LOGIN), VaultCrypto.loadVault(file, MASTER).identifiers)
    }

    @Test fun failedAutomaticSaveShowsUnsavedAndCtrlSRetriesWithoutDiscardingEdits() {
        open()
        provider.beforeWrite = {
            provider.beforeWrite = null
            throw java.io.IOException()
        }
        ui.runOnIdle { session.edit { it.copy(identifiers = listOf(LOGIN)) } }
        finishWork()
        ui.onNodeWithText(Ui.unsaved).assertExists()
        ui.onNodeWithText(Ui.pausedHint).assertExists()
        ui.onNodeWithText(Ui.fileError).assertExists()
        button(Ui.save).assertDoesNotExist()
        ui.runOnIdle { session.edit { it.copy(identifiers = listOf(MAIL)) } }
        assertFalse(session.saving)
        shortcut(Key.S)
        finishWork()
        ui.onNodeWithText(Ui.saved).assertExists()
        ui.onNodeWithText(Ui.pausedHint).assertDoesNotExist()
        assertEquals(listOf(MAIL), VaultCrypto.loadVault(file, MASTER).identifiers)
    }

    @Test fun manualLockAfterAutoSaveConflictConfirmsDiscardAndPreservesExternalChanges() {
        open()
        val replacement = emptyVault().copy(identifiers = listOf(MAIL))
        file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), replacement) }
        val externalBytes = file.readBytes()
        ui.runOnIdle { session.edit { it.copy(identifiers = listOf(LOGIN)) } }
        finishWork()
        ui.onNodeWithText(Ui.documentChanged).assertExists()
        assertTrue(session.savePaused)

        shortcut(Key.L)
        ui.onNodeWithText(Ui.lockConfirmation).assertExists()
        click(Ui.cancel)
        assertEquals(listOf(LOGIN), session.vault!!.identifiers)
        click(Ui.lock)
        ui.onNodeWithText(Ui.lockConfirmation).assertExists()
        ui.onNodeWithText(Ui.lockDiscardsChanges).assertExists()
        click(Ui.lock)
        finishWork()

        button(Ui.unlock).assertExists()
        assertNull(session.vault)
        assertFalse(session.hasUnsavedChanges)
        assertTrue(provider.writeModes.isEmpty())
        assertArrayEquals(externalBytes, file.readBytes())
    }

    @Test fun switchingNotesAndTabsFlushesBeforeDebounce() {
        val empty = emptyVault()
        val note = NoteNode(newId(), SCRATCH_NOTE, "")
        open(empty.copy(notes = empty.notes.copy(children = listOf(note))))
        click(Ui.notes)
        click(SCRATCH_NOTE)
        type(Ui.noteText, PRIVATE_NOTE)
        click(Ui.back)
        finishWork()
        assertEquals(note.copy(content = PRIVATE_NOTE), VaultCrypto.loadVault(file, MASTER).notes.children.single())
        click(SCRATCH_NOTE)
        type(Ui.noteText, RECOVERY_INFO)
        click(Ui.vaultSettings)
        finishWork()
        assertEquals(note.copy(content = RECOVERY_INFO), VaultCrypto.loadVault(file, MASTER).notes.children.single())
    }

    @Test fun gateKeepsThePendingCreationAndEnteredKeysAfterTheIdleInterval() {
        pick(true)
        type(Ui.master, MASTER)
        type(Ui.confirmKey, MASTER)
        advance(IDLE_TIMEOUT + SECOND)

        assertTrue(session.creating)
        ui.onNodeWithText(Ui.timedOut).assertDoesNotExist()
        button(Ui.createVault).assertIsEnabled()
        click(Ui.createVault)
        finishWork()
        assertEquals(emptyVault(), VaultCrypto.loadVault(file, MASTER))
    }

    @Test fun nameSheetRejectsNamesMadeOfUnicodeWhitespace() {
        open()
        click(Ui.newFolder)
        for (value in listOf("\u00A0", "\u0085\u00A0\u202F", "\u2007")) {
            type(Ui.name, value)
            button(Ui.newFolder).assertIsNotEnabled()
        }
        type(Ui.name, "\u00A0$WORK_FOLDER\u00A0")
        button(Ui.newFolder).assertIsEnabled()
        click(Ui.newFolder)
        assertEquals(WORK_FOLDER, session.vault!!.accounts.children.single().title)
    }

    @Test fun pointerInputInsideANameSheetExtendsTheIdleDeadline() {
        open()
        click(Ui.newFolder)
        advance(IDLE_TIMEOUT - SECOND)

        button(Ui.newFolder).performTouchInput {
            down(center)
            cancel()
        }
        advance(SECOND)

        button(Ui.newFolder).assertIsNotEnabled()
        assertNotNull(session.vault)
        advance(IDLE_TIMEOUT)
        ui.onNodeWithText(Ui.timedOut).assertExists()
    }

    @Test fun dropdownActionExtendsTheIdleDeadline() {
        open()
        ui.onNodeWithContentDescription(Ui.options).performClick()
        advance(IDLE_TIMEOUT - SECOND)

        click(Ui.saveVault)
        finishWork()
        advance(SECOND)

        button(Ui.lock).assertExists()
        advance(IDLE_TIMEOUT)
        ui.onNodeWithText(Ui.timedOut).assertExists()
    }

    @Test fun rotationValidationStaysInTheSheetAndPreservesTheBanner() {
        open(manualVault())
        click(Ui.save)
        finishWork()
        ui.onNodeWithContentDescription(Ui.options).performClick()
        click(Ui.rotate)

        click(Ui.rotate)
        ui.onAllNodesWithText(Ui.wrongKey).assertCountEquals(SINGLE_ITEM)
        assertEquals(SessionNotice(Ui.vaultSaved, NoticeSeverity.Success), session.notice)
        type(Ui.currentKey, MASTER)
        click(Ui.rotate)
        ui.onAllNodesWithText(Ui.enterKey).assertCountEquals(SINGLE_ITEM)
        type(Ui.newKey, REPLACEMENT)
        click(Ui.rotate)
        ui.onAllNodesWithText(Ui.mismatch).assertCountEquals(SINGLE_ITEM)
        click(Ui.cancel)

        ui.onNodeWithText(Ui.mismatch).assertDoesNotExist()
        ui.onNodeWithText(Ui.vaultSaved).assertExists()
        ui.onNodeWithContentDescription(Ui.options).performClick()
        click(Ui.rotate)
        ui.onNodeWithText(Ui.wrongKey).assertDoesNotExist()
        ui.onNodeWithText(Ui.enterKey).assertDoesNotExist()
        ui.onNodeWithText(Ui.mismatch).assertDoesNotExist()
    }

    @Test fun rotationThatFinishesAfterAutoLockReportsTheNewKey() {
        open()
        timeOutRotation()
        ui.onNodeWithText(Ui.timedOutRotated).assertExists()
        unlock(REPLACEMENT)
        assertNotNull(session.vault)
    }

    @Test fun ordinarySaveFinishesAndReportsSuccessAfterIdleLock() {
        open(manualVault())
        val edited = manualVault().copy(identifiers = listOf(LOGIN))
        ui.runOnIdle { session.edit { edited } }
        timeOutWrite(session::save, "${Ui.timedOut} Vault save is finishing.")
        ui.onNodeWithText("${Ui.timedOut} ${Ui.vaultSaved}").assertExists()
        unlock(MASTER)
        assertEquals(edited, session.vault)
    }

    @Test fun ordinarySaveCancelsBeforeCommitWhenIdleLockFires() {
        open(manualVault())
        val reading = CountDownLatch(SINGLE_ITEM)
        val finishRead = CountDownLatch(SINGLE_ITEM)
        provider.beforeNextRead = {
            reading.countDown()
            check(finishRead.await(WAIT_MS, TimeUnit.MILLISECONDS))
        }
        try {
            ui.runOnIdle {
                session.edit { it.copy(identifiers = listOf(LOGIN)) }
                session.save()
            }
            assertTrue(reading.await(WAIT_MS, TimeUnit.MILLISECONDS))
            advance(IDLE_TIMEOUT + SECOND)
            ui.onNodeWithText("${Ui.timedOut} Vault save was cancelled before commit.").assertExists()
            assertFalse(session.busy)
        } finally {
            finishRead.countDown()
        }
        unlock(MASTER)
        assertEquals(manualVault(), session.vault)
        assertTrue(provider.writeModes.isEmpty())
    }

    @Test fun interruptedVaultOpensDirtyAndSaveRepairsTheDocument() {
        val context = session.getApplication<Application>()
        val documents = VaultDocuments(context)
        val document = documents.select(TestDocumentProvider.uri)
        val original = emptyVault().copy(identifiers = listOf(LOGIN))
        val key = MASTER.toCharArray()
        documents.write(document, key, original, true) {}
        provider.interruptStagedWrite(context, documents, document, key, emptyVault())
        assertTrue(documents.readRevision(document, key) {}.recovered)
        pick(false)
        unlock(MASTER)
        assertEquals(SessionNotice(Ui.recoveredDocument, NoticeSeverity.Warning), session.notice)
        ui.onNodeWithText(Ui.recoveredDocument).assertExists()
        ui.onNodeWithText(Ui.unsaved).assertExists()
        assertTrue(session.dirty)
        assertEquals(original, session.vault)

        ui.onNodeWithContentDescription(Ui.options).performClick()
        click(Ui.saveVault)
        finishWork()
        ui.onNodeWithText(Ui.saved).assertExists()
        assertFalse(documents.readRevision(document, key) {}.recovered)
        assertEquals(original, VaultCrypto.loadVault(file, key))
    }

    @Test fun identicalKeyIsRejectedBeforeWriting() {
        open()
        ui.runOnIdle {
            assertEquals(Ui.sameKey, session.rotate(MASTER, MASTER, MASTER))
            assertFalse(session.busy)
        }
        assertTrue(provider.writeModes.isEmpty())
    }

    @Test fun rotationThatFailsAfterAutoLockReportsThePreviousKey() {
        val original = manualVault().copy(identifiers = listOf(LOGIN))
        open(original)
        ui.runOnIdle { session.edit { manualVault() } }
        provider.ignoreTruncation = true

        timeOutRotation()

        ui.onNodeWithText(Ui.timedOutRotationFailed).assertExists()
        unlock(MASTER)
        assertEquals(original, session.vault)
    }

    private fun timeOutRotation() = timeOutWrite({
        assertNull(session.rotate(MASTER, REPLACEMENT, REPLACEMENT))
    }, Ui.timedOutRotating)

    private fun timeOutWrite(start: () -> Unit, pendingNotice: String) {
        val writing = CountDownLatch(SINGLE_ITEM)
        val finish = CountDownLatch(SINGLE_ITEM)
        provider.beforeWrite = {
            writing.countDown()
            check(finish.await(WAIT_MS, TimeUnit.MILLISECONDS))
        }
        try {
            ui.runOnIdle { start() }
            assertTrue(writing.await(WAIT_MS, TimeUnit.MILLISECONDS))
            advance(IDLE_TIMEOUT + SECOND)
            assertNull(session.vault)
            assertTrue(session.busy)
            ui.onNodeWithText(pendingNotice).assertExists()
            ui.runOnIdle { session.lock() }
            assertTrue(session.busy)
            ui.onNodeWithText(pendingNotice).assertExists()
        } finally {
            finish.countDown()
        }
        finishWork()
    }

    @Test fun generatorModesPresetsEntryGatingAndAccountCrud() {
        open()
        name(Ui.newFolder, WORK_FOLDER)
        click(Ui.newEntry)
        type(Ui.label, MAIL)
        type(Ui.login, LOGIN)
        click(Ui.addLogin)
        type(Ui.accountNote, RECOVERY_INFO)
        click(Ui.addField)
        type(Ui.fieldName, "Office")
        type(Ui.fieldValue, OFFICE_VALUE)
        button(Ui.saveEntry).assertIsNotEnabled()
        click(Ui.rules)
        type(Ui.key2, GENERATOR_KEY)
        click(Ui.remember)
        assertEquals(STANDARD_PASSWORD_LENGTH, session.navigation.entry!!.recipe.config[LENGTH_KEY])
        modes.keys.forEach { mode ->
            val draft = session.navigation.entry!!
            if (draft.recipe.mode != mode) {
                click(modes.getValue(draft.recipe.mode))
                click(modes.getValue(mode))
                button(Ui.saveEntry).assertIsNotEnabled()
            }
            click(Ui.generate)
            finishWork()
            val expected = generateSecret(GENERATOR_KEY.toCharArray(), MAIL, LOGIN, versionRange.first, mode,
                DEFAULTS.getValue(mode), FRAMED_DERIVATION)
            assertEquals(expected, draft.password)
            button(Ui.saveEntry).assertIsEnabled()
        }
        click(builtins.single { it.mode == PIN }.name)
        click(maxEntropyPresetName)
        click(Ui.settings)
        type(settingLabels.getValue(LENGTH_KEY), CUSTOM_PASSWORD_LENGTH.toString())
        name(Ui.savePreset, WORK_PRESET)
        assertEquals(WORK_PRESET, session.vault!!.presets.single().name)
        click(Ui.generate)
        finishWork()
        type(Ui.key2, NEW_GENERATOR_KEY)
        button(Ui.saveEntry).assertIsNotEnabled()
        click(Ui.generate)
        finishWork()
        click(Ui.saveEntry)
        ui.onNodeWithText(RECOVERY_INFO).assertExists()
        ui.onNodeWithText(OFFICE_VALUE).assertExists()
        click(Ui.edit)
        type(Ui.label, WORK_MAIL)
        button(Ui.saveEntry).assertIsNotEnabled()
        click(Ui.rules)
        click(Ui.deletePreset)
        click(Ui.delete)
        click(Ui.generate)
        finishWork()
        click(Ui.saveEntry)
        click(Ui.move)
        click(Ui.accounts)
        finishWork()
        val stored = VaultCrypto.loadVault(file, MASTER.toCharArray())
        assertEquals(WORK_MAIL, stored.accounts.children.filterIsInstance<AccountNode>().single().label)
        assertTrue(stored.presets.isEmpty())
        assertEquals(NEW_GENERATOR_KEY, stored.savedKey2)
        click(Ui.delete)
        click(Ui.delete)
        click(WORK_FOLDER)
        name(Ui.rename, "Archive")
        click(Ui.delete)
        click(Ui.delete)
        assertTrue(session.vault!!.accounts.children.isEmpty())
    }

    @Test fun invalidNumericSettingsBlockGenerationUntilCorrectedOrResetByAPreset() {
        open()
        click(Ui.newEntry)
        click(Ui.rules)
        type(Ui.key2, GENERATOR_KEY)
        click(Ui.settings)
        val label = settingLabels.getValue(LENGTH_KEY)
        val field = ui.onNode(hasSetTextAction() and hasContentDescription(label))
        val error = ui.onNodeWithText("Enter a valid integer for $label.")
        val draft = session.navigation.entry!!
        button(Ui.generate).assertIsEnabled()
        type(label, "")
        field.assert(SemanticsMatcher.expectValue(SemanticsProperties.EditableText, AnnotatedString("")))
        error.assertExists()
        button(Ui.generate).assertIsNotEnabled()
        click(Ui.details)
        click(Ui.rules)
        error.assertExists()
        button(Ui.generate).assertIsNotEnabled()
        click(Ui.settings)
        type(label, INTEGER_OVERFLOW)
        field.assertTextContains(INTEGER_OVERFLOW)
        error.assertExists()
        button(Ui.generate).assertIsNotEnabled()
        type(label, CUSTOM_PASSWORD_LENGTH.toString())
        assertEquals(CUSTOM_PASSWORD_LENGTH, draft.recipe.config[LENGTH_KEY])
        error.assertDoesNotExist()
        button(Ui.generate).assertIsEnabled()
        type(label, "")
        click(Ui.custom)
        click(maxEntropyPresetName)
        field.assertTextContains(DEFAULT_PASSWORD_LENGTH.toString())
        button(Ui.generate).assertIsEnabled()
    }

    @Test fun disablingPoolsClearsInvalidMinimumsAndInactiveModesCanBeSaved() {
        open()
        click(Ui.newEntry)
        click(Ui.rules)
        type(Ui.key2, GENERATOR_KEY)
        click(Ui.settings)
        click(Ui.symbolsAndExclusions)
        ui.onNodeWithContentDescription(settingLabels.getValue(CUSTOM_SYMBOLS_KEY)).assertExists()
        val minimum = minimumKey(UPPER_KEY)
        val label = settingLabels.getValue(minimum)
        val field = ui.onNodeWithContentDescription(label)
        field.assertDoesNotExist()
        click(Ui.lengthAndPools)
        type(label, "")
        button(Ui.generate).assertIsNotEnabled()
        click(Ui.notes)
        click(Ui.accounts)
        click(Ui.settings)
        field.assert(SemanticsMatcher.expectValue(SemanticsProperties.EditableText, AnnotatedString("")))
        val upper = settingLabels.getValue(UPPER_KEY)
        click(upper)
        field.assertIsNotEnabled()
        button(Ui.generate).assertIsEnabled()
        click(upper)
        field.assertIsEnabled()
        val maximum = LIMITS.getValue(MIN_POOL_LIMIT).last
        type(label, (maximum + 1).toString())
        button(Ui.generate).assertIsNotEnabled()
        click(upper)
        field.assertIsNotEnabled()
        assertEquals(DEFAULTS.getValue(PASSWORD)[minimum], session.navigation.entry!!.recipe.config[minimum])
        click(Ui.generate)
        finishWork()
        button(Ui.saveEntry).assertIsEnabled()

        click(upper)
        type(label, maximum.toString())
        click(upper)
        button(Ui.saveEntry).assertIsEnabled()
        click(upper)
        type(label, INTEGER_OVERFLOW)
        click(modes.getValue(PASSWORD))
        click(modes.getValue(PIN))
        field.assertDoesNotExist()
        click(Ui.generate)
        finishWork()
        button(Ui.saveEntry).assertIsEnabled()
        click(Ui.saveEntry)
        assertEquals(PIN, (session.vault!!.accounts.children.single() as AccountNode).mode)
    }

    @Test fun accountDetailsShowSixRecipePillsForEachMode() {
        val examples = listOf(
            Triple(PASSWORD, "Standard ($STANDARD_PASSWORD_LENGTH)", "A–Z · a–z · 0–9 · #"),
            Triple(PATTERN, Ui.custom, "A–Z · a–z · 0–9 · #"),
            Triple(PHRASE, "Memorable Passphrase", "Words · 0–9"),
            Triple(PIN, "$DEFAULT_PIN_LENGTH-Digit PIN", "0–9"),
        )
        val accounts = examples.map { (mode, _, _) ->
            val config = DEFAULTS.getValue(mode)
            val version = versionRange.first
            val label = "Example $mode"
            AccountNode(newId(), label, LOGIN, version, mode, config,
                generateSecret(GENERATOR_KEY, label, LOGIN, version, mode, config))
        }
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = accounts)))
        accounts.zip(examples).forEach { (account, example) ->
            val (mode, preset, pools) = example
            val config = account.config
            val length = when (mode) {
                PATTERN -> "${(config.getValue(PATTERN_KEY) as String).length} characters"
                PHRASE -> "${config.getValue(WORD_COUNT_KEY)} words"
                else -> "${config.getValue(LENGTH_KEY)} characters"
            }
            val entropy = "≈ %.1f bits".format(estimateEntropy(mode, config).bits)
            click(account.label)
            listOf("v${account.version}", modes.getValue(mode), preset, length, pools, entropy).forEach { pill ->
                ui.onNodeWithText(pill).assertExists()
            }
            click(Ui.back)
        }
    }

    @Test fun invalidAccountRecipeStillShowsTheStoredPassword() {
        open()
        val account = AccountNode(newId(), EXAMPLE_ENTRY, LOGIN, versionRange.first, PIN,
            mapOf(LENGTH_KEY to Int.MAX_VALUE), PIN_SECRET)
        ui.runOnIdle { session.edit { it.copy(accounts = it.accounts.copy(children = listOf(account))) } }

        click(EXAMPLE_ENTRY)

        ui.onNodeWithText("Entropy unavailable").assertExists()
        ui.onNodeWithContentDescription(Ui.show).performClick()
        ui.onNode(hasContentDescription(Ui.storedPassword)).assertTextContains(PIN_SECRET)
    }

    @Test fun foldersCannotExceedDepthLimitAndMovesCheckSubtreeHeight() {
        var chain = FolderNode(newId(), "Level $MAX_TREE_DEPTH")
        for (level in MAX_TREE_DEPTH - 1 downTo 1) chain = FolderNode(newId(), "Level $level", listOf(chain))
        val branch = FolderNode(newId(), BRANCH_FOLDER, listOf(FolderNode(newId(), "Child")))
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(chain, branch))))
        click(BRANCH_FOLDER)
        click(Ui.move)
        val candidates = (1 until MAX_TREE_DEPTH).map { "Level $it" }
        val tooDeep = (listOf(Ui.accounts) + candidates).joinToString(Ui.pathSeparator)
        ui.onNodeWithText(tooDeep).assertDoesNotExist()
        ui.onNodeWithText(tooDeep.substringBeforeLast(Ui.pathSeparator)).assertExists()
        ui.onNodeWithText(Ui.accounts + Ui.pathSeparator + "Level 1").assertExists()
        click(Ui.cancel)
        click(Ui.back)
        for (level in 1..MAX_TREE_DEPTH) click("Level $level")
        ui.onNodeWithContentDescription(Ui.addItem).performClick()
        button(Ui.newFolder).assertIsNotEnabled()
        button(Ui.newEntry).assertIsEnabled()
    }

    @Test fun customPatternPresetRestoresRulesAndAnExistingEntryCanKeepItsPassword() {
        open()
        click(Ui.newEntry)
        type(Ui.label, EXAMPLE_ENTRY)
        click(Ui.rules)
        type(Ui.key2, GENERATOR_KEY)
        click(modes.getValue(PASSWORD))
        click(modes.getValue(PATTERN))
        click(Ui.settings)
        type(settingLabels.getValue(PATTERN_KEY), "---")
        button(Ui.generate).assertIsNotEnabled()
        button(Ui.savePreset).assertIsNotEnabled()
        type(settingLabels.getValue(PATTERN_KEY), "UU-dd/S")
        type(settingLabels.getValue(CUSTOM_SYMBOLS_KEY), "#")
        val presetName = "Straße pattern"
        name(Ui.savePreset, presetName)
        click(Ui.savePreset)
        type(Ui.name, presetName.uppercase())
        button(Ui.savePreset).assertIsNotEnabled()
        click(Ui.cancel)
        click(modes.getValue(PATTERN))
        click(modes.getValue(PHRASE))
        type(settingLabels.getValue(WORD_COUNT_KEY), "3")
        type(settingLabels.getValue(SEPARATOR_KEY), "/")
        click(settingLabels.getValue(CAPITALIZE_KEY))
        click(settingLabels.getValue(APPEND_NUMBER_KEY))
        click(Ui.generate)
        finishWork()
        assertEquals(3, session.navigation.entry!!.password.split("/").size)
        click(Ui.custom)
        click(presetName)
        click(Ui.generate)
        finishWork()
        val password = session.navigation.entry!!.password
        assertTrue(Regex("[A-Z]{2}-[0-9]{2}/#").matches(password))
        click(Ui.saveEntry)
        click(Ui.edit)
        type(Ui.accountNote, METADATA_NOTE)
        button(Ui.saveEntry).assertIsEnabled()
        click(Ui.saveEntry)
        val account = session.vault!!.accounts.children.single() as AccountNode
        assertEquals(password, account.password)
        assertEquals(METADATA_NOTE, account.note)
        click(Ui.back)
        type(Ui.search, "unmatched")
        ui.onNodeWithText(Ui.noResults).assertExists()
        type(Ui.search, "example")
        button(EXAMPLE_ENTRY).assertExists()
    }

    @Test @Config(qualifiers = "w960dp-h900dp") fun tabletNotepadEditsMovesAndEncryptsNotes() {
        open()
        click(Ui.notes)
        name(Ui.newFolder, "Journal")
        name(Ui.newNote, "Draft")
        val beforeTyping = session.vault
        type(Ui.noteText, PRIVATE_NOTE)
        assertSame(beforeTyping, session.vault)
        name(Ui.rename, "Today")
        click(Ui.move)
        click(emptyVault().notes.name)
        finishWork()
        val stored = VaultCrypto.loadVault(file, MASTER.toCharArray())
        assertEquals(PRIVATE_NOTE, stored.notes.children.filterIsInstance<NoteNode>().single().content)
        assertFalse(file.readText().contains(PRIVATE_NOTE))
        click(Ui.delete)
        click(Ui.delete)
        assertTrue(session.vault!!.notes.children.none { it is NoteNode })
    }

    @Test fun savingAnOpenNoteCommitsItsBufferAndLeavesTheEditorOpen() {
        val empty = manualVault()
        val note = NoteNode(newId(), SCRATCH_NOTE, "")
        open(empty.copy(notes = empty.notes.copy(children = listOf(note))))
        click(Ui.notes)
        click(note.name)
        val beforeTyping = session.vault
        type(Ui.noteText, PRIVATE_NOTE)
        assertSame(beforeTyping, session.vault)
        ui.onNodeWithText(Ui.unsaved).assertExists()
        click(Ui.lock)
        ui.onNodeWithText(Ui.lockConfirmation).assertExists()
        ui.onNodeWithText(Ui.lockDiscardsChanges).assertExists()
        click(Ui.cancel)
        click(Ui.save)
        finishWork()
        val stored = VaultCrypto.loadVault(file, MASTER.toCharArray())
        assertEquals(note.copy(content = PRIVATE_NOTE), stored.notes.children.single())
        ui.onNode(hasSetTextAction() and hasContentDescription(Ui.noteText)).assertTextContains(PRIVATE_NOTE)
        assertNull(session.navigation.noteDraft)
    }

    @Test fun cancellingNoteActionsKeepsTheBufferAndConfirmedActionsKeepTheLatestText() {
        val empty = manualVault()
        val note = NoteNode(newId(), SCRATCH_NOTE, "")
        val folder = FolderNode(newId(), WORK_FOLDER, listOf(note))
        open(empty.copy(notes = empty.notes.copy(children = listOf(folder))))
        click(Ui.notes)
        click(WORK_FOLDER)
        click(SCRATCH_NOTE)
        type(Ui.noteText, PRIVATE_NOTE)
        ui.onNodeWithText(Ui.unsaved).assertExists()
        type(Ui.noteText, "")
        ui.onNodeWithText(Ui.saved).assertExists()
        type(Ui.noteText, PRIVATE_NOTE)
        val originalVault = session.vault

        for (action in listOf(Ui.rename, Ui.move)) {
            click(action)
            click(Ui.cancel)
            assertSame(originalVault, session.vault)
            assertEquals(PRIVATE_NOTE, session.navigation.noteDraft?.text)
            ui.onNodeWithText(Ui.unsaved).assertExists()
        }

        name(Ui.rename, "Renamed")
        val renamed = session.vault!!.notes.locationIndex().getValue(note.id).node as NoteNode
        assertEquals(PRIVATE_NOTE, renamed.content)
        assertNull(session.navigation.noteDraft)

        type(Ui.noteText, "Latest note")
        click(Ui.move)
        click(empty.notes.name)
        assertEquals("Latest note", (session.vault!!.notes.children.last() as NoteNode).content)
        assertNull(session.navigation.noteDraft)
        assertNull(session.navigation.notes.returnFolder)
        click(Ui.back)
        assertEquals(empty.notes.id, session.navigation.notes.folder)
        click(WORK_FOLDER)
        val browser = session.navigation.notes
        assertTrue(folder.id in browser.scrollPositions)
        click(Ui.delete)
        click(Ui.delete)
        assertFalse(folder.id in browser.scrollPositions)
        assertEquals(empty.notes.id, browser.folder)
    }

    @Test fun rememberedGeneratorKeyIsDirtyOnlyWhileItDiffersFromTheSavedValue() {
        open(manualVault().copy(savedKey2 = GENERATOR_KEY))
        ui.runOnIdle { session.changeGeneratorKey(NEW_GENERATOR_KEY) }
        ui.onNodeWithText(Ui.unsaved).assertExists()
        ui.runOnIdle { session.changeGeneratorKey(GENERATOR_KEY) }
        ui.onNodeWithText(Ui.saved).assertExists()

        ui.runOnIdle {
            session.edit { it.copy(identifiers = listOf(LOGIN)) }
            session.rememberGeneratorKey(false)
            session.rememberGeneratorKey(true)
            assertTrue(session.dirty)
        }
        click(Ui.save)
        finishWork()
        ui.onNodeWithText(Ui.saved).assertExists()
    }

    @Test fun previewSelectionCopyRejectsTheSameStaleRecipeAsTheCopyButton() {
        val account = AccountNode(newId(), MAIL, LOGIN, versionRange.first, PIN, emptyMap(), PIN_SECRET)
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(account))))
        click(MAIL)
        click(Ui.edit)
        click(Ui.rules)
        val preview = ui.onNodeWithContentDescription(Ui.password)
        fun copySelection() {
            ui.onNode(
                hasClickAction() and hasAnyDescendant(hasContentDescription(Ui.show)) and
                    hasAnyAncestor(hasContentDescription(Ui.password)),
                useUnmergedTree = true,
            ).performSemanticsAction(SemanticsActions.OnClick)
            preview.assert(SemanticsMatcher.keyNotDefined(SemanticsProperties.Password))
            preview.performTextInputSelection(TextRange(0, PIN_SECRET.length))
            preview.performSemanticsAction(SemanticsActions.CopyText)
            ui.waitForIdle()
        }
        val clipboard = session.clipboard.manager
        copySelection()
        assertEquals(PIN_SECRET, clipboard.primaryClip?.getItemAt(PRIMARY_CLIP_ITEM_INDEX)?.text)
        click(Ui.clear)

        click(Ui.details)
        type(Ui.label, WORK_MAIL)
        click(Ui.rules)
        button(Ui.copy).assertIsNotEnabled()
        copySelection()
        assertFalse(clipboard.hasPrimaryClip())
    }

    @Test fun backAtTheRootLocksImmediatelyWhenClean() {
        open()
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }
        ui.onNodeWithText(Ui.lockConfirmation).assertDoesNotExist()
        assertNull(session.vault)
    }

    @Test fun lockPromptsForVaultChangesAndForAnEntryDraft() {
        open(manualVault())
        click(Ui.newEntry)
        click(Ui.lock)
        assertNull(session.vault)
        unlock(MASTER)
        click(Ui.newEntry)
        click(Ui.rules)
        click(Ui.settings)
        type(settingLabels.getValue(LENGTH_KEY), "")
        assertFalse(session.dirty)
        ui.onNodeWithText(Ui.draft).assertExists()
        click(Ui.lock)
        ui.onNodeWithText(Ui.lockConfirmation).assertExists()
        ui.onNodeWithText(Ui.lockDiscardsChanges).assertExists()
        click(Ui.cancel)
        assertTrue(session.navigation.entry!!.changed)
        click(Ui.lock)
        click(Ui.lock)
        assertNull(session.vault)

        unlock(MASTER)
        ui.runOnIdle { session.edit { it.copy(identifiers = listOf(LOGIN)) } }
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }
        ui.onNodeWithText(Ui.lockDiscardsChanges).assertExists()
        click(Ui.lock)
        assertNull(session.vault)
    }

    @Test fun workspaceShortcutsFocusSearchCreateEntriesSaveAndLock() {
        open()
        click(Ui.notes)
        shortcut(Key.F)
        ui.onNodeWithContentDescription(Ui.search).assertIsFocused()
        shortcut(Key.N)
        ui.onNodeWithContentDescription(Ui.label).assertExists()
        type(Ui.label, MAIL)
        shortcut(Key.F)
        ui.onNodeWithText(Ui.discardChanges).assertExists()
        click(Ui.cancel)
        ui.onNodeWithContentDescription(Ui.label).assertTextContains(MAIL)
        shortcut(Key.F)
        click(Ui.discard)
        ui.onNodeWithContentDescription(Ui.search).assertIsFocused()
        ui.runOnIdle { session.edit { it.copy(identifiers = listOf(LOGIN)) } }
        shortcut(Key.S)
        finishWork()
        assertEquals(listOf(LOGIN), VaultCrypto.loadVault(file, MASTER).identifiers)
        shortcut(Key.L)
        ui.onNodeWithText(Ui.lockConfirmation).assertDoesNotExist()
        assertNull(session.vault)
    }

    @Test fun gateCanForgetTheRecentVault() {
        open()
        click(Ui.lock)
        click(Ui.forgetRecent)
        ui.onNodeWithText(Ui.noFile).assertExists()
        ui.onNodeWithText(Ui.recentCleared).assertExists()
        ui.onNodeWithContentDescription(NoticeSeverity.Info.name).assertExists()
        button(Ui.unlock).assertIsNotEnabled()
        assertNull(VaultDocuments(ui.activity).recent())
        assertFalse(VaultDocuments(ui.activity).hasRecent())
        pick(false)
        unlock(MASTER)
        assertNotNull(session.vault)
    }

    @Test fun savingAShorterVaultTruncatesTheDocument() {
        val documents = VaultDocuments(ui.activity)
        val document = documents.select(TestDocumentProvider.uri)
        assertEquals(file.name, document.name)
        val empty = emptyVault()
        val original = empty.copy(identifiers = listOf(LOGIN))
        documents.write(document, MASTER.toCharArray(), original, true) {}
        val originalSize = file.length()
        documents.write(document, MASTER.toCharArray(), empty, false) {}
        assertTrue(file.length() < originalSize)
        assertEquals(empty, documents.read(document, MASTER.toCharArray()))
        assertEquals(listOf(TRUNCATE_WRITE_MODE, TRUNCATE_WRITE_MODE), provider.writeModes)
    }

    @Test fun savingAShorterVaultFallsBackWhenTheProviderRejectsTruncateMode() {
        val documents = VaultDocuments(ui.activity)
        val document = documents.select(TestDocumentProvider.uri)
        val empty = emptyVault()
        val original = empty.copy(identifiers = listOf(LOGIN))
        val rejections = listOf(IllegalArgumentException(), UnsupportedOperationException())
        for (rejection in rejections) {
            val key = MASTER.toCharArray()
            file.outputStream().use { VaultCrypto.saveVault(it, key, original) }
            provider.truncateRejection = rejection
            provider.writeModes.clear()
            documents.write(document, key, empty, false) {}
            assertEquals(empty, documents.read(document, key))
            assertEquals(listOf(TRUNCATE_WRITE_MODE, WRITE_MODE), provider.writeModes)
        }
    }

    @Test fun failedWriteVerificationKeepsTheVaultDirty() {
        val original = manualVault().copy(identifiers = listOf(LOGIN))
        open(original)
        ui.runOnIdle { session.edit { manualVault() } }
        provider.ignoreTruncation = true

        click(Ui.save)
        finishWork()

        assertTrue(session.dirty)
        ui.onNodeWithText(Ui.documentSizeMismatch).assertExists()
        ui.onNodeWithContentDescription(NoticeSeverity.Error.name).assertExists()
        assertEquals(original, VaultCrypto.loadVault(file, MASTER))
    }

    @Test fun sensitiveClipboardCountsDownAndRespectsReplacement() {
        val empty = emptyVault()
        val account = AccountNode(newId(), "Card", "", 1, PIN, emptyMap(), PIN_SECRET)
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(account))))
        fun copy() = ui.onNodeWithContentDescription(Ui.copy).performClick()
        val clipboard = session.clipboard.manager
        copy()
        assertTrue(clipboard.primaryClipDescription!!.extras.getBoolean(ClipDescription.EXTRA_IS_SENSITIVE))
        fun progress(fraction: Float) = SemanticsMatcher.expectValue(
            SemanticsProperties.ProgressBarRangeInfo, ProgressBarRangeInfo(fraction, 0f..1f),
        )
        ui.onNode(progress(1f)).assertExists()
        advance(SECOND)
        ui.onNodeWithText(Ui.expires(CLIP_SECONDS - 1)).assertExists()
        ui.onNode(progress((CLIP_SECONDS - 1f) / CLIP_SECONDS)).assertExists()
        val shorter = CLIPBOARD_CLEAR_SECONDS_RANGE.first
        ui.runOnIdle { session.edit { it.copy(settings = it.settings.copy(clipboardClearSeconds = shorter)) } }
        ui.onNode(progress((shorter - 1f) / shorter)).assertExists()
        advance(CLIP_SECONDS * SECOND)
        assertFalse(clipboard.hasPrimaryClip())
        copy()
        clipboard.setPrimaryClip(ClipData.newPlainText(OTHER_CLIP_OWNER, account.password))
        advance(CLIP_SECONDS * SECOND)
        assertEquals(OTHER_CLIP_OWNER, clipboard.primaryClipDescription!!.label)
        copy()
        click(Ui.clear)
        assertFalse(clipboard.hasPrimaryClip())
        copy()
        ui.activity.finish()
        assertFalse(clipboard.hasPrimaryClip())
    }

    @Test @Config(qualifiers = "w960dp-h900dp") fun holdingSearchResultEditsHeldAccountOnTablet() {
        val first = AccountNode(newId(), "Straße A", "", 1, PIN, emptyMap(), PIN_SECRET)
        val held = first.copy(id = newId(), label = "Straße B")
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(first, held))))
        type(Ui.search, "STRASSE")
        click(first.label)
        button(held.label).performTouchInput { longClick() }
        click(Ui.edit)
        assertEquals(held.id, session.navigation.entry!!.original!!.id)
    }

    @Test @Config(qualifiers = "w960dp-h900dp") fun reorderingAnAccountSelectsTheMovedAccountOnTablet() {
        val first = AccountNode(newId(), "First account", "", versionRange.first, PIN, emptyMap(), PIN_SECRET)
        val moved = first.copy(id = newId(), label = "Moved account")
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(first, moved))))
        click(first.label)
        button(moved.label).performTouchInput { longClick() }
        click(Ui.move)
        click(Ui.earlier)
        assertEquals(listOf(moved.id, first.id), session.vault!!.accounts.children.map { it.id })
        assertEquals(moved.id, session.navigation.accounts.selected)
    }

    @Test fun invalidVersionShowsTheAllowedRangeOnDetails() {
        val account = AccountNode(newId(), MAIL, LOGIN, versionRange.first, PIN, emptyMap(), PIN_SECRET)
        val empty = emptyVault()
        open(empty.copy(accounts = empty.accounts.copy(children = listOf(account))))
        click(MAIL)
        click(Ui.edit)
        val error = ui.onNodeWithText(Ui.numericRange(Ui.version, versionRange))
        val save = ui.onNodeWithText(Ui.saveEntry)
        save.assertIsEnabled()

        type(Ui.version, versionRange.last.inc().toString())
        error.assertIsDisplayed()
        save.assertIsNotEnabled()

        type(Ui.version, versionRange.first.toString())
        error.assertDoesNotExist()
        save.assertIsEnabled()
    }

    @Test fun blankIdentifierCannotBeAddedToSavedLogins() {
        open()
        click(Ui.newEntry)
        type(Ui.login, " \t ")
        ui.onNodeWithText(Ui.addLogin).assertIsNotEnabled()
        assertTrue(session.vault!!.identifiers.isEmpty())
        type(Ui.login, LOGIN)
        click(Ui.addLogin)
        assertEquals(listOf(LOGIN), session.vault!!.identifiers)
    }

    @Test fun copyingSelectedNoteTextUsesTheSensitiveClipboard() {
        open()
        click(Ui.notes)
        name(Ui.newNote, "Private")
        val value = "test selection"
        type(Ui.noteText, value)
        val field = ui.onNode(hasSetTextAction() and hasContentDescription(Ui.noteText))
        field.performTextInputSelection(TextRange(value.indices.first, value.length))
        field.performSemanticsAction(SemanticsActions.CopyText)
        val clip = session.clipboard.manager.primaryClip!!
        if (clip.itemCount > PRIMARY_CLIP_ITEM_INDEX) {
            assertEquals(value, clip.getItemAt(PRIMARY_CLIP_ITEM_INDEX).text.toString())
        } else fail("Expected copied text")
        assertTrue(clip.description.extras.getBoolean(ClipDescription.EXTRA_IS_SENSITIVE))
        click(Ui.clear)
        assertFalse(session.clipboard.manager.hasPrimaryClip())
    }

    @Test fun inactivityResetsOnInteractionAndInvalidatesRunningGenerator() {
        open()
        click(Ui.newEntry)
        click(Ui.rules)
        type(Ui.key2, GENERATOR_KEY)
        advance(IDLE_TIMEOUT - SECOND)
        ui.runOnIdle { ui.activity.onUserInteraction() }
        advance(SECOND)
        button(Ui.generate).assertExists()
        val draft = session.navigation.entry!!
        ui.runOnIdle {
            session.generate(draft.recipe, draft.generationDerivation) { draft.generated(it, draft.generationDerivation) }
            assertTrue(session.busy)
            org.robolectric.shadows.ShadowSystemClock.advanceBy(Duration.ofMillis(IDLE_TIMEOUT))
            session.checkDeadline()
        }
        ui.onNodeWithText(Ui.timedOut).assertExists()
        assertNull(session.vault)
        assertNull(session.navigation.entry)
        assertEquals("", session.generatorText())
        unlock(MASTER)
        assertEquals("", draft.password)
    }

    @Test fun savedInstanceStateExcludesEditingContents() {
        open()
        click(Ui.notes)
        name(Ui.newNote, SCRATCH_NOTE)
        val marker = "transient note body"
        type(Ui.noteText, marker)
        ui.runOnIdle {
            val state = Bundle()
            InstrumentationRegistry.getInstrumentation().callActivityOnSaveInstanceState(ui.activity, state)
            val parcel = Parcel.obtain()
            try {
                parcel.writeBundle(state)
                val bytes = parcel.marshall()
                for (secret in listOf(marker, MASTER)) {
                    assertFalse(bytes.toString(Charsets.UTF_16LE).contains(secret))
                    assertFalse(bytes.toString(Charsets.UTF_8).contains(secret))
                }
            } finally {
                parcel.recycle()
            }
        }
    }

    @Test fun inactivityDiscardsUnsavedNoteAndRelocksTheWorkspace() {
        open(manualVault())
        click(Ui.notes)
        name(Ui.newNote, SCRATCH_NOTE)
        val marker = "only in memory"
        type(Ui.noteText, marker)
        advance(IDLE_TIMEOUT + SECOND)
        ui.onNodeWithText(Ui.timedOut).assertExists()
        ui.onNodeWithText(marker).assertDoesNotExist()
        assertNull(session.vault)
        unlock(MASTER)
        assertTrue(session.vault!!.notes.children.isEmpty())
    }

    @Test fun lockingDuringUnlockCannotReopenTheWorkspace() {
        file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), emptyVault()) }
        pick(false)
        ui.runOnIdle {
            session.open(MASTER, "")
            assertTrue(session.busy)
            session.lock()
        }
        unlock("wrong key")
        assertNull(session.vault)
        button(Ui.unlock).assertExists()
        unlock(MASTER)
        assertNotNull(session.vault)
    }

    companion object {
        private const val WORK_FOLDER = "Work"
        private const val RECOVERY_INFO = "Recovery info"
        private const val OFFICE_VALUE = "North"
        private const val WORK_PRESET = "Work policy"
        private const val NEW_GENERATOR_KEY = "new generator"
        private const val WORK_MAIL = "Work Mail"
        private const val BRANCH_FOLDER = "Branch"
        private const val EXAMPLE_ENTRY = "Example"
        private const val METADATA_NOTE = "Metadata only"
        private const val OTHER_CLIP_OWNER = "another app"
        private const val WAIT_MS = 45_000L
        private const val SINGLE_ITEM = 1
        private const val MASTER = "test vault key"
        private const val REPLACEMENT = "rotated key"
        private const val GENERATOR_KEY = "test generator key"
        private const val MAIL = "Mail"
        private const val LOGIN = "me@example.test"
        private const val PRIVATE_NOTE = "A private note"
        private const val SCRATCH_NOTE = "Scratch"
        private const val PIN_SECRET = "123456"
        private const val CUSTOM_PASSWORD_LENGTH = 22
        private const val INTEGER_OVERFLOW = "2147483648"
        private const val PRIMARY_CLIP_ITEM_INDEX = 0
        private val maxEntropyPresetName = builtins.single { it.config[LENGTH_KEY] == DEFAULT_PASSWORD_LENGTH }.name
    }
}
