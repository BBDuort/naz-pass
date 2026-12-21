package com.nazpass.ui

import android.content.ClipDescription
import androidx.compose.ui.geometry.Offset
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
class ExplorerTreeUiTest : VaultUiFixture() {
    private val first = AccountNode(newId(), "Mail", "login", versionRange.first, PIN, emptyMap(), "123456")
    private val last = first.copy(id = newId(), label = "Other", identifier = "")
    private val folder = FolderNode(newId(), "Work")
    private val child = FolderNode(newId(), "Subfolder")
    private val note = NoteNode(newId(), "Packing", "before")

    private fun accounts() {
        val data = manualVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(first, last, folder))))
    }

    private fun drag(source: String, target: SemanticsNodeInteraction, position: Float = MIDDLE) {
        val grip = ui.onNodeWithContentDescription(Ui.drag(source), useUnmergedTree = true)
        val bounds = target.fetchSemanticsNode().boundsInRoot
        val start = grip.fetchSemanticsNode().boundsInRoot.center
        val end = Offset(bounds.center.x, bounds.top + bounds.height * position)
        grip.performTouchInput {
            down(center)
            moveTo(center + (end - start) * MIDDLE)
            moveTo(center + end - start)
        }
        ui.runOnUiThread {
            val drag = session.navigation.drag
            assertNotNull("Gesture from $start to $end did not start", drag.source)
            assertNotNull("Gesture from $start to $end did not hit a row", drag.target)
        }
        grip.performTouchInput {
            up()
        }
        ui.waitForIdle()
        assertNull(session.navigation.drag.source)
        assertNull(session.navigation.drag.target)
    }

    @Test fun searchClearRestoresFocusAndTabletTreeStaysInPlaceDuringSelection() {
        accounts()
        fun clear(label: String, browser: Browser) {
            type(label, "missing")
            ui.onNodeWithContentDescription(Ui.clearSearch).performSemanticsAction(
                androidx.compose.ui.semantics.SemanticsActions.OnClick)
            ui.onNodeWithContentDescription(label).assertIsFocused()
            assertEquals("", browser.query)
            ui.onNodeWithContentDescription(Ui.clearSearch).assertDoesNotExist()
        }
        clear(Ui.search, session.navigation.accounts)
        click(first.label)
        ui.waitForIdle()
        val anchor = ui.onNodeWithContentDescription(Ui.search).fetchSemanticsNode().boundsInRoot
        ui.mainClock.autoAdvance = false
        click(last.label)
        ui.mainClock.advanceTimeBy(PAGE_MS / 2L)
        ui.waitForIdle()
        assertEquals(last.id, session.navigation.accounts.selected)
        assertEquals(anchor, ui.onNodeWithContentDescription(Ui.search).fetchSemanticsNode().boundsInRoot)
        ui.mainClock.autoAdvance = true
        click(Ui.notes)
        clear(Ui.searchNotes, session.navigation.notes)
    }

    @Test fun touchDragReordersBothWaysAndMovesIntoCollapsedFolderAndBackToRoot() {
        accounts()
        drag(first.label, button(last.label), BOTTOM)
        assertEquals(listOf(last, first, folder), session.vault!!.accounts.children)
        drag(first.label, button(last.label), TOP)
        assertEquals(listOf(first, last, folder), session.vault!!.accounts.children)
        drag(first.label, button(folder.name))
        assertEquals(listOf(last, folder.copy(children = listOf(first))), session.vault!!.accounts.children)
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, true)).assertExists()
        drag(first.label, ui.onNodeWithContentDescription(Ui.addItem))
        assertEquals(listOf(last, folder, first), session.vault!!.accounts.children)
    }

    @Test fun draggingNoteAndFolderFlushesLatestDraftAndRejectsDescendantDrops() {
        val data = manualVault()
        open(data.copy(notes = data.notes.copy(children = listOf(folder, note, child))))
        click(Ui.notes)
        drag(note.name, button(folder.name), TOP)
        assertEquals(listOf(note, folder, child), session.vault!!.notes.children)
        click(note.name)
        type(Ui.noteText, "latest")
        drag(note.name, button(folder.name))
        val updated = note.copy(content = "latest")
        val moved = folder.copy(children = listOf(updated))
        assertEquals(listOf(moved, child), session.vault!!.notes.children)
        assertEquals(note.id, session.navigation.notes.selected)
        drag(folder.name, button(child.name))
        val before = session.vault
        assertEquals(listOf(child.copy(children = listOf(moved))), before!!.notes.children)
        assertTrue(session.navigation.notes.expanded(child.id))
        drag(child.name, button(folder.name))
        assertSame(before, session.vault)
        assertEquals(SessionNotice(Ui.cycle, NoticeSeverity.Warning), session.notice)
        click(Ui.undo)
        assertEquals(note.content, session.navigation.noteDraft!!.text)
        drag(folder.name, button(child.name), TOP)
        assertEquals(listOf(folder.copy(children = listOf(note)), child), session.vault!!.notes.children)
    }

    @Test fun staleDragAndMenuCannotApplyAfterTabSwitchTimeoutOrLock() {
        accounts()
        val nav = session.navigation
        val controller = TreeController(session)
        val target = DropTarget(folder.id, DropZone.Into)
        fun begin() {
            nav.drag.start(first.id)
            nav.drag.hover(target)
        }
        ui.runOnIdle {
            begin()
            nav.tab = WorkspaceTab.Notepad
            assertNull(nav.drag.source)
            assertNull(nav.drag.target)
            assertFalse(controller.move(first.id, target))
            nav.tab = WorkspaceTab.Accounts
            begin()
            session.lock()
            assertNull(nav.drag.source)
            assertNull(nav.drag.target)
            assertFalse(controller.move(first.id, target))
        }
        unlock(MASTER)
        val next = session.navigation
        val current = TreeController(session)
        ui.runOnIdle {
            assertFalse(controller.move(first.id, target))
            next.drag.start(first.id)
            next.drag.hover(target)
            org.robolectric.shadows.ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(IDLE_TIMEOUT))
            assertFalse(current.move(first.id, target))
            assertNull(next.drag.source)
            assertNull(next.drag.target)
            assertNull(session.vault)
        }
    }

    @Test fun rowMenusUseGuardedCopyAndOnlyOfferLoginWhenPresent() {
        accounts()
        rowMenu(first.label)
        listOf(Ui.copyUsername, Ui.copyPassword, Ui.move, Ui.delete, Ui.edit).forEach { button(it).assertExists() }
        click(Ui.copyUsername)
        fun checkClipboard(value: String) {
            val clip = session.clipboard.manager.primaryClip!!
            assertEquals(value, clip.getItemAt(PRIMARY_ITEM).text.toString())
            assertTrue(clip.description.extras.getBoolean(ClipDescription.EXTRA_IS_SENSITIVE))
            assertTrue(session.clipboard.seconds > 0)
        }
        checkClipboard(first.identifier)
        assertEquals(accountUsernameSource(first.id), session.clipboard.activeSource)
        rowMenu(last.label)
        ui.onNodeWithText(Ui.copyUsername).assertDoesNotExist()
        click(Ui.copyPassword)
        ui.onNodeWithText(Ui.copyPasswordTitle).assertExists()
        button(Ui.copyPassword).performClick()
        checkClipboard(last.password)
        assertEquals(accountPasswordSource(last.id), session.clipboard.activeSource)
        click(Ui.clear)
        assertNull(session.clipboard.activeSource)
        ui.onAllNodesWithContentDescription(Ui.copy).onFirst().performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertExists()
        click(Ui.cancel)
        assertFalse(session.clipboard.manager.hasPrimaryClip())
        assertNull(session.clipboard.activeSource)
        ui.onAllNodesWithContentDescription(Ui.copy).onFirst().performClick()
        button(Ui.copyPassword).performClick()
        checkClipboard(first.password)
        assertEquals(accountPasswordSource(first.id), session.clipboard.activeSource)
        rowMenu(folder.name)
        listOf(Ui.newEntry, Ui.newFolder, Ui.move, Ui.rename, Ui.delete).forEach { button(it).assertExists() }
        click(Ui.newEntry)
        assertEquals(folder.id, session.navigation.entry!!.parent)
    }

    @Test fun usernameLabelsAndPersistentClipboardSyncAcrossDetailTreeAndTabs() {
        val field = CustomField("Recovery", "rec-value")
        val detailed = first.copy(customFields = listOf(field), note = "private note")
        val data = manualVault().copy(
            settings = VaultSettings(autoSave = false, confirmPasswordCopy = false),
            accounts = manualVault().accounts.copy(children = listOf(detailed, last)),
        )
        open(data)
        assertEquals("Username", Ui.login)
        assertEquals("Copy Username", Ui.copyUsername)
        assertEquals("Saved usernames", Ui.logins)
        click(detailed.label)
        ui.onNodeWithText("Username").assertExists()
        ui.onNodeWithText("Login").assertDoesNotExist()
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[1].performClick()
        assertEquals(accountPasswordSource(detailed.id), session.clipboard.activeSource)
        ui.onNodeWithText(Ui.copied).assertExists()
        ui.onAllNodesWithContentDescription(Ui.copy).onFirst().assert(
            SemanticsMatcher.expectValue(androidx.compose.ui.semantics.SemanticsProperties.StateDescription, Ui.copied),
        )
        click(last.label)
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
        click(detailed.label)
        ui.onNodeWithText(Ui.copied).assertExists()
        click(Ui.notes)
        click(Ui.accounts)
        ui.onNodeWithText(Ui.copied).assertExists()
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[0].performClick()
        assertEquals(accountUsernameSource(detailed.id), session.clipboard.activeSource)
        ui.onAllNodes(hasText(Ui.copied) and hasClickAction()).assertCountEquals(1)
        click(Ui.edit)
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
        click(Ui.copy)
        assertEquals(EDITOR_PASSWORD_SOURCE, session.clipboard.activeSource)
        click(Ui.back)
        click(detailed.label)
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[2].performClick()
        assertEquals(accountFieldSource(detailed.id, 0), session.clipboard.activeSource)
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[2].performClick()
        assertEquals(accountNoteSource(detailed.id), session.clipboard.activeSource)
        click(Ui.clear)
        assertNull(session.clipboard.activeSource)
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
    }

    @Test fun confirmPasswordCopyPromptsOnDetailAndTreeAndSkipsNonPasswordCopies() {
        val field = CustomField("Recovery", "rec-value")
        val detailed = first.copy(customFields = listOf(field), note = "private note")
        val data = manualVault().copy(accounts = manualVault().accounts.copy(children = listOf(detailed)))
        open(data)
        click(detailed.label)
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[1].performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertExists()
        ui.onNodeWithText(Ui.copyPasswordPrompt).assertExists()
        ui.onAllNodesWithText(detailed.label).assertCountEquals(3)
        click(Ui.cancel)
        assertFalse(session.clipboard.manager.hasPrimaryClip())
        assertNull(session.clipboard.activeSource)
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()

        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[0].performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertDoesNotExist()
        assertEquals(accountUsernameSource(detailed.id), session.clipboard.activeSource)

        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[1].performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertDoesNotExist()
        assertEquals(accountFieldSource(detailed.id, 0), session.clipboard.activeSource)

        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[2].performSemanticsAction(
            androidx.compose.ui.semantics.SemanticsActions.OnClick,
        )
        ui.onNodeWithText(Ui.copyPasswordTitle).assertDoesNotExist()
        assertEquals(accountNoteSource(detailed.id), session.clipboard.activeSource)

        click(Ui.edit)
        click(Ui.copy)
        ui.onNodeWithText(Ui.copyPasswordTitle).assertDoesNotExist()
        assertEquals(EDITOR_PASSWORD_SOURCE, session.clipboard.activeSource)
        click(Ui.back)

        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.confirmPasswordCopy).performScrollTo().performClick()
        assertFalse(session.vault!!.settings.confirmPasswordCopy)
        click(Ui.accounts)
        click(detailed.label)
        ui.onAllNodes(hasText(Ui.copy) and hasClickAction())[1].performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertDoesNotExist()
        assertEquals(accountPasswordSource(detailed.id), session.clipboard.activeSource)
    }

    @Test fun nestedCreationAndTopPlusHaveIndependentDestinationsAndMoveSheetSupportsLater() {
        open(manualVault())
        click(Ui.notes)
        ui.onNodeWithText(Ui.emptyNotes).assertExists()
        name(Ui.newFolder, folder.name)
        rowMenu(folder.name)
        name(Ui.newFolder, child.name)
        rowMenu(child.name)
        name(Ui.newNote, note.name)
        val browser = session.navigation.notes
        val root = session.vault!!.notes
        val nested = root.locationIndex().getValue(browser.selected!!)
        assertEquals(listOf(root.name, folder.name, child.name), nested.parents.map { it.name })
        rowMenu(note.name)
        listOf(Ui.move, Ui.rename, Ui.delete).forEach { button(it).assertExists() }
        click(Ui.cancel)
        name(Ui.newNote, "Root note")
        val top = session.vault!!.notes.children.last() as NoteNode
        assertEquals("Root note", top.name)
        rowMenu(folder.name)
        click(Ui.move)
        button(Ui.earlier).assertIsNotEnabled()
        click(Ui.later)
        assertEquals(top, session.vault!!.notes.children.first())
    }

    @Test fun accountSearchMatchesExactFieldsWithUnicodeTrimmingAndEditorSourceClearsAcrossDrafts() {
        val secretAccount = AccountNode(
            newId(), "Straße Account", "user-name", versionRange.first, MANUAL, emptyMap(),
            "secret-only-value", listOf(CustomField("Recovery", "backup-token")), "note-only-value",
        )
        val group = FolderNode(newId(), "Gaming", listOf(secretAccount))
        val data = manualVault().copy(accounts = manualVault().accounts.copy(children = listOf(group, last)))
        open(data)
        assertEquals("Search by label, username, or field", Ui.search)
        val browser = session.navigation.accounts
        assertFalse(browser.expanded(group.id))
        type(Ui.search, "\u00a0STRASSE\u00a0")
        button(secretAccount.label).assertExists()
        assertTrue(browser.expanded(group.id))
        for ((query, visible) in listOf(
            "user-name" to true,
            "recovery" to true,
            "backup-token" to true,
            "secret-only-value" to false,
            "note-only-value" to false,
            "gaming" to false,
        )) {
            type(Ui.search, query)
            if (visible) button(secretAccount.label).assertExists()
            else button(secretAccount.label).assertDoesNotExist()
        }
        type(Ui.search, "\u00a0")
        assertFalse(browser.expanded(group.id))
        button(group.name).assertExists()

        click(last.label)
        click(Ui.edit)
        click(Ui.copy)
        assertEquals(EDITOR_PASSWORD_SOURCE, session.clipboard.activeSource)
        click(Ui.vaultSettings)
        click(Ui.accounts)
        assertEquals(EDITOR_PASSWORD_SOURCE, session.clipboard.activeSource)
        click(Ui.back)
        assertNull(session.clipboard.activeSource)
        click(group.name)
        click(secretAccount.label)
        click(Ui.edit)
        assertNull(session.clipboard.activeSource)
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
    }

    companion object {
        private const val PRIMARY_ITEM = 0
        private const val TOP = 0.1f
        private const val MIDDLE = 0.5f
        private const val BOTTOM = 0.9f
    }
}
