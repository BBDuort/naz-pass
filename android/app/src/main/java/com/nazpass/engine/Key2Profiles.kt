package com.nazpass.engine

const val DEFAULT_KEY2_PROFILE_ID = "00000000-0000-4000-8000-000000000001"
const val DEFAULT_KEY2_PROFILE_NAME = "Default"
internal const val KEY2_PROFILES_FIELD = "key2_profiles"
internal const val KEY2_PROFILE_ID_FIELD = "key2_profile_id"
internal const val CUSTOM_KEY2_FIELD = "custom_key2"
private val PROFILE_FIELDS = setOf(ID_FIELD, NAME_FIELD, KEY_FIELD)

data class Key2Profile(
    val id: String,
    val name: String,
    val key: String,
    val extras: Map<String, Any?> = emptyMap(),
)

private fun defaultProfiles(key: String) =
    if (key.isEmpty()) emptyList() else listOf(Key2Profile(DEFAULT_KEY2_PROFILE_ID, DEFAULT_KEY2_PROFILE_NAME, key))

internal fun readProfiles(vault: Map<*, *>): List<Key2Profile> {
    val legacy = text(vault.getOrDefault(SAVED_KEY2_FIELD, ""))
    if (KEY2_PROFILES_FIELD !in vault) return defaultProfiles(legacy)
    val profiles = vault[KEY2_PROFILES_FIELD] as? List<*> ?: throw VaultError("Invalid Key 2 profile list.")
    val seen = mutableSetOf<String>()
    return profiles.map { profile ->
        if (profile !is Map<*, *> || !profile.keys.containsAll(PROFILE_FIELDS)) throw VaultError("Invalid Key 2 profile.")
        val id = text(profile[ID_FIELD])
        validateId(id, seen)
        val name = text(profile[NAME_FIELD])
        if (!nameHasText(name)) throw VaultError("Key 2 profile names must contain text.")
        Key2Profile(id, name, text(profile[KEY_FIELD]), profile.extrasExcept(PROFILE_FIELDS))
    }
}

internal fun Key2Profile.toJsonObject() = mapOf(ID_FIELD to id, NAME_FIELD to name, KEY_FIELD to key).withExtras(extras)

internal val VaultData.defaultProfile: Key2Profile?
    get() = key2Profiles.find { it.id.equals(DEFAULT_KEY2_PROFILE_ID, ignoreCase = true) } ?: key2Profiles.firstOrNull()

fun VaultData.withSavedKey2(key: String): VaultData {
    val profile = defaultProfile ?: return copy(key2Profiles = defaultProfiles(key))
    return copy(key2Profiles = key2Profiles.map { if (it == profile) it.copy(key = key) else it })
}

fun VaultData.resolveKey2(account: AccountNode, useDefault: Boolean = false): String {
    if (account.customKey2.isNotEmpty()) return account.customKey2
    val match = key2Profiles.find { it.id.equals(account.key2ProfileId, ignoreCase = true) }
    return match?.key ?: if (useDefault) savedKey2 else ""
}

fun VaultData.deleteKey2Profile(profileId: String): VaultData {
    validateId(profileId)
    val remaining = key2Profiles.filterNot { it.id.equals(profileId, ignoreCase = true) }
    if (remaining.size == key2Profiles.size) return this
    fun detach(folder: FolderNode): FolderNode = folder.copy(children = folder.children.map { node ->
        when {
            node is FolderNode -> detach(node)
            node is AccountNode && node.key2ProfileId.equals(profileId, ignoreCase = true) -> node.copy(key2ProfileId = "")
            else -> node
        }
    })
    return copy(accounts = detach(accounts), key2Profiles = remaining)
}
