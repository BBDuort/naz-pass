"""Portable vault format and deterministic password generator. No UI dependencies."""

import base64
import hashlib
import json
import os
import tempfile
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
SYMBOLS = "!@#$%^&*_-+=?"
POOLS = {"upper": UPPER, "lower": LOWER, "digits": DIGITS, "symbols": SYMBOLS}
MAX_NOTE_DEPTH = 20  # The root is level zero. Notes may live in the deepest folder.


class VaultError(ValueError):
    """An error suitable for display without revealing secret values."""


def empty_vault():
    return {"emails": [], "accounts": [], "notes": _notes_root()}


def _notes_root():
    return {"id": "root", "name": "Notes", "type": "folder", "children": []}


def new_id():
    return str(uuid.uuid4())


def _pools(version, length, rules):
    if type(version) is not int or version < 1:
        raise VaultError("Version must be a positive integer.")
    if type(length) is not int or not 4 <= length <= 64:
        raise VaultError("Length must be an integer from 4 to 64.")
    if (not isinstance(rules, dict) or rules.keys() != POOLS.keys()
            or any(type(value) is not bool for value in rules.values())):
        raise VaultError("The four character rules must be true or false.")
    enabled = [pool for name, pool in POOLS.items() if rules[name]]
    if not enabled or length < len(enabled):
        raise VaultError("Choose at least one pool and allow one character per pool.")
    return enabled


def fingerprint(key2):
    return hashlib.sha256(key2.encode("utf-8")).hexdigest()[:4] if key2 else "----"


def generate_password(key2: str, label: str, email: str, version: int,
                      length: int, rules: dict) -> str:
    if not isinstance(key2, str) or not key2:
        raise VaultError("Enter Key 2 to generate a password.")
    if not isinstance(label, str) or not isinstance(email, str):
        raise VaultError("Label and email must be text.")
    pools = _pools(version, length, rules)
    salt = f"{label}|{email}|v{version}".encode("utf-8")
    stream = iter(hashlib.pbkdf2_hmac("sha256", key2.encode("utf-8"), salt, 100_000, 128))
    chars = [pool[next(stream) % len(pool)] for pool in pools]
    alphabet = "".join(pools)
    while len(chars) < length:
        chars.append(alphabet[next(stream) % len(alphabet)])
    for i in range(length - 1, 0, -1):
        j = next(stream) % (i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


def _text(value):
    if not isinstance(value, str):
        raise VaultError("Invalid text field in vault.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise VaultError("Invalid UTF-8 text in vault.") from None


def _validate_note_node(node, seen, *, root=False, depth=0):
    if not isinstance(node, dict):
        raise VaultError("Invalid notepad item.")
    kind = node.get("type")
    fields = {"id", "name", "type"}
    if kind == "folder":
        if depth > MAX_NOTE_DEPTH:
            raise VaultError(f"Notepad folders can be nested up to {MAX_NOTE_DEPTH} levels.")
        fields.add("children")
    elif kind == "note" and not root:
        fields.add("content")
    else:
        raise VaultError("Invalid notepad item type.")
    if node.keys() != fields:
        raise VaultError("Invalid notepad item fields.")
    _text(node["id"])
    _text(node["name"])
    if not node["name"].strip():
        raise VaultError("Notepad item names must contain text.")
    if root:
        if node["id"] != "root" or node["name"] != "Notes":
            raise VaultError("Invalid notepad root.")
    else:
        try:
            identifier = uuid.UUID(node["id"])
        except ValueError:
            raise VaultError("Invalid notepad item UUID.") from None
        if identifier.version != 4 or str(identifier) != node["id"].lower():
            raise VaultError("Invalid notepad item UUID.")
        if identifier in seen:
            raise VaultError("Duplicate notepad item UUID.")
        seen.add(identifier)

    if kind == "folder":
        if not isinstance(node["children"], list):
            raise VaultError("Invalid notepad folder contents.")
        for child in node["children"]:
            _validate_note_node(child, seen, depth=depth + 1)
    else:
        _text(node["content"])


def validate_vault(vault):
    if not isinstance(vault, dict) or set(vault) != {"emails", "accounts", "notes"}:
        raise VaultError("Invalid vault structure.")
    _validate_note_node(vault["notes"], set(), root=True)
    if not isinstance(vault["emails"], list) or not isinstance(vault["accounts"], list):
        raise VaultError("Invalid email or account list.")
    for email in vault["emails"]:
        _text(email)
    seen = set()
    fields = {"id", "label", "email", "version", "length", "rules", "password"}
    for account in vault["accounts"]:
        if not isinstance(account, dict) or set(account) != fields:
            raise VaultError("Invalid account structure.")
        for field in ("id", "label", "email", "password"):
            _text(account[field])
        try:
            identifier = uuid.UUID(account["id"])
        except ValueError:
            raise VaultError("Invalid account UUID.") from None
        if identifier.version != 4 or str(identifier) != account["id"].lower():
            raise VaultError("Invalid account UUID.")
        if identifier in seen:
            raise VaultError("Duplicate account UUID.")
        seen.add(identifier)
        pools = _pools(account["version"], account["length"], account["rules"])
        password = account["password"]
        if (len(password) != account["length"] or not set(password) <= set("".join(pools))
                or any(set(pool).isdisjoint(password) for pool in pools)):
            raise VaultError("Stored password does not match its character rules.")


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
        if isinstance(vault, dict) and isinstance(vault.get("notes"), str):
            legacy_notes = vault["notes"]
            vault["notes"] = _notes_root()
            if legacy_notes:
                vault["notes"]["children"].append({
                    "id": new_id(), "name": "Imported Note", "type": "note", "content": legacy_notes,
                })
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
