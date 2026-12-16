package com.nazpass.engine

const val THEME_MIDNIGHT_SLATE = "midnight_slate"
const val THEME_CARBON = "carbon"
const val THEME_COOL_SLATE_LIGHT = "cool_slate_light"
const val THEME_WARM_PAPER = "warm_paper"
val BUILTIN_THEMES = setOf(THEME_MIDNIGHT_SLATE, THEME_CARBON, THEME_COOL_SLATE_LIGHT, THEME_WARM_PAPER)
private const val MIN_IDLE_LOCK_MINUTES = 1
private const val MAX_IDLE_LOCK_MINUTES = 60
private const val MIN_CLIPBOARD_CLEAR_SECONDS = 5
private const val MAX_CLIPBOARD_CLEAR_SECONDS = 300
val IDLE_LOCK_MINUTES_RANGE = MIN_IDLE_LOCK_MINUTES..MAX_IDLE_LOCK_MINUTES
val CLIPBOARD_CLEAR_SECONDS_RANGE = MIN_CLIPBOARD_CLEAR_SECONDS..MAX_CLIPBOARD_CLEAR_SECONDS
private const val DEFAULT_AUTO_SAVE = true
private const val DEFAULT_IDLE_LOCK_MINUTES = 5
private const val DEFAULT_CLIPBOARD_CLEAR_SECONDS = 20
internal const val SETTINGS_FIELD = "settings"
internal const val CUSTOM_COLORS_FIELD = "custom_colors"
private const val THEME = "theme"
private const val AUTO_SAVE = "auto_save"
private const val IDLE_LOCK_MINUTES = "idle_lock_minutes"
private const val CLIPBOARD_CLEAR_SECONDS = "clipboard_clear_seconds"
private val SETTINGS_FIELDS = setOf(THEME, CUSTOM_COLORS_FIELD, AUTO_SAVE, IDLE_LOCK_MINUTES, CLIPBOARD_CLEAR_SECONDS)

data class VaultSettings(
    val theme: String = THEME_MIDNIGHT_SLATE,
    val customColors: Map<String, String> = emptyMap(),
    val autoSave: Boolean = DEFAULT_AUTO_SAVE,
    val idleLockMinutes: Int = DEFAULT_IDLE_LOCK_MINUTES,
    val clipboardClearSeconds: Int = DEFAULT_CLIPBOARD_CLEAR_SECONDS,
    val extras: Map<String, Any?> = emptyMap(),
)

internal fun readSettings(raw: Any?): VaultSettings {
    val values = raw as? Map<*, *> ?: throw VaultError("Invalid vault settings.")
    val colors = values.getOrDefault(CUSTOM_COLORS_FIELD, emptyMap<String, String>()) as? Map<*, *>
        ?: throw VaultError("Invalid custom colors.")
    fun duration(key: String, default: Int, range: IntRange): Int {
        val value = values.getOrDefault(key, default)
        checkInteger(value, range, key)
        return (value as Number).toInt()
    }
    return VaultSettings(
        theme = text(values.getOrDefault(THEME, THEME_MIDNIGHT_SLATE)),
        customColors = colors.entries.associate { text(it.key) to text(it.value) },
        autoSave = values.getOrDefault(AUTO_SAVE, DEFAULT_AUTO_SAVE) as? Boolean
            ?: throw VaultError("Invalid auto-save setting."),
        idleLockMinutes = duration(IDLE_LOCK_MINUTES, DEFAULT_IDLE_LOCK_MINUTES, IDLE_LOCK_MINUTES_RANGE),
        clipboardClearSeconds = duration(CLIPBOARD_CLEAR_SECONDS, DEFAULT_CLIPBOARD_CLEAR_SECONDS, CLIPBOARD_CLEAR_SECONDS_RANGE),
        extras = values.extrasExcept(SETTINGS_FIELDS),
    )
}

internal fun VaultSettings.toJsonObject() = mapOf(
    THEME to theme, CUSTOM_COLORS_FIELD to customColors, AUTO_SAVE to autoSave,
    IDLE_LOCK_MINUTES to idleLockMinutes, CLIPBOARD_CLEAR_SECONDS to clipboardClearSeconds,
).withExtras(extras)
