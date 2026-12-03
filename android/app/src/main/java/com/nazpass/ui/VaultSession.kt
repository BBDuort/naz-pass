package com.nazpass.ui

import android.app.Application
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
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
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.util.concurrent.atomic.AtomicReference

private const val IDLE_MINUTES = 5L
private const val SECONDS_PER_MINUTE = 60L
internal const val IDLE_TIMEOUT = IDLE_MINUTES * SECONDS_PER_MINUTE * SECOND
private enum class RotationPhase { Pending, Committing, Cancelled }

private const val ERASED = '\u0000'

internal enum class NoticeSeverity { Info, Warning, Error, Success }

internal data class SessionNotice(val message: String, val severity: NoticeSeverity)

internal class VaultSession(application: Application) : AndroidViewModel(application) {
    private val documents = VaultDocuments(application)
    val clipboard = SecretClipboard(application)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val handler = Handler(Looper.getMainLooper())
    private val timeout = Runnable { checkDeadline() }
    private var deadline: Long? = null
    private var job: Job? = null
    private var rotation: AtomicReference<RotationPhase>? = null
    private var lockedRotation: Int? = null
    private var rotationTimedOut = false
    private var revision: ByteArray? = null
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
    var dirty by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf(documents.rotationNotice(document))
        private set
    val hasUnsavedChanges get() = dirty || navigation.noteDraft?.changed == true || navigation.entry?.changed == true
    var keyRevision by mutableIntStateOf(0)
        private set
    var rememberKey by mutableStateOf(false)
        private set

    fun touch(): Boolean {
        if (vault == null) return true
        if (checkDeadline()) return false
        deadline = SystemClock.elapsedRealtime() + IDLE_TIMEOUT
        handler.removeCallbacks(timeout)
        handler.postDelayed(timeout, IDLE_TIMEOUT)
        return true
    }

    fun checkDeadline(): Boolean {
        val expires = deadline ?: return false
        if (vault == null || SystemClock.elapsedRealtime() < expires) return false
        lock(timedOut = true)
        return true
    }

    fun select(uri: Uri?, create: Boolean) {
        if (uri == null || busy || vault != null) return
        try {
            document = documents.select(uri)
            creating = create
            generation++
            notice = if (create) null else documents.rotationNotice(document)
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
        edit { it.copy(savedKey2 = if (rememberKey) generatorText() else "") }
    }

    fun edit(change: (VaultData) -> VaultData): Boolean {
        val current = vault ?: return false
        if (busy || checkDeadline()) return false
        val updated = change(current)
        if (updated != current) {
            vault = updated
            dirty = true
            notice = null
        }
        return true
    }

    fun commitNote(): Boolean {
        val draft = navigation.noteDraft ?: return true
        val committed = edit { data ->
            if (draft.changed) data.copy(notes = data.notes.replace(draft.original.copy(content = draft.text))) else data
        }
        if (committed) navigation.noteDraft = null
        return committed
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
            revision = opened.revision
            dirty = opened.recovered
            if (opened.recovered) notice = SessionNotice(Ui.recoveredDocument, NoticeSeverity.Warning)
            documents.clearRotationNotice(target)
            generatorKey.fill(ERASED)
            generatorKey = data.savedKey2.toCharArray()
            keyRevision++
            rememberKey = data.savedKey2.isNotEmpty()
            vault = data
            creating = false
            touch()
            documents.remember(target)
            hasRecentDocument = documents.hasRecent()
        }
    }

    fun save() = write(null)

    fun copy(value: String) {
        if (vault != null && touch()) clipboard.copy(value)
    }

    fun rotate(current: String, replacement: String, confirm: String): String? {
        if (vault == null || busy || checkDeadline()) return null
        val typed = current.toCharArray()
        val correct = try { typed.contentEquals(master) } finally { typed.fill(ERASED) }
        if (!correct) return Ui.wrongKey
        if (replacement.isEmpty()) return Ui.enterKey
        if (replacement != confirm) return Ui.mismatch
        write(replacement)
        return null
    }

    private fun write(replacement: String?) {
        val target = document ?: return
        if (!commitNote()) return
        val snapshot = vault ?: return
        val replacingKey = replacement != null
        val expectedRevision = revision ?: return
        val phase = if (replacingKey) AtomicReference(RotationPhase.Pending) else null
        run(replacement?.toCharArray() ?: master.copyOf(), adoptKey = replacingKey, rotationPhase = phase, work = { key, active ->
            documents.write(target, key, snapshot, false, expectedRevision, beforeCommit = {
                if (phase != null && !phase.compareAndSet(RotationPhase.Pending, RotationPhase.Committing)) {
                    throw CancellationException()
                }
            }, checkActive = active)
        }) { committed ->
            revision = committed
            dirty = false
            notice = SessionNotice(if (replacingKey) Ui.rotated else Ui.vaultSaved, NoticeSeverity.Success)
        }
    }

    fun generate(recipe: Recipe, derivation: Int, accept: (String) -> Unit) {
        if (vault == null) return
        run(generatorKey.copyOf(), work = { key, _ ->
            generateSecret(key, recipe.label, recipe.login, recipe.version, recipe.mode, recipe.config, derivation)
        }, done = accept)
    }

    @OptIn(ExperimentalCoroutinesApi::class)
    private fun <T> run(
        key: CharArray,
        adoptKey: Boolean = false,
        rotationPhase: AtomicReference<RotationPhase>? = null,
        work: (CharArray, () -> Unit) -> T,
        done: (T) -> Unit,
    ) {
        if (busy || !touch()) {
            key.fill(ERASED)
            return
        }
        busy = true
        notice = null
        rotation = rotationPhase
        val started = generation
        job = scope.launch(Dispatchers.IO, start = CoroutineStart.ATOMIC) {
            var nextMaster: CharArray? = null
            val context = coroutineContext
            val active = { context.ensureActive() }
            val result = try {
                val value = io.withLock {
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
                    if (started != generation && started != lockedRotation) return@withContext
                    try {
                        if (started == lockedRotation) {
                            val failure = result.exceptionOrNull()
                            val unverified = failure is VaultError && failure.message in setOf(Ui.documentRestoreFailed, Ui.documentChanged)
                            val message = if (rotationTimedOut) {
                                when {
                                    failure == null -> Ui.timedOutRotated
                                    unverified -> Ui.timedOutRotationUnverified
                                    else -> Ui.timedOutRotationFailed
                                }
                            } else {
                                when {
                                    failure == null -> Ui.lockedRotated
                                    unverified -> Ui.lockedRotationUnverified
                                    else -> Ui.lockedRotationFailed
                                }
                            }
                            val outcome = SessionNotice(message, if (failure == null) NoticeSeverity.Success else NoticeSeverity.Error)
                            notice = outcome
                            document?.let { documents.recordRotation(it, outcome) }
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
                        val message = when (failure) {
                            is VaultError -> failure.message ?: Ui.fileError
                            is IllegalStateException -> if (failure.message == Ui.chooseEmpty) Ui.chooseEmpty else Ui.fileError
                            else -> Ui.fileError
                        }
                        notice = SessionNotice(message, NoticeSeverity.Error)
                    } finally {
                        busy = false
                        job = null
                        rotation = null
                        lockedRotation = null
                        rotationTimedOut = false
                    }
                }
            } finally {
                nextMaster?.fill(ERASED)
            }
        }
    }

    fun requestLock(confirm: () -> Unit) {
        if (vault == null || busy || checkDeadline()) return
        if (hasUnsavedChanges) confirm() else lock()
    }

    fun lock() = lock(timedOut = false)

    private fun lock(timedOut: Boolean) {
        val phase = rotation
        if (lockedRotation == null && phase != null &&
            !phase.compareAndSet(RotationPhase.Pending, RotationPhase.Cancelled) &&
            phase.get() == RotationPhase.Committing) {
            lockedRotation = generation
            rotationTimedOut = timedOut
        }
        val finishingRotation = lockedRotation != null
        generation++
        handler.removeCallbacks(timeout)
        deadline = null
        if (!finishingRotation) {
            job?.cancel()
            job = null
            rotation = null
        }
        master.fill(ERASED)
        generatorKey.fill(ERASED)
        generatorKey = charArrayOf()
        keyRevision++
        rememberKey = false
        vault = null
        revision = null
        navigation = WorkspaceState()
        dirty = false
        busy = finishingRotation
        notice = when {
            finishingRotation -> SessionNotice(if (rotationTimedOut) Ui.timedOutRotating else Ui.lockedRotating, NoticeSeverity.Info)
            timedOut -> SessionNotice(Ui.timedOut, NoticeSeverity.Info)
            else -> null
        }
        clipboard.clear()
    }

    override fun onCleared() {
        lock()
        val pendingRotation = job
        if (pendingRotation == null) scope.cancel()
        else pendingRotation.invokeOnCompletion { scope.cancel() }
    }

    private companion object {
        val io = Mutex()
    }
}
