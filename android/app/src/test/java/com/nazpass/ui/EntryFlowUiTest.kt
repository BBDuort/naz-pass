package com.nazpass.ui

import androidx.compose.ui.semantics.SemanticsActions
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
class EntryFlowUiTest : VaultUiFixture() {
    private val profile = Key2Profile(newId(), "Work", "private profile key")
    private val mail = AccountNode(newId(), "Mail", "me", versionRange.first, PIN, emptyMap(), "123456",
        key2ProfileId = profile.id.uppercase())
    private val draft get() = session.navigation.entry!!
    private val saved get() = session.vault!!.accounts.children.single() as AccountNode

    private fun edit(account: AccountNode) {
        val data = manualVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(account)), key2Profiles = listOf(profile)))
        click(account.label)
        click(Ui.edit)
    }

    private fun mode(mode: String) {
        click(modes.getValue(draft.recipe.mode))
        click(modes.getValue(mode))
    }

    private fun reveal(label: String) {
        ui.onNode(hasClickAction() and hasAnyDescendant(hasContentDescription(Ui.show)) and
            hasAnyAncestor(hasContentDescription(label)), useUnmergedTree = true)
            .performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun masked(label: String, hidden: Boolean) {
        val field = ui.onNodeWithContentDescription(label)
        val action = if (hidden) Ui.show else Ui.hide
        ui.onNode(hasContentDescription(action) and hasAnyAncestor(hasContentDescription(label)),
            useUnmergedTree = true).assertExists()
        if (hidden) field.assert(SemanticsMatcher.keyIsDefined(SemanticsProperties.Password))
        if (label == Ui.key2 && draft.keys.resolved.isNotEmpty()) {
            val displayed = field.fetchSemanticsNode().config[SemanticsProperties.EditableText].text
            assertEquals(!hidden, displayed == draft.keys.resolved)
        }
    }

    @Test @Config(qualifiers = "w960dp-h900dp")
    fun switchingAccountsOnTabletResetsRecipeAndConcealsKeyValues() {
        val custom = mail.copy(id = newId(), label = "Custom account", customKey2 = "private override")
        val data = manualVault()
        open(data.copy(accounts = data.accounts.copy(children = listOf(custom, mail)), key2Profiles = listOf(profile)))
        click(custom.label)
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.sourceDetail(Ui.custom)).assertExists()
        ui.onNodeWithText(custom.customKey2).assertDoesNotExist()
        click(mail.label)
        ui.onNodeWithText(Ui.versionBadge(mail.version)).assertDoesNotExist()
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.sourceDetail(profile.name)).assertExists()
        ui.onNodeWithText(profile.key).assertDoesNotExist()
    }

    @Test fun uriRowsCanBeEditedCopiedAndRemoved() {
        val app = "androidapp://com.example.app"
        val site = "example.org"
        edit(mail.copy(uris = listOf("old.example")))
        type(Ui.uri, site)
        click(Ui.addUri)
        button(Ui.saveEntry).assertIsNotEnabled()
        ui.onAllNodesWithContentDescription(Ui.uri).onLast().performTextReplacement(app)
        click(Ui.saveEntry)
        assertEquals(listOf(site, app), saved.uris)
        assertTrue(saved.matchesFoldedQuery("EXAMPLE.APP".caseFold()))
        ui.onNodeWithText(site).assertExists()
        ui.onNodeWithText(app).assertExists()
        click(Ui.copy)
        assertEquals(app, session.clipboard.manager.primaryClip?.getItemAt(FIRST_ITEM)?.text.toString())
        click(Ui.edit)
        click(Ui.removeUri)
        click(Ui.removeUri)
        click(Ui.saveEntry)
        assertTrue(saved.uris.isEmpty())
        ui.onNodeWithText(Ui.uri).assertDoesNotExist()
    }

    @Test fun oneFlowKeepsDrawersCleanAndGeneratesDirectlyIntoAutoSave() {
        open(emptyVault().copy(key2Profiles = listOf(profile)))
        click(Ui.newEntry)
        button(Ui.generateAndSave).assertIsEnabled().assertIsDisplayed()
        ui.onNodeWithContentDescription(Ui.version).assertDoesNotExist()
        ui.onNodeWithContentDescription(Ui.accountNote).assertDoesNotExist()
        click(Ui.advancedRules)
        click(Ui.extraDetails)
        ui.onNodeWithContentDescription(Ui.version).assertExists()
        ui.onNodeWithContentDescription(settingLabels.getValue(minimumKey(UPPER_KEY))).assertExists()
        ui.onNodeWithContentDescription(settingLabels.getValue(EXCLUDE_CHARS_KEY)).assertExists()
        ui.onNodeWithContentDescription(Ui.accountNote).assertExists()
        assertFalse(draft.changed)
        type(Ui.label, mail.label)
        type(Ui.login, mail.identifier)
        type(Ui.accountNote, "metadata")
        click(Ui.extraDetails)
        click(Ui.generateAndSave)
        finishWork()
        assertNull(session.navigation.entry)
        assertFalse(session.dirty)
        val stored = VaultCrypto.loadVault(file, MASTER).accounts.children.single() as AccountNode
        assertEquals(FRAMED_DERIVATION, stored.derivation)
        assertEquals(profile.id, stored.key2ProfileId)
        assertEquals(generateSecret(profile.key, mail.label, mail.identifier, versionRange.first,
            PASSWORD, DEFAULTS.getValue(PASSWORD), FRAMED_DERIVATION), stored.password)
        ui.onNodeWithText("metadata").assertExists()
        ui.onNodeWithText(Ui.sourceDetail(profile.name)).assertDoesNotExist()
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.sourceDetail(profile.name)).assertExists()
        ui.onNodeWithText(profile.key).assertDoesNotExist()
        click(Ui.edit)
        ui.onNodeWithContentDescription(Ui.accountNote).assertTextContains("metadata")
        button(Ui.saveEntry).assertIsEnabled()
        click(Ui.back)
        ui.onNodeWithText(Ui.sourceDetail(profile.name)).assertDoesNotExist()
    }

    @Test fun manualAndPreviewRemainSeparateAndModeSwitchesConcealSecrets() {
        open(manualVault())
        click(Ui.newEntry)
        type(Ui.label, mail.label)
        type(Ui.key2, profile.key)
        click(Ui.generate)
        finishWork()
        val generated = draft.password
        assertTrue(generated.isNotEmpty())
        reveal(Ui.password)
        mode(MANUAL)
        masked(Ui.manualPassword, true)
        button(Ui.saveEntry).assertIsNotEnabled()
        button(Ui.copy).assertIsNotEnabled()
        listOf(Ui.preset, Ui.key2Source, Ui.advancedRules, Ui.generate).forEach {
            ui.onNodeWithText(it).assertDoesNotExist()
        }
        val manual = "🎵 secret 漢字"
        type(Ui.manualPassword, manual)
        reveal(Ui.manualPassword)
        click(Ui.copy)
        assertEquals(manual, session.clipboard.manager.primaryClip?.getItemAt(FIRST_ITEM)?.text.toString())
        mode(PASSWORD)
        masked(Ui.password, true)
        assertEquals(generated, draft.password)
        mode(MANUAL)
        assertEquals(manual, draft.password)
        masked(Ui.manualPassword, true)
        click(Ui.saveEntry)
        assertTrue(session.dirty)
        assertEquals(manual, saved.password)
        assertEquals(MANUAL, saved.mode)
        assertTrue(saved.config.isEmpty())
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.noEntropy).assertExists()
        ui.onNodeWithText(modes.getValue(MANUAL)).assertExists()
        ui.onNodeWithText(Ui.custom).assertDoesNotExist()
        ui.onNodeWithText(Ui.sourceDetail(Ui.unsavedKey)).assertDoesNotExist()
        click(Ui.edit)
        type(Ui.manualPassword, "edited")
        click(Ui.saveEntry)
        assertEquals("edited", saved.password)
        click(Ui.edit)
        mode(PIN)
        type(Ui.key2, profile.key)
        click(Ui.generateAndSave)
        finishWork()
        assertEquals(FRAMED_DERIVATION, saved.derivation)
        assertEquals(PIN, saved.mode)
        assertEquals("", saved.customKey2)
        assertEquals("", saved.key2ProfileId)
    }

    @Test fun keyInputsStayRevealedWhileTypingAndConcealOnSourceOrModeChange() {
        open(manualVault())
        click(Ui.newEntry)
        val abandoned = draft
        reveal(Ui.key2)
        type(Ui.key2, profile.key)
        masked(Ui.key2, false)
        ui.onNodeWithText(Ui.fingerprint(fingerprint(profile.key))).assertExists()
        click(Ui.generate)
        finishWork()
        type(Ui.key2, "session")
        masked(Ui.key2, false)
        assertEquals("", draft.password)
        click(Ui.temporaryKey)
        click(Ui.customKey)
        masked(Ui.key2, true)
        button(Ui.generate).assertIsNotEnabled()
        reveal(Ui.key2)
        type(Ui.key2, "custom")
        masked(Ui.key2, false)
        mode(MANUAL)
        mode(PIN)
        masked(Ui.key2, true)
        assertEquals("custom", draft.keys.resolved)
        click(Ui.customKey)
        click(Ui.temporaryKey)
        masked(Ui.key2, true)
        assertEquals("session", draft.keys.resolved)
        click(Ui.back)
        click(Ui.discard)
        assertEquals("", abandoned.keys.resolved)
        assertEquals("", abandoned.keys.customValue)
        click(Ui.newEntry)
        assertEquals("", draft.keys.resolved)
        button(Ui.generateAndSave).assertIsNotEnabled()
    }

    @Test fun detachedMetadataSavePreservesUnknownFieldsAndStoredPassword() {
        val extras = mapOf("unknown" to "preserve")
        val account = mail.copy(key2ProfileId = newId(), config = extras, extras = extras,
            customFields = listOf(CustomField("site", "old", extras)))
        edit(account)
        button(Ui.detached).assertExists()
        button(Ui.generate).assertIsNotEnabled()
        button(Ui.saveEntry).assertIsEnabled()
        type(Ui.label, "changed")
        button(Ui.generateAndSave).assertIsNotEnabled()
        type(Ui.label, account.label)
        type(Ui.fieldValue, "updated")
        click(Ui.saveEntry)
        assertEquals(account.key2ProfileId, saved.key2ProfileId)
        assertEquals(account.password, saved.password)
        assertEquals(extras, saved.extras)
        assertEquals(extras, saved.config.filterKeys { it in extras })
        assertEquals(CustomField("site", "updated", extras), saved.customFields.single())
        click(Ui.recipeDetails)
        ui.onNodeWithText(Ui.sourceDetail(Ui.detached)).assertExists()
    }

    @Test fun legacyVersionSurvivesUntilExplicitChangeAndThenUsesFraming() {
        val legacy = versionRange.last.toBigInteger().inc()
        edit(mail.copy(version = legacy, explicitLegacyDerivation = true))
        click(Ui.advancedRules)
        ui.onNodeWithText(Ui.version + " " + legacy).assertExists()
        type(Ui.login, "updated")
        click(Ui.generateAndSave)
        finishWork()
        assertEquals(legacy.toString(), saved.version.toString())
        assertTrue(saved.explicitLegacyDerivation)
        assertEquals(generateSecret(profile.key, mail.label, "updated", legacy, PIN, mail.config, LEGACY_DERIVATION), saved.password)
        click(Ui.edit)
        click(Ui.advancedRules)
        click(Ui.changeVersion)
        click(Ui.generateAndSave)
        finishWork()
        assertEquals(versionRange.last, saved.version)
        assertEquals(FRAMED_DERIVATION, saved.derivation)
        assertFalse(saved.explicitLegacyDerivation)
    }

    companion object {
        private const val FIRST_ITEM = 0
    }
}
