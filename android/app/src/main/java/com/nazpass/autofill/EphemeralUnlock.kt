package com.nazpass.autofill

import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.AccountNode
import com.nazpass.engine.INCORRECT_VAULT_KEY
import com.nazpass.engine.VaultError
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
    expired: () -> Unit,
) {
    private val idle = IdleTimer(expired)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var accounts = emptyList<Candidate>()
    val quick = QuickUnlock(store)
    val gateTheme = documents.gateTheme()
    var document by mutableStateOf(documents.recent())
        private set
    var master by mutableStateOf("")
        private set
    var query by mutableStateOf("")
        private set
    var error by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var unlocked by mutableStateOf(false)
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
        master = ""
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
        if (touch() && !busy && !unlocked && !quick.prompting) master = value
    }

    fun unlock() {
        val selected = document ?: return
        if (!touch() || busy || unlocked || quick.prompting || master.isEmpty()) return
        val key = master.toCharArray()
        master = ""
        read(selected, key, biometric = false)
    }

    fun authenticate() {
        val selected = document ?: return
        if (!touch() || busy || unlocked || quick.prompting || documents.recent() != selected) return
        master = ""
        quick.unlock(selected, valid = {
            touch() && !busy && !unlocked && document == selected && documents.recent() == selected
        }) { read(selected, it.copyOf(), biometric = true) }
    }

    private fun read(selected: Document, key: CharArray, biometric: Boolean) {
        busy = true
        error = null
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            try {
                val (minutes, candidates) = withContext(Dispatchers.IO) {
                    val data = vaultIo.withLock {
                        try {
                            documents.readRevision(selected, key) { ensureActive() }.data
                        } finally {
                            key.fill(ERASED)
                        }
                    }
                    ensureActive()
                    val choices = data.accounts.locationIndex().values.mapNotNull {
                        ensureActive()
                        val account = it.node as? AccountNode ?: return@mapNotNull null
                        Candidate(account, target != null && account.uris.any { uri -> uriMatches(uri, target) })
                    }
                    data.settings.idleLockMinutes to choices.sortedByDescending { it.matched }
                }
                if (!touch()) return@launch
                idle.configure(minutes)
                accounts = candidates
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

    fun search(text: String) {
        if (touch() && unlocked) query = text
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

    fun choose(index: Int, deliver: (AccountNode) -> Unit) {
        if (!touch() || !unlocked) return
        val account = accounts.getOrNull(index)?.account ?: return
        close()
        deliver(account)
    }

    fun close() {
        if (closed) return
        closed = true
        accounts = emptyList()
        unlocked = false
        master = ""
        query = ""
        idle.stop()
        scope.cancel()
        quick.detach(host)
    }
}
