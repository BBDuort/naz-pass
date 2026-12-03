"""Vault tree structure, validation and migration of older account formats."""

import uuid

from .generator import (
    DEFAULTS, DERIVATION_FIELD, DIGITS, LEGACY_DERIVATION, LETTERS, PASSPHRASE_SUFFIX_DIGITS, POOLS, _alphabet, _password_pools,
    _pattern_pools, _settings, _text, _version, derivation_format, estimate_entropy,
)
from .vault_crypto import VaultError
from .wordlist import WORDS


MAX_TREE_DEPTH = 20  # The root is level zero. Notes may live in the deepest folder.
MIN_WORD_LENGTH = min(map(len, WORDS))
MAX_WORD_LENGTH = max(map(len, WORDS))
ITEM_UUID_VERSION = 4


def empty_vault():
    return {"identifiers": [], "accounts": _tree_root("Accounts"),
            "notes": _tree_root("Notes"), "presets": [], "saved_key2": ""}


def _tree_root(name):
    return {"id": "root", "name": name, "type": "folder", "children": []}


def new_id():
    return str(uuid.uuid4())


def _validate_id(value, seen):
    _text(value)
    try:
        identifier = uuid.UUID(value)
    except ValueError:
        raise VaultError("Invalid item UUID.") from None
    if identifier.version != ITEM_UUID_VERSION or str(identifier) != value.lower():
        raise VaultError("Invalid item UUID.")
    if identifier in seen:
        raise VaultError("Duplicate item UUID.")
    seen.add(identifier)


def _matches_phrase(password, c):
    if c["append_number"]:
        digits = PASSPHRASE_SUFFIX_DIGITS
        if len(password) < digits or any(ch not in DIGITS for ch in password[-digits:]):
            return False
        password = password[:-digits]
    words = {word.title() if c["capitalize"] else word for word in WORDS}
    # Separators can be empty or occur inside words. Track all possible word boundaries.
    positions = {0}
    for index in range(c["word_count"]):
        separator = c["separator"] if index else ""
        starts = [pos + len(separator) for pos in positions if password.startswith(separator, pos)]
        positions = {pos + size for pos in starts for size in range(MIN_WORD_LENGTH, MAX_WORD_LENGTH + 1)
                     if pos + size <= len(password) and password[pos:pos + size] in words}
    return len(password) in positions


def _matches_password(password, mode, c):
    if mode == "passphrase":
        return _matches_phrase(password, c)
    if mode == "pattern":
        pools = _pattern_pools(c)
        return len(password) == len(c["pattern"]) and all(
            ch in pools.get(token, token) for ch, token in zip(password, c["pattern"])
        )
    if len(password) != c["length"]:
        return False
    if mode == "pin":
        return all(ch in DIGITS for ch in password) and (
            not c["no_repeats"] or all(a != b for a, b in zip(password, password[1:]))
        )
    pools = _password_pools(c)
    alphabet = set(_alphabet(pools))
    return (all(ch in alphabet for ch in password)
            and (not c["start_with_letter"] or password[0] in LETTERS)
            and all(sum(ch in pool for ch in password) >= c[f"min_{name}"]
                    for name, pool in pools.items()))


def _validate_account(node):
    fields = {"type", "id", "label", "identifier", "version", "mode", "config",
              "custom_fields", "password", "note"}
    if node.keys() - {DERIVATION_FIELD} != fields:
        raise VaultError("Invalid account fields.")
    derivation_format(node.get(DERIVATION_FIELD, LEGACY_DERIVATION))
    for name in ("label", "identifier", "password", "note"):
        _text(node[name])
    _version(node["version"])
    c = _settings(node["mode"], node["config"])
    if not _matches_password(node["password"], node["mode"], c):
        raise VaultError("Stored password does not match its generator settings.")
    if not isinstance(node["custom_fields"], list):
        raise VaultError("Invalid custom field list.")
    for field in node["custom_fields"]:
        if not isinstance(field, dict) or field.keys() != {"key", "value"}:
            raise VaultError("Invalid custom field.")
        _text(field["key"])
        _text(field["value"])


def _validate_tree(node, title, seen, depth=0):
    if not isinstance(node, dict):
        raise VaultError("Invalid tree item.")
    if depth == 0:
        if (node.get("id"), node.get("type"), node.get("name")) != ("root", "folder", title):
            raise VaultError(f"Invalid {title} root.")
    else:
        _validate_id(node.get("id"), seen)
    kind = node.get("type")
    if kind == "account" and title == "Accounts":
        _validate_account(node)
        return
    if kind == "note" and title == "Notes":
        if node.keys() != {"type", "id", "name", "content"}:
            raise VaultError("Invalid note fields.")
        _text(node["content"])
    elif kind == "folder":
        if depth > MAX_TREE_DEPTH:
            raise VaultError(f"Folders can be nested up to {MAX_TREE_DEPTH} levels.")
        if node.keys() != {"type", "id", "name", "children"} or not isinstance(node["children"], list):
            raise VaultError("Invalid folder fields.")
        for child in node["children"]:
            _validate_tree(child, title, seen, depth + 1)
    else:
        raise VaultError("Invalid tree item type.")
    _text(node["name"])
    if not node["name"].strip():
        raise VaultError("Folder and note names must contain text.")


def validate_vault(vault):
    if not isinstance(vault, dict) or vault.keys() - {"saved_key2"} != {"identifiers", "accounts", "notes", "presets"}:
        raise VaultError("Invalid vault structure.")
    _text(vault.get("saved_key2", ""))
    _validate_tree(vault["accounts"], "Accounts", set())
    _validate_tree(vault["notes"], "Notes", set())
    if not isinstance(vault["identifiers"], list) or not isinstance(vault["presets"], list):
        raise VaultError("Invalid identifiers or presets list.")
    for identifier in vault["identifiers"]:
        _text(identifier)
    for preset in vault["presets"]:
        if not isinstance(preset, dict) or preset.keys() != {"name", "mode", "config"}:
            raise VaultError("Invalid preset fields.")
        _text(preset["name"])
        if not preset["name"].strip():
            raise VaultError("Preset names must contain text.")
        estimate_entropy(preset["mode"], preset["config"])


def _migrate(vault):
    if isinstance(vault, dict) and "identifiers" in vault:
        vault.setdefault("saved_key2", "")
        pending = [vault.get("accounts")]
        while pending:
            node = pending.pop()
            if isinstance(node, dict):
                if node.get("type") == "account":
                    node.setdefault("note", node.pop("key2_hint", ""))
                elif node.get("type") == "folder" and isinstance(node.get("children"), list):
                    pending.extend(node["children"])
        return vault
    if not isinstance(vault, dict) or vault.keys() != {"emails", "accounts", "notes"}:
        return vault
    if not isinstance(vault["accounts"], list):
        raise VaultError("Invalid legacy account list.")
    result = empty_vault()
    result["identifiers"] = vault["emails"]
    if isinstance(vault["notes"], str):
        if vault["notes"]:
            result["notes"]["children"].append({
                "id": new_id(), "name": "Imported Note", "type": "note", "content": vault["notes"],
            })
    else:
        result["notes"] = vault["notes"]
    for account in vault["accounts"]:
        if not isinstance(account, dict) or account.keys() != {
            "id", "label", "email", "version", "length", "rules", "password"
        }:
            raise VaultError("Invalid legacy account fields.")
        rules = account["rules"]
        if not isinstance(rules, dict) or rules.keys() != POOLS.keys():
            raise VaultError("Invalid legacy character rules.")
        result["accounts"]["children"].append({
            "id": account["id"], "type": "account", "label": account["label"],
            "identifier": account["email"], "version": account["version"],
            "mode": "password", "config": DEFAULTS["password"] | rules | {"length": account["length"]},
            "custom_fields": [], "password": account["password"], "note": "",
        })
    return result
