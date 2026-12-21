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
import org.robolectric.shadows.ShadowSystemClock
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(qualifiers = "w411dp-h891dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class MotionUiTest : VaultUiFixture() {
    private val account = AccountNode(newId(), "Inbox", "", versionRange.first, PIN, emptyMap(), "123456")
    private val folder = FolderNode(newId(), "Personal", listOf(account))

    private fun openDetail() {
        val data = manualVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(folder))))
        fun tapIcon(title: String) {
            ui.onNodeWithContentDescription(Ui.drag(title), useUnmergedTree = true).performTouchInput { click() }
            assertNull(session.navigation.drag.source)
        }
        tapIcon(folder.name)
        tapIcon(account.label)
        ui.onNodeWithContentDescription(Ui.storedPassword).assertExists()
    }

    @Test fun tappingIconsOpensDetailsAndLeavingAlwaysMasksThePassword() {
        openDetail()
        fun reveal() {
            ui.onNodeWithContentDescription(Ui.show).performClick()
            ui.onNodeWithContentDescription(Ui.hide).assertExists()
        }
        fun masked() {
            ui.onNodeWithContentDescription(Ui.storedPassword).assert(SemanticsMatcher.keyIsDefined(SemanticsProperties.Password))
            ui.onNodeWithContentDescription(Ui.hide).assertDoesNotExist()
        }
        reveal()
        click(Ui.notes)
        click(Ui.accounts)
        masked()
        reveal()
        button(Ui.edit).performClick()
        click(Ui.back)
        masked()
        button(Ui.delete).performClick()
        ui.onNodeWithText(Ui.deleteItem).assertExists()
        click(Ui.cancel)
        assertEquals(folder, session.vault!!.accounts.children.single())
    }

    @Test fun copyFeedbackRestartsAndLockClearsTheClipboardDuringTheHold() {
        openDetail()
        button(Ui.copy).performClick()
        ui.onNodeWithText(Ui.copyPasswordTitle).assertExists()
        ui.mainClock.autoAdvance = false
        button(Ui.copyPassword).performClick()
        ui.mainClock.advanceTimeBy(COPY_MS + COPY_HOLD_MS)
        assertTrue(session.clipboard.manager.hasPrimaryClip())
        button(Ui.copied).assertExists()
        assertEquals(accountPasswordSource(account.id), session.clipboard.activeSource)
        ui.runOnUiThread {
            assertTrue(session.clipboard.manager.hasPrimaryClip())
            session.lock()
            assertNull(session.vault)
            assertFalse(session.clipboard.manager.hasPrimaryClip())
            assertNull(session.clipboard.activeSource)
        }
        ui.mainClock.advanceTimeByFrame()
        ui.onNodeWithContentDescription(Ui.master).assertExists()
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.storedPassword).assertDoesNotExist()
    }

    @Test fun timeoutDuringThemeChangeAndDisclosureImmediatelyWipesTheDraft() {
        open(manualVault())
        click(Ui.newEntry)
        type(Ui.key2, "temporary")
        val draft = session.navigation.entry!!
        ui.mainClock.autoAdvance = false
        click(Ui.advancedRules)
        ui.runOnUiThread { session.edit { it.copy(settings = it.settings.copy(theme = THEME_WARM_PAPER)) } }
        ui.waitForIdle()
        ui.mainClock.advanceTimeBy(SECTION_MS / 2L)
        ui.runOnUiThread {
            val generation = session.generation
            ShadowSystemClock.advanceBy(Duration.ofMillis(IDLE_TIMEOUT))
            assertTrue(session.checkDeadline())
            assertTrue(session.generation > generation)
            assertNull(session.vault)
            assertNull(session.navigation.entry)
            assertEquals("", draft.keys.resolved)
        }
        ui.mainClock.advanceTimeByFrame()
        ui.onNodeWithContentDescription(Ui.master).assertExists()
        ui.onNodeWithContentDescription(Ui.key2).assertDoesNotExist()
    }

    @Test fun openingRecipeBelowLongDetailsScrollsTheBadgesIntoView() {
        val data = manualVault()
        val longEntry = account.copy(customFields = List(FIELD_COUNT) { CustomField("Field $it", "Value $it") })
        open(data.copy(accounts = data.accounts.copy(children = listOf(longEntry))))
        click(account.label)
        button(Ui.edit).assertIsDisplayed()
        button(Ui.delete).assertIsDisplayed()
        button(Ui.recipeDetails).performScrollTo().performClick()
        ui.onNodeWithText(Ui.sourceDetail(Ui.unsavedKey)).assertIsDisplayed()
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.sourceDetail(Ui.unsavedKey)).assertDoesNotExist()
    }

    @Test fun repeatedGateFailuresAdvanceTheErrorTickWithoutChangingTheNotice() {
        pick(true)
        type(Ui.master, MASTER)
        type(Ui.confirmKey, "other")
        click(Ui.createVault)
        val first = session.errorTick
        val warning = session.notice
        click(Ui.createVault)
        assertTrue(session.errorTick > first)
        assertEquals(warning, session.notice)
        assertNull(session.vault)
    }

    @Test fun revealAnimationToggleDisablesAndSkipsReveal() {
        val data = manualVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(folder))))
        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.revealAnimation).performScrollTo().performClick()
        assertFalse(session.vault!!.settings.revealAnimation)
        click(Ui.accounts)
        click(folder.name)
        click(account.label)
        ui.onNodeWithContentDescription(Ui.show).performClick()
        ui.onNodeWithContentDescription(Ui.hide).assertExists()
        assertFalse(session.vault!!.settings.revealAnimation)
        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.revealAnimation).performScrollTo().performClick()
        assertTrue(session.vault!!.settings.revealAnimation)
        assertFalse(REVEAL_ANIMATION_FIELD in session.vault!!.settings.toJsonObject())
    }

    @Test fun confirmPasswordCopyTogglePersistsFalseAndReomitsTrue() {
        open(manualVault())
        click(Ui.vaultSettings)
        ui.onNodeWithText(Ui.confirmPasswordCopy).performScrollTo().performClick()
        assertFalse(session.vault!!.settings.confirmPasswordCopy)
        assertEquals(false, session.vault!!.settings.toJsonObject()[CONFIRM_PASSWORD_COPY_FIELD])
        ui.onNodeWithText(Ui.confirmPasswordCopy).performScrollTo().performClick()
        assertTrue(session.vault!!.settings.confirmPasswordCopy)
        assertFalse(CONFIRM_PASSWORD_COPY_FIELD in session.vault!!.settings.toJsonObject())
    }

    private companion object {
        const val FIELD_COUNT = 12
    }
}
