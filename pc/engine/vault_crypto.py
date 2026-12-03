"""Authenticated vault encryption and atomic file storage."""

import base64
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


PBKDF2_ITERATIONS = 600_000
AES_KEY_BYTES = 32
SALT_BYTES = 16
IV_BYTES = 12
AUTH_TAG_BYTES = 16
BASE64_INPUT_BYTES = 3
BASE64_GROUP_LENGTH = 4
REVISION_CONFLICT = "The vault file changed on disk. Reopen it before saving."
MISSING_REVISION = b""


class VaultError(ValueError):
    """An error suitable for display without revealing secret values."""


def _validated(vault, *, migrate=False):
    # The schema and generator share VaultError. Resolve the schema at the I/O boundary.
    from . import vault_schema

    if migrate:
        vault = vault_schema._migrate(vault)
    vault_schema.validate_vault(vault)
    return vault


def _cipher(appkey, salt):
    secret = appkey.encode("utf-8") if isinstance(appkey, str) else appkey
    if not isinstance(secret, (bytes, bytearray)) or not secret:
        raise VaultError("Enter a vault key.")
    key = hashlib.pbkdf2_hmac("sha256", secret, salt, PBKDF2_ITERATIONS, AES_KEY_BYTES)
    return AESGCM(key)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise VaultError("Duplicate JSON field in vault.")
    return result


def _invalid_json_constant(_value):
    raise VaultError("Invalid or damaged vault file.")


def _parse_json(contents):
    return json.loads(contents.decode("utf-8"), object_pairs_hook=_unique_object,
                      parse_constant=_invalid_json_constant)


def _decode_base64(value):
    decoded = base64.b64decode(value, validate=True)
    groups = (len(decoded) + BASE64_INPUT_BYTES - 1) // BASE64_INPUT_BYTES
    if len(value) != groups * BASE64_GROUP_LENGTH:
        raise VaultError("Invalid or damaged vault file.")
    return decoded


def load_vault(path, appkey):
    return load_vault_revision(path, appkey)[0]


def vault_revision(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).digest()
    except FileNotFoundError:
        return MISSING_REVISION
    except OSError:
        raise VaultError("Could not read the selected file.") from None


def load_vault_revision(path, appkey):
    try:
        with open(path, "rb") as source:
            contents = source.read()
        envelope = _parse_json(contents)
        if not isinstance(envelope, dict) or set(envelope) != {"salt", "iv", "data"}:
            raise VaultError("Expected a vault with salt, iv and data fields.")
        salt, iv, data = (_decode_base64(envelope[k]) for k in ("salt", "iv", "data"))
        if len(salt) != SALT_BYTES or len(iv) != IV_BYTES or len(data) < AUTH_TAG_BYTES:
            raise VaultError("Invalid vault salt, IV or ciphertext length.")
        plaintext = _cipher(appkey, salt).decrypt(iv, data, None)
        vault = _parse_json(plaintext)
        return _validated(vault, migrate=True), hashlib.sha256(contents).digest()
    except VaultError:
        raise
    except InvalidTag:
        raise VaultError("Incorrect vault key or damaged vault.") from None
    except OSError:
        raise VaultError("Could not read the selected file.") from None
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise VaultError("Invalid or damaged vault file.") from None


@contextmanager
def _commit_lock(path):
    identity = os.path.normcase(os.path.realpath(path))
    name = hashlib.sha256(os.fsencode(identity)).hexdigest()
    lock_path = Path(tempfile.gettempdir(), f"nazpass-{name}.lock")
    with lock_path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def save_vault(path, appkey, vault, *, expected_revision=None):
    temp_path = None
    try:
        _validated(vault)
        salt, iv = os.urandom(SALT_BYTES), os.urandom(IV_BYTES)
        plaintext = json.dumps(vault, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        data = _cipher(appkey, salt).encrypt(iv, plaintext, None)
        envelope = {k: base64.b64encode(v).decode("ascii")
                    for k, v in (("salt", salt), ("iv", iv), ("data", data))}
        path = os.path.realpath(path)
        directory = os.path.dirname(path)
        contents = json.dumps(envelope, separators=(",", ":")).encode("ascii")
        with tempfile.NamedTemporaryFile("wb", dir=directory, delete=False) as temp:
            temp_path = temp.name
            temp.write(contents)
            temp.flush()
            os.fsync(temp.fileno())
        with _commit_lock(path):
            if expected_revision is not None and vault_revision(path) != expected_revision:
                raise VaultError(REVISION_CONFLICT)
            os.replace(temp_path, path)
            temp_path = None
        return hashlib.sha256(contents).digest()
    except VaultError:
        raise
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        raise VaultError("Could not save the vault. Check the file and directory permissions.") from None
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
