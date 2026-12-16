package com.nazpass.ui

import androidx.compose.runtime.*
import com.nazpass.engine.VaultJson
import com.nazpass.engine.VaultSettings

internal const val COLOR_DEBOUNCE_MS = 180L
private const val JSON_INDENT = "  "

internal fun colorJson(colors: Map<String, String>) =
    colors.entries.joinToString(",\n", "{\n", "\n}") { (name, value) ->
        val key = VaultJson.encode(name).decodeToString()
        val rgb = VaultJson.encode(value).decodeToString()
        "$JSON_INDENT$key: $rgb"
    }

internal fun VaultSettings.baseColors() = copy(customColors = emptyMap()).resolvedColors()

internal fun VaultSettings.editorColors(): Map<String, String> =
    resolvedColors() + customColors.filterKeys { key -> Token.entries.none { it.field == key } }

internal fun VaultSettings.withColors(values: Map<String, String>): VaultSettings {
    val base = baseColors()
    return copy(customColors = values.filter { (name, value) -> !value.equals(base[name], ignoreCase = true) })
}

internal class ThemeDraft {
    var text by mutableStateOf<String?>(null)
        private set
    var input by mutableStateOf<ColorInput?>(null)
        private set

    fun edit(json: String) {
        text = json
        input = parseColors(json)
    }

    fun apply(session: VaultSession) {
        val colors = input?.colors ?: return
        if (session.edit { it.copy(settings = it.settings.withColors(colors)) }) clear()
    }

    fun clear() {
        text = null
        input = null
    }
}
