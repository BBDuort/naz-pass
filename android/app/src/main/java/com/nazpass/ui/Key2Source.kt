package com.nazpass.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.nazpass.engine.*

internal class SecretInput(initial: String = "") {
    private var buffer by mutableStateOf(initial.toCharArray())
    val text get() = buffer.concatToString()

    fun replace(value: String) {
        buffer.fill(ERASED)
        buffer = value.toCharArray()
    }

    fun clear() = replace("")
}

internal fun keyFingerprint(key: String): String? = try {
    fingerprint(key)
} catch (_: VaultError) {
    null
}

internal sealed interface KeySource {
    data class Profile(val id: String) : KeySource
    data object Custom : KeySource
    data object Temporary : KeySource
}

private fun List<Key2Profile>.findProfile(id: String) = firstOrNull { it.id.equals(id, ignoreCase = true) }

private fun List<Key2Profile>.defaultSource(): KeySource =
    (findProfile(DEFAULT_KEY2_PROFILE_ID) ?: firstOrNull())?.let { KeySource.Profile(it.id) } ?: KeySource.Temporary

internal fun AccountNode.sourceLabel(profiles: List<Key2Profile>) = when {
    customKey2.isNotEmpty() -> Ui.custom
    key2ProfileId.isEmpty() -> Ui.unsavedKey
    else -> profiles.findProfile(key2ProfileId)?.name ?: Ui.detached
}

internal class Key2Source(account: AccountNode?, profiles: List<Key2Profile>, private val invalidate: () -> Unit) {
    private val newAccount = account == null
    private val custom = SecretInput(account?.customKey2.orEmpty())
    private val temporary = SecretInput()
    private var originalCustom = account?.customKey2.orEmpty()
    var originalId by mutableStateOf(account?.key2ProfileId.orEmpty())
        private set
    private var available by mutableStateOf(profiles)
    private var baseline: KeySource = when {
        newAccount -> profiles.defaultSource()
        originalCustom.isNotEmpty() -> KeySource.Custom
        originalId.isNotEmpty() -> KeySource.Profile(profiles.findProfile(originalId)?.id ?: originalId)
        else -> KeySource.Temporary
    }
    var selected by mutableStateOf(baseline)
        private set
    val options get() = buildList {
        available.forEach { add(KeySource.Profile(it.id)) }
        add(KeySource.Custom)
        add(KeySource.Temporary)
        if (originalId.isNotEmpty() && available.findProfile(originalId) == null) add(KeySource.Profile(originalId))
    }
    val profileId get() = (selected as? KeySource.Profile)?.id.orEmpty()
    val customValue get() = if (selected == KeySource.Custom) custom.text else ""
    val resolved get() = when (val source = selected) {
        KeySource.Custom -> custom.text
        KeySource.Temporary -> temporary.text
        is KeySource.Profile -> available.findProfile(source.id)?.key.orEmpty()
    }
    val changed get() = selected != baseline || when (selected) {
        KeySource.Custom -> custom.text != originalCustom
        KeySource.Temporary -> temporary.text.isNotEmpty()
        is KeySource.Profile -> false
    }

    fun title(source: KeySource) = when (source) {
        KeySource.Custom -> Ui.customKey
        KeySource.Temporary -> Ui.temporaryKey
        is KeySource.Profile -> available.findProfile(source.id)?.name ?: Ui.detached
    }

    fun select(source: KeySource) {
        if (source == selected || source !in options) return
        selected = source
        invalidate()
    }

    fun input(text: String) {
        val field = when (selected) {
            KeySource.Custom -> custom
            KeySource.Temporary -> temporary
            is KeySource.Profile -> return
        }
        if (field.text == text) return
        field.replace(text)
        invalidate()
    }

    fun sync(profiles: List<Key2Profile>) {
        val previous = available
        val current = selected
        val oldKey = resolved
        fun removed(id: String) = previous.findProfile(id) != null && profiles.findProfile(id) == null
        val fallback = if (newAccount) profiles.defaultSource() else KeySource.Temporary
        if (removed(originalId)) originalId = ""
        val initial = baseline
        if (initial is KeySource.Profile && removed(initial.id)) baseline = fallback
        if (current is KeySource.Profile && removed(current.id)) {
            selected = fallback
        } else if (newAccount && previous.isEmpty() && current == KeySource.Temporary && !changed) {
            selected = fallback
            baseline = fallback
        }
        available = profiles
        if (current != selected || oldKey != resolved) invalidate()
    }

    fun clear() {
        custom.clear()
        temporary.clear()
        originalCustom = ""
        originalId = ""
        available = emptyList()
        selected = KeySource.Temporary
        baseline = selected
    }
}
