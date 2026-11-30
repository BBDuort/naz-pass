"""Public desktop vault and deterministic password API."""

if __package__:
    from .generator import (
        DEFAULTS, DIGITS, LIMITS, LOWER, POOLS, SYMBOLS, TOKENS, UPPER, WORDS,
        estimate_entropy, fingerprint, generate_password, generate_secret,
    )
    from .vault_crypto import VaultError, load_vault, save_vault
    from .vault_schema import MAX_TREE_DEPTH, empty_vault, new_id, validate_vault
else:
    from generator import (
        DEFAULTS, DIGITS, LIMITS, LOWER, POOLS, SYMBOLS, TOKENS, UPPER, WORDS,
        estimate_entropy, fingerprint, generate_password, generate_secret,
    )
    from vault_crypto import VaultError, load_vault, save_vault
    from vault_schema import MAX_TREE_DEPTH, empty_vault, new_id, validate_vault


__all__ = [
    "DEFAULTS", "DIGITS", "LIMITS", "LOWER", "MAX_TREE_DEPTH", "POOLS", "SYMBOLS",
    "TOKENS", "UPPER", "WORDS", "VaultError", "empty_vault", "estimate_entropy",
    "fingerprint", "generate_password", "generate_secret", "load_vault", "new_id",
    "save_vault", "validate_vault",
]


if __name__ == "__main__":
    # Fixed interoperability check, independent of the vault encryption randomness.
    actual = generate_password("sample key 2", "fb", "a@gmail.com", 1, 16,
                               dict.fromkeys(POOLS, True))
    if actual != "4QHus+U8aY^nJ-lG":
        raise SystemExit("Generator test vector failed.")
    print("Generator test vector passed.")
