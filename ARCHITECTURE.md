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

- **Vault data** — `vault_schema.py` and `VaultSchema.kt` validate the decrypted model and migrate older vaults in memory. `vault_json.py` and `VaultJson.kt` handle strict JSON. Android maps typed objects to JSON in `VaultData.kt`.
- **Key 1** — `vault_crypto.py` and `VaultCrypto.kt` derive a 32-byte key with PBKDF2-HMAC-SHA256 (600,000 iterations). Each write uses a fresh 16-byte salt and 12-byte IV. AES-256-GCM encrypts compact UTF-8 JSON without additional authenticated data. The JSON envelope holds Base64 `salt`, `iv` and `data` (ciphertext followed by the 16-byte tag).
- **Key 2** — `generator.py` and `Generator.kt` use PBKDF2-HMAC-SHA256 (100,000 iterations). Legacy salts encode `label|identifier|vN`. Format 2 starts with `NazPass recipe v2` and a NUL byte, then frames the label, identifier and decimal version with each field’s decimal UTF-8 byte length and a colon. Preserve the saved format, mode, settings and word-list order to reproduce passwords, patterns, passphrases and PINs.

## v4 vault contract

The encrypted file is the only source of vault data, settings, colors and Key 2 profiles. Unlocking an older vault leaves its file untouched. The next manual or automatic save writes the v4 shape without a separate schema version or `saved_key2` field.

### Structure and compatibility

- The root requires `identifiers` (strings), `accounts` and `notes` (folder trees), and `presets` (named mode and config objects). Each tree starts at `root`, named `Accounts` or `Notes`. Folders nest up to 20 levels. Descendant UUID v4 IDs are unique within each tree, ignoring case. Folder, note, preset and profile names must contain non-whitespace text.
- v4 preserves unknown JSON fields on the root, settings, profiles, folders, accounts, notes, custom fields, presets and both kinds of config. Python retains the dictionaries. Kotlin carries extension maps through data-class copies. Configs retain their original fields while generation uses only settings recognized for the selected mode. A client editing one field must carry the other fields through unchanged.
- Both readers reject duplicate JSON keys, non-JSON numeric constants, malformed UTF-8 and unpaired surrogates, including in extensions. Known fields keep their type and range checks. Unknown values may contain nested arrays, objects, nulls and precise decimal numbers. Compact encoding preserves fractional number tokens across clients. The outer envelope still requires exactly its three fields.
- Old flat accounts and notes migrate to trees. Older tree vaults without either v4 block use an existing account note, then the legacy `key2_hint`, then empty text. In v4, `note` is required and an extra `key2_hint` is preserved.

### Settings

`vault_fields.py` and `VaultSettings.kt` fill missing `settings` or individual missing fields from these defaults. Explicit nulls are invalid.

| Field | Default | Accepted values |
| --- | --- | --- |
| `theme` | `midnight_slate` | Any string. Built-ins are `midnight_slate`, `carbon`, `cool_slate_light` and `warm_paper`. Preserve an unrecognized ID for a future client. |
| `custom_colors` | `{}` | UTF-8 string token names mapped to UTF-8 string values |
| `auto_save` | `true` | Boolean |
| `idle_lock_minutes` | `5` | Integer from 1 through 60 |
| `clipboard_clear_seconds` | `20` | Integer from 5 through 300 |

The desktop Gate always starts in Midnight Slate. Unlock applies the vault's palette and timer values. Lock and close restore the defaults and stop the idle timer. The Settings tab edits individual fields in place, preserving extensions. Changing clipboard expiry recalculates the time left from the original copy, including the progress bar. Expiry still checks clipboard ownership. Android stores the settings for a later UI pass.

### Desktop color tokens

`palettes.py` defines the four presets and resolves overrides. The shared token names are case sensitive. Each value is a `#RRGGBB` string with exactly six hexadecimal digits. The editor checks the JSON object and string types before Apply. Unknown tokens and malformed colors survive a save but have no visual effect. An unknown theme displays Midnight Slate until the user chooses a preset. Reset Custom Colors clears just the override object.

| Tokens | Purpose |
| --- | --- |
| `background`, `surface`, `surface_alt` | Window and input wells, panels and lists, secondary controls and alternate rows |
| `border` | Panel outlines and dividers |
| `text`, `text_muted` | Main content and supporting text |
| `accent`, `accent_text` | Primary actions, selection and focus, plus ink on filled actions and selections |
| `danger`, `success`, `warning` | Destructive controls and message severity |

`theme.py` applies the resolved palette to Qt, the window stylesheet and custom checkbox drawing. Hover, disabled and badge colors derive from the shared tokens. The vault stores only explicit overrides.

### Key 2 profiles

`key2_profiles` is an ordered list. Each entry has a unique UUID v4 `id`, a `name` and a UTF-8 string `key`. When the list is absent, a nonempty legacy `saved_key2` becomes one profile named `Default` with ID `00000000-0000-4000-8000-000000000001`. Empty or absent legacy keys yield an empty list. An explicit list takes precedence.

`resolve_key2` and `VaultData.resolveKey2` use a nonempty account `custom_key2` first, followed by a matching `key2_profile_id`. A well-formed UUID with no match is detached. Only an explicit fallback request uses the deterministic default profile or, if absent, the first profile. An unresolved key returns empty text. Saving omits empty account overrides.

The existing remember control reads and updates that default or first profile. Clearing it clears the key while retaining profile metadata and references. `delete_key2_profile` mutates the desktop vault and `VaultData.deleteKey2Profile` returns an updated Android vault. Both remove matching references throughout the account tree and leave custom overrides and stored passwords intact.

### Manual accounts

An account with `mode` set to `manual` stores a nonempty UTF-8 password. Its `config` is an object with no required settings. Its positive integer `version` defaults to 1. Omitted `derivation` stays omitted. Explicit derivation values still undergo validation. Generation raises `VaultError` and recipe views show entropy as unavailable. The four generated modes retain their password matching and derivation rules.

## Write paths

- **Desktop** — `vault_commit.py` coordinates cancellation. The engine flushes and syncs a temporary file in the destination directory, checks the expected SHA-256 revision under a lock, then calls `os.replace`. For new files, `system.py` publishes a staged vault using a non-overwriting rename or hard link.
- **Android** — `VaultCrypto` syncs and atomically moves local files. For SAF documents, `VaultDocuments` checks the revision, journals the original and replacement encrypted bytes in `noBackupFilesDir`, then rechecks the document before commit. It reads the write back, verifies size and bytes including any padding, and attempts a verified restore on failure. The journal supports recovery after interruption.

## UI map

| Area | Desktop (`pc/ui/`) | Android (`com/nazpass/ui/`) |
| --- | --- | --- |
| Entry, unlock and session | `pc/main.py` → `window`, `gate`, `workspace` | `MainActivity` → `NazPass`, `Gate`, `VaultSession`, `VaultCommit` |
| Settings and saving | `settings`, `vault_saves`, `vault_commit` | `VaultSession`, `VaultCommit` |
| Navigation and notes | `accounts_tree`, `tree_move`, `account_detail`, `notepad` | `Workspace`, `WorkspaceState`, `VaultTree` |
| Editing and generation | `account_editor`, `entry_password`, `extra_details`, `generator_panel`, `recipe_presentation` | `EntryEditor`, `EntryDraft`, `RecipePresentation` |
| Reveal and clipboard | `reveal*`, `system`, `window` | `PrivateContent`, `RevealNoteField`, `SecretClipboard` |
| Shared presentation | `palettes`, `theme`, `widgets`, `banner`, `transitions` | `Ui`, `ThemePalette`, `Components`, `EditorTransitions` |

### Desktop account lookup and editing

`account_detail.py` opens each account with **Recipe & Details** collapsed. The breadcrumb, service and stored password stay in view. Login, note and custom fields appear when present. Expanding the section shows the version, mode, preset, length, pools and entropy estimate. Manual entries show the version, mode and unavailable entropy status.

`account_editor.py` uses a single scrollable form with a fixed action row. The identifier suggestions, mode and password share the form with Key 2, its fingerprint, the preset and live entropy for generated modes. **Advanced Rules** opens the version, mode-specific controls and preset actions inline. **Extra Details** opens automatically for an existing note or custom fields. Both sections use `CollapsibleSection` in `widgets.py`. Toggling a section leaves the draft unchanged.

`entry_password.py` keeps manual text separate from the read-only generated result and masks the field on mode changes. Manual accepts a nonempty password and hides generation controls. Generated previews are valid only for the matching recipe, ignoring minimums on disabled pools. Changing Key 2 invalidates the result. **Generate** previews a password. **Generate & Save** commits it through the same entry update as **Save Entry**. Each request belongs to the current form. Changes, navigation, loading another account and disposal invalidate outstanding callbacks.

Generated entries retain their original derivation at the saved version, including the distinction between an omitted field and an explicit Format 1. New entries, upgrades from Manual and version changes use Format 2. Versions above the editor limit survive until **Change Version** is selected. Saving Manual removes the derivation field and keeps a positive version. The workspace updates the account in place, keeping Key 2 overrides and unknown account fields. The editor merges unrecognized config fields and each surviving custom field's original data into the saved values.

### Desktop save lifecycle

`workspace.py` keeps Accounts, Notepad and Settings beside the status indicator, vault menu and Lock. Ctrl+S and the menu's Save Vault action write the committed vault and leave open drafts untouched. Turning Auto-Save off reveals the toolbar save button and leaves the setting itself pending until a save. Turning it on saves outstanding edits. Both entry save actions mark the vault dirty and trigger a background write when Auto-Save is on. Changes to the remembered Key 2 update the profile independently through `saved_key2` and `set_saved_key2`.

`vault_saves.py` tracks the current edit version, the version being written and the last successful version. Discrete changes request an immediate snapshot. Notepad text restarts a 1,600 ms timer that flushes on note or tab changes, lock and close. The worker encrypts a private copy while the UI stays editable. Later edits share a single follow-up snapshot using the previous commit's returned revision. The worker clears its snapshot and key buffer on every exit. A failed write leaves the status Unsaved, reports the error and pauses automatic writes until manual retry or re-enabling Auto-Save.

`window.py` serializes writes, key rotation and generation. A requested lock or close waits for saves, keeps the workspace open on failure and asks before discarding remaining changes or drafts. Idle lock immediately clears the workspace and live keys. An outstanding automatic write can finish behind the disabled Gate with at most one final snapshot. If the first write fails, the queued copy is wiped and the Gate reports the error. Key rotation and cancellable manual operations retain the commit boundary in `vault_commit.py`.

## Parity checks

Both engine suites use [vectors.json](spec/vectors.json) for deterministic outputs, validation and vault fixtures. With `NAZPASS_PC_PYTHON` set, `LiveVaultRoundTripTest` calls [round_trip.py](spec/round_trip.py) to create a desktop vault. The exchange includes generated and manual accounts, profile and custom Key 2 overrides, and unknown fields at every supported level. Kotlin edits a setting, profile name, custom field and note, rotates Key 1 and rejects the old key. Python checks the data and exact decrypted JSON bytes, saves again, and Kotlin reopens the result. See [verification commands](AGENTS.md#verification).
