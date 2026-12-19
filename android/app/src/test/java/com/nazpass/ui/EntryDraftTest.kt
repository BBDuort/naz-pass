package com.nazpass.ui

import com.nazpass.engine.*
import org.junit.Assert.*
import org.junit.Test

class EntryDraftTest {
    private val extensions = mapOf("future" to listOf("extension", null))
    private val profile = Key2Profile(newId(), "Personal", "personal key")
    private val default = Key2Profile(DEFAULT_KEY2_PROFILE_ID, "Default", "default key")
    private val profiles = listOf(profile, default)
    private val base = AccountNode(newId(), "Mail", "id", versionRange.first, PIN,
        DEFAULTS.getValue(PIN) + extensions, "123456", key2ProfileId = profile.id.uppercase(),
        customFields = listOf(CustomField("Field", "Value", extensions)), extras = extensions)

    private fun draft(item: AccountNode?) = EntryDraft(item, ROOT_FOLDER_ID, profiles)

    @Test fun uriChangesPreserveExtensionsAndCancelPendingGeneration() {
        val original = base.copy(customFields = emptyList(), uris = listOf("Example.org"))
        val draft = draft(original)
        assertTrue(draft.extra)
        draft.extra = false
        assertFalse(draft.changed)
        val pending = kotlinx.coroutines.Job()
        draft.startGeneration(pending)
        draft.uris = original.uris + "\u0085"
        assertTrue(pending.isCancelled)
        assertTrue(draft.changed)
        assertFalse(draft.canSave)
        draft.uris = listOf("\uD800")
        assertFalse(draft.canSave)
        draft.uris = original.uris + "androidapp://com.example.app"
        assertEquals(original.copy(uris = draft.uris, key2ProfileId = profile.id), draft.entry())
        draft.uris = original.uris
        assertFalse(draft.changed)
        draft.clear()
        assertTrue(draft.uris.isEmpty())
        assertNull(draft.original)
    }

    @Test fun savedVersionRetainsBothLegacyShapesAndVersionChangeUsesFraming() {
        listOf(false, true).forEach { explicit ->
            val draft = draft(base.copy(explicitLegacyDerivation = explicit))
            draft.recipe = draft.recipe.copy(login = "another login")
            assertFalse(draft.canSave)
            assertEquals(LEGACY_DERIVATION, draft.generationDerivation)
            draft.generated(base.password)
            assertEquals(explicit, draft.entry().explicitLegacyDerivation)
            assertEquals(LEGACY_DERIVATION, draft.entry().derivation)
            draft.version(versionRange.last.toString())
            assertFalse(draft.canSave)
            assertEquals(FRAMED_DERIVATION, draft.generationDerivation)
            draft.generated(base.password)
            assertEquals(FRAMED_DERIVATION, draft.entry().derivation)
            assertFalse(draft.entry().explicitLegacyDerivation)
        }
        assertEquals(FRAMED_DERIVATION, draft(null).generationDerivation)
    }

    @Test fun manualConversionKeepsUnknownFieldsAndOverridesThenUpgradeUsesFormatTwo() {
        val original = base.copy(customKey2 = "override", explicitLegacyDerivation = true)
        val draft = draft(original)
        assertEquals(KeySource.Custom, draft.keys.selected)
        draft.use(MANUAL)
        assertFalse(draft.canSave)
        draft.editManual("\uD800")
        assertFalse(draft.canSave)
        draft.editManual(" ")
        assertTrue(draft.canSave)
        draft.editManual("雪\n🔑")
        draft.fields = listOf(original.customFields.single().copy(value = "edited"))
        draft.keys.select(KeySource.Temporary)
        draft.keys.input("ignored")
        val manual = draft.entry()
        assertEquals(extensions, manual.config)
        assertEquals(extensions, manual.extras)
        assertEquals(extensions, manual.customFields.single().extras)
        assertEquals(original.key2ProfileId, manual.key2ProfileId)
        assertEquals(original.customKey2, manual.customKey2)
        assertEquals(original.version, manual.version)
        assertEquals(LEGACY_DERIVATION, manual.derivation)
        assertFalse(manual.explicitLegacyDerivation)
        val upgrade = draft(manual)
        upgrade.use(PIN)
        assertFalse(upgrade.canSave)
        assertEquals(FRAMED_DERIVATION, upgrade.generationDerivation)
        upgrade.generated(base.password)
        val generated = upgrade.entry()
        assertEquals(FRAMED_DERIVATION, generated.derivation)
        assertEquals("", generated.key2ProfileId)
        assertEquals(original.customKey2, generated.customKey2)
        assertEquals(original.config, generated.config)
        assertEquals(original.extras, generated.extras)
        assertEquals(manual.customFields, generated.customFields)
    }

    @Test fun selectionUsesIdsAndOnlyPersistsTheActiveSource() {
        val draft = draft(null)
        assertEquals(default.id, draft.keys.profileId)
        assertFalse(draft.changed)
        draft.keys.select(KeySource.Profile(profile.id))
        draft.generated(base.password)
        assertEquals(profile.id, draft.entry().key2ProfileId)
        draft.keys.select(KeySource.Custom)
        assertFalse(draft.canSave)
        draft.keys.input("custom")
        draft.generated(base.password)
        assertEquals("custom", draft.entry().customKey2)
        assertEquals("", draft.entry().key2ProfileId)
        draft.keys.select(KeySource.Temporary)
        assertEquals("", draft.keys.resolved)
        draft.keys.input("temporary")
        draft.generated(base.password)
        assertEquals("", draft.entry().customKey2)
        assertEquals("", draft.entry().key2ProfileId)
        draft.keys.select(KeySource.Custom)
        assertEquals("custom", draft.keys.resolved)
        assertFalse(draft.canSave)
        draft.keys.select(KeySource.Temporary)
        assertEquals("temporary", draft.keys.resolved)
        draft.keys.sync(listOf(profile))
        assertEquals("temporary", draft.keys.resolved)
        draft.clear()
        assertEquals("", draft.keys.resolved)
        draft.keys.select(KeySource.Custom)
        assertEquals("", draft.keys.resolved)
    }

    @Test fun profileSyncUsesSourceIdentityAndNeverReattachesDeletedAccounts() {
        val draft = draft(base)
        assertEquals(profile.id, draft.keys.profileId)
        draft.note = "kept"
        draft.generated("654321")
        draft.keys.sync(listOf(profile.copy(name = "Renamed")))
        assertEquals("654321", draft.password)
        draft.keys.sync(listOf(profile.copy(key = "changed")))
        assertEquals("", draft.password)
        assertFalse(draft.canCopy)
        draft.keys.sync(emptyList())
        assertEquals(KeySource.Temporary, draft.keys.selected)
        assertEquals("kept", draft.note)
        assertFalse(draft.canSave)
        draft.use(MANUAL)
        draft.editManual("converted")
        assertEquals("", draft.entry().key2ProfileId)
        val fresh = draft(null)
        fresh.keys.sync(listOf(profile))
        assertEquals(profile.id, fresh.keys.profileId)
        assertFalse(fresh.changed)
        fresh.keys.sync(emptyList())
        fresh.keys.input("typed")
        fresh.keys.sync(profiles)
        assertEquals("typed", fresh.keys.resolved)
    }
}
