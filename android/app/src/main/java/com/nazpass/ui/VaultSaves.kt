package com.nazpass.ui

import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.Key2Profile
import com.nazpass.engine.VaultData
import com.nazpass.engine.VaultError
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

internal const val NOTEPAD_DEBOUNCE_MS = 1_600L
internal const val ERASED = '\u0000'
private const val INITIAL_VERSION = 0L
internal val vaultIo = Mutex()

private class Snapshot(val version: Long, data: VaultData, master: CharArray, var manual: Boolean) {
    val commit = VaultCommit(rotating = false)
    val key = master.copyOf()
    var data: VaultData? = data
        private set

    fun clear() {
        key.fill(ERASED)
        data = null
    }
}

internal class VaultSaves(
    private val documents: VaultDocuments,
    private val scope: CoroutineScope,
    flushNote: () -> Unit,
    private val checkDeadline: () -> Unit,
    private val finished: (SessionNotice?) -> Unit,
) {
    private val handler = Handler(Looper.getMainLooper())
    private val debounce = Runnable { flushNote() }
    private var version by mutableLongStateOf(INITIAL_VERSION)
    private var savedVersion by mutableLongStateOf(INITIAL_VERSION)
    private var lastVaultEdit = INITIAL_VERSION
    private var savedProfiles = emptyList<Key2Profile>()
    private var active by mutableStateOf<Snapshot?>(null)
    private var queued: Snapshot? = null
    private var worker: Job? = null
    private var detached = false
    private var timeoutMinutes: Int? = null
    var revision: ByteArray? = null
        private set
    var paused by mutableStateOf(false)
        private set
    val saving get() = active != null
    val dirty get() = version != savedVersion || paused

    fun opened(opened: OpenedVault) {
        revision = opened.revision
        savedProfiles = opened.data.key2Profiles
        if (opened.recovered) {
            version++
            lastVaultEdit = version
        }
    }

    fun rotated(data: VaultData, committed: ByteArray) {
        revision = committed
        savedProfiles = data.key2Profiles
        savedVersion = version
        paused = false
    }

    fun rotationFailed(failure: Exception) {
        if (failure is RestoredDocumentWrite) revision = failure.revision
        paused = true
    }

    fun deferNote(enabled: Boolean) {
        handler.removeCallbacks(debounce)
        if (enabled && !paused) handler.postDelayed(debounce, NOTEPAD_DEBOUNCE_MS)
    }

    fun changed(data: VaultData, reenabled: Boolean, keyOnly: Boolean = false) {
        version++
        if (!keyOnly) lastVaultEdit = version
        if (reenabled) paused = false
        if (!data.settings.autoSave) {
            deferNote(false)
            if (queued?.manual == false) replaceQueue(null)
        }
        if (keyOnly && !saving && lastVaultEdit <= savedVersion && data.key2Profiles == savedProfiles) {
            savedVersion = version
        }
    }

    fun request(target: Document, data: VaultData, master: CharArray, manual: Boolean = false) {
        if (manual) paused = false
        else if (!data.settings.autoSave || paused || !dirty) return
        if (active?.version == version) return
        if (queued?.version == version) {
            if (manual) queued?.manual = true
            return
        }
        val next = Snapshot(version, data, master, manual)
        if (saving) replaceQueue(next) else start(target, next)
    }

    private fun replaceQueue(next: Snapshot?) {
        queued?.clear()
        queued = next
    }

    private fun start(target: Document, write: Snapshot) {
        val expected = checkNotNull(revision)
        active = write
        worker = scope.launch {
            try {
                val result = runCatching {
                    withContext(Dispatchers.IO) {
                        vaultIo.withLock {
                            documents.write(target, write.key, checkNotNull(write.data), false, expected,
                                beforeCommit = write.commit::begin, checkActive = { ensureActive() })
                        }
                    }
                }
                if (active !== write) return@launch
                checkDeadline()
                if (active !== write) return@launch
                worker = null
                active = null
                val failure = result.exceptionOrNull()
                if (failure == null) {
                    revision = result.getOrThrow()
                    savedVersion = write.version
                    if (!detached) savedProfiles = checkNotNull(write.data).key2Profiles
                    val next = queued
                    queued = null
                    if (next != null) {
                        start(target, next)
                        return@launch
                    }
                } else {
                    replaceQueue(null)
                    deferNote(false)
                    if (failure is RestoredDocumentWrite) revision = failure.revision
                    paused = true
                }
                if (detached) {
                    val outcome = write.commit.outcome(timeoutMinutes, failure)
                    reset()
                    documents.recordWriteNotice(target, outcome)
                    finished(outcome)
                } else if (failure != null) {
                    finished(SessionNotice((failure as? VaultError)?.message ?: Ui.fileError, NoticeSeverity.Error))
                } else {
                    finished(if (write.manual && !dirty) SessionNotice(Ui.vaultSaved, NoticeSeverity.Success) else null)
                }
            } finally {
                write.clear()
            }
        }
    }

    fun detach(minutes: Int?): SessionNotice? {
        deferNote(false)
        val write = active
        if (write == null) {
            reset()
            return null
        }
        if (write.manual && write.data?.settings?.autoSave == false && queued == null && write.commit.cancelPending()) {
            active = null
            worker?.cancel()
            worker = null
            reset()
            return SessionNotice(Ui.cancelled(lockMessage(minutes), write.commit.operation), NoticeSeverity.Info)
        }
        detached = true
        timeoutMinutes = minutes
        savedProfiles = emptyList()
        return SessionNotice(write.commit.finishing(minutes), NoticeSeverity.Info)
    }

    private fun reset() {
        detached = false
        timeoutMinutes = null
        revision = null
        savedProfiles = emptyList()
        savedVersion = INITIAL_VERSION
        version = INITIAL_VERSION
        lastVaultEdit = INITIAL_VERSION
        paused = false
    }
}
