package com.nazpass.ui

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Density
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onAllNodesWithContentDescription
import org.junit.Assert.assertTrue
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.performClick
import androidx.lifecycle.ViewModelProvider
import com.nazpass.engine.FolderNode
import com.nazpass.engine.NoteNode
import com.nazpass.engine.emptyVault
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class FolderBrowserTest {
    @get:Rule val ui = createAndroidComposeRule<ComponentActivity>()

    @Test @Config(qualifiers = "w320dp-h700dp") fun eyeControlsStayInsideSecretFieldsAtLargeFontScale() {
        ui.setContent {
            CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, 2f)) {
                VaultTheme {
                    Column {
                        Field(Ui.master, "key", {}, secret = true)
                        Field(Ui.password, "generated", {}, secret = true, readOnly = true)
                    }
                }
            }
        }
        listOf(Ui.master, Ui.password).forEach { label ->
            val field = ui.onNodeWithContentDescription(label).fetchSemanticsNode().boundsInRoot
            val eye = ui.onAllNodesWithContentDescription(Ui.show).onFirst()
            val bounds = eye.fetchSemanticsNode().boundsInRoot
            assertTrue(bounds.left >= field.left && bounds.right < field.right)
            assertTrue(bounds.top >= field.top && bounds.bottom <= field.bottom)
            eye.performClick()
        }
        assertEquals(2, ui.onAllNodesWithContentDescription(Ui.hide).fetchSemanticsNodes().size)
    }

    @Test fun expandingAndCollapsingKeepsTheCurrentFolderAndOpensNestedNotes() {
        val session = ViewModelProvider(ui.activity)[VaultSession::class.java]
        val note = NoteNode("note", "Packing list", "Clothes and books")
        val folder = FolderNode("folder", "Travel", listOf(note))
        val empty = emptyVault()
        val data = empty.copy(notes = empty.notes.copy(children = listOf(folder)))
        ui.setContent { VaultTheme { Workspace(session, data, Modifier, {}) } }
        ui.onNodeWithText(Ui.notes).performClick()
        ui.onNodeWithText(note.name).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, false)).performClick()
        ui.onNodeWithText(note.name).assertExists()
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, true)).performClick()
        ui.onNodeWithText(note.name).assertDoesNotExist()
        ui.runOnIdle { assertEquals(setOf(data.notes.id), session.navigation.notes.expandedFolders.toSet()) }
        ui.onNodeWithText(data.notes.name).performClick()
        ui.onNodeWithText(folder.name).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.folderDisclosure(data.notes.name, false)).performClick()
        ui.onNodeWithText(folder.name).performClick()
        ui.onNodeWithText(note.name).performTouchInput { longClick() }
        ui.onNodeWithText(Ui.rename).performClick()
        ui.onNodeWithContentDescription(Ui.name).assertExists()
        ui.onNodeWithText(Ui.cancel).performClick()
        ui.onNodeWithText(note.name).performClick()
        ui.runOnIdle {
            assertTrue(folder.id in session.navigation.notes.expandedFolders)
            assertEquals(note.id, session.navigation.notes.selected)
        }
        val field = ui.onNodeWithContentDescription(Ui.noteText)
        field.assertTextContains(note.content)
        ui.onNodeWithText(Ui.back).performClick()
        ui.onNodeWithText(note.name).assertExists()
        ui.onNodeWithText(folder.name).performClick()
        ui.onNodeWithText(note.name).assertDoesNotExist()
    }
}
