"""Authenticated vault encryption and atomic file storage."""

import base64
import errno
import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from functools import partial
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
KEY_STATE_UNVERIFIED = "Could not verify the active Key 1 after the write failed."
COMMIT_LOCK_BYTES = 1
COMMIT_LOCK_TIMEOUT_SECONDS = 10
COMMIT_LOCK_RETRY_SECONDS = 0.05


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


def _lock_file(lock, check_active):
    if os.name == "nt":
        import msvcrt

        busy_errors = {errno.EACCES, errno.EAGAIN, errno.EDEADLK}
        acquire = partial(msvcrt.locking, lock.fileno(), msvcrt.LK_NBLCK, COMMIT_LOCK_BYTES)
    else:
        import fcntl

        busy_errors = {errno.EACCES, errno.EAGAIN}
        acquire = partial(fcntl.flock, lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    deadline = time.monotonic() + COMMIT_LOCK_TIMEOUT_SECONDS
    while True:
        check_active()
        try:
            acquire()
            return
        except OSError as error:
            remaining = deadline - time.monotonic()
            if error.errno not in busy_errors:
                raise
            if remaining <= 0:
                raise VaultError("The vault is busy. Try saving again.") from None
            time.sleep(min(remaining, COMMIT_LOCK_RETRY_SECONDS))


@contextmanager
def _commit_lock(path, check_active):
    identity = os.path.normcase(os.path.realpath(path))
    name = hashlib.sha256(os.fsencode(identity)).hexdigest()
    lock_path = Path(tempfile.gettempdir(), f"nazpass-{name}.lock")
    with lock_path.open("a+b") as lock:
        lock.seek(0)
        _lock_file(lock, check_active)
        yield


def _continue_write():
    pass


def save_vault(path, appkey, vault, *, expected_revision=None,
               check_active=_continue_write, before_commit=_continue_write):
    temp_path = None
    try:
        check_active()
        _validated(vault)
        salt, iv = os.urandom(SALT_BYTES), os.urandom(IV_BYTES)
        plaintext = json.dumps(vault, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        data = _cipher(appkey, salt).encrypt(iv, plaintext, None)
        envelope = {k: base64.b64encode(v).decode("ascii")
                    for k, v in (("salt", salt), ("iv", iv), ("data", data))}
        path = os.path.realpath(path)
        directory = os.path.dirname(path)
        contents = json.dumps(envelope, separators=(",", ":")).encode("ascii")
        revision = hashlib.sha256(contents).digest()
        check_active()
        with tempfile.NamedTemporaryFile("wb", dir=directory, delete=False) as temp:
            temp_path = temp.name
            temp.write(contents)
            temp.flush()
            os.fsync(temp.fileno())
        with _commit_lock(path, check_active):
            previous = vault_revision(path)
            if expected_revision is not None and previous != expected_revision:
                raise VaultError(REVISION_CONFLICT)
            before_commit()
            try:
                os.replace(temp_path, path)
            except OSError:
                try:
                    unchanged = vault_revision(path) == previous
                except VaultError:
                    unchanged = False
                if not unchanged:
                    raise VaultError(KEY_STATE_UNVERIFIED) from None
                raise
            temp_path = None
        return revision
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
