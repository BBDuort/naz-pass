"""Regression checks for portable derivation and desktop vault migration."""

import base64
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import tempfile
import unittest
from uuid import UUID
from pathlib import Path
from threading import Event
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from pc import engine
from pc.engine import generator, vault_crypto, vault_schema
from pc.engine.wordlist import WORDS


VECTORS = json.loads((Path(__file__).resolve().parents[2] / "spec" / "vectors.json").read_text(encoding="utf-8"))


def generate(mode, config):
    return engine.generate_secret("sample key 2", "fb", "a@gmail.com", 1, mode, config)


class GeneratorTests(unittest.TestCase):
    def test_engine_reexports(self):
        for module, names in (
            (generator, ("UPPER", "LOWER", "DIGITS", "SYMBOLS", "WORDS", "POOLS", "TOKENS", "LOOKALIKE_CHARACTERS",
                         "DEFAULTS", "LIMITS", "estimate_entropy", "fingerprint",
                         "generate_secret", "generate_password")),
            (vault_crypto, ("VaultError", "load_vault", "save_vault")),
            (vault_schema, ("MAX_TREE_DEPTH", "empty_vault", "new_id", "validate_vault")),
        ):
            for name in names:
                with self.subTest(name=name):
                    self.assertIs(getattr(engine, name), getattr(module, name))

    def test_framed_recipe_separates_fields_and_matches_android(self):
        def derive(label, login, derivation):
            return engine.generate_secret("sample key 2", label, login, 1, "password", {}, derivation=derivation)

        label = "Café|鍵"
        login = "用户-💌@example.test"
        self.assertEqual(derive(label, login, engine.LEGACY_DERIVATION),
                         derive("Café", "鍵|" + login, engine.LEGACY_DERIVATION))
        self.assertEqual(derive(label, login, engine.FRAMED_DERIVATION), "L7ZRRyHG-jLkBYyF")
        self.assertNotEqual(derive("Café", "鍵|" + login, engine.FRAMED_DERIVATION), "L7ZRRyHG-jLkBYyF")

    def test_wordlist(self):
        expected = VECTORS["wordlist"]
        self.assertEqual(len(WORDS), expected["count"])
        self.assertEqual(len(set(WORDS)), 256)
        self.assertEqual(hashlib.sha256("\n".join(WORDS).encode()).hexdigest(), expected["sha256"])
        for index, word in expected["samples"].items():
            self.assertEqual(WORDS[int(index)], word)
        for word in WORDS:
            self.assertRegex(word, r"^[a-z]{4,7}$")

    def test_vectors(self):
        covered = set()
        for case in VECTORS["generator_vectors"]:
            inputs = case["input"]
            with self.subTest(case=case["name"]):
                covered.add((inputs["mode"], inputs.get("derivation", engine.LEGACY_DERIVATION)))
                self.assertEqual(engine.generate_secret(**inputs), case["expected_secret"])
                bits, summary = engine.estimate_entropy(inputs["mode"], inputs["config"])
                self.assertAlmostEqual(bits, case["expected_entropy"]["bits"], delta=1e-12)
                self.assertEqual(summary, case["expected_entropy"]["summary"])
                if "legacy_generate_password_input" in case:
                    self.assertEqual(engine.generate_password(**case["legacy_generate_password_input"]),
                                     case["expected_secret"])
        self.assertEqual(covered, {(mode, derivation) for mode in engine.DEFAULTS
                                   for derivation in (engine.LEGACY_DERIVATION, engine.FRAMED_DERIVATION)})

    def test_shared_fingerprints_and_validation(self):
        for case in VECTORS["fingerprints"]:
            self.assertEqual(engine.fingerprint(case["key2"]), case["expected_fingerprint"])
        for case in VECTORS["validation_errors"]:
            with self.subTest(case=case["name"]):
                with self.assertRaises(engine.VaultError) as error:
                    engine.generate_secret(**case["input"])
                self.assertEqual(str(error.exception), case["expected_generate_error"])
                inputs = case["input"]
                with self.assertRaises(engine.VaultError) as error:
                    engine.estimate_entropy(inputs["mode"], inputs["config"])
                self.assertEqual(str(error.exception), case["expected_entropy_error"])

    def test_entropy(self):
        cases = [
            ("password", {}, 16 * math.log2(75)),
            ("pattern", {"pattern": "U-dd"}, math.log2(26) + 2 * math.log2(10)),
            ("passphrase", {}, 32 + math.log2(100)),
            ("pin", {"no_repeats": True}, math.log2(10) + 5 * math.log2(9)),
        ]
        for mode, config, expected in cases:
            with self.subTest(mode=mode):
                bits, summary = engine.estimate_entropy(mode, config)
                self.assertAlmostEqual(bits, expected)
                self.assertTrue(summary)

    def test_invalid_settings(self):
        for mode, config in [
            ("password", {"exclude_chars": engine.UPPER}),
            ("password", {"min_upper": 16}),
            ("password", {"upper": False, "lower": False, "start_with_letter": True}),
            ("password", {"min_digits": 16, "min_upper": 0, "min_lower": 0, "min_symbols": 0,
                          "start_with_letter": True}),
            ("pattern", {"pattern": "abc-123"}),
            ("pattern", {"pattern": "d" * 65}),
            ("passphrase", {"word_count": 13}),
            ("pin", {"length": 3}),
        ]:
            with self.subTest(mode=mode, config=config):
                with self.assertRaises(engine.VaultError):
                    engine.estimate_entropy(mode, config)
                with self.assertRaises(engine.VaultError):
                    generate(mode, config)

    def test_long_password_with_wide_symbol_pool(self):
        symbols = "".join(chr(i) for i in range(0x400, 0x600))
        config = {"length": 64, "upper": False, "lower": False, "digits": False,
                  "custom_symbols": symbols}
        with patch.object(hashlib, "pbkdf2_hmac", wraps=hashlib.pbkdf2_hmac) as derive:
            result = generate("password", config)
        self.assertEqual(len(result), 64)
        self.assertTrue(set(result) <= set(symbols))
        self.assertEqual(derive.call_args.args[-1], 192)

    def test_passphrase_validation_accepts_shortest_and_longest_words(self):
        shortest = min(WORDS, key=len).title()
        longest = max(WORDS, key=len).title()
        vault = engine.empty_vault()
        vault["accounts"]["children"].append({
            "type": "account", "id": engine.new_id(), "label": "Example", "identifier": "",
            "version": 1, "mode": "passphrase", "config": {"word_count": 3, "separator": ""},
            "password": shortest + longest + shortest + "04", "custom_fields": [], "note": "",
        })
        engine.validate_vault(vault)


class SharedVaultTests(unittest.TestCase):
    def test_save_retries_when_another_writer_holds_the_commit_lock(self):
        vault = engine.empty_vault()
        retrying = Event()
        lock_file = vault_crypto._lock_file

        def observe_retry(lock, check_active):
            checked = False

            def observe():
                nonlocal checked
                check_active()
                if checked:
                    retrying.set()
                checked = True

            lock_file(lock, observe)

        with tempfile.TemporaryDirectory() as directory, ThreadPoolExecutor() as writer:
            path = Path(directory) / "vault.json"
            with vault_crypto._commit_lock(path, vault_crypto._continue_write):
                with patch.object(vault_crypto, "_lock_file", side_effect=observe_retry):
                    pending = writer.submit(engine.save_vault, path, "fixture key", vault)
                    self.assertTrue(retrying.wait(timeout=vault_crypto.COMMIT_LOCK_TIMEOUT_SECONDS))
                    self.assertFalse(path.exists())
            pending.result(timeout=vault_crypto.COMMIT_LOCK_TIMEOUT_SECONDS)
            self.assertEqual(engine.load_vault(path, "fixture key"), vault)

    def test_legacy_derivation_field_presence_survives_encrypted_round_trip(self):
        vault = engine.empty_vault()
        for label, recipe in VECTORS["legacy_derivation_serialization"].items():
            vault["accounts"]["children"].append({
                "id": engine.new_id(), "type": "account", "label": label, "identifier": "",
                "version": engine.LIMITS["version"][0], "custom_fields": [], "note": "", **recipe,
            })
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vault.json"
            engine.save_vault(path, "fixture key", vault)
            loaded = engine.load_vault(path, "fixture key")
            self.assertEqual(loaded, vault)

    @staticmethod
    def read_plaintext(envelope, key1):
        salt, iv, data = (base64.b64decode(envelope[name], validate=True) for name in ("salt", "iv", "data"))
        key = hashlib.pbkdf2_hmac("sha256", key1.encode(), salt, 600_000, 32)
        return AESGCM(key).decrypt(iv, data, None)

    def test_desktop_and_android_envelopes_and_saved_key2(self):
        previous = VECTORS["vault_round_trip"]
        fixture = VECTORS["recipe_vault_round_trip"]
        self.assertEqual(set(fixture["envelopes"]), {"pc", "android"})
        cases = {"previous_pc": (previous, previous["envelope"])} | {
            platform: (fixture, envelope) for platform, envelope in fixture["envelopes"].items()
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault.json")
            for platform, (case, envelope) in cases.items():
                with self.subTest(platform=platform):
                    key1, expected = case["key1"], case["decrypted_vault"]
                    path.write_bytes(json.dumps(envelope, separators=(",", ":")).encode())
                    self.assertEqual(json.loads(self.read_plaintext(envelope, key1)), expected)
                    vault, revision = engine.load_vault_revision(path, key1)
                    self.assertEqual(vault, expected)
                    if case is fixture:
                        key2 = vault["saved_key2"]
                        with self.assertRaisesRegex(engine.VaultError, "Incorrect vault key"):
                            engine.load_vault(path, key2)
                        for entry in vault["accounts"]["children"]:
                            secret = engine.generate_secret(
                                key2, entry["label"], entry["identifier"], entry["version"],
                                entry["mode"], entry["config"], derivation=entry["derivation"],
                            )
                            self.assertEqual(secret, entry["password"])
                    engine.save_vault(path, key1, vault, expected_revision=revision)
                    replacement = json.loads(path.read_bytes())
                    self.assertNotEqual(replacement, envelope)
                    self.assertEqual(set(replacement), {"salt", "iv", "data"})
                    self.assertEqual(self.read_plaintext(replacement, key1),
                                     json.dumps(vault, ensure_ascii=False, separators=(",", ":")).encode())
                    self.assertEqual(engine.load_vault(path, key1), expected)

    def test_shared_encrypted_migrations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault.json")
            for case in VECTORS["schema_migrations"]:
                with self.subTest(case=case["name"]):
                    original = json.dumps(case["envelope"]).encode()
                    path.write_bytes(original)
                    key1 = case["key1"]
                    migrated = engine.load_vault(path, key1)
                    self.assertEqual(path.read_bytes(), original)
                    expected = deepcopy(case["decrypted_vault"])
                    if case.get("imported_note"):
                        note_id = migrated["notes"]["children"][0]["id"]
                        self.assertEqual(UUID(note_id).version, 4)
                        expected["notes"]["children"][0]["id"] = note_id
                    self.assertEqual(migrated, expected)
                    engine.save_vault(path, key1, migrated)
                    self.assertEqual(engine.load_vault(path, key1), expected)
                    self.assertEqual(json.loads(self.read_plaintext(json.loads(path.read_bytes()), key1)), expected)

    def test_rejects_duplicate_fields_and_invalid_envelope_encoding(self):
        case = VECTORS["vault_round_trip"]
        envelope = case["envelope"]
        salt = base64.b64decode(envelope["salt"])
        iv = base64.b64decode(envelope["iv"])
        key = hashlib.pbkdf2_hmac("sha256", case["key1"].encode(), salt, 600_000, 32)
        duplicate_payload = br'{"identifiers":[],"accounts":{"id":"root","\u0069d":"root"}}'
        ciphertext = base64.b64encode(AESGCM(key).encrypt(iv, duplicate_payload, None)).decode()
        invalid = {
            "duplicate envelope": json.dumps(envelope).replace("{", r'{"sa\u006ct":"unused",', 1),
            "duplicate payload": json.dumps(envelope | {"data": ciphertext}),
            "extra padding": json.dumps(envelope | {"iv": envelope["iv"] + "===="}),
            "non-JSON number": json.dumps(envelope | {"iv": float("nan")}),
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault.json")
            for name, contents in invalid.items():
                with self.subTest(name=name):
                    path.write_text(contents, encoding="utf-8")
                    message = "Duplicate JSON field" if name.startswith("duplicate") else "Invalid or damaged vault file"
                    with self.assertRaisesRegex(engine.VaultError, message):
                        engine.load_vault(path, case["key1"])


class MigrationTests(unittest.TestCase):
    def test_previous_tree_vault_gets_defaults_on_unlock(self):
        vault = engine.empty_vault()
        del vault["saved_key2"]
        entry = {"type": "account", "id": engine.new_id(), "label": "fb",
                 "identifier": "a@gmail.com", "version": 1, "mode": "pin", "config": {},
                 "password": "123456", "custom_fields": []}
        folder = {"type": "folder", "name": "Gaming", "id": engine.new_id(), "children": [entry]}
        hint = "café 🔑\nRecovery email"
        folder["children"].extend([
            entry | {"id": engine.new_id(), "key2_hint": hint},
            entry | {"id": engine.new_id(), "key2_hint": "old", "note": "preferred"},
        ])
        vault["accounts"]["children"].append(folder)
        salt, iv = bytes(range(16)), bytes(range(12))
        key = hashlib.pbkdf2_hmac("sha256", b"old key", salt, 600_000, 32)
        data = AESGCM(key).encrypt(iv, json.dumps(vault).encode(), None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault")
            path.write_text(json.dumps({k: base64.b64encode(v).decode()
                            for k, v in (("salt", salt), ("iv", iv), ("data", data))}))
            original = path.read_bytes()
            migrated = engine.load_vault(path, b"old key")
            self.assertEqual(original, path.read_bytes())
            self.assertEqual(migrated["saved_key2"], "")
            accounts = migrated["accounts"]["children"][0]["children"]
            self.assertEqual([a["note"] for a in accounts], ["", hint, "preferred"])
            self.assertTrue(all("key2_hint" not in a for a in accounts))
            account = accounts[0]
            account["key2_hint"] = "obsolete"
            with self.assertRaises(engine.VaultError):
                vault_schema.validate_vault(migrated)
            del account["key2_hint"]
            for field, obj in (("saved_key2", migrated), ("note", account)):
                for invalid in (None, 5, "\ud800"):
                    with self.subTest(field=field, invalid=repr(invalid)):
                        obj[field] = invalid
                        with self.assertRaises(engine.VaultError):
                            engine.validate_vault(migrated)
                obj[field] = "café 🔑"
            engine.save_vault(path, b"old key", migrated)
            self.assertEqual(set(json.loads(path.read_bytes())), {"salt", "iv", "data"})
            self.assertEqual(engine.load_vault(path, b"old key"), migrated)

    def test_encrypted_legacy_vault(self):
        # Construct the old envelope independently of the current writer.
        legacy_id = engine.new_id()
        legacy = {"emails": ["a@gmail.com"], "notes": "original note", "accounts": [{
            "id": legacy_id, "label": "fb", "email": "a@gmail.com", "version": 1001,
            "length": 16, "rules": dict.fromkeys(engine.POOLS, True), "password": "LIr!LjptMS+ENK0H",
        }]}
        salt, iv = bytes(range(16)), bytes(range(12))
        key = hashlib.pbkdf2_hmac("sha256", b"test vault", salt, 600_000, 32)
        data = AESGCM(key).encrypt(iv, json.dumps(legacy).encode(), None)
        envelope = {k: base64.b64encode(v).decode("ascii")
                    for k, v in (("salt", salt), ("iv", iv), ("data", data))}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault")
            original = json.dumps(envelope).encode()
            path.write_bytes(original)
            vault = engine.load_vault(path, b"test vault")
            self.assertEqual(path.read_bytes(), original)
            entry = vault["accounts"]["children"].pop()
            self.assertEqual((entry["id"], entry["identifier"], entry["version"], entry["password"]),
                             (legacy_id, "a@gmail.com", 1001, legacy["accounts"][0]["password"]))
            self.assertEqual(engine.generate_secret("sample key 2", entry["label"], entry["identifier"],
                                                    entry["version"], entry["mode"], entry["config"]),
                             entry["password"])
            self.assertEqual(vault["identifiers"], legacy["emails"])
            self.assertEqual(vault["notes"]["children"][0]["content"], legacy["notes"])
            self.assertEqual(entry["custom_fields"], [])
            self.assertEqual(entry["note"], "")
            self.assertEqual(vault["saved_key2"], "")
            self.assertEqual(entry["config"], engine.DEFAULTS["password"])
            vault["accounts"]["children"].append({
                "type": "folder", "name": "Work", "id": engine.new_id(), "children": [entry],
            })
            entry["custom_fields"].append({"key": "Recovery", "value": "example"})
            vault["presets"].append({"name": "Long PIN", "mode": "pin", "config": {"length": 12}})
            engine.save_vault(path, b"test vault", vault)
            self.assertEqual(engine.load_vault(path, b"test vault"), vault)


if __name__ == "__main__":
    unittest.main()
