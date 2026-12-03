package com.nazpass.engine

internal const val INVALID_VAULT_FILE = "Invalid or damaged vault file."

open class VaultError(message: String) : IllegalArgumentException(message)
