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
from pc.engine import generator, vault_crypto, vault_fields, vault_json, vault_schema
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

    def test_unpaired_surrogate_key2_raises_vault_error(self):
        invalid_key = "\ud800"
        with self.assertRaises(engine.VaultError):
            engine.fingerprint(invalid_key)
        with self.assertRaises(engine.VaultError):
            engine.generate_secret(invalid_key, "fb", "a@gmail.com", 1, "password", {})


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
                    expected = vault_schema.canonical_vault(expected)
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


class VaultV4Tests(unittest.TestCase):
    def setUp(self):
        self.vault = deepcopy(VECTORS["v4_vault"])
        self.manual, self.pin = self.vault["accounts"]["children"][0]["children"]
        self.work, self.default = self.vault["key2_profiles"]

    def test_shared_account_uri_vectors(self):
        vectors = VECTORS["account_uris"]
        for value, expected in vectors["normalize"].items():
            with self.subTest(value=value):
                self.assertEqual(engine.normalize_uri(value), engine.AccountUri(*expected) if expected else None)
        for case in vectors["matches"]:
            with self.subTest(case=case):
                self.assertEqual(engine.uri_matches(case["saved"], case["target"]), case["expected"])
        for invalid in [*vectors["invalid_lists"], ["\ud800"], ["\udfff"], [b"\xff"]]:
            self.manual["uris"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(engine.VaultError):
                engine.validate_vault(self.vault)

    def test_account_uri_defaults_and_order(self):
        original = vault_json.encode_json(self.vault)
        account = vault_schema.canonical_vault(self.vault)["accounts"]["children"][0]["children"][0]
        self.assertEqual(account["uris"], [])
        self.manual["uris"] = []
        self.assertEqual(vault_json.encode_json(vault_schema.canonical_vault(self.vault)), original)
        values = ["example.org", "androidapp://com.example.app", "example.org"]
        self.manual["uris"] = values
        self.manual["future_account"] = {"uris": []}
        saved = vault_schema.canonical_vault(self.vault)
        self.assertEqual(saved, self.vault)
        self.assertEqual(saved["accounts"]["children"][0]["children"][0]["uris"], values)

    def test_auto_saved_folder_is_top_level_ordered_and_reused(self):
        children = self.vault["accounts"]["children"]
        children[0]["children"].append(dict(id=engine.new_id(), name="Auto-Saved", type="folder", children=[]))
        children.append(dict(self.manual, id=engine.new_id(), label="Auto-Saved"))
        before = deepcopy(children)
        folder = engine.ensure_auto_saved_folder(self.vault)
        self.assertEqual(children, before + [folder])
        self.assertEqual(folder["name"], "Auto-Saved")
        folder["name"] = "aUTO-sAVED"
        self.assertIs(engine.ensure_auto_saved_folder(self.vault), folder)
        self.assertEqual(children, before + [folder])
        engine.validate_vault(self.vault)

    def test_unknown_numbers_retain_precision_and_exponents(self):
        encoded = b'{"future":[1.00000000000000001,1e-07,-0.0]}'
        parsed = deepcopy(vault_json.parse_json(encoded))
        self.assertEqual(vault_json.encode_json(parsed), encoded)

    def test_extensions_survive_encrypted_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "vault")
            key = "v4 fixture key"
            engine.save_vault(path, key, self.vault)
            opened = engine.load_vault(path, key)
            self.assertEqual(opened, self.vault)
            opened["accounts"]["children"][0]["children"][0]["custom_fields"][0]["value"] = "Edited"
            opened["settings"]["theme"] = vault_fields.THEME_CARBON
            engine.save_vault(path, key, opened)
            self.manual["custom_fields"][0]["value"] = "Edited"
            self.vault["settings"]["theme"] = vault_fields.THEME_CARBON
            self.assertEqual(engine.load_vault(path, key), self.vault)
            plaintext = SharedVaultTests.read_plaintext(json.loads(path.read_bytes()), key)
            self.assertEqual(plaintext, json.dumps(self.vault, ensure_ascii=False, separators=(",", ":")).encode())

    def test_manual_defaults_and_detached_references(self):
        del self.manual["version"]
        self.manual.update(key2_profile_id="", custom_key2="")
        self.pin["key2_profile_id"] = engine.new_id()
        result = vault_schema.canonical_vault(self.vault)
        manual, pin = result["accounts"]["children"][0]["children"]
        self.assertEqual(manual["version"], engine.LIMITS["version"][0])
        self.assertTrue({"derivation", "key2_profile_id", "custom_key2"}.isdisjoint(manual))
        self.assertEqual(pin, self.pin)
        self.assertEqual(engine.resolve_key2(result, pin), "")
        self.assertEqual(engine.resolve_key2(result, pin, use_default=True), self.default["key"])
        with self.assertRaisesRegex(engine.VaultError, "Manual"):
            generate(engine.MANUAL, {})
        self.assertIn("Manual", engine.estimate_entropy(engine.MANUAL, manual["config"])[1])
        self.assertEqual(generate("pin", self.pin["config"]), generate("pin", {}))

    def test_profile_precedence_bridge_and_deletion(self):
        self.assertEqual(engine.resolve_key2(self.vault, self.manual), self.manual["custom_key2"])
        self.pin["key2_profile_id"] = self.work["id"].upper()
        self.assertEqual(engine.resolve_key2(self.vault, self.pin), self.work["key"])
        self.assertEqual(engine.saved_key2(self.vault), self.default["key"])
        engine.set_saved_key2(self.vault, "Updated")
        self.assertEqual(self.default["key"], "Updated")
        self.assertNotIn("saved_key2", self.vault)
        expected = deepcopy(self.vault)
        expected["key2_profiles"].remove(self.work)
        for account in expected["accounts"]["children"][0]["children"]:
            del account["key2_profile_id"]
        engine.delete_key2_profile(self.vault, self.work["id"].upper())
        self.assertEqual(self.vault, expected)
        engine.delete_key2_profile(self.vault, self.default["id"])
        self.assertEqual(engine.resolve_key2(self.vault, self.pin, use_default=True), "")

    def test_partial_settings_and_inclusive_bounds(self):
        partial = {"theme": "future", "extension": [None]}
        self.vault["settings"] = partial
        self.assertEqual(vault_schema.canonical_vault(self.vault)["settings"], engine.default_settings() | partial)
        for name, bounds in (("idle_lock_minutes", vault_fields.IDLE_LOCK_MINUTES_RANGE),
                             ("clipboard_clear_seconds", vault_fields.CLIPBOARD_CLEAR_SECONDS_RANGE)):
            for value in bounds:
                partial[name] = value
                engine.validate_vault(self.vault)
            for value in (bounds[0] - 1, bounds[1] + 1, True, float(bounds[0]), None):
                partial[name] = value
                with self.assertRaises(engine.VaultError):
                    engine.validate_vault(self.vault)
            del partial[name]

    def test_known_fields_and_future_json_are_strict(self):
        settings = self.vault["settings"]
        duplicate = self.work | {"id": self.work["id"].upper()}
        custom_theme = settings["custom_themes"][0]
        duplicate_theme = custom_theme | {"id": custom_theme["id"].upper()}
        for target, name, invalid in (
            (self.vault, "settings", [None, []]),
            (settings, "theme", [None, False]),
            (settings, "custom_colors", [[], {"token": None}, {"\ud800": "bad"}]),
            (settings, "auto_save", [None, 1]),
            (settings, "protect_screenshots", [None, 1, "true"]),
            (settings, "custom_themes", [None, {}, [{}], [custom_theme, duplicate_theme]]),
            (custom_theme, "id", ["", "bad", None]),
            (custom_theme, "name", [" \u0085", None]),
            (custom_theme, "colors", [None, [], {"accent": None}, {"\ud800": "#112233"}]),
            (self.vault, "key2_profiles", [None, {}, [self.work, duplicate], [{}]]),
            (self.work, "id", ["", "bad"]),
            (self.work, "name", [" \u0085", None]),
            (self.work, "key", [False, "\ud800"]),
            (self.manual, "password", ["", None, "\ud800"]),
            (self.manual, "version", [False, None, 0]),
            (self.manual, "key2_profile_id", ["bad", None]),
            (self.manual, "custom_key2", [None, "\ud800"]),
            (self.manual, "config", [None, []]),
            (self.pin, "config", [{"future": True, "length": False}]),
            (self.vault, "future_root", [[{"bad": "\ud800"}], {False: None}, float("nan"), float("inf")]),
        ):
            original = target[name]
            for value in invalid:
                with self.subTest(field=name, value=repr(value)), self.assertRaises(engine.VaultError):
                    target[name] = value
                    engine.validate_vault(self.vault)
            target[name] = original

    def test_six_builtin_themes_defaults_and_next_custom_theme_name(self):
        self.assertEqual(
            engine.BUILTIN_THEMES,
            (
                vault_fields.THEME_CARBON,
                vault_fields.THEME_PURE_BLACK,
                vault_fields.THEME_MIDNIGHT_SLATE,
                vault_fields.THEME_CLEAN_LIGHT,
                vault_fields.THEME_COOL_SLATE_LIGHT,
                vault_fields.THEME_WARM_PAPER,
            ),
        )
        defaults = engine.default_settings()
        self.assertEqual(defaults["theme"], vault_fields.THEME_CARBON)
        self.assertTrue(defaults["protect_screenshots"])
        self.assertEqual(defaults["custom_themes"], [])
        self.assertEqual(engine.next_custom_theme_name([]), "Custom 1")
        themes = [
            {"id": engine.new_id(), "name": "custom 1", "colors": {}},
            {"id": engine.new_id(), "name": "CUSTOM 3", "colors": {}},
        ]
        self.assertEqual(engine.next_custom_theme_name(themes), "Custom 2")
        themes.append({"id": engine.new_id(), "name": " Custom 2 ", "colors": {}})
        self.assertEqual(engine.next_custom_theme_name(themes), "Custom 4")

    def test_reveal_animation_default_omission_order_and_validation(self):
        original = engine.empty_vault()
        original["settings"]["extension"] = [True, None]
        expected = vault_json.encode_json(original)
        self.assertNotIn(b"reveal_animation", expected)
        self.assertTrue(vault_fields.read_settings({})["reveal_animation"])
        original["settings"]["reveal_animation"] = True
        canonical = vault_schema.canonical_vault(original)
        self.assertTrue(canonical["settings"]["reveal_animation"])
        self.assertNotIn("reveal_animation", canonical["settings"])
        self.assertEqual(vault_json.encode_json(canonical), expected)
        original["settings"]["reveal_animation"] = False
        canonical_off = vault_schema.canonical_vault(original)
        self.assertFalse(canonical_off["settings"]["reveal_animation"])
        self.assertEqual(
            list(canonical_off["settings"].keys()),
            [*vault_fields.SETTINGS_ORDER, "extension"],
        )
        encoded_off = vault_json.encode_json(canonical_off)
        self.assertIn(b'"reveal_animation":false,"extension":[true,null]', encoded_off)
        for invalid in (None, 0, 1, "false", [], {}):
            with self.subTest(value=repr(invalid)), self.assertRaises(engine.VaultError):
                vault_fields.read_settings({"reveal_animation": invalid})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reveal.json"
            key = b"sample key"
            engine.save_vault(path, key, canonical_off)
            loaded = engine.load_vault(path, key)
            self.assertFalse(loaded["settings"]["reveal_animation"])
            self.assertEqual(loaded["settings"]["extension"], [True, None])
            loaded["settings"].pop("reveal_animation", None)
            engine.save_vault(path, key, loaded)
            reopened = engine.load_vault(path, key)
            self.assertTrue(reopened["settings"]["reveal_animation"])
            self.assertNotIn("reveal_animation", reopened["settings"])


class MigrationTests(unittest.TestCase):
    def test_previous_tree_vault_gets_defaults_on_unlock(self):
        vault = engine.empty_vault()
        del vault["settings"], vault["key2_profiles"]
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
            vault_schema.validate_vault(migrated)
            for field, obj in (("saved_key2", migrated), ("note", account)):
                for invalid in (None, 5, "\ud800"):
                    with self.subTest(field=field, invalid=repr(invalid)):
                        obj[field] = invalid
                        with self.assertRaises(engine.VaultError):
                            engine.validate_vault(migrated)
                obj[field] = "café 🔑"
            del migrated["saved_key2"]
            engine.save_vault(path, b"old key", migrated)
            self.assertEqual(set(json.loads(path.read_bytes())), {"salt", "iv", "data"})
            self.assertEqual(engine.load_vault(path, b"old key"), migrated)

    def test_encrypted_legacy_vault(self):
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
