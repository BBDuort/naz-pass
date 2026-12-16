package com.nazpass.ui

import androidx.compose.ui.graphics.Color
import com.nazpass.engine.CUSTOM_COLORS_FIELD
import com.nazpass.engine.DUPLICATE_JSON_FIELD
import com.nazpass.engine.INVALID_VAULT_FILE
import com.nazpass.engine.THEME_CARBON
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.THEME_COOL_SLATE_LIGHT
import com.nazpass.engine.THEME_MIDNIGHT_SLATE
import com.nazpass.engine.THEME_PURE_BLACK
import com.nazpass.engine.THEME_WARM_PAPER
import com.nazpass.engine.VaultError
import com.nazpass.engine.VaultJson
import com.nazpass.engine.VaultSettings
import com.nazpass.engine.readSettings

internal const val DEFAULT_THEME = THEME_CARBON

internal enum class Token(val field: String) {
    Background("background"), Surface("surface"), SurfaceAlt("surface_alt"), Border("border"),
    Text("text"), TextMuted("text_muted"), Accent("accent"), AccentText("accent_text"),
    Danger("danger"), Success("success"), Warning("warning"),
}

internal enum class Preset(val id: String, val title: String, vararg rgb: String) {
    Carbon(THEME_CARBON, "Carbon",
        "#141516", "#202123", "#303235", "#505357", "#f1f2f3", "#bcbfc4",
        "#c4ccd4", "#181b1e", "#ffaaa4", "#99dab7", "#f0cd91"),
    PureBlack(THEME_PURE_BLACK, "Pure Black",
        "#09090b", "#131417", "#1e2025", "#383b42", "#f4f5f7", "#a8adb8",
        "#d4dce6", "#09090b", "#ff9e99", "#8de0b5", "#f2cc84"),
    MidnightSlate(THEME_MIDNIGHT_SLATE, "Midnight Slate",
        "#101822", "#1a2634", "#243445", "#42566b", "#e9f0f8", "#afc0d3",
        "#91b9e3", "#102031", "#ffa7a2", "#8dd9bb", "#edc887"),
    CleanLight(THEME_CLEAN_LIGHT, "Clean Light",
        "#eff1f4", "#ffffff", "#e4e7ec", "#b8c0cc", "#181b20", "#525a66",
        "#2c3542", "#ffffff", "#b42336", "#1e6b4b", "#8a5a14"),
    CoolSlateLight(THEME_COOL_SLATE_LIGHT, "Cool Slate Light",
        "#c6d1dc", "#e5edf2", "#d2dfe8", "#839aac", "#1d303f", "#43586a",
        "#275879", "#f7fbff", "#92314a", "#28624b", "#74511c"),
    WarmPaper(THEME_WARM_PAPER, "Warm Paper",
        "#eee7d9", "#fffaf0", "#f3ebdc", "#b4a68f", "#332e28", "#655b4e",
        "#795332", "#fffaf1", "#963f34", "#416340", "#805515");

    val colors = Token.entries.associateWith { rgb[it.ordinal] }

    companion object {
        fun display(id: String?) = entries.find { it.id == id } ?: Carbon
    }
}

private const val HEX_RADIX = 16
private const val OPAQUE = 0xFF000000
internal val hexColor = Regex("#[0-9a-fA-F]{6}")
private val fields = Token.entries.map { it.field }.toSet()

internal fun parseHex(rgb: String) = Color(OPAQUE or rgb.removePrefix("#").toLong(HEX_RADIX))

internal fun VaultSettings.activeTheme() = customThemes.find { it.id.equals(theme, ignoreCase = true) }

internal fun VaultSettings.resolvedColors(): Map<String, String> {
    val preset = Preset.entries.find { it.id == theme }
    val customTheme = activeTheme()
    val base = (preset ?: Preset.Carbon).colors
    return base.entries.associate { (token, default) ->
        val fromTheme = customTheme?.colors?.get(token.field)?.takeIf(hexColor::matches) ?: default
        val rgb = customColors[token.field]?.takeIf(hexColor::matches) ?: fromTheme
        token.field to rgb
    }
}

private fun resolvePalette(settings: VaultSettings?, fallbackTheme: String): Map<Token, Color> {
    val values = (settings ?: VaultSettings(theme = fallbackTheme)).resolvedColors()
    return Token.entries.associateWith { parseHex(values.getValue(it.field)) }
}

internal class Palette(private val colors: Map<Token, Color>) {
    constructor(settings: VaultSettings?, fallbackTheme: String = DEFAULT_THEME) : this(resolvePalette(settings, fallbackTheme))
    operator fun get(token: Token) = colors.getValue(token)
}

internal data class ColorInput(val colors: Map<String, String>?, val feedback: String)

internal fun parseColors(json: String): ColorInput = try {
    val colors = readSettings(mapOf(CUSTOM_COLORS_FIELD to VaultJson.parse(json))).customColors
    val ignored = colors.count { (name, value) -> name !in fields || !hexColor.matches(value) }
    ColorInput(colors, Ui.colorFeedback(ignored))
} catch (failure: VaultError) {
    ColorInput(null, when (failure.message) {
        DUPLICATE_JSON_FIELD -> Ui.duplicateColor
        INVALID_VAULT_FILE -> Ui.invalidColorJson
        else -> Ui.invalidColors
    })
}
