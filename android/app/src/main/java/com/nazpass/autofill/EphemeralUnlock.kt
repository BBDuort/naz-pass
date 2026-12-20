package com.nazpass.autofill

import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.AccountNode
import com.nazpass.engine.INCORRECT_VAULT_KEY
import com.nazpass.engine.VaultError
import com.nazpass.engine.VaultSettings
import com.nazpass.engine.uriMatches
import com.nazpass.ui.*
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.withLock

internal class AccountRow(val index: Int, val label: String, val identifier: String, val matched: Boolean)

private class Candidate(val account: AccountNode, val matched: Boolean)

internal class EphemeralUnlock(
    private val documents: VaultDocuments,
    store: QuickUnlockStore,
    private val host: BiometricHost,
    private val target: String?,
    val review: SaveReview? = null,
    expired: () -> Unit,
) {
    private val idle = IdleTimer(expired)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var accounts = emptyList<Candidate>()
    private var commit: VaultCommit? = null
    val quick = QuickUnlock(store)
    val gateTheme = documents.gateTheme()
    var document by mutableStateOf(documents.recent())
        private set
    private val typedKey = SecretInput()
    val master get() = typedKey.text
    var query by mutableStateOf("")
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var unlocked by mutableStateOf(false)
        private set
    var settings by mutableStateOf<VaultSettings?>(null)
        private set
    var closed by mutableStateOf(false)
        private set

    init {
        quick.attach(host, document)
        idle.touch()
    }

    fun touch() = !closed && idle.touch()

    fun select(uri: Uri) {
        if (!touch() || busy || unlocked || quick.prompting) return
        typedKey.clear()
        try {
            val selected = documents.select(uri)
            if (selected.uri != document?.uri && quick.enabled) quick.disable()
            documents.remember(selected)
            document = selected
            quick.refresh(selected)
            error = null
        } catch (_: Exception) {
            error = Ui.fileError
        }
    }

    fun typeKey(value: String) {
        if (touch() && !busy && !unlocked && !quick.prompting) typedKey.replace(value)
    }

    fun unlock() {
        val selected = document ?: return
        if (!touch() || busy || unlocked || quick.prompting || master.isEmpty()) return
        val key = master.toCharArray()
        typedKey.clear()
        read(selected, key, biometric = false)
    }

    fun authenticate() {
        val selected = document ?: return
        if (!touch() || busy || unlocked || quick.prompting || documents.recent() != selected) return
        typedKey.clear()
        quick.unlock(selected, valid = {
            touch() && !busy && !unlocked && document == selected && documents.recent() == selected
        }) { read(selected, it.copyOf(), biometric = true) }
    }

    private fun read(selected: Document, key: CharArray, biometric: Boolean) {
        busy = true
        error = null
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            try {
                val (opened, candidates) = withContext(Dispatchers.IO) {
                    val vault = vaultIo.withLock {
                        try {
                            documents.readRevision(selected, key) { ensureActive() }
                        } finally {
                            if (review == null) key.fill(ERASED)
                        }
                    }
                    ensureActive()
                    val choices = vault.data.accounts.locationIndex().values.mapNotNull {
                        ensureActive()
                        val account = it.node as? AccountNode ?: return@mapNotNull null
                        val matched = target != null && account.uris.any { uri -> uriMatches(uri, target) }
                        if (review != null && !matched) return@mapNotNull null
                        Candidate(account, matched)
                    }
                    vault to choices.sortedByDescending { it.matched }
                }
                if (!touch()) return@launch
                idle.configure(opened.data.settings.idleLockMinutes)
                settings = opened.data.settings
                if (review == null) accounts = candidates else {
                    review.open(opened, key, candidates.map { it.account })
                    if (opened.recovered) error = Ui.recoveredDocument
                }
                unlocked = true
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                if (failure is VaultError && failure.message == INCORRECT_VAULT_KEY) {
                    if (biometric) quick.disable(Ui.biometricReset)
                    error = INCORRECT_VAULT_KEY
                } else error = Ui.fileError
            } finally {
                key.fill(ERASED)
                busy = false
            }
        }
    }

    fun save(finish: () -> Unit) {
        val draft = review ?: return
        val selected = document ?: return
        if (!touch() || !unlocked || busy || draft.validation != null || draft.needsConfirmation) return
        val updated = draft.updated()
        val revision = draft.revision
        val key = draft.copyKey()
        val write = VaultCommit(rotating = false)
        commit = write
        busy = true
        error = null
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            val failure = try {
                withContext(Dispatchers.IO) {
                    vaultIo.withLock {
                        documents.write(selected, key, updated, creating = false, expectedRevision = revision,
                            beforeCommit = {
                                key.fill(ERASED)
                                write.begin()
                            }, checkActive = { ensureActive() })
                    }
                }
                null
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Exception) {
                failure
            } finally {
                key.fill(ERASED)
                commit = null
                busy = false
            }
            if (closed || idle.checkDeadline()) {
                documents.recordWriteNotice(selected, write.outcome(null, failure))
                scope.cancel()
            } else if (failure == null) {
                close()
                finish()
            } else {
                if (failure is RestoredDocumentWrite) draft.restored(failure.revision)
                error = (failure as? VaultError)?.message ?: Ui.fileError
            }
        }
    }

    fun search(text: String) {
        if (touch() && unlocked) {
            query = text
            error = null
        }
    }

    fun clearError() {
        if (touch() && unlocked) error = null
    }

    fun rows(): List<AccountRow> {
        val folded = query.trim().caseFold()
        return accounts.mapIndexedNotNull { index, candidate ->
            val account = candidate.account
            if (folded.isEmpty() || account.matchesFoldedQuery(folded)) {
                AccountRow(index, account.label, account.identifier, candidate.matched)
            } else null
        }
    }

    fun choose(index: Int, mode: FillMode? = null, deliver: (AccountNode) -> Unit) {
        if (!touch() || !unlocked) return
        val account = accounts.getOrNull(index)?.account ?: return
        if (mode == FillMode.Identifier && account.identifier.isEmpty()) {
            error = Ui.emptyLoginError
            return
        }
        if (mode == FillMode.Password && account.password.isEmpty()) {
            error = Ui.emptyPasswordError
            return
        }
        error = null
        close()
        deliver(account)
    }

    fun close() {
        if (closed) return
        closed = true
        review?.clear()
        accounts = emptyList()
        settings = null
        unlocked = false
        typedKey.clear()
        query = ""
        idle.stop()
        if (commit?.cancelPending() != false) scope.cancel()
        quick.detach(host)
    }
}
