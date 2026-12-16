package com.nazpass.ui

import androidx.compose.ui.graphics.Color
import com.nazpass.engine.BUILTIN_THEMES
import com.nazpass.engine.CustomTheme
import com.nazpass.engine.THEME_CARBON
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.VaultSettings
import com.nazpass.engine.newId
import org.junit.Assert.*
import org.junit.Test

class PaletteResolverTest {
    @Test fun allPresetsMatchTheDesktopTokensInOrder() {
        assertEquals(THEME_CARBON, DEFAULT_THEME)
        assertEquals(Preset.Carbon, Preset.display(null))
        assertEquals(BUILTIN_THEMES.toList(), Preset.entries.map { it.id })
        assertEquals("background surface surface_alt border text text_muted accent accent_text danger success warning",
            Token.entries.joinToString(" ") { it.field })
        val expected = mapOf(
            "carbon" to "141516 202123 303235 505357 f1f2f3 bcbfc4 c4ccd4 181b1e ffaaa4 99dab7 f0cd91",
            "pure_black" to "09090b 131417 1e2025 383b42 f4f5f7 a8adb8 d4dce6 09090b ff9e99 8de0b5 f2cc84",
            "midnight_slate" to "101822 1a2634 243445 42566b e9f0f8 afc0d3 91b9e3 102031 ffa7a2 8dd9bb edc887",
            "clean_light" to "eff1f4 ffffff e4e7ec b8c0cc 181b20 525a66 2c3542 ffffff b42336 1e6b4b 8a5a14",
            "cool_slate_light" to "c6d1dc e5edf2 d2dfe8 839aac 1d303f 43586a 275879 f7fbff 92314a 28624b 74511c",
            "warm_paper" to "eee7d9 fffaf0 f3ebdc b4a68f 332e28 655b4e 795332 fffaf1 963f34 416340 805515",
        )
        for ((id, values) in expected) {
            val palette = Palette(VaultSettings(theme = id))
            assertEquals(values.split(" ").map { Color("ff$it".toLong(HEX_RADIX)) }, Token.entries.map { palette[it] })
            val scheme = palette.scheme()
            assertEquals(palette[Token.Accent], scheme.primary)
            assertEquals(palette[Token.AccentText], scheme.onPrimary)
            assertEquals(scheme.onPrimary, copyMarkColor(true, scheme, palette))
            assertEquals(palette[Token.Success], copyMarkColor(false, scheme, palette))
            assertEquals(palette[Token.SurfaceAlt], scheme.surfaceVariant)
            assertEquals(palette[Token.Danger], scheme.error)
            assertEquals(palette[Token.TextMuted], scheme.onSurfaceVariant)
            assertEquals(palette[Token.Border], scheme.outline)
        }
    }

    @Test fun customThemesResolveOnCarbonAndCustomColorsOverlayOnTop() {
        val themeId = newId()
        val studio = CustomTheme(
            id = themeId,
            name = "Studio",
            colors = mapOf(
                Token.Background.field to "#12161a",
                Token.Accent.field to "#44aa88",
                Token.Text.field to "not-hex",
                "future" to "#123456",
            ),
            extras = mapOf("tag" to "v1"),
        )
        val carbon = Palette(null)
        val base = Palette(VaultSettings(theme = themeId.uppercase(), customThemes = listOf(studio)))
        assertEquals(Color(CUSTOM_BACKGROUND), base[Token.Background])
        assertEquals(Color(CUSTOM_THEME_ACCENT), base[Token.Accent])
        assertEquals(carbon[Token.Text], base[Token.Text])
        assertEquals(carbon[Token.Surface], base[Token.Surface])

        val overlaid = Palette(VaultSettings(
            theme = themeId.uppercase(),
            customThemes = listOf(studio),
            customColors = mapOf(Token.Accent.field to "#00aAbB", Token.Border.field to "bad"),
        ))
        assertEquals(Color(CUSTOM_BACKGROUND), overlaid[Token.Background])
        assertEquals(Color(OVERRIDE), overlaid[Token.Accent])
        assertEquals(carbon[Token.Border], overlaid[Token.Border])

        val lightGate = Palette(null, THEME_CLEAN_LIGHT)
        assertEquals(Palette(VaultSettings(theme = THEME_CLEAN_LIGHT))[Token.Background], lightGate[Token.Background])
    }

    @Test fun unknownThemeUsesNeutralColorsWithoutRewritingExtensions() {
        val json = """{"accent":"#00aAbB","Text":"#abcdef","surface_alt":"#fff","danger":"#DEADBEEF","future":"ok"}"""
        val input = parseColors(json)
        val settings = VaultSettings(theme = "future", customColors = checkNotNull(input.colors))
        val neutral = Palette(null)
        val palette = Palette(settings)
        assertEquals(Ui.colorFeedback(IGNORED_COUNT), input.feedback)
        for (token in Token.entries) {
            assertEquals(if (token == Token.Accent) Color(OVERRIDE) else neutral[token], palette[token])
        }
        assertEquals("future", settings.theme)
        assertEquals("ok", settings.customColors["future"])
        for (invalid in listOf("#abcdef\n", " #abcdef", "abcdef", "#abcdeG", "#12345", "#abcdef0")) {
            val changed = settings.copy(customColors = mapOf("accent" to invalid))
            assertEquals(neutral[Token.Accent], Palette(changed)[Token.Accent])
        }
    }

    @Test fun editorRequiresExactlyOneStringMapWithUniqueFields() {
        for (invalid in listOf("", "null", "[]", "{}{}", "{", """{"accent":1}""", """{"a":"x","a":"y"}""")) {
            val input = parseColors(invalid)
            assertNull(input.colors)
            assertTrue(input.feedback.isNotEmpty())
        }
        assertEquals(Ui.invalidColorJson, parseColors("{").feedback)
        assertEquals(Ui.duplicateColor, parseColors("""{"a":"x","a":"y"}""").feedback)
        assertEquals(Ui.invalidColors, parseColors("[]").feedback)
        assertEquals(emptyMap<String, String>(), parseColors("{}").colors)
    }

    private companion object {
        const val HEX_RADIX = 16
        const val OVERRIDE = 0xFF00AABB
        const val CUSTOM_BACKGROUND = 0xFF12161A
        const val CUSTOM_THEME_ACCENT = 0xFF44AA88
        const val IGNORED_COUNT = 4
    }
}
