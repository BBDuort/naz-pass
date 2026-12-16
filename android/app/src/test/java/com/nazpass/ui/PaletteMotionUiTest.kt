package com.nazpass.ui

import androidx.compose.runtime.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.*
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.THEME_WARM_PAPER
import com.nazpass.engine.VaultSettings
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class PaletteMotionUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun destinationChangeInterruptsTheEntranceAndDefersRevealUntilItCompletes() {
        var target by mutableStateOf(Destination(WorkspaceTab.Accounts, Page.Explorer, null))
        var ready = false
        ui.setContent {
            DestinationEntrance(target) {
                val complete = LocalEntranceComplete.current
                SideEffect { ready = complete }
            }
        }
        ui.waitForIdle()
        assertTrue(ready)
        ui.mainClock.autoAdvance = false
        ui.runOnUiThread { target = target.copy(page = Page.Detail) }
        ui.waitForIdle()
        ui.mainClock.advanceTimeBy(PAGE_MS / 2L)
        ui.waitForIdle()
        assertFalse(ready)
        ui.runOnUiThread { target = target.copy(page = Page.Editor) }
        ui.waitForIdle()
        ui.mainClock.advanceTimeBy(PAGE_MS / 2L)
        ui.waitForIdle()
        assertFalse(ready)
        ui.mainClock.advanceTimeBy(PAGE_MS.toLong())
        ui.waitForIdle()
        assertTrue(ready)
    }

    @Test fun changingOrDisablingACopyTargetCancelsItsFeedback() {
        var value by mutableStateOf("first")
        var enabled by mutableStateOf(true)
        ui.setContent { VaultTheme { CopyButton(value, enabled) { true } } }
        ui.waitForIdle()
        ui.mainClock.autoAdvance = false
        fun copy() {
            ui.onNodeWithText(Ui.copy).performClick()
            ui.mainClock.advanceTimeBy(COPY_MS.toLong())
            ui.onNodeWithText(Ui.copied).assertExists()
        }
        copy()
        ui.runOnUiThread { value = "second" }
        ui.waitForIdle()
        ui.mainClock.advanceTimeByFrame()
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
        copy()
        ui.runOnUiThread { enabled = false }
        ui.waitForIdle()
        ui.mainClock.advanceTimeByFrame()
        ui.onNodeWithText(Ui.copy).assertIsNotEnabled()
        ui.onNodeWithText(Ui.copied).assertDoesNotExist()
    }

    @Test fun presetsAndCustomColorsInterpolateButGateRestoresEveryTokenInOneFrame() {
        val midnight = Palette(null)
        val warm = VaultSettings(theme = THEME_WARM_PAPER)
        val custom = warm.copy(customColors = mapOf(Token.Accent.field to "#2299ff"))
        var settings by mutableStateOf<VaultSettings?>(VaultSettings())
        var current = midnight
        ui.setContent {
            VaultTheme(settings) {
                val palette = LocalPalette.current
                SideEffect { current = palette }
            }
        }
        ui.waitForIdle()
        ui.mainClock.autoAdvance = false
        fun startTransition(next: VaultSettings) {
            val previous = current[Token.Accent]
            ui.runOnUiThread { settings = next }
            ui.waitForIdle()
            ui.mainClock.advanceTimeBy(THEME_MS / 2L)
            ui.waitForIdle()
            assertNotEquals(previous, current[Token.Accent])
            assertNotEquals(Palette(next)[Token.Accent], current[Token.Accent])
        }
        startTransition(warm)
        ui.mainClock.advanceTimeBy(THEME_MS.toLong())
        ui.waitForIdle()
        assertEquals(Palette(warm)[Token.Accent], current[Token.Accent])
        startTransition(custom)
        ui.runOnUiThread { settings = null }
        ui.waitForIdle()
        ui.mainClock.advanceTimeByFrame()
        for (token in Token.entries) assertEquals(midnight[token], current[token])
    }

    @Test fun gateInterpolatesAllTokensAndCanReverseBeforeCompletion() {
        var gate by mutableStateOf(DEFAULT_THEME)
        val dark = Palette(null)
        val light = Palette(null, THEME_CLEAN_LIGHT)
        var current = dark
        ui.setContent {
            VaultTheme(gateTheme = gate) {
                val palette = LocalPalette.current
                SideEffect { current = palette }
            }
        }
        ui.waitForIdle()
        ui.mainClock.autoAdvance = false
        ui.runOnUiThread { gate = THEME_CLEAN_LIGHT }
        ui.waitForIdle()
        ui.mainClock.advanceTimeBy(THEME_MS / 2L)
        ui.waitForIdle()
        for (token in Token.entries) {
            assertNotEquals(dark[token], current[token])
            assertNotEquals(light[token], current[token])
        }
        ui.runOnUiThread { gate = DEFAULT_THEME }
        ui.mainClock.advanceTimeByFrame()
        assertNotEquals(dark[Token.Background], current[Token.Background])
        ui.mainClock.advanceTimeBy(THEME_MS * 2L)
        ui.waitForIdle()
        for (token in Token.entries) assertEquals(dark[token], current[token])
    }

    @Test fun gateSnapsToSavedLightGateThemeInOneFrameOnLock() {
        val lightGate = Palette(null, THEME_CLEAN_LIGHT)
        val warm = VaultSettings(theme = THEME_WARM_PAPER)
        var settings by mutableStateOf<VaultSettings?>(warm)
        var current = Palette(warm)
        ui.setContent {
            VaultTheme(settings, THEME_CLEAN_LIGHT) {
                val palette = LocalPalette.current
                SideEffect { current = palette }
            }
        }
        ui.waitForIdle()
        ui.mainClock.autoAdvance = false
        ui.runOnUiThread { settings = null }
        ui.waitForIdle()
        ui.mainClock.advanceTimeByFrame()
        for (token in Token.entries) assertEquals(lightGate[token], current[token])
    }
}
