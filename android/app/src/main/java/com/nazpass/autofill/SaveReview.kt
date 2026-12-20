package com.nazpass.autofill

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.*
import com.nazpass.ui.*

internal class SaveReview(submission: Submission) {
    val origin = submission.target
    private val destination = requireNotNull(normalizeUri(origin))
    private val login = SecretInput(submission.identifier.concatToString())
    private val secret = SecretInput(submission.password.concatToString())
    private var opened: OpenedVault? = null
    private var candidates = emptyList<AccountNode>()
    private var key = charArrayOf()
    private var editedLabel by mutableStateOf<String?>(null)
    private var confirmed by mutableStateOf<String?>(null)
    var matches by mutableStateOf(emptyList<AccountNode>())
        private set
    var selected by mutableStateOf<AccountNode?>(null)
        private set
    var target by mutableStateOf(origin)
        private set
    val label get() = editedLabel ?: selected?.label?.takeIf(::nameHasText) ?: destination.host
    val identifier get() = login.text
    val password get() = secret.text
    val converting get() = selected?.mode?.let { it != MANUAL } == true
    val needsConfirmation get() = converting && confirmed != selected?.id
    val validation: String? get() = when {
        !nameHasText(label) -> Ui.saveLabelRequired
        password.isEmpty() -> Ui.savePasswordRequired
        normalizeUri(target) != destination -> Ui.saveOriginRequired
        listOf(label, identifier, password).any { !Charsets.UTF_8.newEncoder().canEncode(it) } -> Ui.invalidSaveText
        else -> null
    }

    init {
        submission.clear()
    }

    fun open(vault: OpenedVault, master: CharArray, matchingOrigin: List<AccountNode>) {
        check(opened == null)
        opened = vault
        candidates = matchingOrigin
        key = master.copyOf()
        matchAccounts()
    }

    private fun matchAccounts() {
        val folded = identifier.trim().caseFold()
        matches = candidates.filter { it.identifier.trim().caseFold() == folded }
        select(matches.singleOrNull()?.takeIf { it.mode == MANUAL && folded.isNotEmpty() })
    }

    fun select(account: AccountNode?) {
        require(account == null || matches.any { it === account })
        selected = account
        confirmed = null
    }

    fun confirmConversion(id: String) {
        if (converting && selected?.id == id) confirmed = id
    }

    fun editLabel(value: String) {
        editedLabel = value
        confirmed = null
    }

    fun editIdentifier(value: String) {
        login.replace(value)
        matchAccounts()
    }

    fun editPassword(value: String) {
        secret.replace(value)
        confirmed = null
    }

    fun editTarget(value: String) {
        target = value
        confirmed = null
    }

    fun updated(): VaultData {
        val data = checkNotNull(opened).data
        check(validation == null && !needsConfirmation)
        val existing = selected
        if (existing == null) {
            val (vault, folder) = data.ensureAutoSavedFolder()
            val entry = AccountNode(newId(), label, identifier.trim(), mode = MANUAL, config = emptyMap(),
                password = password, uris = listOf(target))
            return vault.copy(accounts = vault.accounts.put(folder.id, entry))
        }
        val uris = if (existing.uris.any { uriMatches(it, target) }) existing.uris else existing.uris + target
        val entry = existing.copy(label = label, identifier = identifier.trim(), password = password, uris = uris)
        val manual = if (entry.mode == MANUAL) entry else entry.copy(
            mode = MANUAL, config = entry.config - DEFAULTS.getValue(entry.mode).keys,
            derivation = LEGACY_DERIVATION, explicitLegacyDerivation = false, key2ProfileId = "", customKey2 = "",
        )
        return data.copy(accounts = data.accounts.replace(manual))
    }

    fun copyKey() = key.copyOf()
    val revision get() = checkNotNull(opened).revision

    fun restored(revision: ByteArray) {
        opened = opened?.copy(revision = revision)
    }

    fun clear() {
        key.fill(ERASED)
        opened = null
        candidates = emptyList()
        matches = emptyList()
        select(null)
        login.clear()
        secret.clear()
        editedLabel = ""
        target = ""
    }
}
