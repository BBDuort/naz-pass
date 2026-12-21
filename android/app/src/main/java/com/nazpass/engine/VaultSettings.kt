package com.nazpass.engine

import java.util.Locale

const val THEME_CARBON = "carbon"
const val THEME_PURE_BLACK = "pure_black"
const val THEME_MIDNIGHT_SLATE = "midnight_slate"
const val THEME_CLEAN_LIGHT = "clean_light"
const val THEME_COOL_SLATE_LIGHT = "cool_slate_light"
const val THEME_WARM_PAPER = "warm_paper"
val BUILTIN_THEMES = setOf(
    THEME_CARBON, THEME_PURE_BLACK, THEME_MIDNIGHT_SLATE,
    THEME_CLEAN_LIGHT, THEME_COOL_SLATE_LIGHT, THEME_WARM_PAPER,
)
private const val MIN_IDLE_LOCK_MINUTES = 1
private const val MAX_IDLE_LOCK_MINUTES = 60
private const val MIN_CLIPBOARD_CLEAR_SECONDS = 5
private const val MAX_CLIPBOARD_CLEAR_SECONDS = 300
val IDLE_LOCK_MINUTES_RANGE = MIN_IDLE_LOCK_MINUTES..MAX_IDLE_LOCK_MINUTES
val CLIPBOARD_CLEAR_SECONDS_RANGE = MIN_CLIPBOARD_CLEAR_SECONDS..MAX_CLIPBOARD_CLEAR_SECONDS
private const val DEFAULT_AUTO_SAVE = true
private const val DEFAULT_IDLE_LOCK_MINUTES = 5
private const val DEFAULT_CLIPBOARD_CLEAR_SECONDS = 20
const val DEFAULT_PROTECT_SCREENSHOTS = true
const val DEFAULT_REVEAL_ANIMATION = true
const val DEFAULT_CONFIRM_PASSWORD_COPY = true
private const val CUSTOM_THEME_NAME_PREFIX = "Custom "
private const val FIRST_CUSTOM_THEME_INDEX = 1
internal const val SETTINGS_FIELD = "settings"
internal const val CUSTOM_COLORS_FIELD = "custom_colors"
internal const val PROTECT_SCREENSHOTS_FIELD = "protect_screenshots"
internal const val REVEAL_ANIMATION_FIELD = "reveal_animation"
internal const val CONFIRM_PASSWORD_COPY_FIELD = "confirm_password_copy"
internal const val CUSTOM_THEMES_FIELD = "custom_themes"
internal const val COLORS_FIELD = "colors"
private const val THEME = "theme"
private const val AUTO_SAVE = "auto_save"
private const val IDLE_LOCK_MINUTES = "idle_lock_minutes"
private const val CLIPBOARD_CLEAR_SECONDS = "clipboard_clear_seconds"
private val CUSTOM_THEME_FIELDS = setOf(ID_FIELD, NAME_FIELD, COLORS_FIELD)
private val SETTINGS_FIELDS = setOf(
    THEME, CUSTOM_COLORS_FIELD, AUTO_SAVE, IDLE_LOCK_MINUTES, CLIPBOARD_CLEAR_SECONDS,
    PROTECT_SCREENSHOTS_FIELD, REVEAL_ANIMATION_FIELD, CONFIRM_PASSWORD_COPY_FIELD,
    CUSTOM_THEMES_FIELD,
)

data class CustomTheme(
    val id: String,
    val name: String,
    val colors: Map<String, String>,
    val extras: Map<String, Any?> = emptyMap(),
)

data class VaultSettings(
    val theme: String = THEME_CARBON,
    val customColors: Map<String, String> = emptyMap(),
    val autoSave: Boolean = DEFAULT_AUTO_SAVE,
    val idleLockMinutes: Int = DEFAULT_IDLE_LOCK_MINUTES,
    val clipboardClearSeconds: Int = DEFAULT_CLIPBOARD_CLEAR_SECONDS,
    val protectScreenshots: Boolean = DEFAULT_PROTECT_SCREENSHOTS,
    val revealAnimation: Boolean = DEFAULT_REVEAL_ANIMATION,
    val confirmPasswordCopy: Boolean = DEFAULT_CONFIRM_PASSWORD_COPY,
    val customThemes: List<CustomTheme> = emptyList(),
    val extras: Map<String, Any?> = emptyMap(),
)

fun nextCustomThemeName(customThemes: List<CustomTheme>): String {
    val taken = customThemes.map { it.name.trim().lowercase(Locale.ROOT) }.toSet()
    var index = FIRST_CUSTOM_THEME_INDEX
    while ("$CUSTOM_THEME_NAME_PREFIX$index".lowercase(Locale.ROOT) in taken) {
        index++
    }
    return "$CUSTOM_THEME_NAME_PREFIX$index"
}

private fun readColorMap(raw: Any?, message: String): Map<String, String> {
    val colors = raw as? Map<*, *> ?: throw VaultError(message)
    return colors.entries.associate { text(it.key) to text(it.value) }
}

private fun readCustomThemes(raw: Any?): List<CustomTheme> {
    val themes = raw as? List<*> ?: throw VaultError("Invalid custom theme list.")
    val seen = mutableSetOf<String>()
    return themes.map { entry ->
        if (entry !is Map<*, *> || !entry.keys.containsAll(CUSTOM_THEME_FIELDS)) {
            throw VaultError("Invalid custom theme.")
        }
        val id = text(entry[ID_FIELD])
        validateId(id, seen)
        val name = text(entry[NAME_FIELD])
        if (!nameHasText(name)) throw VaultError("Custom theme names must contain text.")
        val colors = readColorMap(entry[COLORS_FIELD], "Invalid custom theme colors.")
        CustomTheme(id, name, colors, entry.extrasExcept(CUSTOM_THEME_FIELDS))
    }
}

internal fun readSettings(raw: Any?): VaultSettings {
    val values = raw as? Map<*, *> ?: throw VaultError("Invalid vault settings.")
    fun duration(key: String, default: Int, range: IntRange): Int {
        val value = values.getOrDefault(key, default)
        checkInteger(value, range, key)
        return (value as Number).toInt()
    }
    return VaultSettings(
        theme = text(values.getOrDefault(THEME, THEME_CARBON)),
        customColors = readColorMap(values.getOrDefault(CUSTOM_COLORS_FIELD, emptyMap<String, String>()), "Invalid custom colors."),
        autoSave = values.getOrDefault(AUTO_SAVE, DEFAULT_AUTO_SAVE) as? Boolean
            ?: throw VaultError("Invalid auto-save setting."),
        idleLockMinutes = duration(IDLE_LOCK_MINUTES, DEFAULT_IDLE_LOCK_MINUTES, IDLE_LOCK_MINUTES_RANGE),
        clipboardClearSeconds = duration(CLIPBOARD_CLEAR_SECONDS, DEFAULT_CLIPBOARD_CLEAR_SECONDS, CLIPBOARD_CLEAR_SECONDS_RANGE),
        protectScreenshots = values.getOrDefault(PROTECT_SCREENSHOTS_FIELD, DEFAULT_PROTECT_SCREENSHOTS) as? Boolean
            ?: throw VaultError("Invalid screenshot protection setting."),
        revealAnimation = values.getOrDefault(REVEAL_ANIMATION_FIELD, DEFAULT_REVEAL_ANIMATION) as? Boolean
            ?: throw VaultError("Invalid reveal animation setting."),
        confirmPasswordCopy = values.getOrDefault(CONFIRM_PASSWORD_COPY_FIELD, DEFAULT_CONFIRM_PASSWORD_COPY) as? Boolean
            ?: throw VaultError("Invalid confirm password copy setting."),
        customThemes = readCustomThemes(values.getOrDefault(CUSTOM_THEMES_FIELD, emptyList<Any>())),
        extras = values.extrasExcept(SETTINGS_FIELDS),
    )
}

internal fun CustomTheme.toJsonObject() = mapOf(
    ID_FIELD to id, NAME_FIELD to name, COLORS_FIELD to colors,
).withExtras(extras)

internal fun VaultSettings.toJsonObject() = buildMap<String, Any?> {
    put(THEME, theme)
    put(CUSTOM_COLORS_FIELD, customColors)
    put(AUTO_SAVE, autoSave)
    put(IDLE_LOCK_MINUTES, idleLockMinutes)
    put(CLIPBOARD_CLEAR_SECONDS, clipboardClearSeconds)
    put(PROTECT_SCREENSHOTS_FIELD, protectScreenshots)
    if (revealAnimation != DEFAULT_REVEAL_ANIMATION) {
        put(REVEAL_ANIMATION_FIELD, revealAnimation)
    }
    if (confirmPasswordCopy != DEFAULT_CONFIRM_PASSWORD_COPY) {
        put(CONFIRM_PASSWORD_COPY_FIELD, confirmPasswordCopy)
    }
    put(CUSTOM_THEMES_FIELD, customThemes.map { it.toJsonObject() })
}.withExtras(extras)
