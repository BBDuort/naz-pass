package com.nazpass.engine

private const val AUTO_SAVED = "Auto-Saved"

fun VaultData.ensureAutoSavedFolder(): Pair<VaultData, FolderNode> {
    val existing = accounts.children.firstOrNull { it is FolderNode && it.name.lowercase() == AUTO_SAVED.lowercase() }
    if (existing is FolderNode) return this to existing
    val folder = FolderNode(newId(), AUTO_SAVED)
    return copy(accounts = accounts.copy(children = accounts.children + folder)) to folder
}
