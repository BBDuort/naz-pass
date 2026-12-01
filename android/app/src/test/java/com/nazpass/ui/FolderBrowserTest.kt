package com.nazpass.ui

import androidx.activity.ComponentActivity
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.performTouchInput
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

    @Test fun expandingAndCollapsingKeepsTheCurrentFolderAndOpensNestedNotes() {
        val session = ViewModelProvider(ui.activity)[VaultSession::class.java]
        val note = NoteNode("note", "Packing list", "")
        val folder = FolderNode("folder", "Travel", listOf(note))
        val empty = emptyVault()
        val data = empty.copy(notes = empty.notes.copy(children = listOf(folder)))
        ui.setContent { VaultTheme { Workspace(session, data, Modifier) } }
        ui.onNodeWithText(Ui.notes).performClick()
        ui.onNodeWithText(note.name).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, false)).performClick()
        ui.onNodeWithText(note.name).assertExists()
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, true)).performClick()
        ui.onNodeWithText(note.name).assertDoesNotExist()
        ui.runOnIdle { assertEquals(data.notes.id, session.navigation.notes.folder) }
        ui.onNodeWithContentDescription(Ui.folderDisclosure(folder.name, false)).performClick()
        ui.onNodeWithText(note.name).performTouchInput { longClick() }
        ui.onNodeWithText(Ui.rename).performClick()
        ui.onNodeWithContentDescription(Ui.name).assertExists()
        ui.onNodeWithText(Ui.cancel).performClick()
        ui.onNodeWithText(note.name).performClick()
        ui.runOnIdle {
            assertEquals(folder.id, session.navigation.notes.folder)
            assertEquals(note.id, session.navigation.notes.selected)
        }
    }
}
