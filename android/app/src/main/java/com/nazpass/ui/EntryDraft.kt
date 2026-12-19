package com.nazpass.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.*
import kotlinx.coroutines.Job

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

private class GeneratedPassword(val recipe: Recipe, val text: String, val stored: Boolean)

internal class EntryDraft(account: AccountNode?, val parent: String, profiles: List<Key2Profile>) {
    var original = account
        private set
    private var pending by mutableStateOf<Job?>(null)
    val generating get() = pending != null
    val keys = Key2Source(account, profiles, ::invalidatePreview)
    private val initial: Recipe = original?.toRecipe() ?: Recipe("", "", versionRange.first, PASSWORD, DEFAULTS.getValue(PASSWORD))
    private var current by mutableStateOf(initial)
    var recipe: Recipe
        get() = current
        set(value) {
            if (current != value) cancelGeneration()
            current = value
        }
    val manual get() = recipe.mode == MANUAL
    var versionText by mutableStateOf(initial.version.toString())
        private set
    var keepLegacy by mutableStateOf(initial.version.toString().toBigInteger() > versionRange.last.toBigInteger())
        private set
    val versionValid get() = keepLegacy || versionText.toIntOrNull()?.let { it in versionRange } == true
    val versionError get() = if (versionValid) null else Ui.numericRange(Ui.version, versionRange)
    var note by mutableStateOf(original?.note.orEmpty())
    private var currentUris by mutableStateOf(original?.uris.orEmpty())
    var uris: List<String>
        get() = currentUris
        set(value) {
            if (currentUris != value) cancelGeneration()
            currentUris = value
        }
    val validUris get() = uris.all { nameHasText(it) && Charsets.UTF_8.newEncoder().canEncode(it) }
    var fields by mutableStateOf(original?.customFields.orEmpty())
    private val manualText = SecretInput(original?.takeIf { it.mode == MANUAL }?.password.orEmpty())
    private val storedPassword get() = original?.takeUnless { it.mode == MANUAL }?.password.orEmpty()
    private var output by mutableStateOf(storedPassword.takeIf { it.isNotEmpty() }?.let {
        GeneratedPassword(initial.withActiveMinimums(), it, stored = true)
    })
    val password get() = if (manual) manualText.text else output?.takeIf {
        (!it.stored || !keys.changed) && it.recipe == recipe.withActiveMinimums()
    }?.text.orEmpty()
    val generationDerivation get() = original?.takeIf {
        it.mode != MANUAL && recipe.version.toString() == initial.version.toString()
    }?.derivation ?: FRAMED_DERIVATION
    private val modeSettings = mutableMapOf<String, Map<String, Any>>()
    private val numericInputs = mutableStateMapOf<String, String>()
    var advanced by mutableStateOf(false)
    var extra by mutableStateOf(note.isNotEmpty() || fields.isNotEmpty() || uris.isNotEmpty())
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
    val canCopy get() = password.isNotEmpty() && if (manual) {
        Charsets.UTF_8.newEncoder().canEncode(password)
    } else versionValid && numericError == null
    val canSave get() = versionValid && canCopy && validUris
    val needsGeneration get() = !manual && password.isEmpty()
    val changed get() = recipe != initial || versionText != initial.version.toString() ||
        uris != original?.uris.orEmpty() ||
        note != original?.note.orEmpty() || fields != original?.customFields.orEmpty() ||
        manualText.text != original?.takeIf { it.mode == MANUAL }?.password.orEmpty() ||
        (output?.let { it.text != storedPassword } == true) || keys.changed || numericError != null

    fun editManual(text: String) {
        if (manual) manualText.replace(text)
    }

    fun use(mode: String, config: Map<String, Any?> = modeSettings[mode] ?: DEFAULTS[mode].orEmpty()) {
        if (mode == MANUAL && !versionValid) versionText = recipe.version.toString()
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
        cancelGeneration()
        numericInputs[name] = input
        val value = input.toIntOrNull() ?: return
        if (name !in poolForMinimum || value in poolMinimumRange) changeSetting(name, value)
    }

    fun changeSetting(name: String, value: Any) {
        recipe = recipe.copy(config = recipe.config + (name to value))
        if (value == false && name in POOLS) numericInputs.remove(minimumKey(name))
    }

    fun changeLegacyVersion() {
        keepLegacy = false
        version(versionRange.last.toString())
    }

    fun version(value: String) {
        if (keepLegacy) return
        cancelGeneration()
        versionText = value
        value.toIntOrNull()?.takeIf { it in versionRange }?.let { recipe = recipe.copy(version = it) }
    }

    fun startGeneration(job: Job) {
        cancelGeneration()
        pending = job
    }

    fun finishGeneration(job: Job) {
        if (pending === job) pending = null
    }

    fun cancelGeneration() {
        pending?.cancel()
        pending = null
    }

    fun generated(value: String) {
        output = GeneratedPassword(recipe.withActiveMinimums(), value, stored = false)
    }

    private fun invalidatePreview() {
        cancelGeneration()
        if (output?.stored == false) output = null
    }

    fun clear() {
        cancelGeneration()
        output = null
        manualText.clear()
        keys.clear()
        original = null
        uris = emptyList()
        fields = emptyList()
        note = ""
    }

    fun entry() = with(recipe) {
        check(canSave)
        val base = original ?: AccountNode(newId(), label, login, version, mode, config, password)
        val extensions = base.config - DEFAULTS[base.mode].orEmpty().keys
        val derivation = if (manual) LEGACY_DERIVATION else generationDerivation
        base.copy(label = label, identifier = login, version = version, mode = mode, config = extensions + config,
            password = password, customFields = fields, note = note, uris = uris, derivation = derivation,
            explicitLegacyDerivation = !manual && derivation == LEGACY_DERIVATION && base.explicitLegacyDerivation,
            key2ProfileId = if (manual) keys.originalId else keys.profileId,
            customKey2 = if (manual) base.customKey2 else keys.customValue)
    }
}
