package com.nazpass.ui

import androidx.compose.runtime.*
import com.nazpass.engine.NoteNode

internal const val NOTE_HISTORY_STEPS = 100
internal const val NOTE_HISTORY_CHARACTERS = 2_000_000

internal class NoteDraft(note: NoteNode) {
    val id = note.id
    private var committed by mutableStateOf(note.content)
    private val undo = ArrayDeque<String>()
    private val redo = ArrayDeque<String>()
    private var characters = 0
    var text by mutableStateOf(note.content)
        private set
    val changed by derivedStateOf(structuralEqualityPolicy()) { text != committed }
    var canUndo by mutableStateOf(false)
        private set
    var canRedo by mutableStateOf(false)
        private set

    fun edit(value: String) {
        if (value == text) return
        while (redo.isNotEmpty()) characters -= redo.removeLast().length
        record(undo, redo, value)
    }

    fun step(forward: Boolean): Boolean {
        val source = if (forward) redo else undo
        val value = source.removeLastOrNull() ?: return false
        characters -= value.length
        record(if (forward) undo else redo, source, value)
        return true
    }

    private fun record(stack: ArrayDeque<String>, opposite: ArrayDeque<String>, value: String) {
        stack.addLast(text)
        characters += text.length
        while (undo.size + redo.size > NOTE_HISTORY_STEPS || characters > NOTE_HISTORY_CHARACTERS) {
            val evicted = if (opposite.isNotEmpty()) opposite.removeFirst() else stack.removeFirst()
            characters -= evicted.length
        }
        text = value
        canUndo = undo.isNotEmpty()
        canRedo = redo.isNotEmpty()
    }

    fun markCommitted() {
        committed = text
    }

    fun clear() {
        undo.clear()
        redo.clear()
        characters = 0
        canUndo = false
        canRedo = false
        text = ""
        committed = ""
    }
}
