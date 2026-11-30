"""Portable vault format and deterministic password generator. No UI dependencies."""

import base64
import hashlib
import json
import math
import os
import tempfile
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


if __package__:
    from .wordlist import WORDS
else:
    from wordlist import WORDS


UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
SYMBOLS = "!@#$%^&*_-+=?"
POOLS = {"upper": UPPER, "lower": LOWER, "digits": DIGITS, "symbols": SYMBOLS}
MAX_TREE_DEPTH = 20  # The root is level zero. Notes may live in the deepest folder.


class VaultError(ValueError):
    """An error suitable for display without revealing secret values."""


def empty_vault():
    return {"identifiers": [], "accounts": _tree_root("Accounts"),
            "notes": _tree_root("Notes"), "presets": []}


def _tree_root(name):
    return {"id": "root", "name": name, "type": "folder", "children": []}


def new_id():
    return str(uuid.uuid4())


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise VaultError(f"{label} must be an integer from {minimum} to {maximum}.")


def _version(value):
    if type(value) is not int or value < 1:
        raise VaultError("Version must be a positive integer.")


DEFAULTS = {
    "password": {
        "length": 16, **dict.fromkeys(POOLS, True), "custom_symbols": SYMBOLS,
        "exclude_chars": "", "exclude_lookalikes": False, "start_with_letter": False,
        **{f"min_{name}": 1 for name in POOLS},
    },
    "pattern": {"pattern": "Ulll-dddd-Slll", "custom_symbols": SYMBOLS,
                "exclude_chars": "", "exclude_lookalikes": False},
    "passphrase": {"word_count": 4, "separator": "-", "capitalize": True, "append_number": True},
    "pin": {"length": 6, "no_repeats": False},
}
TOKENS = {"U": "upper", "l": "lower", "d": "digits", "S": "symbols"}


def _settings(mode, config):
    if not isinstance(mode, str) or mode not in DEFAULTS:
        raise VaultError("Unknown generator mode.")
    defaults = DEFAULTS[mode]
    if not isinstance(config, dict) or config.keys() - defaults.keys():
        raise VaultError("Invalid generator settings.")
    settings = defaults | config
    for name, value in settings.items():
        if type(value) is not type(defaults[name]):
            raise VaultError(f"Invalid setting for {name}.")
        if isinstance(value, str):
            _text(value)
    if mode == "pin":
        _integer(settings["length"], 4, 12, "PIN length")
    if mode == "passphrase":
        _integer(settings["word_count"], 3, 12, "Word count")
    return settings


def _filtered_pools(config, active):
    excluded = set(config["exclude_chars"])
    if config["exclude_lookalikes"]:
        excluded.update("0O1lI|")
    pools = {}
    for name in active:
        source = config["custom_symbols"] if name == "symbols" else POOLS[name]
        pool = "".join(c for c in dict.fromkeys(source) if c not in excluded)
        if not pool:
            raise VaultError(f"The {name} pool is empty after exclusions.")
        pools[name] = pool
    return pools


def _password_pools(c):
    _integer(c["length"], 4, 64, "Password length")
    pools = _filtered_pools(c, [name for name in POOLS if c[name]])
    if not pools:
        raise VaultError("Enable at least one character pool.")
    for name in POOLS:
        _integer(c[f"min_{name}"], 0, 64, f"Minimum {name}")
    reserved = sum(c[f"min_{name}"] for name in pools)
    if reserved > c["length"]:
        raise VaultError("The active minimum counts exceed the password length.")
    if c["start_with_letter"]:
        if not ({"upper", "lower"} & pools.keys()):
            raise VaultError("Enable a letter pool to start with a letter.")
        if reserved == c["length"] and not any(
            c[f"min_{name}"] and any(ch in UPPER + LOWER for ch in pool)
            for name, pool in pools.items()
        ):
            raise VaultError("Leave room in the minimum counts for a starting letter.")
    return pools


def _pattern_pools(c):
    pattern = c["pattern"]
    active = dict.fromkeys(TOKENS[ch] for ch in pattern if ch in TOKENS)
    if not active or len(pattern) > 64:
        raise VaultError("Use at least one generator token and at most 64 pattern characters.")
    pools = _filtered_pools(c, active)
    return {ch: pools[name] for ch, name in TOKENS.items() if name in pools}


def _alphabet(pools):
    return "".join(dict.fromkeys("".join(pools.values())))


def estimate_entropy(mode: str, config: dict) -> tuple[float, str]:
    """Ideal pool-size estimate. Password minima and byte-mapping bias are not modeled."""
    c = _settings(mode, config)
    if mode == "password":
        size = len(_alphabet(_password_pools(c)))
        return c["length"] * math.log2(size), f"{size} characters in pool"
    if mode == "pattern":
        pools = _pattern_pools(c)
        bits = [math.log2(len(pools[ch])) for ch in c["pattern"] if ch in pools]
        return sum(bits), f"{len(bits)} generated positions"
    if mode == "passphrase":
        extra = math.log2(100) if c["append_number"] else 0
        return c["word_count"] * 8.0 + extra, "256 words" + (" + 2 digits" if extra else "")
    following = 9 if c["no_repeats"] else 10
    return math.log2(10) + (c["length"] - 1) * math.log2(following), (
        "10 digits, no adjacent repeats" if c["no_repeats"] else "10 digits"
    )


def _width(size):
    return max(1, ((size - 1).bit_length() + 7) // 8)


def _draw(pool, stream):
    # Original single-byte mapping for ordinary pools. Wider alphabets need more bytes.
    index = int.from_bytes(bytes(next(stream) for _ in range(_width(len(pool)))), "big")
    return pool[index % len(pool)]


def _password(c, pools, alphabet, stream):
    # Default minima preserve the original pool order, fill order and Fisher-Yates bytes.
    slots = [pool for name, pool in pools.items() for _ in range(c[f"min_{name}"])]
    slots.extend([alphabet] * (c["length"] - len(slots)))
    chars = [_draw(pool, stream) for pool in slots]
    letters = UPPER + LOWER
    if c["start_with_letter"] and not any(ch in letters for ch in chars):
        # Replace only a slot whose original pool permits the replacement.
        pos = next(i for i, pool in enumerate(slots) if any(ch in letters for ch in pool))
        chars[pos] = _draw("".join(ch for ch in slots[pos] if ch in letters), stream)
    for i in range(len(chars) - 1, 0, -1):
        j = next(stream) % (i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    if c["start_with_letter"] and chars[0] not in letters:
        pos = next(i for i, ch in enumerate(chars) if ch in letters)
        chars[0], chars[pos] = chars[pos], chars[0]
    return "".join(chars)


def fingerprint(key2):
    return hashlib.sha256(key2.encode("utf-8")).hexdigest()[:4] if key2 else "----"


def generate_secret(key2, label, identifier, version, mode, config):
    if not isinstance(key2, str) or not key2:
        raise VaultError("Enter Key 2 to generate a password.")
    _text(label)
    _text(identifier)
    _version(version)
    c = _settings(mode, config)
    if mode == "password":
        pools = _password_pools(c)
        alphabet = _alphabet(pools)
        required = c["length"] * _width(len(alphabet)) + c["length"] - 1
        if c["start_with_letter"]:
            required += 1  # at most 52 possible ASCII letters
    elif mode == "pattern":
        tokens = _pattern_pools(c)
        required = sum(_width(len(tokens[ch])) for ch in c["pattern"] if ch in tokens)
    elif mode == "passphrase":
        required = c["word_count"] + int(c["append_number"])
    else:
        required = c["length"]
    dklen = max(128, 32 * ((required + 31) // 32))
    salt = f"{label}|{identifier}|v{version}".encode("utf-8")
    stream = iter(hashlib.pbkdf2_hmac("sha256", key2.encode("utf-8"), salt, 100_000, dklen))
    if mode == "password":
        return _password(c, pools, alphabet, stream)
    if mode == "pattern":
        return "".join(_draw(tokens[ch], stream) if ch in tokens else ch for ch in c["pattern"])
    if mode == "passphrase":
        words = [WORDS[next(stream)] for _ in range(c["word_count"])]
        if c["capitalize"]:
            words = [word.title() for word in words]
        phrase = c["separator"].join(words)
        return phrase + (f"{next(stream) % 100:02d}" if c["append_number"] else "")
    digits = []
    for _ in range(c["length"]):
        pool = DIGITS.replace(digits[-1], "") if digits and c["no_repeats"] else DIGITS
        digits.append(_draw(pool, stream))
    return "".join(digits)


def generate_password(key2: str, label: str, email: str, version: int,
                      length: int, rules: dict) -> str:
    """Original public API for standard passwords."""
    if not isinstance(rules, dict) or rules.keys() != POOLS.keys():
        raise VaultError("Supply all four character rules.")
    return generate_secret(key2, label, email, version, "password", {"length": length, **rules})


def _text(value):
    if not isinstance(value, str):
        raise VaultError("Invalid text field in vault.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise VaultError("Invalid UTF-8 text in vault.") from None


def _validate_id(value, seen):
    _text(value)
    try:
        identifier = uuid.UUID(value)
    except ValueError:
        raise VaultError("Invalid item UUID.") from None
    if identifier.version != 4 or str(identifier) != value.lower():
        raise VaultError("Invalid item UUID.")
    if identifier in seen:
        raise VaultError("Duplicate item UUID.")
    seen.add(identifier)


def _matches_phrase(password, c):
    if c["append_number"]:
        if len(password) < 2 or any(ch not in DIGITS for ch in password[-2:]):
            return False
        password = password[:-2]
    words = {word.title() if c["capitalize"] else word for word in WORDS}
    # Separators can be empty or occur inside words. Track all possible word boundaries.
    positions = {0}
    for index in range(c["word_count"]):
        separator = c["separator"] if index else ""
        starts = [pos + len(separator) for pos in positions if password.startswith(separator, pos)]
        positions = {pos + size for pos in starts for size in range(4, 8)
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
            and (not c["start_with_letter"] or password[0] in UPPER + LOWER)
            and all(sum(ch in pool for ch in password) >= c[f"min_{name}"]
                    for name, pool in pools.items()))


def _validate_account(node):
    fields = {"type", "id", "label", "identifier", "version", "mode", "config",
              "custom_fields", "password"}
    if node.keys() != fields:
        raise VaultError("Invalid account fields.")
    for name in ("label", "identifier", "password"):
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
    if not isinstance(vault, dict) or vault.keys() != {"identifiers", "accounts", "notes", "presets"}:
        raise VaultError("Invalid vault structure.")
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
            "custom_fields": [], "password": account["password"],
        })
    return result


def _cipher(appkey, salt):
    secret = appkey.encode("utf-8") if isinstance(appkey, str) else appkey
    if not isinstance(secret, (bytes, bytearray)) or not secret:
        raise VaultError("Enter a vault key.")
    key = hashlib.pbkdf2_hmac("sha256", secret, salt, 600_000, 32)
    return AESGCM(key)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise VaultError("Duplicate JSON field in vault.")
    return result


def load_vault(path, appkey):
    try:
        with open(path, "r", encoding="utf-8") as source:
            envelope = json.load(source, object_pairs_hook=_unique_object)
        if not isinstance(envelope, dict) or set(envelope) != {"salt", "iv", "data"}:
            raise VaultError("Expected a vault with salt, iv and data fields.")
        salt, iv, data = (base64.b64decode(envelope[k], validate=True)
                          for k in ("salt", "iv", "data"))
        if len(salt) != 16 or len(iv) != 12 or len(data) < 16:
            raise VaultError("Invalid vault salt, IV or ciphertext length.")
        plaintext = _cipher(appkey, salt).decrypt(iv, data, None)
        vault = json.loads(plaintext.decode("utf-8"), object_pairs_hook=_unique_object)
        vault = _migrate(vault)
        validate_vault(vault)
        return vault
    except VaultError:
        raise
    except InvalidTag:
        raise VaultError("Incorrect vault key or damaged vault.") from None
    except OSError:
        raise VaultError("Could not read the selected file.") from None
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise VaultError("Invalid or damaged vault file.") from None


def save_vault(path, appkey, vault):
    temp_path = None
    try:
        validate_vault(vault)
        salt, iv = os.urandom(16), os.urandom(12)
        plaintext = json.dumps(vault, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        data = _cipher(appkey, salt).encrypt(iv, plaintext, None)
        envelope = {k: base64.b64encode(v).decode("ascii")
                    for k, v in (("salt", salt), ("iv", iv), ("data", data))}
        directory = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False,
                                         encoding="ascii") as temp:
            temp_path = temp.name
            json.dump(envelope, temp, separators=(",", ":"))
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp_path, path)
        temp_path = None
    except VaultError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        raise VaultError("Could not save the vault. Check the file and directory permissions.") from None
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    # Fixed interoperability check, independent of the vault encryption randomness.
    actual = generate_password("sample key 2", "fb", "a@gmail.com", 1, 16,
                               dict.fromkeys(POOLS, True))
    if actual != "4QHus+U8aY^nJ-lG":
        raise SystemExit("Generator test vector failed.")
    print("Generator test vector passed.")
