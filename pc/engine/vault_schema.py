import uuid

from .generator import (
    DEFAULTS, DERIVATION_FIELD, DIGITS, LEGACY_DERIVATION, LETTERS, LIMITS, MANUAL, PASSPHRASE_SUFFIX_DIGITS, POOLS, _alphabet, _password_pools,
    _pattern_pools, _settings, _version, derivation_format, estimate_entropy,
)
from .vault_fields import (
    DEFAULT_AUTO_TYPE_HOTKEY, DEFAULT_REVEAL_ANIMATION, default_settings, read_profiles, read_settings,
    saved_key2, validate_id,
)
from .vault_json import VaultError, _text, validate_json
from .wordlist import WORDS


MAX_TREE_DEPTH = 20
MIN_WORD_LENGTH = min(map(len, WORDS))
MAX_WORD_LENGTH = max(map(len, WORDS))
INITIAL_VERSION = LIMITS["version"][0]
ACCOUNT_FIELDS = {"type", "id", "label", "identifier", "mode", "config", "custom_fields", "password", "note"}
ACCOUNT_ORDER = (
    "id", "type", "label", "identifier", "version", "mode", "config", "custom_fields", "password", "note",
    DERIVATION_FIELD, "key2_profile_id", "custom_key2", "uris",
)
VAULT_FIELDS = {"identifiers", "accounts", "notes", "presets"}


class Account(dict):
    def __missing__(self, key):
        if key == "uris":
            return self.setdefault(key, [])
        raise KeyError(key)


class Vault(dict):
    def __missing__(self, key):
        if key == "saved_key2":
            return saved_key2(self)
        raise KeyError(key)


def empty_vault():
    return Vault(identifiers=[], accounts=_tree_root("Accounts"), notes=_tree_root("Notes"),
                 presets=[], settings=default_settings(), key2_profiles=[])


def _tree_root(name):
    return {"id": "root", "name": name, "type": "folder", "children": []}


def new_id():
    return str(uuid.uuid4())


def _matches_phrase(password, c):
    if c["append_number"]:
        digits = PASSPHRASE_SUFFIX_DIGITS
        if len(password) < digits or any(ch not in DIGITS for ch in password[-digits:]):
            return False
        password = password[:-digits]
    words = {word.title() if c["capitalize"] else word for word in WORDS}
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


def _read_account(node, legacy):
    if legacy:
        node.setdefault("note", node.pop("key2_hint", ""))
    if node.get("mode") == MANUAL:
        node.setdefault("version", INITIAL_VERSION)
    if not ACCOUNT_FIELDS <= node.keys() or "version" not in node:
        raise VaultError("Invalid account fields.")
    derivation_format(node.get(DERIVATION_FIELD, LEGACY_DERIVATION))
    for name in ("label", "identifier", "password", "note"):
        _text(node[name])
    for name in ("key2_profile_id", "custom_key2"):
        if name in node:
            _text(node[name])
            if not node[name]:
                del node[name]
    if "key2_profile_id" in node:
        validate_id(node["key2_profile_id"])
    _version(node["version"])
    c = _settings(node["mode"], node["config"])
    if node["mode"] == MANUAL:
        if not node["password"]:
            raise VaultError("Manual passwords must contain text.")
    elif not _matches_password(node["password"], node["mode"], c):
        raise VaultError("Stored password does not match its generator settings.")
    uris = node.get("uris", [])
    if not isinstance(uris, list):
        raise VaultError("Invalid account URI list.")
    for uri in uris:
        _text(uri)
        if not uri.strip():
            raise VaultError("Account URIs must contain text.")
    if uris:
        ordered = Account((key, node[key]) for key in ACCOUNT_ORDER if key in node)
        ordered.update(node)
        node = ordered
    else:
        node.pop("uris", None)
    if not isinstance(node["custom_fields"], list):
        raise VaultError("Invalid custom field list.")
    for field in node["custom_fields"]:
        if not isinstance(field, dict) or not {"key", "value"} <= field.keys():
            raise VaultError("Invalid custom field.")
        _text(field["key"])
        _text(field["value"])
    return node


def _read_tree(node, title, seen, legacy=False, depth=0):
    if not isinstance(node, dict):
        raise VaultError("Invalid tree item.")
    if depth == 0:
        if (node.get("id"), node.get("type"), node.get("name")) != ("root", "folder", title):
            raise VaultError(f"Invalid {title} root.")
    else:
        validate_id(node.get("id"), seen)
    kind = node.get("type")
    if kind == "account" and title == "Accounts":
        return _read_account(Account(node), legacy)
    if kind == "note" and title == "Notes":
        if not {"type", "id", "name", "content"} <= node.keys():
            raise VaultError("Invalid note fields.")
        _text(node["content"])
    elif kind == "folder":
        if depth > MAX_TREE_DEPTH:
            raise VaultError(f"Folders can be nested up to {MAX_TREE_DEPTH} levels.")
        if not {"type", "id", "name", "children"} <= node.keys() or not isinstance(node["children"], list):
            raise VaultError("Invalid folder fields.")
        node = node.copy()
        node["children"] = [_read_tree(child, title, seen, legacy, depth + 1) for child in node["children"]]
    else:
        raise VaultError("Invalid tree item type.")
    _text(node["name"])
    if not node["name"].strip():
        raise VaultError("Folder and note names must contain text.")
    return node


def validate_vault(vault):
    canonical_vault(vault)


def canonical_vault(vault, *, migrate=False):
    validate_json(vault)
    if migrate and isinstance(vault, dict) and "identifiers" not in vault and "emails" in vault:
        vault = _migrate_flat(vault)
    if not isinstance(vault, dict) or not VAULT_FIELDS <= vault.keys():
        raise VaultError("Invalid vault structure.")
    legacy = migrate and "key2_profiles" not in vault and "settings" not in vault
    vault = Vault(vault)
    settings = read_settings(vault.get("settings", {}))
    if settings["auto_type_hotkey"] == DEFAULT_AUTO_TYPE_HOTKEY:
        settings.pop("auto_type_hotkey", None)
    if settings["reveal_animation"] is DEFAULT_REVEAL_ANIMATION:
        settings.pop("reveal_animation", None)
    vault["settings"] = settings
    vault["key2_profiles"] = read_profiles(vault)
    vault.pop("saved_key2", None)
    vault["accounts"] = _read_tree(vault["accounts"], "Accounts", set(), legacy)
    vault["notes"] = _read_tree(vault["notes"], "Notes", set())
    if not isinstance(vault["identifiers"], list) or not isinstance(vault["presets"], list):
        raise VaultError("Invalid identifiers or presets list.")
    for identifier in vault["identifiers"]:
        _text(identifier)
    for preset in vault["presets"]:
        if not isinstance(preset, dict) or not {"name", "mode", "config"} <= preset.keys():
            raise VaultError("Invalid preset fields.")
        _text(preset["name"])
        if not preset["name"].strip():
            raise VaultError("Preset names must contain text.")
        estimate_entropy(preset["mode"], preset["config"])
    return vault


def _migrate_flat(vault):
    if not {"emails", "accounts", "notes"} <= vault.keys():
        raise VaultError("Invalid vault structure.")
    if not isinstance(vault["accounts"], list):
        raise VaultError("Invalid legacy account list.")
    result = empty_vault()
    result.update({key: value for key, value in vault.items() if key not in {"emails", "accounts", "notes"}})
    if "key2_profiles" not in vault:
        del result["key2_profiles"]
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
