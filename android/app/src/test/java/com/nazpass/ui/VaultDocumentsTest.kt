package com.nazpass.ui

import android.content.ContentResolver
import android.net.Uri
import com.nazpass.engine.THEME_CARBON
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.VaultError
import com.nazpass.engine.emptyVault
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowContentResolver

@RunWith(RobolectricTestRunner::class)
class VaultDocumentsTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private lateinit var provider: TestDocumentProvider
    private lateinit var documents: VaultDocuments

    @Before fun setup() {
        provider = TestDocumentProvider.install(app)
        documents = VaultDocuments(app)
    }

    @Test fun restoresOriginalBytesWhenTheProviderSilentlyKeepsTheTail() {
        val document = documents.select(TestDocumentProvider.uri)
        val key = TEST_KEY.toCharArray()
        val empty = emptyVault()
        val original = empty.copy(identifiers = listOf(TEST_LOGIN))
        documents.write(document, key, original, true) {}
        val originalBytes = provider.file.readBytes()
        provider.ignoreTruncation = true

        val failure = assertThrows(VaultError::class.java) { documents.write(document, key, empty, false) {} }

        assertEquals(Ui.documentSizeMismatch, failure.message)
        assertArrayEquals(originalBytes, provider.file.readBytes())
        assertEquals(original, documents.read(document, key))
    }

    @Test fun reopensAndRepairsAnInterruptedDocumentUsingItsEncryptedJournal() {
        val document = documents.select(TestDocumentProvider.uri)
        val key = TEST_KEY.toCharArray()
        val original = emptyVault().copy(identifiers = listOf(TEST_LOGIN))
        documents.write(document, key, original, true) {}
        provider.interruptStagedWrite(app, documents, document, key, emptyVault())

        val recovered = documents.readRevision(document, key) {}
        assertTrue(recovered.recovered)
        assertEquals(original, recovered.data)
        documents.write(document, key, recovered.data, false, recovered.revision) {}
        val repaired = documents.readRevision(document, key) {}
        assertFalse(repaired.recovered)
        assertEquals(original, repaired.data)
    }

    @Test fun malformedJournalDoesNotPreventOpeningThePrimaryEnvelope() {
        val document = documents.select(TestDocumentProvider.uri)
        val key = TEST_KEY.toCharArray()
        val original = emptyVault().copy(identifiers = listOf(TEST_LOGIN))
        documents.write(document, key, original, true) {}
        val primary = provider.file.readBytes()
        provider.interruptStagedWrite(app, documents, document, key, emptyVault())
        app.noBackupFilesDir.listFiles().orEmpty().single { it.extension == "pending" }.writeBytes(byteArrayOf())
        provider.file.writeBytes(primary)
        assertEquals(original, documents.read(document, key))
    }

    @Test fun rejectsStaleRevisionsBeforeOpeningTheWriteStream() {
        val document = documents.select(TestDocumentProvider.uri)
        val key = TEST_KEY.toCharArray()
        val original = emptyVault()
        val revision = documents.write(document, key, original, true) {}
        val external = original.copy(identifiers = listOf(TEST_LOGIN))
        documents.write(document, key, external, false) {}
        val modes = provider.writeModes.toList()

        val failure = assertThrows(VaultError::class.java) {
            documents.write(document, key, original, false, revision) {}
        }
        assertEquals(Ui.documentChanged, failure.message)
        assertEquals(modes, provider.writeModes)
        assertEquals(external, documents.read(document, key))
    }

    @Test fun restoresOriginalAfterSameLengthCorruption() {
        val document = documents.select(TestDocumentProvider.uri)
        val key = TEST_KEY.toCharArray()
        val original = emptyVault()
        val revision = documents.write(document, key, original, true) {}
        val encrypted = provider.file.readBytes()
        provider.writeModes.clear()
        provider.afterNextWrite = {
            val damaged = provider.file.readBytes()
            damaged[0] = ' '.code.toByte()
            provider.file.writeBytes(damaged)
        }

        val failure = assertThrows(VaultError::class.java) {
            documents.write(document, key, original, false, revision) {}
        }
        assertEquals(Ui.documentContentMismatch, failure.message)
        assertArrayEquals(encrypted, provider.file.readBytes())
    }

    @Test
    @Config(shadows = [DocumentPermissionShadow::class])
    fun onlyRemembersDocumentsAfterTakingPersistentPermission() {
        val resolver = Shadow.extract<DocumentPermissionShadow>(app.contentResolver)
        val uri = TestDocumentProvider.uri
        resolver.deniedUri = uri
        val temporary = documents.select(uri)

        assertFalse(temporary.hasPersistentAccess)
        documents.remember(temporary)
        assertNull(VaultDocuments(app).recent())

        resolver.deniedUri = null
        val persistent = documents.select(uri)
        assertTrue(persistent.hasPersistentAccess)
        documents.remember(persistent)
        assertEquals(persistent, VaultDocuments(app).recent())

        val other = Uri.withAppendedPath(uri, TEMPORARY_DOCUMENT)
        resolver.deniedUri = other
        val otherDocument = documents.select(other)
        val key = TEST_KEY.toCharArray()
        val vault = emptyVault()
        documents.write(otherDocument, key, vault, true) {}
        assertEquals(vault, documents.read(otherDocument, key))
        documents.remember(otherDocument)
        assertEquals(persistent, VaultDocuments(app).recent())
    }

    @Test fun gateThemePersistsValidChoicesAndIgnoresInvalidValues() {
        assertEquals(THEME_CARBON, documents.gateTheme())
        assertEquals(THEME_CARBON, documents.saveGateTheme("unknown"))
        assertEquals(THEME_CARBON, VaultDocuments(app).gateTheme())
        assertEquals(THEME_CLEAN_LIGHT, documents.saveGateTheme(THEME_CLEAN_LIGHT))
        assertEquals(THEME_CLEAN_LIGHT, VaultDocuments(app).gateTheme())
        documents.forgetRecent()
        assertEquals(THEME_CLEAN_LIGHT, VaultDocuments(app).gateTheme())
    }

    private companion object {
        const val TEST_KEY = "test document key"
        const val TEST_LOGIN = "example@example.test"
        const val TEMPORARY_DOCUMENT = "temporary"
    }
}

@Implements(ContentResolver::class)
class DocumentPermissionShadow : ShadowContentResolver() {
    var deniedUri: Uri? = null

    @Implementation
    override fun takePersistableUriPermission(uri: Uri, modeFlags: Int) {
        if (uri == deniedUri) throw SecurityException()
        super.takePersistableUriPermission(uri, modeFlags)
    }
}
