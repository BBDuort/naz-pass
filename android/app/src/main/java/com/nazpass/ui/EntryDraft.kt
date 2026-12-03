package com.nazpass.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.*

internal val versionRange = LIMITS.getValue(VERSION_KEY)

internal fun settingsFor(mode: String, config: Map<String, Any>) =
    (DEFAULTS.getValue(mode) + config).mapValues { (_, value) -> if (value is Number) value.toInt() else value }

internal data class Recipe(val label: String, val login: String, val version: Number, val mode: String, val config: Map<String, Any>)

internal fun AccountNode.toRecipe(): Recipe = Recipe(label, identifier, version, mode, settingsFor(mode, config))

internal fun PresetItem.matches(recipe: Recipe) = mode == recipe.mode && settingsFor(mode, config) == recipe.config

internal class EntryDraft(val original: AccountNode?, val parent: String) {
    private val initial: Recipe = original?.toRecipe() ?: Recipe("", "", versionRange.first, PASSWORD, DEFAULTS.getValue(PASSWORD))
    var recipe by mutableStateOf(initial)
    var versionText by mutableStateOf(initial.version.toString())
    val legacyVersion = initial.version.toString().toBigInteger() > versionRange.last.toBigInteger()
    var keepLegacy by mutableStateOf(legacyVersion)
    val versionValid get() = keepLegacy || versionText.toIntOrNull()?.let { it in versionRange } == true
    var note by mutableStateOf(original?.note.orEmpty())
    var fields by mutableStateOf(original?.customFields.orEmpty())
    var password by mutableStateOf(original?.password.orEmpty())
        private set
    private var generatedFor by mutableStateOf(initial.takeIf { original != null })
    private var fresh = false
    private var outputDerivation by mutableIntStateOf(original?.derivation ?: FRAMED_DERIVATION)
    val generationDerivation get() = if (original != null && recipe.version == initial.version) original.derivation else FRAMED_DERIVATION
    private val modeSettings = mutableMapOf<String, Map<String, Any>>()
    var rules by mutableStateOf(false)
    var presetChoice by mutableStateOf<String?>(null)
    var settingsRevision by mutableIntStateOf(0)
        private set
    val canSave get() = versionValid && password.isNotEmpty() && generatedFor == recipe
    val changed get() = recipe != initial || versionText != initial.version.toString() ||
        note != original?.note.orEmpty() || fields != original?.customFields.orEmpty() || password != original?.password.orEmpty() || outputDerivation != (original?.derivation ?: FRAMED_DERIVATION)

    fun use(mode: String, config: Map<String, Any> = modeSettings[mode] ?: DEFAULTS.getValue(mode)) {
        modeSettings[recipe.mode] = recipe.config
        recipe = recipe.copy(mode = mode, config = settingsFor(mode, config))
        presetChoice = null
        settingsRevision++
    }

    fun version(value: String) {
        versionText = value
        value.toIntOrNull()?.takeIf { it in versionRange }?.let { recipe = recipe.copy(version = it) }
    }

    fun generated(value: String, derivation: Int) {
        outputDerivation = derivation
        password = value
        generatedFor = recipe
        fresh = true
    }

    fun keyChanged() {
        if (fresh) {
            generatedFor = null
            password = ""
            fresh = false
        }
    }

    fun entry() = with(recipe) {
        check(canSave)
        AccountNode(original?.id ?: newId(), label, login, version, mode, config, password, fields, note, outputDerivation)
    }
}
