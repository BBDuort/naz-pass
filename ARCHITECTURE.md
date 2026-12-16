# NazPass architecture

NazPass has two offline clients. They exchange one encrypted vault file and share test fixtures. Each client implements its own engine.

| Path | Responsibility |
| --- | --- |
| `pc/` | Python engine, PyQt6 UI and pytest suites under `tests/` |
| `android/` | Gradle project with Kotlin engine and Compose UI under `app/src/main/java/com/nazpass/`, JVM and Robolectric tests under `app/src/test/` |
| `spec/` | Shared test vectors and Python side of the live vault exchange |
| `web/` | Empty placeholder |
| `scripts/` | Source hygiene checks |
| `build_apps.py` | Packages the PyInstaller desktop executable and Android debug APK into `apps/` |

## Shared engine contracts

- **Vault data** — `vault_schema.py` and `VaultSchema.kt` migrate legacy input and validate identifiers, account and note trees, generator presets and optional `saved_key2`. Android uses `VaultJson.kt` for JSON encoding and decoding.
- **Key 1** — `vault_crypto.py` and `VaultCrypto.kt` derive a 32-byte key with PBKDF2-HMAC-SHA256 (600,000 iterations). Each write uses a fresh 16-byte salt and 12-byte IV. AES-256-GCM encrypts compact UTF-8 JSON without additional authenticated data. The JSON envelope holds Base64 `salt`, `iv` and `data` (ciphertext followed by the 16-byte tag).
- **Key 2** — `generator.py` and `Generator.kt` use PBKDF2-HMAC-SHA256 (100,000 iterations). Legacy salts encode `label|identifier|vN`. Format 2 starts with `NazPass recipe v2` and a NUL byte, then frames the label, identifier and decimal version with each field’s decimal UTF-8 byte length and a colon. Preserve the saved format, mode, settings and word-list order to reproduce passwords, patterns, passphrases and PINs.

## Write paths

- **Desktop** — `vault_commit.py` coordinates cancellation. The engine flushes and syncs a temporary file in the destination directory, checks the expected SHA-256 revision under a lock, then calls `os.replace`. For new files, `system.py` publishes a staged vault using a non-overwriting rename or hard link.
- **Android** — `VaultCrypto` syncs and atomically moves local files. For SAF documents, `VaultDocuments` checks the revision, journals the original and replacement encrypted bytes in `noBackupFilesDir`, then rechecks the document before commit. It reads the write back, verifies size and bytes including any padding, and attempts a verified restore on failure. The journal supports recovery after interruption.

## UI map

| Area | Desktop (`pc/ui/`) | Android (`com/nazpass/ui/`) |
| --- | --- | --- |
| Entry, unlock and session | `pc/main.py` → `window`, `gate`, `workspace` | `MainActivity` → `NazPass`, `Gate`, `VaultSession`, `VaultCommit` |
| Navigation and notes | `accounts_tree`, `tree_move`, `account_detail`, `notepad` | `Workspace`, `WorkspaceState`, `VaultTree` |
| Editing and generation | `account_editor`, `generator_panel`, `recipe_presentation` | `EntryEditor`, `EntryDraft`, `RecipePresentation` |
| Reveal and clipboard | `reveal*`, `system`, `window` | `PrivateContent`, `RevealNoteField`, `SecretClipboard` |
| Shared presentation | `theme`, `widgets`, `banner`, `transitions` | `Ui`, `ThemePalette`, `Components`, `EditorTransitions` |

## Parity checks

Both engine suites use [vectors.json](spec/vectors.json) for deterministic outputs, validation and vault fixtures. With `NAZPASS_PC_PYTHON` set, `LiveVaultRoundTripTest` calls [round_trip.py](spec/round_trip.py) to create a desktop vault. Kotlin edits a custom field and note, rotates Key 1 and rejects the old key. Python checks the data and exact decrypted JSON bytes, saves again, and Kotlin reopens the result. See [verification commands](AGENTS.md#verification).
