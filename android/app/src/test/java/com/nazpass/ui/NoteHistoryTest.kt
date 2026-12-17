package com.nazpass.ui

import com.nazpass.engine.NoteNode
import com.nazpass.engine.newId
import org.junit.Assert.*
import org.junit.Test

class NoteHistoryTest {
    private val draft = NoteDraft(NoteNode(newId(), "Test", MIXED))

    @Test fun editsRoundTripExactSeparatorsAndBranchAfterUndo() {
        draft.edit(MIXED)
        assertFalse(draft.canUndo)
        draft.edit(REVERSED)
        draft.markCommitted()
        assertFalse(draft.changed)
        draft.edit("")
        assertTrue(draft.step(false))
        assertEquals(REVERSED, draft.text)
        assertFalse(draft.changed)
        assertTrue(draft.step(false))
        assertEquals(MIXED, draft.text)
        assertFalse(draft.step(false))
        assertTrue(draft.step(true))
        assertEquals(REVERSED, draft.text)
        draft.edit("replacement")
        assertFalse(draft.step(true))
        assertTrue(draft.step(false))
        assertEquals(REVERSED, draft.text)
        draft.clear()
        assertFalse(draft.step(false))
        assertFalse(draft.step(true))
        assertEquals("", draft.text)
    }

    @Test fun historyIsBoundedByBothStepCountAndTextSize() {
        repeat(NOTE_HISTORY_STEPS + 1) { draft.edit(it.toString()) }
        repeat(NOTE_HISTORY_STEPS) { assertTrue(draft.step(false)) }
        assertFalse(draft.step(false))
        assertEquals("0", draft.text)
        draft.edit("x".repeat(NOTE_HISTORY_CHARACTERS))
        draft.edit(MIXED)
        assertTrue(draft.step(false))
        assertFalse(draft.canUndo)
        assertTrue(draft.step(true))
        assertEquals(MIXED, draft.text)
    }

    @Test fun undoNearCharacterCapEvictsOldestUndoBeforeJustPushedRedo() {
        val chunkA = "a".repeat(LARGE_CHUNK)
        val chunkB = "b".repeat(LARGE_CHUNK)
        val chunkC = "c".repeat(LARGE_CHUNK)
        draft.edit(chunkA)
        draft.edit(chunkB)
        draft.edit(TINY)
        draft.edit(chunkC)
        assertTrue(draft.step(false))
        assertEquals(TINY, draft.text)
        assertTrue(draft.canRedo)
        assertTrue(draft.step(true))
        assertEquals(chunkC, draft.text)
    }

    companion object {
        private const val MIXED = "a\r\nb\rc\nd\u2029e"
        private const val REVERSED = "e\u2029d\nc\rb\r\na"
        private const val LARGE_CHUNK = 700_000
        private const val TINY = "t"
    }
}
