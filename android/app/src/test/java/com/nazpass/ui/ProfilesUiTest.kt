package com.nazpass.ui

import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.*
import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ProfilesUiTest : VaultUiFixture() {
    private val profile = Key2Profile(newId(), "Personal", "key value", mapOf("original" to true))
    private val account = AccountNode(newId(), "Account", "", versionRange.first, PIN,
        emptyMap(), "123456", key2ProfileId = profile.id.uppercase())
    private val draft get() = session.navigation.entry!!

    @Test fun managerCountsNestedReferencesAndDetachesWithoutChangingPasswordsOrOverrides() {
        val manual = account.copy(id = newId(), mode = MANUAL, password = "manual entry")
        val custom = account.copy(id = newId(), customKey2 = "custom", password = "654321")
        val folder = FolderNode(newId(), "Folder", listOf(manual, custom))
        val data = emptyVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(account, folder)), key2Profiles = listOf(profile)))
        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.accountCount(REFERENCE_COUNT)).assertExists()
        ui.onNodeWithText(Ui.fingerprint(fingerprint(profile.key))).assertExists()
        ui.onNodeWithText(profile.key).assertDoesNotExist()
        click(Ui.editProfile)
        val editor = session.navigation.profileEditor!!
        ui.onNodeWithContentDescription(Ui.key2).assert(SemanticsMatcher.keyIsDefined(SemanticsProperties.Password))
        type(Ui.profileName, "\u0085\u2003\u00a0")
        button(Ui.saveProfile).assertIsNotEnabled()
        type(Ui.profileName, "\u0085  $RENAMED  ")
        type(Ui.key2, NEW_KEY)
        ui.onNodeWithText(Ui.fingerprint(fingerprint(NEW_KEY))).assertExists()
        click(Ui.saveProfile)
        assertEquals("", editor.key.text)
        finishWork()
        val updated = VaultCrypto.loadVault(file, MASTER)
        assertEquals(profile.copy(name = RENAMED, key = NEW_KEY), updated.key2Profiles.single())
        assertEquals(account, updated.accounts.children.first())
        click(Ui.deleteProfile)
        ui.onNodeWithText(Ui.deleteProfilePrompt).assertExists()
        ui.onAllNodesWithText(RENAMED).assertCountEquals(2)
        ui.onNodeWithText(Ui.detachWarning(REFERENCE_COUNT)).assertExists()
        click(Ui.cancel)
        assertEquals(updated.key2Profiles, session.vault!!.key2Profiles)
        click(Ui.deleteProfile)
        click(Ui.delete)
        finishWork()
        val deleted = VaultCrypto.loadVault(file, MASTER)
        assertTrue(deleted.key2Profiles.isEmpty())
        assertEquals(account.copy(key2ProfileId = ""), deleted.accounts.children.first())
        assertEquals(listOf(manual.copy(key2ProfileId = ""), custom.copy(key2ProfileId = "")),
            (deleted.accounts.children.last() as FolderNode).children)
    }

    @Test fun firstProfileAdoptsUntouchedDraftRenameKeepsPreviewAndKeyEditDropsIt() {
        open(manualVault())
        click(Ui.newEntry)
        button(Ui.temporaryKey).assertExists()
        click(Ui.vaultSettings)
        click(Ui.addProfile)
        type(Ui.profileName, profile.name)
        type(Ui.key2, profile.key)
        click(Ui.saveProfile)
        ui.onNodeWithText(Ui.accountCount(NO_REFERENCES)).assertExists()
        assertTrue(session.dirty)
        assertFalse(draft.changed)
        click(Ui.accounts)
        button(profile.name).assertExists()
        type(Ui.label, account.label)
        click(Ui.extraDetails)
        type(Ui.accountNote, NOTE)
        click(Ui.generate)
        finishWork()
        val preview = draft.password
        assertTrue(preview.isNotEmpty())
        click(Ui.vaultSettings)
        click(Ui.editProfile)
        type(Ui.profileName, RENAMED)
        click(Ui.saveProfile)
        click(Ui.accounts)
        button(RENAMED).assertExists()
        assertEquals(preview, draft.password)
        button(Ui.saveEntry).assertIsEnabled()
        click(Ui.vaultSettings)
        click(Ui.editProfile)
        type(Ui.key2, NEW_KEY)
        click(Ui.saveProfile)
        click(Ui.accounts)
        ui.onNodeWithText(Ui.fingerprint(fingerprint(NEW_KEY))).assertExists()
        assertEquals("", draft.password)
        assertEquals(NOTE, draft.note)
        click(Ui.generateAndSave)
        finishWork()
        click(Ui.vaultSettings)
        ui.onNodeWithText("1 account").assertExists()
        click(Ui.accounts)
        click(Ui.edit)
        click(Ui.generate)
        finishWork()
        click(Ui.vaultSettings)
        click(Ui.deleteProfile)
        click(Ui.delete)
        click(Ui.accounts)
        button(Ui.temporaryKey).assertExists()
        button(Ui.generate).assertIsNotEnabled()
        assertEquals(NOTE, draft.note)
        assertEquals("", draft.password)
        button(Ui.copy).assertIsNotEnabled()
        button(Ui.generateAndSave).assertIsNotEnabled()
        assertEquals("", (session.vault!!.accounts.children.single() as AccountNode).key2ProfileId)
    }

    @Test fun profileCountsRefreshAfterDeletingAnAccountAndTheContainingFolder() {
        val data = manualVault()
        val folder = FolderNode(newId(), "Work", listOf(account))
        val other = account.copy(id = newId(), label = "Other")
        open(data.copy(accounts = data.accounts.copy(children = listOf(folder, other)), key2Profiles = listOf(profile)))
        click(Ui.vaultSettings)
        ui.onNodeWithText("2 accounts").assertExists()
        click(Ui.accounts)
        rowMenu(other.label)
        click(Ui.delete)
        click(Ui.delete)
        click(Ui.vaultSettings)
        ui.onNodeWithText("1 account").assertExists()
        click(Ui.accounts)
        rowMenu(folder.name)
        click(Ui.delete)
        click(Ui.delete)
        click(Ui.vaultSettings)
        ui.onNodeWithText("0 accounts").assertExists()
    }

    @Test fun cancellingAndLockingDiscardProfileAndAccountKeyBuffers() {
        open()
        click(Ui.newEntry)
        type(Ui.key2, NEW_KEY)
        val entry = draft
        click(modes.getValue(PASSWORD))
        click(modes.getValue(MANUAL))
        type(Ui.manualPassword, "unsaved manual")
        click(Ui.vaultSettings)
        click(Ui.addProfile)
        type(Ui.key2, profile.key)
        val cancelled = session.navigation.profileEditor!!
        click(Ui.cancel)
        assertEquals("", cancelled.key.text)
        assertFalse(session.dirty)
        click(Ui.addProfile)
        val locked = session.navigation.profileEditor!!
        assertEquals("", locked.key.text)
        type(Ui.key2, NEW_KEY)
        ui.runOnIdle { session.lock() }
        assertEquals("", entry.keys.resolved)
        assertEquals("", entry.password)
        assertEquals("", locked.key.text)
        assertNull(session.navigation.profileEditor)
        assertNull(session.navigation.entry)
        assertNull(session.vault)
    }

    companion object {
        private const val REFERENCE_COUNT = 3
        private const val NO_REFERENCES = 0
        private const val NEW_KEY = "new profile key"
        private const val RENAMED = "Renamed"
        private const val NOTE = "preserve my note"
    }
}
