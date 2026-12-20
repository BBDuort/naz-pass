package com.nazpass.autofill

import com.nazpass.engine.*
import com.nazpass.ui.*
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.util.UUID

internal val generated = matchedAccount.copy(mode = PIN, config = mapOf("future" to true),
    password = "123456", customKey2 = "synthetic key", derivation = FRAMED_DERIVATION)
private const val RANDOM_UUID_VERSION = 4

internal fun vaultWith(vararg accounts: AccountNode): VaultData {
    val vault = emptyVault()
    val folder = FolderNode(newId(), "Nested", accounts.toList())
    return vault.copy(accounts = vault.accounts.copy(children = listOf(folder)), settings = VaultSettings(autoSave = false))
}

internal fun VaultData.autoSaved(): AccountNode = accounts.children.filterIsInstance<FolderNode>()
    .single { it.name == "Auto-Saved" }.children.single() as AccountNode

@RunWith(RobolectricTestRunner::class)
class SaveReviewTest {
    private fun review(vault: VaultData, login: String = USERNAME): SaveReview {
        val input = submission(login)
        val review = SaveReview(input)
        assertTrue(input.password.all { it == ERASED })
        assertTrue(input.identifier.all { it == ERASED })
        assertThrows(IllegalStateException::class.java) { review.updated() }
        val candidates = vault.accounts.locationIndex().values.mapNotNull { it.node as? AccountNode }
            .filter { account -> account.uris.any { uriMatches(it, review.origin) } }
        review.open(OpenedVault(vault, byteArrayOf()), "synthetic".toCharArray(), candidates)
        return review
    }

    @Test fun manualUpdatePreservesExtensionsAndLocationAndCanBeSavedSeparately() {
        val existing = matchedAccount.copy(uris = listOf("other.org", "example.org"),
            note = "retained", customFields = manualAccount.customFields, extras = mapOf("future" to true),
            config = mapOf("extension" to "value"))
        val original = vaultWith(existing)
        val review = review(original, " ALEX ")
        assertEquals(existing, review.selected)
        assertEquals(existing.label, review.label)
        review.editLabel("Edited")
        val updated = review.updated()
        assertEquals(existing.copy(label = "Edited", password = SUBMITTED, identifier = "ALEX"),
            updated.accounts.locationIndex().getValue(existing.id).node)
        assertEquals(original.accounts.children.single().id, updated.accounts.children.single().id)
        review.select(null)
        val separate = review.updated()
        assertEquals(existing, separate.accounts.locationIndex().getValue(existing.id).node)
        assertEquals("Edited", separate.autoSaved().label)
        review.clear()
    }

    @Test fun generatedEntryRequiresSpecificConfirmationThatEditsInvalidate() {
        val review = review(vaultWith(generated))
        assertNull(review.selected)
        val separate = review.updated()
        assertEquals(generated, separate.accounts.locationIndex().getValue(generated.id).node)
        assertEquals(MANUAL, separate.autoSaved().mode)
        assertEquals(RANDOM_UUID_VERSION, UUID.fromString(separate.autoSaved().id).version())
        review.select(generated)
        review.confirmConversion(newId())
        assertThrows(IllegalStateException::class.java) { review.updated() }
        review.confirmConversion(generated.id)
        review.editPassword("edited")
        assertTrue(review.needsConfirmation)
        review.confirmConversion(generated.id)
        val converted = review.updated().accounts.locationIndex().getValue(generated.id).node as AccountNode
        assertEquals(MANUAL, converted.mode)
        assertEquals("", converted.customKey2)
        assertEquals(LEGACY_DERIVATION, converted.derivation)
        assertEquals(generated.config, converted.config)
        assertEquals("edited", converted.password)
        review.clear()
    }

    @Test fun ambiguousOrChangedIdentifierCannotSilentlyReplaceAnAccount() {
        val another = generated.copy(id = newId())
        val review = review(vaultWith(matchedAccount, another))
        assertNull(review.selected)
        review.select(another)
        review.confirmConversion(another.id)
        review.editIdentifier("another")
        assertTrue(review.matches.isEmpty())
        assertNull(review.selected)
        assertEquals("another", review.updated().autoSaved().identifier)
        review.editIdentifier(USERNAME)
        review.select(another)
        assertTrue(review.needsConfirmation)
        review.clear()
    }

    @Test fun validationRejectsEmptyFieldsAndChangesOfOrigin() {
        val review = review(vaultWith(manualAccount))
        assertTrue(review.matches.isEmpty())
        review.editLabel(" ")
        assertEquals(Ui.saveLabelRequired, review.validation)
        review.editLabel("Site")
        review.editPassword("")
        assertEquals(Ui.savePasswordRequired, review.validation)
        review.editPassword(SUBMITTED)
        for (target in listOf("", "bad host", "http://$DOMAIN", "https://example.org", "$ORIGIN:1234")) {
            review.editTarget(target)
            assertEquals(Ui.saveOriginRequired, review.validation)
            assertThrows(IllegalStateException::class.java) { review.updated() }
        }
        review.editTarget("$ORIGIN/login")
        assertEquals(listOf("$ORIGIN/login"), review.updated().autoSaved().uris)
        review.clear()
    }
}
