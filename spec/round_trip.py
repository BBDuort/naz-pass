"""PC steps of the live PC and Android interoperability test."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from pc import engine
from pc.engine.vault_crypto import AES_KEY_BYTES, PBKDF2_ITERATIONS


ORIGINAL_KEY = "PC interoperability fixture key"
ROTATED_KEY = "Android interoperability fixture key"
GENERATOR_KEY = "Interoperability fixture Key 2"
ANDROID_NOTE = "Updated on Android\r\nUnicode stays exact: 🔑\u2028e\u0301"
ANDROID_VALUE = "Modified on Android 🔒"
INITIAL_VERSION = engine.LIMITS["version"][0]


def folder(name, children, item_id=None):
    return dict(id=item_id or engine.new_id(), name=name, type="folder", children=children)


def fixture():
    recipes = {
        "password": {"upper": False, "min_upper": engine.LIMITS["min_pool"][1]},
        "pattern": {"pattern": "Uld🔒S"},
        "passphrase": {"separator": "\u2028🔑e\u0301"},
        "pin": {"no_repeats": True},
    }
    identifier = "café-鍵@example.test"
    accounts = []
    for mode, config in recipes.items():
        label = f"Portable {mode}"
        derivation = engine.LEGACY_DERIVATION if mode == "password" else engine.FRAMED_DERIVATION
        password = engine.generate_secret(GENERATOR_KEY, label, identifier, INITIAL_VERSION, mode, config, derivation=derivation)
        accounts.append(dict(
            id=engine.new_id(), type="account", label=label, identifier=identifier,
            version=INITIAL_VERSION, mode=mode, config=config,
            custom_fields=[{"key": "Recovery hint", "value": "Keep spacing  & 🍃"}],
            password=password, note="Details\r\nSecond line\u2029", derivation=derivation,
        ))
    note = dict(id=engine.new_id(), name="Encrypted note", type="note", content="Original\r\nNotes 🧪")
    return dict(identifiers=[identifier], accounts=folder("Accounts", [folder("Work", accounts)], "root"),
                notes=folder("Notes", [folder("Journal", [note])], "root"),
                presets=[dict(name="Custom phrase", mode="passphrase", config=recipes["passphrase"])],
                saved_key2=GENERATOR_KEY)


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def decrypt_raw(path, password):
    envelope = json.loads(path.read_bytes())
    salt, iv, data = (base64.b64decode(envelope[field], validate=True) for field in ("salt", "iv", "data"))
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS, AES_KEY_BYTES)
    return AESGCM(key).decrypt(iv, data, None)


def generate(directory):
    engine.save_vault(directory / "pc.json", ORIGINAL_KEY, fixture())


def verify(directory):
    original = directory / "pc.json"
    android = directory / "android.json"
    expected = engine.load_vault(original, ORIGINAL_KEY)
    assert decrypt_raw(original, ORIGINAL_KEY) == compact(expected)
    expected["notes"]["children"][0]["children"][0]["content"] = ANDROID_NOTE
    expected["accounts"]["children"][0]["children"][0]["custom_fields"][0]["value"] = ANDROID_VALUE
    opened, revision = engine.load_vault_revision(android, ROTATED_KEY)
    assert opened == expected, "Android changed vault data outside the agreed edits"
    assert decrypt_raw(android, ROTATED_KEY) == compact(expected), "Android changed compact plaintext JSON formatting"
    engine.save_vault(android, ROTATED_KEY, opened, expected_revision=revision)
    assert decrypt_raw(android, ROTATED_KEY) == compact(expected), "PC changed compact plaintext JSON formatting"
    print("PC and Android round trip preserved data and exact compact plaintext bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("generate", "verify"))
    parser.add_argument("directory", type=Path)
    options = parser.parse_args()
    {"generate": generate, "verify": verify}[options.phase](options.directory)
