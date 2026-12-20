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
CUSTOM_KEY = "Interoperability fixture Key 2"
VECTORS = Path(__file__).with_name("vectors.json")
ANDROID_NOTE = "Updated on Android\r\nUnicode stays exact: 🔑\u2028e\u0301"
ANDROID_VALUE = "Modified on Android 🔒"
ANDROID_THEME_NAME = "Studio Renamed on Android"
ACCOUNT_URIS = ["HTTPS://Example.org.:443/雪", "androidapp://com.example.app", "example.org:8443"]
INITIAL_VERSION = engine.LIMITS["version"][0]


def folder(name, children):
    return dict(id=engine.new_id(), name=name, type="folder", children=children)


def fixture():
    vault = json.loads(VECTORS.read_text(encoding="utf-8"))["v4_vault"]
    work = vault["accounts"]["children"][0]
    manual = work["children"][0]
    profile = vault["key2_profiles"][0]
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
        overrides = {"key2_profile_id": profile["id"]}
        if mode == "pattern":
            overrides["custom_key2"] = CUSTOM_KEY
        key = engine.resolve_key2(vault, overrides)
        password = engine.generate_secret(key, label, identifier, INITIAL_VERSION, mode, config, derivation=derivation)
        accounts.append(dict(
            id=engine.new_id(), type="account", label=label, identifier=identifier,
            version=INITIAL_VERSION, mode=mode, config=config,
            custom_fields=[{"key": "Recovery hint", "value": "Keep spacing  & 🍃", "future_field": None}],
            password=password, note="Details\r\nSecond line\u2029", derivation=derivation, **overrides,
        ))
    accounts[0]["config"]["future_rules"] = {"opaque": [None, "🔒"]}
    accounts[0]["uris"] = ACCOUNT_URIS
    accounts[1]["uris"] = []
    manual["uris"] = ACCOUNT_URIS
    work["children"] = [*accounts, manual]
    vault["identifiers"].append(identifier)
    vault["notes"]["children"] = [folder("Journal", vault["notes"]["children"])]
    vault["presets"].append(dict(name="Custom phrase", mode="passphrase", config=recipes["passphrase"]))
    return vault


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
    plaintext = decrypt_raw(original, ORIGINAL_KEY)
    expected = json.loads(plaintext)
    assert engine.load_vault(original, ORIGINAL_KEY) == expected
    assert plaintext == compact(expected)
    accounts = expected["accounts"]["children"][0]["children"]
    assert accounts[0]["uris"] == accounts[-1]["uris"] == ACCOUNT_URIS
    assert all("uris" not in account for account in accounts[1:-1])
    assert "reveal_animation" not in expected["settings"]
    expected["settings"]["auto_save"] = True
    expected["settings"]["protect_screenshots"] = not expected["settings"]["protect_screenshots"]
    expected["settings"]["custom_themes"][0]["name"] = ANDROID_THEME_NAME
    expected["settings"] = engine.vault_fields.read_settings(expected["settings"] | {"reveal_animation": False})
    expected["key2_profiles"][0]["name"] = "Renamed on Android"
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
