package com.nazpass.ui

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.nazpass.engine.NoteNode
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import com.nazpass.engine.emptyVault
import com.nazpass.engine.fingerprint
import com.nazpass.engine.generateSecret
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

internal enum class NoticeSeverity { Info, Warning, Error, Success }

internal data class SessionNotice(val message: String, val severity: NoticeSeverity)

internal class VaultSession(application: Application) : AndroidViewModel(application) {
    private val documents = VaultDocuments(application)
    val clipboard = SecretClipboard(application)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val idle: IdleTimer = IdleTimer(::expire)
    private val saves = VaultSaves(documents, scope, { commitNote() }, { checkDeadline() }, ::saveFinished)
    private var pendingLock: (() -> Unit)? = null
    private var cleared = false
    private var job: Job? = null
    private var commit: VaultCommit? = null
    private var lockedCommit: Int? = null
    private var commitTimeout: Int? = null
    private var master = charArrayOf()
    private var generatorKey = charArrayOf()
    var navigation = WorkspaceState()
        private set

    var generation by mutableIntStateOf(0)
        private set
    var document by mutableStateOf(documents.recent())
        private set
    var hasRecentDocument by mutableStateOf(documents.hasRecent())
        private set
    var creating by mutableStateOf(false)
        private set
    var vault by mutableStateOf<VaultData?>(null)
        private set
    val dirty get() = saves.dirty
    val saving get() = saves.saving
    val savePaused get() = saves.paused
    val canRotate get() = !busy && !saving && vault != null
    val idleMinutes get() = idle.minutes
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf(documents.writeNotice(document))
        private set
    val hasUnsavedChanges get() = dirty || navigation.noteDraft?.changed == true || navigation.entry?.changed == true
    var keyRevision by mutableIntStateOf(0)
        private set
    var rememberKey by mutableStateOf(false)
        private set

    private fun expire() = lock(idle.minutes)

    fun touch() = vault == null || idle.touch()

    fun checkDeadline() = idle.checkDeadline()

    fun select(uri: Uri?, create: Boolean) {
        if (uri == null || busy || vault != null) return
        try {
            document = documents.select(uri)
            creating = create
            generation++
            notice = if (create) null else documents.writeNotice(document)
        } catch (_: Exception) {
            notice = SessionNotice(Ui.fileError, NoticeSeverity.Error)
        }
    }

    fun forgetRecent() {
        if (busy || vault != null || !hasRecentDocument) return
        val forgotten = documents.forgetRecent()
        hasRecentDocument = false
        if (forgotten != null && document?.uri == forgotten) {
            document = null
            creating = false
            generation++
        }
        notice = SessionNotice(Ui.recentCleared, NoticeSeverity.Info)
    }

    fun generatorText(): String {
        keyRevision
        return generatorKey.concatToString()
    }

    fun keyFingerprint(): String {
        keyRevision
        return try { fingerprint(generatorKey) } catch (_: VaultError) { Ui.invalidKey }
    }

    fun changeGeneratorKey(text: String) {
        if (vault == null || busy || checkDeadline()) return
        generatorKey.fill(ERASED)
        generatorKey = text.toCharArray()
        keyRevision++
        if (rememberKey) updateRemembered()
    }

    fun rememberGeneratorKey(enabled: Boolean) {
        if (vault == null || busy || checkDeadline()) return
        rememberKey = enabled
        updateRemembered()
    }

    private fun updateRemembered() {
        val current = vault ?: return
        val remembered = if (rememberKey) generatorText() else ""
        if (current.savedKey2 != remembered) {
            update(current.copy(savedKey2 = remembered), keyOnly = true)
        }
    }

    fun edit(change: (VaultData) -> VaultData): Boolean {
        if (busy || checkDeadline()) return false
        val current = vault ?: return false
        val updated = change(current)
        if (updated != current) update(updated)
        return vault != null
    }

    private fun update(data: VaultData, keyOnly: Boolean = false, save: Boolean = true) {
        val previous = vault?.settings ?: return
        vault = data
        val settings = data.settings
        saves.changed(data, !previous.autoSave && settings.autoSave, keyOnly)
        if (!savePaused) notice = null
        if (save) saves.request(checkNotNull(document), data, master)
        if (settings.clipboardClearSeconds != previous.clipboardClearSeconds) clipboard.configure(settings.clipboardClearSeconds)
        if (settings.idleLockMinutes != previous.idleLockMinutes) idle.configure(settings.idleLockMinutes)
    }

    fun typeNote(note: NoteNode, text: String) {
        if (busy || checkDeadline()) return
        val draft = navigation.noteDraft ?: NoteDraft(note).also { navigation.noteDraft = it }
        draft.text = text
        saves.deferNote(vault?.settings?.autoSave == true && draft.changed)
        if (pendingLock != null) commitNote()
    }

    fun commitNote(): Boolean {
        if (navigation.noteDraft == null) return true
        if (busy || checkDeadline() || vault == null) return false
        flushNote()
        return true
    }

    private fun flushNote(save: Boolean = true) {
        saves.deferNote(false)
        val draft = navigation.noteDraft ?: return
        navigation.noteDraft = null
        val data = vault ?: return
        if (draft.changed) {
            update(data.copy(notes = data.notes.replace(draft.original.copy(content = draft.text))), save = save)
        }
    }

    fun open(password: String, confirmation: String) {
        val target = document ?: return
        if (busy || vault != null || password.isEmpty()) return
        val create = creating
        if (create && password != confirmation) {
            notice = SessionNotice(Ui.mismatch, NoticeSeverity.Warning)
            return
        }
        run(password.toCharArray(), adoptKey = true, work = { key, active ->
            if (create) {
                val data = emptyVault()
                OpenedVault(data, documents.write(target, key, data, true, checkActive = active))
            } else documents.readRevision(target, key, active)
        }) { opened ->
            val data = opened.data
            saves.opened(opened)
            if (opened.recovered) notice = SessionNotice(Ui.recoveredDocument, NoticeSeverity.Warning)
            documents.clearWriteNotice(target)
            generatorKey.fill(ERASED)
            generatorKey = data.savedKey2.toCharArray()
            keyRevision++
            rememberKey = data.savedKey2.isNotEmpty()
            vault = data
            idle.configure(data.settings.idleLockMinutes)
            clipboard.configure(data.settings.clipboardClearSeconds)
            creating = false
            touch()
            documents.remember(target)
            hasRecentDocument = documents.hasRecent()
        }
    }

    fun save() {
        if (busy || !touch()) return
        val target = document ?: return
        flushNote(save = false)
        val data = vault ?: return
        notice = null
        saves.request(target, data, master, manual = true)
    }

    private fun saveFinished(result: SessionNotice?) {
        if (result != null) notice = result
        if (vault == null) {
            busy = false
            if (cleared) scope.cancel()
            return
        }
        val confirm = pendingLock
        pendingLock = null
        if (confirm != null && !savePaused) requestLock(confirm)
    }

    fun copy(value: String) {
        if (vault != null && touch()) clipboard.copy(value)
    }

    fun rotate(current: String, replacement: String, confirm: String): String? {
        if (!canRotate || checkDeadline()) return null
        if (!matchesMaster(current)) return Ui.wrongKey
        if (replacement.isEmpty()) return Ui.enterKey
        if (replacement != confirm) return Ui.mismatch
        if (matchesMaster(replacement)) return Ui.sameKey
        write(replacement)
        return null
    }

    private fun matchesMaster(text: String): Boolean {
        val candidate = text.toCharArray()
        return try {
            var difference = candidate.size xor master.size
            master.forEachIndexed { index, character ->
                difference = difference or (character.code xor candidate.getOrElse(index) { ERASED }.code)
            }
            difference == 0
        } finally {
            candidate.fill(ERASED)
        }
    }

    private fun write(replacement: String) {
        val target = document ?: return
        flushNote(save = false)
        val snapshot = vault ?: return
        val expectedRevision = saves.revision ?: return
        val writeCommit = VaultCommit(rotating = true)
        run(replacement.toCharArray(), adoptKey = true, writeCommit = writeCommit, work = { key, active ->
            documents.write(target, key, snapshot, false, expectedRevision, beforeCommit = writeCommit::begin, checkActive = active)
        }) { committed ->
            saves.rotated(snapshot, committed)
            notice = SessionNotice(Ui.rotated, NoticeSeverity.Success)
        }
    }

    fun generate(recipe: Recipe, derivation: Int, accept: (String) -> Unit) {
        if (vault == null || pendingLock != null || !commitNote()) return
        run(generatorKey.copyOf(), work = { key, _ ->
            generateSecret(key, recipe.label, recipe.login, recipe.version, recipe.mode, recipe.config, derivation)
        }, done = accept)
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    private fun <T> run(
        key: CharArray,
        adoptKey: Boolean = false,
        writeCommit: VaultCommit? = null,
        work: (CharArray, () -> Unit) -> T,
        done: (T) -> Unit,
    ) {
        if (busy || !touch()) {
            key.fill(ERASED)
            return
        }
        busy = true
        if (!savePaused) notice = null
        commit = writeCommit
        val started = generation
        job = scope.launch(Dispatchers.IO, start = CoroutineStart.ATOMIC) {
            var nextMaster: CharArray? = null
            val context = coroutineContext
            val active = { context.ensureActive() }
            val result = try {
                val value = vaultIo.withLock {
                    active()
                    work(key, active)
                }
                active()
                if (adoptKey) nextMaster = key.copyOf()
                Result.success(value)
            } catch (failure: Exception) {
                Result.failure(failure)
            } finally {
                key.fill(ERASED)
            }
            try {
                withContext(Dispatchers.Main.immediate) {
                    if (started == generation) checkDeadline()
                    if (started != generation && started != lockedCommit) return@withContext
                    try {
                        if (started == lockedCommit && writeCommit != null) {
                            val outcome = writeCommit.outcome(commitTimeout, result.exceptionOrNull())
                            notice = outcome
                            document?.let { documents.recordWriteNotice(it, outcome) }
                        } else {
                            val value = result.getOrThrow()
                            nextMaster?.let {
                                master.fill(ERASED)
                                master = it
                                nextMaster = null
                            }
                            done(value)
                        }
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (failure: Exception) {
                        if (writeCommit != null) saves.rotationFailed(failure)
                        val message = when (failure) {
                            is VaultError -> failure.message ?: Ui.fileError
                            is IllegalStateException -> if (failure.message == Ui.chooseEmpty) Ui.chooseEmpty else Ui.fileError
                            else -> Ui.fileError
                        }
                        notice = SessionNotice(message, NoticeSeverity.Error)
                    } finally {
                        busy = false
                        job = null
                        commit = null
                        lockedCommit = null
                        commitTimeout = null
                    }
                }
            } finally {
                nextMaster?.fill(ERASED)
            }
        }
    }

    fun requestLock(confirm: () -> Unit) {
        if (vault == null || checkDeadline() || busy) return
        flushNote()
        when {
            saving -> pendingLock = confirm
            hasUnsavedChanges -> confirm()
            else -> lock()
        }
    }

    fun lock() = lock(null)

    private fun lock(minutes: Int?) {
        if (lockedCommit != null || vault == null && saving) return
        pendingLock = null
        flushNote()
        val background = saves.detach(minutes)
        val activeCommit = commit
        if (activeCommit != null && !activeCommit.cancelPending()) {
            lockedCommit = generation
            commitTimeout = minutes
        }
        generation++
        idle.stop()
        if (lockedCommit == null) {
            job?.cancel()
            job = null
            commit = null
        }
        master.fill(ERASED)
        master = charArrayOf()
        generatorKey.fill(ERASED)
        generatorKey = charArrayOf()
        keyRevision++
        rememberKey = false
        vault = null
        navigation = WorkspaceState()
        busy = lockedCommit != null || saving
        notice = when {
            background != null -> background
            lockedCommit != null && activeCommit != null -> SessionNotice(activeCommit.finishing(minutes), NoticeSeverity.Info)
            activeCommit != null -> SessionNotice(Ui.cancelled(lockMessage(minutes), activeCommit.operation), NoticeSeverity.Info)
            minutes != null -> SessionNotice(Ui.timedOut(minutes), NoticeSeverity.Info)
            else -> null
        }
        clipboard.clear()
        clipboard.configure(CLIP_SECONDS)
    }

    override fun onCleared() {
        cleared = true
        lock()
        if (saving) return
        val pendingCommit = job
        if (pendingCommit == null) scope.cancel()
        else pendingCommit.invokeOnCompletion { scope.cancel() }
    }
}
