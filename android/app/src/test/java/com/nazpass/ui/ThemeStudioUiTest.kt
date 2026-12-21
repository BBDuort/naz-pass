package com.nazpass.ui

import androidx.compose.ui.test.*
import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class ThemeStudioUiTest : VaultUiFixture() {
    private val settings get() = session.vault!!.settings
    private val editor get() = ui.onNodeWithContentDescription(Ui.colorJson)

    private fun settle() {
        ui.mainClock.advanceTimeBy(COLOR_DEBOUNCE_MS * 2)
        ui.waitForIdle()
    }

    private fun saveAs(name: String) {
        click(Ui.saveTheme)
        ui.onNodeWithContentDescription(Ui.name).assertTextContains(name)
        click(Ui.saveTheme)
        button(name).assertExists()
        assertTrue(settings.customColors.isEmpty())
        assertEquals(settings.theme, settings.customThemes.last().id)
        ui.mainClock.advanceTimeBy(COPY_HOLD_MS + COPY_MS * 2)
    }

    @Test fun studioResolvesPresetsDebouncesEditsAndManagesSavedThemes() {
        open(manualVault())
        click(Ui.vaultSettings)
        click(Preset.Carbon.title)
        click(Preset.WarmPaper.title)
        val base = Preset.WarmPaper.colors.mapKeys { it.key.field }
        val json = colorJson(base)
        editor.assertTextContains(json)
        assertEquals(Token.entries.size, base.size)
        val override = mapOf(Token.Accent.field to ACCENT)
        val edited = colorJson(base + override)
        type(Ui.colorJson, edited)
        settle()
        assertEquals(override, settings.customColors)
        button(Ui.custom).assertExists()
        type(Ui.colorJson, DUPLICATE)
        settle()
        button(Ui.saveTheme).assertIsNotEnabled()
        ui.onNodeWithText(Ui.duplicateColor).assertExists()
        editor.assertTextContains(DUPLICATE)
        assertEquals(override, settings.customColors)
        click(Ui.resetColors)
        editor.assertTextContains(json)
        assertTrue(settings.customColors.isEmpty())
        type(Ui.colorJson, edited)
        settle()
        type(Ui.colorJson, json)
        settle()
        button(Preset.WarmPaper.title).assertExists()
        assertTrue(settings.customColors.isEmpty())
        type(Ui.colorJson, edited)
        settle()
        click(Ui.copyJson)
        assertEquals(edited, session.clipboard.manager.primaryClip?.getItemAt(FIRST_ITEM)?.text.toString())
        assertEquals(THEME_JSON_SOURCE, session.clipboard.activeSource)
        ui.mainClock.advanceTimeBy(COPY_HOLD_MS + COPY_MS * 2)
        button(Ui.copied).assertExists()
        saveAs("Custom 1")
        assertEquals(THEME_JSON_SOURCE, session.clipboard.activeSource)
        assertEquals(base + override, settings.customThemes.single().colors)
        type(Ui.colorJson, json)
        settle()
        assertNull(session.clipboard.activeSource)
        button(Ui.copyJson).assertExists()
        button(Ui.updateTheme).assertIsEnabled()
        click(Ui.updateTheme)
        assertTrue(settings.customColors.isEmpty())
        assertEquals(base, settings.customThemes.single().colors)
        ui.mainClock.advanceTimeBy(COPY_HOLD_MS + COPY_MS * 2)
        button(Ui.updateTheme).assertIsNotEnabled()
        name(Ui.rename, "Paper")
        assertEquals("Paper", settings.customThemes.single().name)
        name(Ui.rename, "Custom 1")
        saveAs("Custom 2")
        click("Custom 2")
        click("Custom 1")
        assertEquals(settings.customThemes.first().id, settings.theme)
        click(Ui.delete)
        click(Ui.cancel)
        button("Custom 1").assertExists()
        click(Ui.delete)
        click(Ui.delete)
        assertEquals(THEME_CARBON, settings.theme)
        assertEquals("Custom 2", settings.customThemes.single().name)
        assertTrue(settings.customColors.isEmpty())
        click(Ui.save)
        finishWork()
        assertEquals(settings, VaultCrypto.loadVault(file, MASTER).settings)
    }

    @Test fun pickingAColorRequiresValidHexAndConfirmationAndLockCancelsTheDraft() {
        open(manualVault())
        click(Ui.vaultSettings)
        click(Token.Accent.field)
        type(Ui.hex, "#xyz")
        button(Ui.useColor).assertIsNotEnabled()
        type(Ui.hex, ACCENT)
        click(Ui.cancel)
        assertTrue(settings.customColors.isEmpty())
        click(Token.Accent.field)
        type(Ui.hex, ACCENT)
        click(Ui.useColor)
        assertEquals(ACCENT, settings.customColors[Token.Accent.field])
        editor.assertTextContains(colorJson(settings.editorColors()))
        ui.mainClock.autoAdvance = false
        type(Ui.colorJson, "{}")
        val draft = session.navigation.themeDraft
        ui.runOnUiThread { session.lock() }
        ui.mainClock.advanceTimeByFrame()
        assertNull(draft.text)
        assertNull(session.vault)
        editor.assertDoesNotExist()
        ui.mainClock.autoAdvance = true
    }

    companion object {
        private const val ACCENT = "#125abc"
        private const val FIRST_ITEM = 0
        private const val DUPLICATE = """{"accent":"#aaaaaa","accent":"#bbbbbb"}"""
    }
}
