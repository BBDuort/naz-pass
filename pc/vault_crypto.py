"""Authenticated vault encryption and atomic file storage."""

import base64
import hashlib
import json
import os
import tempfile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class VaultError(ValueError):
    """An error suitable for display without revealing secret values."""


def _validated(vault, *, migrate=False):
    # The schema and generator share VaultError. Resolve the schema at the I/O boundary.
    if __package__:
        from . import vault_schema
    else:
        import vault_schema
    if migrate:
        vault = vault_schema._migrate(vault)
    vault_schema.validate_vault(vault)
    return vault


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
        return _validated(vault, migrate=True)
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
        _validated(vault)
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
