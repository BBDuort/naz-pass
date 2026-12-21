package com.nazpass.ui

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import com.nazpass.engine.DEFAULT_PROTECT_SCREENSHOTS
import com.nazpass.engine.INCORRECT_VAULT_KEY
import com.nazpass.engine.NoteNode
import com.nazpass.engine.THEME_CARBON
import com.nazpass.engine.THEME_CLEAN_LIGHT
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import com.nazpass.engine.emptyVault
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
import kotlinx.coroutines.job
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.nio.CharBuffer

internal enum class NoticeSeverity { Info, Warning, Error, Success }

internal data class SessionNotice(val message: String, val severity: NoticeSeverity)

internal class VaultSession @JvmOverloads constructor(
    application: Application,
    quickUnlockStore: QuickUnlockStore = QuickUnlockStore(application),
) : AndroidViewModel(application) {
    private val documents = VaultDocuments(application)
    val quickUnlock = QuickUnlock(quickUnlockStore)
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
    private var screenshotProtectionObserver: ((Boolean) -> Unit)? = null
    private fun newNavigation() = WorkspaceState { clipboard.clearSource(EDITOR_PASSWORD_SOURCE) }
    var navigation = newNavigation()
        private set

    var errorTick by mutableIntStateOf(0)
        private set
    var generation by mutableIntStateOf(0)
        private set
    var document by mutableStateOf(documents.recent())
        private set
    var hasRecentDocument by mutableStateOf(documents.hasRecent())
        private set
    var creating by mutableStateOf(false)
        private set
    private var vaultState by mutableStateOf<VaultData?>(null)
    val vault: VaultData? get() = vaultState
    val protectScreenshots: Boolean get() = vaultState?.settings?.protectScreenshots ?: DEFAULT_PROTECT_SCREENSHOTS
    var gateTheme by mutableStateOf(documents.gateTheme())
        private set
    val dirty get() = saves.dirty
    val saving get() = saves.saving
    val savePaused get() = saves.paused
    val canRotate get() = !busy && !saving && vault != null && navigation.entry?.generating != true
    val idleMinutes get() = idle.minutes
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf(documents.writeNotice(document))
        private set
    private val themeDraftPending get() = vault?.settings?.let { settings ->
        navigation.themeDraft.input?.colors?.let { settings.withColors(it) != settings }
    } == true
    val hasUnsavedChanges get() = dirty || navigation.noteDraft?.changed == true || navigation.entry?.changed == true || themeDraftPending

    fun observeScreenshotProtection(observer: (Boolean) -> Unit) {
        screenshotProtectionObserver = observer
        observer(protectScreenshots)
    }

    fun clearScreenshotProtectionObserver(observer: (Boolean) -> Unit) {
        if (screenshotProtectionObserver === observer) screenshotProtectionObserver = null
    }

    private fun setVault(data: VaultData?) {
        vaultState = data
        screenshotProtectionObserver?.invoke(protectScreenshots)
    }

    fun toggleGateTheme() {
        val next = if (gateTheme == THEME_CARBON) THEME_CLEAN_LIGHT else THEME_CARBON
        gateTheme = documents.saveGateTheme(next)
    }

    private fun expire() = lock(idle.minutes)

    fun touch() = vault == null || idle.touch()

    fun checkDeadline() = idle.checkDeadline()

    fun select(uri: Uri?, create: Boolean) {
        if (uri == null || busy || vault != null) return
        try {
            val selected = documents.select(uri)
            quickUnlock.cancel()
            if (create || (document != null && document?.uri != selected.uri)) quickUnlock.disable()
            document = selected
            quickUnlock.refresh(selected)
            creating = create
            generation++
            notice = if (create) null else documents.writeNotice(document)
        } catch (_: Exception) {
            errorTick++
            notice = SessionNotice(Ui.fileError, NoticeSeverity.Error)
        }
    }

    fun forgetRecent() {
        if (busy || vault != null || !hasRecentDocument) return
        quickUnlock.disable()
        val forgotten = documents.forgetRecent()
        hasRecentDocument = false
        if (forgotten != null && document?.uri == forgotten) {
            document = null
            creating = false
            generation++
        }
        notice = SessionNotice(Ui.recentCleared, NoticeSeverity.Info)
    }

    fun edit(change: (VaultData) -> VaultData): Boolean {
        if (busy || checkDeadline()) return false
        val current = vault ?: return false
        val updated = change(current)
        if (updated != current) update(updated)
        return vault != null
    }

    private fun update(data: VaultData, save: Boolean = true) {
        val current = vault ?: return
        val previous = current.settings
        if (current.key2Profiles != data.key2Profiles) navigation.entry?.keys?.sync(data.key2Profiles)
        setVault(data)
        val settings = data.settings
        saves.changed(data, !previous.autoSave && settings.autoSave)
        if (!savePaused) notice = null
        if (save) saves.request(checkNotNull(document), data, master)
        if (settings.clipboardClearSeconds != previous.clipboardClearSeconds) clipboard.configure(settings.clipboardClearSeconds)
        if (settings.idleLockMinutes != previous.idleLockMinutes) idle.configure(settings.idleLockMinutes)
    }

    fun typeNote(note: NoteNode, text: String) {
        if (busy || checkDeadline() || vault == null) return
        val draft = navigation.draftFor(note)
        draft.edit(text)
        noteChanged(draft)
    }

    fun stepNote(forward: Boolean) {
        if (busy || checkDeadline() || vault == null || navigation.tab != WorkspaceTab.Notepad) return
        val draft = navigation.noteDraft ?: return
        if (navigation.notes.selected == draft.id && draft.step(forward)) noteChanged(draft)
    }

    private fun noteChanged(draft: NoteDraft) {
        saves.deferNote(vault?.settings?.autoSave == true && draft.changed)
        if (pendingLock != null) commitNote()
    }

    fun commitNote(): Boolean {
        if (navigation.noteDraft == null) return true
        if (busy || checkDeadline() || vault == null) return false
        flushNote()
        return true
    }

    private fun flushTheme(save: Boolean = true) {
        val draft = navigation.themeDraft
        val colors = draft.input?.colors ?: return
        val data = vault ?: return
        val next = data.settings.withColors(colors)
        if (next != data.settings) update(data.copy(settings = next), save = save)
        draft.clear()
    }

    private fun flushNote(save: Boolean = true) {
        saves.deferNote(false)
        val draft = navigation.noteDraft ?: return
        val data = vault ?: return
        if (draft.changed) {
            val note = data.notes.locationIndex()[draft.id]?.node as? NoteNode ?: return
            update(data.copy(notes = data.notes.replace(note.copy(content = draft.text))), save = save)
            draft.markCommitted()
        }
    }

    fun warn(message: String) {
        if (vault != null && !checkDeadline()) notice = SessionNotice(message, NoticeSeverity.Warning)
    }

    fun open(password: String, confirmation: String) {
        val target = document ?: return
        if (busy || vault != null || password.isEmpty()) return
        val create = creating
        if (create && password != confirmation) {
            errorTick++
            notice = SessionNotice(Ui.mismatch, NoticeSeverity.Warning)
            return
        }
        quickUnlock.cancel()
        open(target, password.toCharArray(), create, biometric = false)
    }

    fun enrollBiometrics() {
        val target = document ?: return
        val started = generation
        quickUnlock.enroll(target, valid = {
            !checkDeadline() && !busy && vault != null && started == generation && document == target
        }) { master }
    }

    fun unlockWithBiometrics() {
        val target = document ?: return
        val started = generation
        quickUnlock.unlock(target, valid = {
            !busy && vault == null && !creating && started == generation && document == target
        }) { key -> open(target, key.copyOf(), create = false, biometric = true) }
    }

    private fun open(target: Document, password: CharArray, create: Boolean, biometric: Boolean) {
        run(password, biometric = biometric, work = { key, active ->
            if (create) {
                val data = emptyVault()
                OpenedVault(data, documents.write(target, key, data, true, checkActive = active))
            } else documents.readRevision(target, key, active)
        }) { opened ->
            val data = opened.data
            saves.opened(opened)
            if (opened.recovered) notice = SessionNotice(Ui.recoveredDocument, NoticeSeverity.Warning)
            documents.clearWriteNotice(target)
            setVault(data)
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
        flushTheme(save = false)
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

    fun copy(value: String, sourceKey: String? = null): Boolean {
        if (value.isEmpty() || vault == null || !touch()) return false
        clipboard.copy(value, sourceKey)
        return true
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
        flushTheme(save = false)
        flushNote(save = false)
        val snapshot = vault ?: return
        val expectedRevision = saves.revision ?: return
        quickUnlock.cancel()
        val writeCommit = VaultCommit(rotating = true)
        run(replacement.toCharArray(), writeCommit = writeCommit, work = { key, active ->
            documents.write(target, key, snapshot, false, expectedRevision, beforeCommit = writeCommit::begin, checkActive = active)
        }) { committed ->
            saves.rotated(committed)
            notice = SessionNotice(Ui.rotated, NoticeSeverity.Success)
        }
    }

    fun generate(draft: EntryDraft, key: CharArray, save: (() -> Unit)? = null) {
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            val request = coroutineContext.job
            val recipe = draft.recipe
            val derivation = draft.generationDerivation
            val password = try {
                ensureActive()
                if (vault == null || busy || pendingLock != null || navigation.entry !== draft ||
                    navigation.tab != WorkspaceTab.Accounts || draft.manual || !draft.versionValid ||
                    draft.numericError != null || key.isEmpty() ||
                    !draft.keys.resolved.contentEquals(CharBuffer.wrap(key)) || !touch()) return@launch
                if (!savePaused) notice = null
                draft.startGeneration(request)
                withContext(Dispatchers.Default) {
                    generateSecret(key, recipe.label, recipe.login, recipe.version, recipe.mode, recipe.config, derivation)
                }
            } catch (failure: VaultError) {
                ensureActive()
                errorTick++
                notice = SessionNotice(failure.message ?: Ui.invalidKey, NoticeSeverity.Error)
                return@launch
            } finally {
                key.fill(ERASED)
                draft.finishGeneration(request)
            }
            ensureActive()
            if (checkDeadline() || navigation.entry !== draft || draft.recipe != recipe) return@launch
            draft.generated(password)
            save?.invoke()
        }
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    private fun <T> run(
        key: CharArray,
        writeCommit: VaultCommit? = null,
        biometric: Boolean = false,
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
                nextMaster = key.copyOf()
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
                        if (writeCommit != null && result.isSuccess) quickUnlock.disable()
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
                        if (biometric && failure is VaultError && failure.message == INCORRECT_VAULT_KEY) {
                            quickUnlock.disable(Ui.biometricReset)
                        }
                        if (writeCommit != null) saves.rotationFailed(failure)
                        val message = when (failure) {
                            is VaultError -> failure.message ?: Ui.fileError
                            is IllegalStateException -> if (failure.message == Ui.chooseEmpty) Ui.chooseEmpty else Ui.fileError
                            else -> Ui.fileError
                        }
                        errorTick++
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
        navigation.drag.cancel()
        navigation.entry?.cancelGeneration()
        flushTheme()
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
        flushTheme()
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
        navigation.clear()
        setVault(null)
        navigation = newNavigation()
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
        quickUnlock.cancel()
    }

    override fun onCleared() {
        cleared = true
        lock()
        clipboard.dispose()
        if (saving) return
        val pendingCommit = job
        if (pendingCommit == null) scope.cancel()
        else pendingCommit.invokeOnCompletion { scope.cancel() }
    }
}
