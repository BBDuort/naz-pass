package com.nazpass.engine

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class VaultV4Test {
    private val raw = vectors["v4_vault"].jsonObject()
    private val vault = readVault(raw)
    private val folder = vault.accounts.children.single() as FolderNode
    private val manual = folder.children.first() as AccountNode
    private val pin = folder.children.last() as AccountNode
    private val work = vault.key2Profiles.first()
    private val default = vault.key2Profiles.last()

    @Test
    fun unknownNumbersRetainPrecisionAndExponents() {
        val encoded = """{"future":[1.00000000000000001,1e-07,-0.0]}""".encodeToByteArray()
        assertArrayEquals(encoded, jsonBytes(VaultJson.parse(encoded)))
    }

    @Test
    fun preservesAllExtensionsThroughEncryptedEdits() {
        assertArrayEquals(jsonBytes(raw), jsonBytes(vault.toJsonObject()))
        val opened = VaultCrypto.loadVault(VaultCrypto.saveVault(SAMPLE_GENERATOR_KEY, vault), SAMPLE_GENERATOR_KEY)
        val edited = opened.copy(settings = opened.settings.copy(theme = THEME_CARBON))
        val reloaded = VaultCrypto.loadVault(VaultCrypto.saveVault(SAMPLE_GENERATOR_KEY, edited), SAMPLE_GENERATOR_KEY)
        val expected = raw + (SETTINGS_FIELD to (raw[SETTINGS_FIELD].jsonObject() + ("theme" to THEME_CARBON)))
        assertArrayEquals(jsonBytes(expected), jsonBytes(reloaded.toJsonObject()))
    }

    @Test
    fun detachesEveryReferenceWithoutChangingSecretsOrExtensions() {
        assertEquals(manual.customKey2, vault.resolveKey2(manual))
        assertEquals(work.key, vault.resolveKey2(pin.copy(key2ProfileId = work.id.uppercase())))
        assertEquals(default.key, vault.savedKey2)
        val updated = vault.withSavedKey2("Updated")
        assertEquals(listOf(work, default.copy(key = "Updated")), updated.key2Profiles)
        assertFalse(SAVED_KEY2_FIELD in updated.toJsonObject())
        val detached = vault.deleteKey2Profile(work.id.uppercase())
        assertEquals(listOf(default), detached.key2Profiles)
        val children = listOf(manual.copy(key2ProfileId = ""), pin.copy(key2ProfileId = ""))
        assertEquals(folder.copy(children = children), detached.accounts.children.single())
        val missing = pin.copy(key2ProfileId = newId())
        validateVault(vault.copy(accounts = vault.accounts.copy(children = listOf(missing))))
        assertEquals("", vault.resolveKey2(missing))
        assertEquals(default.key, vault.resolveKey2(missing, useDefault = true))
        assertEquals(work.key, vault.deleteKey2Profile(default.id).resolveKey2(missing, useDefault = true))
    }

    private fun withManual(transform: (JsonObject) -> JsonObject): JsonObject {
        val accounts = raw[ACCOUNTS_FIELD].jsonObject()
        val folder = (accounts[CHILDREN_FIELD] as List<*>).single().jsonObject()
        val entry = (folder[CHILDREN_FIELD] as List<*>).first().jsonObject()
        return raw + (ACCOUNTS_FIELD to (accounts + (CHILDREN_FIELD to listOf(transform(entry)))))
    }

    @Test
    fun sharedAccountUriVectors() {
        val cases = vectors["account_uris"].jsonObject()
        for ((value, expected) in cases["normalize"].jsonObject()) {
            val normalized = normalizeUri(value)
            assertEquals(value, expected, normalized?.let { listOf(it.scheme, it.host, it.port) })
        }
        for (item in cases["matches"] as List<*>) {
            val case = item.jsonObject()
            assertEquals(case.toString(), case["expected"], uriMatches(text(case["saved"]), text(case["target"])))
        }
        val invalidLists = cases["invalid_lists"] as List<*>
        for (invalid in invalidLists + listOf(listOf(UNPAIRED_SURROGATE), listOf("\udfff"))) {
            assertThrows(VaultError::class.java) { readVault(withManual { it + (URIS_FIELD to invalid) }) }
        }
    }

    @Test
    fun accountUrisPreserveOrderAndOmitEmptyLists() {
        assertTrue(manual.uris.isEmpty())
        val empty = readVault(withManual { it + (URIS_FIELD to emptyList<String>()) })
        assertArrayEquals(jsonBytes(manual.toJsonObject()), jsonBytes(empty.accounts.children.single().toJsonObject()))
        val values = listOf("example.org", "androidapp://com.example.app", "example.org")
        val edited = readVault(withManual { it + (URIS_FIELD to values) })
        val account = edited.accounts.children.single() as AccountNode
        assertEquals(manual.copy(uris = values), account)
        assertEquals(values, account.toJsonObject()[URIS_FIELD])
        assertVaultError(DUPLICATE_JSON_FIELD) { manual.copy(extras = mapOf(URIS_FIELD to values)).toJsonObject() }
    }

    @Test
    fun autoSavedFolderIsTopLevelOrderedAndReused() {
        val nested = FolderNode(newId(), "Auto-Saved")
        val root = vault.accounts.copy(children = listOf(folder.copy(children = folder.children + nested),
            manual.copy(id = newId(), label = nested.name)))
        val original = vault.copy(accounts = root)
        val (updated, created) = original.ensureAutoSavedFolder()
        assertEquals("Auto-Saved", created.name)
        assertEquals(original.copy(accounts = root.copy(children = root.children + created)), updated)
        validateVault(updated)
        val mixed = created.copy(name = "aUTO-sAVED")
        val renamed = original.copy(accounts = root.copy(children = root.children + mixed))
        assertEquals(renamed to mixed, renamed.ensureAutoSavedFolder())
    }

    @Test
    fun manualPasswordsAreStoredWithoutGenerationOrImplicitDerivation() {
        val input = withManual { it - VERSION_KEY + mapOf(KEY2_PROFILE_ID_FIELD to "", CUSTOM_KEY2_FIELD to "") }
        val account = readVault(input).accounts.children.single() as AccountNode
        assertEquals(DEFAULT_VERSION, account.version)
        assertEquals(manual.password, account.password)
        val saved = account.toJsonObject()
        assertTrue(saved.keys.intersect(setOf(DERIVATION_FIELD, KEY2_PROFILE_ID_FIELD, CUSTOM_KEY2_FIELD)).isEmpty())
        assertVaultError(MANUAL_GENERATION_ERROR) { generateSecret("", "", "", DEFAULT_VERSION, MANUAL) }
        assertTrue(estimateEntropy(MANUAL, account.config).summary.contains("Manual"))
    }

    @Test
    fun fillsPartialSettingsAndChecksBothBounds() {
        val partial = mapOf("theme" to "future", "extension" to listOf(null))
        fun load(values: JsonObject) = readVault(raw + (SETTINGS_FIELD to values)).settings
        assertEquals(VaultSettings().toJsonObject() + partial, load(partial).toJsonObject())
        for ((key, range) in mapOf("idle_lock_minutes" to IDLE_LOCK_MINUTES_RANGE,
            "clipboard_clear_seconds" to CLIPBOARD_CLEAR_SECONDS_RANGE)) {
            for (value in listOf(range.first, range.last)) {
                assertEquals(value, load(mapOf(key to value)).toJsonObject()[key])
            }
            for (value in listOf(range.first - 1, range.last + 1, range.first.toDouble(), true, null)) {
                assertThrows(VaultError::class.java) { load(mapOf(key to value)) }
            }
        }
    }

    @Test
    fun extensionsCannotOverrideTypedFieldsOrRestoreTheLegacyKey() {
        assertVaultError(DUPLICATE_JSON_FIELD) { validateVault(vault.copy(extras = mapOf(SAVED_KEY2_FIELD to "old"))) }
        assertVaultError(DUPLICATE_JSON_FIELD) { manual.copy(extras = mapOf(PASSWORD_FIELD to "")).toJsonObject() }
    }

    @Test
    fun rejectsMalformedKnownFieldsAndInvalidExtensions() {
        val customTheme = vault.settings.customThemes.first()
        for (settings in listOf(
            null, false, mapOf("theme" to null), mapOf("auto_save" to INITIAL_VERSION),
            mapOf("custom_colors" to mapOf("invalid" to null)), mapOf("custom_colors" to mapOf(UNPAIRED_SURROGATE to "")),
            mapOf(PROTECT_SCREENSHOTS_FIELD to null), mapOf(PROTECT_SCREENSHOTS_FIELD to INITIAL_VERSION),
            mapOf(PROTECT_SCREENSHOTS_FIELD to "true"),
            mapOf(REVEAL_ANIMATION_FIELD to null), mapOf(REVEAL_ANIMATION_FIELD to INITIAL_VERSION),
            mapOf(REVEAL_ANIMATION_FIELD to "false"), mapOf(REVEAL_ANIMATION_FIELD to emptyList<Any>()),
            mapOf(CUSTOM_THEMES_FIELD to null), mapOf(CUSTOM_THEMES_FIELD to false),
            mapOf(CUSTOM_THEMES_FIELD to listOf(emptyMap<String, Any>())),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme, customTheme.copy(id = customTheme.id.uppercase())).map { it.toJsonObject() }),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme.copy(id = "bad").toJsonObject())),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme.copy(name = " \u0085").toJsonObject())),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme.toJsonObject() + (COLORS_FIELD to null))),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme.toJsonObject() + (COLORS_FIELD to mapOf("accent" to null)))),
            mapOf(CUSTOM_THEMES_FIELD to listOf(customTheme.toJsonObject() + (COLORS_FIELD to mapOf(UNPAIRED_SURROGATE to "#112233")))),
        )) {
            assertThrows(VaultError::class.java) { validateVault(raw + (SETTINGS_FIELD to settings)) }
        }
        assertVaultError(DUPLICATE_JSON_FIELD) {
            customTheme.copy(extras = mapOf(NAME_FIELD to "duplicate")).toJsonObject()
        }
        for (profiles in listOf(null, false, listOf(emptyMap<String, Any>()), listOf(work, work.copy(id = work.id.uppercase())).map { it.toJsonObject() },
            listOf(work.copy(id = "bad").toJsonObject()), listOf(work.copy(name = " \u0085").toJsonObject()),
            listOf(work.toJsonObject() + (KEY_FIELD to null)))) {
            assertThrows(VaultError::class.java) { validateVault(raw + (KEY2_PROFILES_FIELD to profiles)) }
        }
        for ((key, bad) in listOf(PASSWORD_FIELD to "", PASSWORD_FIELD to UNPAIRED_SURROGATE, VERSION_KEY to null,
            VERSION_KEY to false, VERSION_KEY to 0, KEY2_PROFILE_ID_FIELD to "invalid", CUSTOM_KEY2_FIELD to null,
            CONFIG_FIELD to null, DERIVATION_FIELD to false, "future" to listOf(UNPAIRED_SURROGATE),
            "future" to Double.NaN, "future" to Double.POSITIVE_INFINITY)) {
            assertThrows(VaultError::class.java) { validateVault(withManual { it + (key to bad) }) }
        }
    }

    @Test
    fun sixBuiltinThemesDefaultsAndNextCustomThemeName() {
        assertEquals(
            listOf(
                THEME_CARBON, THEME_PURE_BLACK, THEME_MIDNIGHT_SLATE,
                THEME_CLEAN_LIGHT, THEME_COOL_SLATE_LIGHT, THEME_WARM_PAPER,
            ),
            BUILTIN_THEMES.toList(),
        )
        val defaults = VaultSettings()
        assertEquals(THEME_CARBON, defaults.theme)
        assertTrue(defaults.protectScreenshots)
        assertTrue(defaults.revealAnimation)
        assertFalse(REVEAL_ANIMATION_FIELD in defaults.toJsonObject())
        assertTrue(defaults.customThemes.isEmpty())
        assertEquals("Custom 1", nextCustomThemeName(emptyList()))
        val themes = listOf(
            CustomTheme(newId(), "custom 1", emptyMap()),
            CustomTheme(newId(), "CUSTOM 3", emptyMap()),
        )
        assertEquals("Custom 2", nextCustomThemeName(themes))
        assertEquals("Custom 4", nextCustomThemeName(themes + CustomTheme(newId(), " Custom 2 ", emptyMap())))
    }

    @Test
    fun revealAnimationOmitsTrueAndSerializesFalseBeforeExtras() {
        val extras = mapOf("extension" to listOf(true, null))
        val defaultJson = VaultSettings(extras = extras).toJsonObject()
        assertFalse(REVEAL_ANIMATION_FIELD in defaultJson)
        val explicitTrue = readVault(raw + (SETTINGS_FIELD to (extras + (REVEAL_ANIMATION_FIELD to true)))).settings
        assertTrue(explicitTrue.revealAnimation)
        assertFalse(REVEAL_ANIMATION_FIELD in explicitTrue.toJsonObject())
        val disabled = VaultSettings(revealAnimation = false, extras = extras)
        val encoded = jsonBytes(disabled.toJsonObject()).decodeToString()
        assertTrue(encoded.contains(""""reveal_animation":false,"extension":[true,null]"""))
        val reloaded = readVault(raw + (SETTINGS_FIELD to disabled.toJsonObject())).settings
        assertFalse(reloaded.revealAnimation)
        assertEquals(extras, reloaded.extras)
        assertVaultError(DUPLICATE_JSON_FIELD) {
            VaultSettings(revealAnimation = false, extras = mapOf(REVEAL_ANIMATION_FIELD to false)).toJsonObject()
        }
    }
}
