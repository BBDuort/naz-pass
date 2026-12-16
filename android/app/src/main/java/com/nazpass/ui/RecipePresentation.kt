package com.nazpass.ui

import com.nazpass.engine.APPEND_NUMBER_KEY
import com.nazpass.engine.DIGITS_KEY
import com.nazpass.engine.EntropyEstimate
import com.nazpass.engine.LENGTH_KEY
import com.nazpass.engine.MANUAL
import com.nazpass.engine.PATTERN
import com.nazpass.engine.PATTERN_KEY
import com.nazpass.engine.PHRASE
import com.nazpass.engine.PIN
import com.nazpass.engine.POOLS
import com.nazpass.engine.PresetItem
import com.nazpass.engine.TOKENS
import com.nazpass.engine.VaultError
import com.nazpass.engine.WORD_COUNT_KEY
import com.nazpass.engine.codePoints
import com.nazpass.engine.estimateEntropy

internal data class RecipePresentation(
    val preset: PresetItem?,
    val length: String,
    val pools: String,
    val estimate: EntropyEstimate?,
    val summary: String,
) {
    val detailEntropy get() = estimate?.let { Ui.estimatedBits(it.bits) } ?: Ui.noEntropy
    val editorEntropy get() = estimate?.let { Ui.entropy(it.bits, it.summary) } ?: summary
}

internal fun describeRecipe(
    mode: String,
    config: Map<String, Any>,
    presets: List<PresetItem>,
    preferredPreset: String? = null,
): RecipePresentation {
    val settings = settingsFor(mode, config)
    val matches = presets.filter { it.mode == mode && settingsFor(mode, it.config) == settings }
    val preset = matches.firstOrNull { it.name == preferredPreset } ?: matches.firstOrNull()
    val estimate = try {
        estimateEntropy(mode, settings)
    } catch (error: VaultError) {
        return RecipePresentation(preset, Ui.unavailable, Ui.unavailable, null, error.message.orEmpty())
    }
    if (mode == MANUAL) return RecipePresentation(preset, Ui.unavailable, Ui.unavailable, null, estimate.summary)
    val (length, pools) = when (mode) {
        PATTERN -> {
            val pattern = codePoints(settings.getValue(PATTERN_KEY) as String)
            Ui.characters(pattern.size) to pattern.asSequence().mapNotNull(TOKENS::get).distinct().toList()
        }
        PHRASE -> Ui.words(settings.getValue(WORD_COUNT_KEY)) to
            listOfNotNull(Ui.wordPool, DIGITS_KEY.takeIf { settings[APPEND_NUMBER_KEY] == true })
        PIN -> Ui.characters(settings.getValue(LENGTH_KEY)) to listOf(DIGITS_KEY)
        else -> Ui.characters(settings.getValue(LENGTH_KEY)) to POOLS.keys.filter { settings[it] == true }
    }
    return RecipePresentation(preset, length, Ui.poolSummary(pools), estimate, estimate.summary)
}
