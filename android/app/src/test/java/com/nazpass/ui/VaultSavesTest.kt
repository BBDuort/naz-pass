package com.nazpass.ui

import android.os.Looper
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import com.nazpass.engine.*
import java.io.IOException
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf

@RunWith(RobolectricTestRunner::class)
class VaultSavesTest {
    private val store = ViewModelStore()
    private lateinit var provider: TestDocumentProvider
    private lateinit var session: VaultSession
    private val note = NoteNode(newId(), "Note", "")
    private val original = emptyVault().let { it.copy(notes = it.notes.copy(children = listOf(note))) }
    private val looper get() = shadowOf(Looper.getMainLooper())

    @Before fun open() {
        val application = RuntimeEnvironment.getApplication()
        provider = TestDocumentProvider.install(application)
        session = ViewModelProvider(store, ViewModelProvider.AndroidViewModelFactory(application))[VaultSession::class.java]
        provider.file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), original) }
        session.select(TestDocumentProvider.uri, false)
        session.open(MASTER, "")
        finishWork()
        assertEquals(original, session.vault)
    }

    @After fun close() {
        store.clear()
        finishWork()
    }

    private fun finishWork() {
        val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(WAIT_SECONDS)
        while (session.busy || session.saving) {
            check(System.nanoTime() < deadline)
            Thread.sleep(POLL_MILLIS)
            looper.idle()
        }
    }

    private fun stored() = VaultCrypto.loadVault(provider.file, MASTER)

    private fun edit(value: String) {
        assertTrue(session.edit { it.copy(identifiers = listOf(value)) })
    }

    private fun automatic(enabled: Boolean) {
        session.edit { it.copy(settings = it.settings.copy(autoSave = enabled)) }
    }

    private fun holdWrite(fail: Boolean = false, during: () -> Unit) {
        val started = CountDownLatch(SINGLE_WRITE)
        val release = CountDownLatch(SINGLE_WRITE)
        provider.beforeWrite = {
            provider.beforeWrite = null
            started.countDown()
            check(release.await(WAIT_SECONDS, TimeUnit.SECONDS))
            if (fail) throw IOException()
        }
        try {
            edit(FIRST)
            assertTrue(started.await(WAIT_SECONDS, TimeUnit.SECONDS))
            assertTrue(session.saving)
            assertFalse(session.busy)
            assertFalse(session.canRotate)
            during()
        } finally {
            release.countDown()
        }
        finishWork()
    }

    @Test fun coalescesEditsAndProfilesUsingThePreviousRevision() {
        holdWrite {
            edit(SECOND_EDIT)
            session.edit { it.copy(key2Profiles = listOf(Key2Profile(newId(), FIRST, PROFILE_KEY))) }
            edit(LAST)
            session.save()
            assertEquals(SINGLE_WRITE, provider.writeModes.size)
        }
        assertEquals(TWO_WRITES, provider.writeModes.size)
        assertEquals(listOf(LAST), stored().identifiers)
        assertEquals(PROFILE_KEY, stored().key2Profiles.single().key)
        assertFalse(session.dirty)
        assertTrue(session.canRotate)
    }

    @Test fun turningOffDuringSaveCancelsTheQueuedWriteAndReenablingFlushesEverything() {
        holdWrite {
            edit(SECOND_EDIT)
            automatic(false)
            edit(LAST)
        }
        assertTrue(session.dirty)
        assertEquals(listOf(FIRST), stored().identifiers)
        assertTrue(stored().settings.autoSave)
        assertEquals(SINGLE_WRITE, provider.writeModes.size)
        automatic(true)
        finishWork()
        assertEquals(session.vault, stored())
        assertFalse(session.dirty)
    }

    @Test fun failedWriteAbortsRequestedLockAndPausesUntilExplicitRetry() {
        holdWrite(fail = true) {
            edit(SECOND_EDIT)
            session.requestLock { fail() }
            assertNotNull(session.vault)
        }
        assertTrue(session.savePaused)
        assertTrue(session.dirty)
        assertEquals(NoticeSeverity.Error, session.notice?.severity)
        assertNotNull(session.vault)
        edit(LAST)
        session.typeNote(note, LAST)
        looper.idleFor(Duration.ofMillis(NOTEPAD_DEBOUNCE_MS))
        assertFalse(session.saving)
        assertEquals(SINGLE_WRITE, provider.writeModes.size)
        assertEquals(original, stored())
        session.save()
        finishWork()
        assertFalse(session.savePaused)
        assertEquals(session.vault, stored())
        assertEquals(LAST, (stored().notes.children.single() as NoteNode).content)
        edit(FIRST)
        finishWork()
        assertEquals(session.vault, stored())
    }

    @Test fun externalModificationIsNeverOverwrittenAndReenablingResumesSaving() {
        val unchanged = provider.file.readBytes()
        val replacement = original.copy(identifiers = listOf(SECOND_EDIT))
        provider.file.outputStream().use { VaultCrypto.saveVault(it, MASTER.toCharArray(), replacement) }
        edit(FIRST)
        finishWork()
        assertEquals(Ui.documentChanged, session.notice?.message)
        assertEquals(replacement, stored())
        assertTrue(session.savePaused)
        provider.file.writeBytes(unchanged)
        automatic(false)
        automatic(true)
        finishWork()
        assertFalse(session.savePaused)
        assertEquals(session.vault, stored())
    }

    @Test fun typingRestartsDebounceAndClearingTheViewModelFlushesTheLatestText() {
        session.typeNote(note, FIRST)
        looper.idleFor(Duration.ofMillis(NOTEPAD_DEBOUNCE_MS - SECOND))
        session.typeNote(note, SECOND_EDIT)
        looper.idleFor(Duration.ofMillis(SECOND))
        assertFalse(session.saving)
        assertTrue(provider.writeModes.isEmpty())
        looper.idleFor(Duration.ofMillis(NOTEPAD_DEBOUNCE_MS - SECOND))
        finishWork()
        assertEquals(SINGLE_WRITE, provider.writeModes.size)
        val current = stored().notes.children.single() as NoteNode
        assertEquals(SECOND_EDIT, current.content)
        session.typeNote(current, LAST)
        store.clear()
        assertNull(session.vault)
        finishWork()
        assertEquals(LAST, (stored().notes.children.single() as NoteNode).content)
    }

    @Test fun manualLockWaitsForLatestNoteWithoutDiscardPrompt() {
        holdWrite {
            session.typeNote(note, LAST)
            session.requestLock { fail() }
            assertNotNull(session.vault)
        }
        assertNull(session.vault)
        assertEquals(LAST, (stored().notes.children.single() as NoteNode).content)
        assertEquals(TWO_WRITES, provider.writeModes.size)
    }

    @Test fun idleLimitChangesKeepTheLastActivityAndResetOnLock() {
        automatic(false)
        val shortest = IDLE_LOCK_MINUTES_RANGE.first
        val longest = IDLE_LOCK_MINUTES_RANGE.last
        looper.idleFor(Duration.ofMillis(MINUTE))
        session.edit { it.copy(settings = it.settings.copy(idleLockMinutes = longest)) }
        looper.idleFor(Duration.ofMillis(IDLE_TIMEOUT))
        assertNotNull(session.vault)
        session.edit { it.copy(settings = it.settings.copy(idleLockMinutes = shortest)) }
        assertNull(session.vault)
        assertEquals("Vault locked after 1 minute of inactivity.", session.notice?.message)
        assertEquals(DEFAULT_IDLE_MINUTES, session.idleMinutes)
        assertEquals(CLIP_SECONDS, session.clipboard.timeoutSeconds)
        assertTrue(provider.writeModes.isEmpty())
    }

    @Test fun idleLockDropsSecretsAndDrainsOnlyTheLatestSnapshot() {
        holdWrite {
            edit(SECOND_EDIT)
            session.edit { it.copy(key2Profiles = listOf(Key2Profile(newId(), FIRST, PROFILE_KEY))) }
            session.copy(PROFILE_KEY)
            session.typeNote(note, LAST)
            org.robolectric.shadows.ShadowSystemClock.advanceBy(Duration.ofMillis(IDLE_TIMEOUT))
            assertTrue(session.checkDeadline())
            assertNull(session.vault)
            assertNull(session.navigation.noteDraft)
            assertNull(session.navigation.entry)
            assertFalse(session.clipboard.manager.hasPrimaryClip())
            assertTrue(session.busy)
        }
        assertEquals(TWO_WRITES, provider.writeModes.size)
        assertEquals(PROFILE_KEY, stored().key2Profiles.single().key)
        assertEquals(LAST, (stored().notes.children.single() as NoteNode).content)
        assertEquals(NoticeSeverity.Success, session.notice?.severity)
    }

    @Test fun idleLockDropsQueuedSnapshotOnFailureAndRecordsTheOutcome() {
        holdWrite(fail = true) {
            edit(LAST)
            looper.idleFor(Duration.ofMillis(IDLE_TIMEOUT))
            assertNull(session.vault)
        }
        assertEquals(SINGLE_WRITE, provider.writeModes.size)
        assertEquals(original, stored())
        assertEquals(NoticeSeverity.Error, session.notice?.severity)
        assertEquals(session.notice, VaultDocuments(RuntimeEnvironment.getApplication()).writeNotice(session.document))
        session.open(MASTER, "")
        finishWork()
        assertEquals(original, session.vault)
        assertFalse(session.savePaused)
    }

    @Test fun generationWipesKeyOnRejectionFailureCompletionAndEveryCancellationPath() {
        automatic(false)
        val nav = session.navigation
        fun startDraft(): EntryDraft {
            val draft = EntryDraft(null, ROOT_FOLDER_ID, emptyList())
            nav.tab = WorkspaceTab.Accounts
            nav.entry = draft
            draft.keys.input(PROFILE_KEY)
            return draft
        }
        fun waitForWipe(key: CharArray) {
            val deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(WAIT_SECONDS)
            while (key.any { it != ERASED }) {
                check(System.nanoTime() < deadline)
                Thread.sleep(POLL_MILLIS)
                looper.idle()
            }
            assertTrue(key.all { it == ERASED })
        }
        fun invalidate(change: (EntryDraft) -> Unit) {
            val draft = startDraft()
            val key = draft.keys.resolved.toCharArray()
            session.generate(draft, key) { fail("Stale generation committed") }
            assertTrue(draft.generating)
            change(draft)
            waitForWipe(key)
            assertFalse(draft.generating)
            assertEquals("", draft.password)
        }
        val draft = startDraft()
        val key = draft.keys.resolved.toCharArray()
        var committed = false
        session.generate(draft, key) { committed = true }
        waitForWipe(key)
        assertTrue(committed)
        assertTrue(draft.canSave)
        draft.use(PATTERN)
        draft.changeSetting(PATTERN_KEY, "---")
        val invalid = draft.keys.resolved.toCharArray()
        session.generate(draft, invalid) { fail("Invalid pattern committed") }
        waitForWipe(invalid)
        assertEquals(NoticeSeverity.Error, session.notice?.severity)
        invalidate {
            val recipe = it.recipe
            it.recipe = recipe.copy(label = FIRST)
            it.recipe = recipe
        }
        invalidate {
            it.keys.input(FIRST)
            it.keys.input(PROFILE_KEY)
        }
        invalidate {
            nav.tab = WorkspaceTab.Settings
            nav.tab = WorkspaceTab.Accounts
        }
        invalidate { startDraft() }
        invalidate { session.lock() }
        val rejected = PROFILE_KEY.toCharArray()
        session.generate(draft, rejected) { fail("Locked generation committed") }
        waitForWipe(rejected)
    }

    @Test fun selectedProfileEditsInvalidateRunningGenerationBeforeCommit() {
        automatic(false)
        val profile = Key2Profile(newId(), FIRST, PROFILE_KEY)
        session.edit { it.copy(key2Profiles = listOf(profile)) }
        val draft = EntryDraft(null, ROOT_FOLDER_ID, session.vault!!.key2Profiles)
        session.navigation.entry = draft
        draft.note = LAST
        session.generate(draft, draft.keys.resolved.toCharArray()) { fail("Changed key committed") }
        session.edit { it.copy(key2Profiles = listOf(profile.copy(key = LAST))) }
        assertFalse(draft.generating)
        session.generate(draft, draft.keys.resolved.toCharArray()) { fail("Deleted profile committed") }
        session.edit { it.deleteKey2Profile(profile.id) }
        assertFalse(draft.generating)
        assertEquals("", draft.password)
        assertEquals(LAST, draft.note)
        assertEquals(KeySource.Temporary, draft.keys.selected)
    }

    @Test fun pendingThemeDraftFlushesOnRotationRequestLockAndIdleLock() {
        session.navigation.themeDraft.edit(colorJson(mapOf(Token.Accent.field to ACCENT_ONE)))
        assertTrue(session.hasUnsavedChanges)
        assertNull(session.rotate(MASTER, ROTATED_MASTER, ROTATED_MASTER))
        finishWork()
        assertNull(session.navigation.themeDraft.text)
        assertEquals(ACCENT_ONE, VaultCrypto.loadVault(provider.file, ROTATED_MASTER).settings.customColors[Token.Accent.field])

        session.navigation.themeDraft.edit(colorJson(mapOf(Token.Accent.field to ACCENT_TWO)))
        session.requestLock { fail() }
        finishWork()
        assertNull(session.vault)
        assertEquals(ACCENT_TWO, VaultCrypto.loadVault(provider.file, ROTATED_MASTER).settings.customColors[Token.Accent.field])

        session.open(ROTATED_MASTER, "")
        finishWork()
        automatic(false)
        finishWork()
        session.navigation.themeDraft.edit(colorJson(mapOf(Token.Accent.field to ACCENT_THREE)))
        assertTrue(session.hasUnsavedChanges)
        var confirmed = false
        session.requestLock { confirmed = true }
        assertTrue(confirmed)
        assertNotNull(session.vault)
        assertNull(session.navigation.themeDraft.text)
        assertEquals(ACCENT_THREE, session.vault!!.settings.customColors[Token.Accent.field])

        automatic(true)
        finishWork()
        session.navigation.themeDraft.edit(colorJson(mapOf(Token.Accent.field to ACCENT_FOUR)))
        org.robolectric.shadows.ShadowSystemClock.advanceBy(Duration.ofMillis(IDLE_TIMEOUT))
        assertTrue(session.checkDeadline())
        assertNull(session.vault)
        assertNull(session.navigation.themeDraft.text)
        finishWork()
        assertEquals(ACCENT_FOUR, VaultCrypto.loadVault(provider.file, ROTATED_MASTER).settings.customColors[Token.Accent.field])
    }

    private companion object {
        const val SINGLE_WRITE = 1
        const val TWO_WRITES = 2
        const val WAIT_SECONDS = 45L
        const val POLL_MILLIS = 10L
        const val MASTER = "vault test key"
        const val ROTATED_MASTER = "rotated test key"
        const val FIRST = "first"
        const val SECOND_EDIT = "second"
        const val LAST = "last"
        const val PROFILE_KEY = "stored profile key"
        const val ACCENT_ONE = "#112233"
        const val ACCENT_TWO = "#223344"
        const val ACCENT_THREE = "#334455"
        const val ACCENT_FOUR = "#445566"
    }
}
