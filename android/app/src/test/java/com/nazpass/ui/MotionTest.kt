package com.nazpass.ui

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.abs

class MotionTest {
    @Test fun entropyUsesDesktopThresholdsWithClampedDisplayRange() {
        for ((bits, token) in listOf(
            0.0 to Token.Danger, 31.99 to Token.Danger, 32.0 to Token.Warning,
            63.99 to Token.Warning, 64.0 to Token.Accent, 95.99 to Token.Accent, 96.0 to Token.Success,
        )) assertEquals(token, entropyInk(bits))
        assertEquals(0f, entropyRatio(-1.0))
        assertEquals(HALF, entropyRatio(64.0))
        assertEquals(1f, entropyRatio(128.0))
        assertEquals(1f, entropyRatio(256.0))
    }

    @Test fun tabDirectionOverridesStackDepthAndBackReversesEntry() {
        val tree = Destination(WorkspaceTab.Accounts, Page.Explorer, null)
        val detail = tree.copy(page = Page.Detail)
        val editor = tree.copy(page = Page.Editor)
        val notes = tree.copy(tab = WorkspaceTab.Notepad)
        val settings = tree.copy(tab = WorkspaceTab.Settings)
        for ((from, to) in listOf(tree to detail, detail to editor, editor to notes, editor to settings, notes to settings)) {
            assertEquals(1, to.directionFrom(from))
            assertEquals(-1, from.directionFrom(to))
        }
    }

    @Test fun shakeDampsAcrossThreeCyclesAndSettlesExactly() {
        assertEquals(0f, shakeWave(0f), EPSILON)
        assertEquals(0f, shakeWave(1f), EPSILON)
        var previous = 1f
        for (cycle in 0 until CYCLES) {
            val right = shakeWave((cycle + FIRST_PEAK) / CYCLES)
            val left = shakeWave((cycle + SECOND_PEAK) / CYCLES)
            assertTrue(right > 0f && left < 0f && right < previous && abs(left) < right)
            previous = abs(left)
        }
    }

    private companion object {
        const val CYCLES = 3
        const val FIRST_PEAK = 0.25f
        const val SECOND_PEAK = 0.75f
        const val EPSILON = 0.0001f
    }
}
