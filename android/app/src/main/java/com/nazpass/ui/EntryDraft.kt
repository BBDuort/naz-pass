package com.nazpass.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.*

internal val versionRange = LIMITS.getValue(VERSION_KEY)
private val poolMinimumRange = LIMITS.getValue(MIN_POOL_LIMIT)
private val poolForMinimum = POOLS.keys.associateBy(::minimumKey)

internal fun settingsFor(mode: String, config: Map<String, Any?>) =
    DEFAULTS[mode].orEmpty().mapValues { (key, default) ->
        val value = config[key] ?: default
        if (value is Number) value.toInt() else value
    }

internal data class Recipe(val label: String, val login: String, val version: Number, val mode: String, val config: Map<String, Any>)

private fun Recipe.withActiveMinimums(): Recipe {
    val inactive = poolForMinimum.filterValues { config[it] == false }.keys
    return if (inactive.isEmpty()) this else copy(config = config - inactive)
}

internal fun AccountNode.toRecipe(): Recipe = Recipe(label, identifier, version, mode, settingsFor(mode, config))

internal class EntryDraft(val original: AccountNode?, val parent: String) {
    private val initial: Recipe = original?.toRecipe() ?: Recipe("", "", versionRange.first, PASSWORD, DEFAULTS.getValue(PASSWORD))
    var recipe by mutableStateOf(initial)
    var versionText by mutableStateOf(initial.version.toString())
    val legacyVersion = initial.version.toString().toBigInteger() > versionRange.last.toBigInteger()
    var keepLegacy by mutableStateOf(legacyVersion)
    val versionValid get() = keepLegacy || versionText.toIntOrNull()?.let { it in versionRange } == true
    val versionError get() = if (versionValid) null else Ui.numericRange(Ui.version, versionRange)
    var note by mutableStateOf(original?.note.orEmpty())
    var fields by mutableStateOf(original?.customFields.orEmpty())
    var password by mutableStateOf(original?.password.orEmpty())
        private set
    private var generatedFor by mutableStateOf(initial.takeIf { original != null })
    private var fresh = false
    private var outputDerivation by mutableIntStateOf(original?.derivation ?: FRAMED_DERIVATION)
    val generationDerivation get() = if (original != null && recipe.version == initial.version) original.derivation else FRAMED_DERIVATION
    private val modeSettings = mutableMapOf<String, Map<String, Any>>()
    private val numericInputs = mutableStateMapOf<String, String>()
    var rules by mutableStateOf(false)
    var presetChoice by mutableStateOf<String?>(null)
    val numericError: String? get() = DEFAULTS[recipe.mode].orEmpty().keys.firstNotNullOfOrNull { name ->
        if (!settingEnabled(name)) return@firstNotNullOfOrNull null
        val input = numericInputs[name] ?: return@firstNotNullOfOrNull null
        val label = settingLabels.getValue(name)
        val number = input.toIntOrNull()
        when {
            number == null -> Ui.invalidNumericInput(label)
            name in poolForMinimum && number !in poolMinimumRange -> Ui.numericRange(label, poolMinimumRange)
            else -> null
        }
    }
    val canSave get() = versionValid && numericError == null && password.isNotEmpty() &&
        generatedFor?.withActiveMinimums() == recipe.withActiveMinimums()
    val changed get() = recipe != initial || versionText != initial.version.toString() ||
        note != original?.note.orEmpty() || fields != original?.customFields.orEmpty() ||
        password != original?.password.orEmpty() || outputDerivation != (original?.derivation ?: FRAMED_DERIVATION) ||
        numericError != null

    fun use(mode: String, config: Map<String, Any?> = modeSettings[mode] ?: DEFAULTS.getValue(mode)) {
        modeSettings[recipe.mode] = recipe.config
        recipe = recipe.copy(mode = mode, config = settingsFor(mode, config))
        presetChoice = null
        numericInputs.clear()
    }

    fun settingEnabled(name: String): Boolean = name in recipe.config &&
        (poolForMinimum[name]?.let { recipe.config[it] == true } ?: true)

    fun numberText(name: String) = numericInputs[name] ?: recipe.config.getValue(name).toString()

    fun editNumber(name: String, input: String) {
        if (!settingEnabled(name)) return
        numericInputs[name] = input
        val value = input.toIntOrNull() ?: return
        if (name !in poolForMinimum || value in poolMinimumRange) changeSetting(name, value)
    }

    fun changeSetting(name: String, value: Any) {
        recipe = recipe.copy(config = recipe.config + (name to value))
        if (value == false && name in POOLS) numericInputs.remove(minimumKey(name))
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
        val base = original ?: AccountNode(newId(), label, login, version, mode, config, password)
        val extensions = base.config - DEFAULTS[base.mode].orEmpty().keys
        base.copy(label = label, identifier = login, version = version, mode = mode, config = extensions + config,
            password = password, customFields = fields, note = note, derivation = outputDerivation,
            explicitLegacyDerivation = outputDerivation == LEGACY_DERIVATION && base.explicitLegacyDerivation)
    }
}
