package com.nazpass.ui

import androidx.compose.ui.input.key.Key
import androidx.compose.ui.test.*
import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w960dp-h900dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NotepadUiTest : VaultUiFixture() {
    private val first = NoteNode(newId(), "Planning", MIXED)
    private val second = NoteNode(newId(), "Résumé", "Information")
    private val branch = FolderNode(newId(), "Travel", listOf(first, second))
    private val outer = FolderNode(newId(), "Personal", listOf(branch))
    private val other = FolderNode(newId(), "Books", listOf(NoteNode(newId(), "Reading", "List")))

    private fun start(automatic: Boolean = false) {
        val base = if (automatic) emptyVault() else manualVault()
        open(base.copy(notes = base.notes.copy(children = listOf(outer, other))))
        click(Ui.notes)
    }

    private fun current() = session.vault!!.notes.locationIndex().getValue(first.id).node as NoteNode

    @Test fun searchMatchesTitleBodyAndFolderRestoringExactExpansionEvenAfterTogglingResults() {
        start()
        click(other.name)
        val browser = session.navigation.notes
        val before = browser.expandedFolders.toSet()
        type(Ui.searchNotes, "  RÉSUMÉ ")
        button(outer.name).assertExists()
        button(branch.name).assertExists()
        button(second.name).assertExists()
        button(first.name).assertDoesNotExist()
        button(other.name).assertDoesNotExist()
        type(Ui.searchNotes, "STRASSE")
        button(first.name).assertExists()
        button(second.name).assertDoesNotExist()
        type(Ui.searchNotes, "tRaVeL")
        button(first.name).assertExists()
        button(second.name).assertExists()
        click(branch.name)
        button(first.name).assertDoesNotExist()
        type(Ui.searchNotes, "missing")
        ui.onNodeWithText(Ui.noMatchingNotes).assertExists()
        type(Ui.searchNotes, "")
        assertEquals(before, browser.expandedFolders.toSet())
        button(branch.name).assertDoesNotExist()
        button("Reading").assertExists()
    }

    @Test fun activeNoteStaysEditableUntilQueryHidesLatestDraftAndFlushesHistory() {
        start()
        type(Ui.searchNotes, "strasse")
        click(first.name)
        type(Ui.noteText, "Changed")
        val draft = session.navigation.noteDraft!!
        button(first.name).assertExists()
        type(Ui.noteText, "Changed again")
        assertEquals(first, current())
        shortcut(Key.F)
        ui.onNodeWithContentDescription(Ui.searchNotes).assertIsFocused()
        type(Ui.searchNotes, "changed")
        assertEquals(first.id, session.navigation.notes.selected)
        type(Ui.searchNotes, "Résumé")
        assertEquals("Changed again", current().content)
        assertNull(session.navigation.notes.selected)
        assertNull(session.navigation.noteDraft)
        assertFalse(draft.canUndo)
        ui.onNodeWithContentDescription(Ui.noteText).assertDoesNotExist()
        button(second.name).assertExists()
    }

    @Test fun committedEditsStayPinnedUntilClosingSwitchingOrMutatingTheTree() {
        start()
        type(Ui.searchNotes, "information")
        click(first.name)
        type(Ui.noteText, "edited")
        click(second.name)
        assertEquals("edited", current().content)
        button(first.name).assertDoesNotExist()
        button(Ui.undo).assertIsNotEnabled()
        type(Ui.searchNotes, "edited")
        click(first.name)
        type(Ui.noteText, "new text")
        shortcut(Key.S)
        finishWork()
        button(first.name).assertExists()
        click(Ui.back)
        ui.onNodeWithText(Ui.noMatchingNotes).assertExists()
        type(Ui.searchNotes, "new text")
        click(first.name)
        type(Ui.noteText, "another change")
        name(Ui.rename, "Renamed")
        assertEquals("another change", current().content)
        assertEquals("Renamed", current().name)
        assertNull(session.navigation.notes.selected)
        ui.onNodeWithText(Ui.noMatchingNotes).assertExists()
    }

    @OptIn(ExperimentalTestApi::class)
    @Test fun keyboardHistoryAndToolbarPreserveSeparatorsAcrossSaveAndClearOnSwitchTabAndLock() {
        start()
        click(outer.name)
        click(branch.name)
        click(first.name)
        button(Ui.undo).assertIsNotEnabled()
        button(Ui.redo).assertIsNotEnabled()
        type(Ui.noteText, "Updated")
        shortcut(Key.Z)
        val draft = session.navigation.noteDraft!!
        assertEquals(MIXED, draft.text)
        ui.onNodeWithText(Ui.saved).assertExists()
        shortcut(Key.Y)
        assertEquals("Updated", draft.text)
        ui.onNodeWithText(Ui.unsaved).assertExists()
        click(Ui.undo)
        ui.onRoot().performKeyInput {
            withKeyDown(Key.CtrlLeft) { withKeyDown(Key.ShiftLeft) { pressKey(Key.Z) } }
        }
        assertEquals("Updated", draft.text)
        click(Ui.save)
        finishWork()
        click(Ui.undo)
        assertEquals(MIXED, draft.text)
        ui.onNodeWithText(Ui.unsaved).assertExists()
        click(second.name)
        assertFalse(draft.canRedo)
        assertEquals(MIXED, current().content)
        button(Ui.undo).assertIsNotEnabled()
        type(Ui.noteText, "Another")
        val next = session.navigation.noteDraft!!
        click(Ui.accounts)
        assertFalse(next.canUndo)
        assertNull(session.navigation.noteDraft)
        click(Ui.notes)
        button(Ui.undo).assertIsNotEnabled()
        type(Ui.noteText, "pending")
        val pending = session.navigation.noteDraft!!
        click(Ui.lock)
        click(Ui.lock)
        assertFalse(pending.canUndo)
        assertEquals("", pending.text)
        assertNull(session.vault)
    }

    @Test fun undoAndRedoAfterAutoSaveRestartTheSameDebounceAndTimeoutClearsBothStacks() {
        start(automatic = true)
        type(Ui.searchNotes, "strasse")
        click(first.name)
        type(Ui.noteText, "Middle")
        type(Ui.noteText, "Final")
        advance(NOTEPAD_DEBOUNCE_MS)
        finishWork()
        assertEquals("Final", current().content)
        button(first.name).assertExists()
        click(Ui.undo)
        advance(NOTEPAD_DEBOUNCE_MS - SECOND)
        assertEquals("Final", current().content)
        click(Ui.redo)
        advance(NOTEPAD_DEBOUNCE_MS)
        assertEquals("Final", current().content)
        click(Ui.undo)
        advance(NOTEPAD_DEBOUNCE_MS)
        finishWork()
        assertEquals("Middle", current().content)
        val draft = session.navigation.noteDraft!!
        assertTrue(draft.canUndo && draft.canRedo)
        advance(IDLE_TIMEOUT + SECOND)
        assertNull(session.vault)
        assertFalse(draft.canUndo || draft.canRedo)
    }

    @Test @Config(qualifiers = "w411dp-h891dp")
    fun phoneFindClosesTheDetailAndBackClearsSearchBeforeLocking() {
        start()
        type(Ui.searchNotes, "planning")
        click(first.name)
        type(Ui.noteText, "last edit")
        shortcut(Key.F)
        ui.onNodeWithContentDescription(Ui.searchNotes).assertIsFocused()
        assertEquals("last edit", current().content)
        assertNull(session.navigation.noteDraft)
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }
        assertEquals("", session.navigation.notes.query)
        ui.runOnIdle { ui.activity.onBackPressedDispatcher.onBackPressed() }
        ui.onNodeWithText(Ui.lockConfirmation).assertExists()
    }

    companion object {
        private const val MIXED = "Straße\r\nb\rc\nd\u2029Information"
    }
}
