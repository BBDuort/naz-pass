# NazPass architecture

NazPass has two offline clients. They exchange one encrypted vault file and share test fixtures. Each client implements its own engine.

| Path | Responsibility |
| --- | --- |
| `pc/` | Python engine, PyQt6 UI and pytest suites under `tests/` |
| `android/` | Gradle project with Kotlin engine and Compose UI under `app/src/main/java/com/nazpass/`, JVM and Robolectric tests under `app/src/test/` |
| `spec/` | Shared test vectors and Python side of the live vault exchange |
| `scripts/` | Source hygiene checks |
| `build_apps.py` | Packages the PyInstaller desktop executable and Android debug APK into `app/` with versioned filenames; reads the desktop version without importing the UI and verifies the Android version matches |

## Shared engine contracts

- **Vault data** — `vault_schema.py` and `VaultSchema.kt` validate the decrypted model and migrate older vaults in memory. `vault_json.py` and `VaultJson.kt` handle strict JSON. Android maps typed objects to JSON in `VaultData.kt`, shares UTF-8 and PBKDF2 helpers in `Encoding.kt`, and defines `VaultError` in `VaultError.kt` (`vault_crypto.py` on desktop).
- **Key 1** — `vault_crypto.py` and `VaultCrypto.kt` derive a 32-byte key with PBKDF2-HMAC-SHA256 (600,000 iterations). Each write uses a fresh 16-byte salt and 12-byte IV. AES-256-GCM encrypts compact UTF-8 JSON without additional authenticated data. The JSON envelope holds Base64 `salt`, `iv` and `data` (ciphertext followed by the 16-byte tag).
- **Key 2** — `generator.py` and `Generator.kt` use PBKDF2-HMAC-SHA256 (100,000 iterations) with the shared word list in `wordlist.py` and `Wordlist.kt`. Legacy salts encode `label|identifier|vN`. Format 2 starts with `NazPass recipe v2` and a NUL byte, then frames the label, identifier and decimal version with each field’s decimal UTF-8 byte length and a colon. Preserve the saved format, mode, settings and word-list order to reproduce passwords, patterns, passphrases and PINs.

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

Both clients show the Gate in Midnight Slate. Unlock applies the vault's palette and timer values. Lock and close restore the defaults and stop the idle timer. The Settings tab edits individual fields in place, preserving extensions. Changing clipboard expiry recalculates the time left from the original copy, including the progress bar. Expiry still checks clipboard ownership.

### Shared color tokens

`palettes.py` and `PaletteResolver.kt` define the four presets and resolve overrides. The shared token names are case sensitive. Each value is a `#RRGGBB` string with exactly six hexadecimal digits. The editor checks the JSON object and string types before Apply. Unknown tokens and malformed colors survive a save but have no visual effect. An unknown theme displays Midnight Slate until the user chooses a preset. Reset Custom Colors clears just the override object.

| Tokens | Purpose |
| --- | --- |
| `background`, `surface`, `surface_alt` | Window and input wells, panels and lists, secondary controls and alternate rows |
| `border` | Panel outlines and dividers |
| `text`, `text_muted` | Main content and supporting text |
| `accent`, `accent_text` | Primary actions, selection and focus, plus ink on filled actions and selections |
| `danger`, `success`, `warning` | Destructive controls and message severity |

`theme.py` applies the resolved palette to Qt, the window stylesheet and custom checkbox drawing. Hover, disabled and badge colors derive from the shared tokens. `ThemePalette.kt` maps the same colors to solid Material 3 surfaces and controls. Banners and status pills use the semantic colors directly. The vault stores only explicit overrides.

### Key 2 profiles

`key2_profiles` is an ordered list. Each entry has a unique UUID v4 `id`, a `name` and a UTF-8 string `key`. When the list is absent, a nonempty legacy `saved_key2` becomes one profile named `Default` with ID `00000000-0000-4000-8000-000000000001`. Empty or absent legacy keys yield an empty list. An explicit list takes precedence.

`resolve_key2` (`vault_fields.py`) and `VaultData.resolveKey2` (`Key2Profiles.kt`) use a nonempty account `custom_key2` first, followed by a matching `key2_profile_id`. A well-formed UUID with no match is detached. Only an explicit fallback request uses the deterministic default profile or, if absent, the first profile. An unresolved key returns empty text. Saving omits empty account overrides.

On desktop, Settings lists each profile's name, four-character fingerprint and account count. `key2_profiles.py` counts UUID references across the whole tree without regard to case, including references on manual accounts and accounts with a custom override. Add and Edit use a masked key field and trim the name. Edit updates the existing dictionary in place. The dialog clears its key on completion or cancellation.

Deleting a referenced profile requires confirmation showing how many accounts will be detached. `delete_key2_profile` mutates the desktop vault and `VaultData.deleteKey2Profile` returns an updated Android vault. Both remove matching references throughout the account tree and leave custom overrides and stored passwords intact. Editing a key also leaves stored passwords intact. The new key takes effect the next time the user generates a password with that profile.

### Manual accounts

An account with `mode` set to `manual` stores a nonempty UTF-8 password. Its `config` is an object with no required settings. Its positive integer `version` defaults to 1. Omitted `derivation` stays omitted. Explicit derivation values still undergo validation. Generation raises `VaultError` and recipe views show entropy as unavailable. The four generated modes retain their password matching and derivation rules.

## Write paths

- **Desktop** — `vault_commit.py` coordinates cancellation. `vault_crypto.py` flushes and syncs a temporary file in the destination directory, checks the expected SHA-256 revision under a per-path `nazpass-<sha256>.lock` file in the OS temporary directory, then calls `os.replace`. For new files, `system.py` publishes a staged vault using a non-overwriting rename or hard link.
- **Android** — `VaultCrypto` provides local-file syncing and atomic replacement (used by JVM engine and round-trip tests). In the Android app, all vault I/O goes through SAF via `VaultDocuments`, which checks the revision, journals the original and replacement encrypted bytes in `noBackupFilesDir`, then rechecks the document before commit. It reads the write back, verifies size and bytes including any padding, and attempts a verified restore on failure. The journal supports recovery after interruption.

## UI map

| Area | Desktop (`pc/ui/`) | Android (`com/nazpass/ui/`) |
| --- | --- | --- |
| Entry, unlock and session | `pc/main.py` → `window`, `gate`, `workspace` | `MainActivity` → `NazPass`, `Gate`, `VaultSession`, `IdleTimer` |
| Settings and saving | `settings`, `key2_profiles`, `vault_saves`, `vault_commit` | `Settings`, `Key2Profiles`, `VaultSaves`, `VaultCommit`, `VaultDocuments` |
| Navigation and notes | `accounts_tree`, `tree_actions`, `tree_move`, `account_detail`, `notepad`, `note_search`, `note_separators` | `Workspace`, `WorkspaceState`, `ExplorerTree`, `TreeActions`, `TreeController`, `TreeDrag`, `VaultTree`, `AccountDetail`, `NoteSearch`, `NoteHistory` |
| Editing and generation | `account_editor`, `key2_source`, `entry_password`, `extra_details`, `generator_panel`, `recipe_presentation` | `EntryEditor`, `EntryDraft`, `Key2Source`, `AdvancedRules`, `RecipePresentation` |
| Reveal and clipboard | `reveal*`, `system`, `window` | `PrivateContent`, `RevealNoteField`, `SecretClipboard` |
| Shared presentation | `palettes`, `theme`, `widgets`, `banner`, `transitions` | `Ui`, `PaletteResolver`, `ThemePalette`, `Components`, `Disclosure`, `EditorTransitions` |

### Android workspace and settings

`NazPass` reads the theme from the open vault. The Gate has no theme control. Done submits the master key, with Next moving to confirmation during creation. The SAF recent-document pointer and its clear action remain available without unlocking. Secure windows and the disabled Compose saveable state registry keep fields out of screenshots and saved UI state.

`WorkspaceState` tracks Accounts, Notepad and Settings separately from the two folder browsers. `Settings` copies individual fields on the current `VaultSettings`, preserving extensions. The color editor validates its local text with `VaultJson.parse` and `readSettings`. Only Apply or Reset changes the stored overrides. Valid timer input takes effect immediately. `IdleTimer` measures inactivity from the last interaction using elapsed real time. `SecretClipboard` measures from the original copy and checks both its ownership marker and the content digest before clearing. Shortening either interval can expire it immediately.

### Android trees and Notepad

Accounts and Notepad each keep a rooted tree with independent expansion, scrolling, search and selection. Tapping a folder or its chevron toggles its children in place. The count includes all immediate children. Opening a leaf shows the detail beside the tree at 720 dp and wider. On narrower screens Back returns to the tree. Back handles an entry draft first, followed by the selected item, the query and finally a lock request.

The top **+** creates at the root. A row’s **⋯** button and long press open the same actions as the detail header. Folder actions create inside that folder and explain the nesting limit at maximum depth. Account copy actions use `VaultSession.copy`. Settings counts profile references from the current account tree after each edit or deletion.

Drag the grip to place an item before or after another row, or drop in the middle of a folder or on the root heading to append there. `TreeDrag` tracks the source and highlights the insertion edge or destination folder. Leaving the tree, switching tabs or locking cancels the gesture. **Move To...** offers Earlier, Later and eligible folders. Both paths use `VaultTree` to reject cycles, check the entire branch against the depth limit and adjust same-parent indices. `TreeController` commits pending note text before applying a move by ID to the latest tree, then expands the destination path.

Ctrl+S saves the vault, Ctrl+L requests lock, Ctrl+N creates an account or note in the active tree, and Ctrl+F focuses Notepad search on that tab and Accounts search elsewhere. Opening Accounts search asks before discarding a changed entry. `NoteSearch` folds case across titles, bodies and folder names. Matching folders include all descendants. Search uses temporary expansion state so clearing the query restores the original branches. A selected note remains visible during typing and background saves. Query changes check the live draft, committing it before hiding the editor. Closing or switching notes and changing the tree reapply the filter.

`NoteDraft` keeps exact strings for up to 100 undo and redo steps combined, with a budget of two million UTF-16 code units. Saving updates the committed text while keeping the active history. Undo (Ctrl+Z) and Redo (Ctrl+Y or Ctrl+Shift+Z) interrupt the reveal and follow the same dirty-state and debounce rules as typing. Switching or closing notes, leaving Notepad and locking or timing out clear both stacks and release the draft. History stays in session memory.

### Android account details, editing and Key 2

`AccountDetail` opens each account with **Recipe & Details** collapsed. The breadcrumb, title, item actions, login and masked stored password are available above it, along with any custom fields and note. The drawer shows the version and mode. Generated accounts also show the preset, length, pools, entropy and Key 2 source name. Manual accounts show unavailable entropy. The drawer never displays a key.

`EntryEditor` (composable `Editor`) keeps Back and the primary action fixed around one scrolling form. The same `Disclosure` component opens **Advanced Rules** for generated modes and **Extra Details** for any mode. Notes or custom fields open Extra Details automatically. Drawer state does not affect the draft's change tracking. Manual mode accepts nonempty UTF-8 text in a separate masked buffer. Switching modes conceals the password.

`EntryDraft` matches generated previews against the active recipe and key, ignoring minimums for disabled pools. **Generate** previews the result. **Generate & Save** passes the result through the same account update as **Save Entry**. Each generation runs on a background dispatcher with a copied key that is wiped in a finally block. Recipe or source changes, leaving the editor and locking cancel pending work. The main thread checks the draft and idle deadline again before applying a result.

Generated entries retain the saved derivation at the original version, including explicit Format 1. New entries, upgrades from Manual and version changes use Format 2. Versions above the editor range survive until **Change Version**. Saving Manual removes recipe settings and derivation while retaining the version and existing Key 2 fields. All saves preserve account extensions, unknown config fields and the extensions of surviving custom fields.

`Key2Profiles` counts references throughout the current account tree by case-insensitive UUID, including Manual accounts and custom overrides. Settings shows names, fingerprints and counts. Editing preserves each profile's ID, position and extensions. Confirmed deletion calls `VaultData.deleteKey2Profile`. The sheet clears its input on save, cancel or lock.

`Key2Source` selects the default profile for new entries and honors custom keys, profile references and unmatched IDs for existing entries. Generated entries save only the selected profile ID or custom key. Temporary input stays in the draft. Custom and temporary inputs have separate buffers that clear on replacement, close or lock. Profile renames keep previews, while changes to the selected key or deletion discard unsaved previews. Deletion selects temporary input for existing accounts and the remaining default for new drafts. A new draft with untouched temporary input adopts the first added profile.

### Android save lifecycle

`VaultSession` hands immutable vault versions to `VaultSaves`. With Auto-Save enabled, committed edits, settings changes and Key 2 profile updates request a background write. Notepad typing stays in a local draft and restarts a 1,600 ms timer. Changing notes or tabs, explicit saving, locking and closing flush the draft. An entry draft stays separate until the user saves the entry. Turning Auto-Save off leaves the setting pending and reveals Save. Save Vault and Ctrl+S work in either mode.

The coordinator tracks the edited, active and saved versions. One follow-up snapshot can wait for the active write. New automatic edits replace that snapshot. Each write uses the previous verified revision and shares an I/O mutex with opening, creation and rotation. Those foreground operations block interaction. Saving leaves the workspace editable and disables rotation. A failed write drops the queue, shows Unsaved and pauses automatic writes until a manual retry or re-enabling Auto-Save.

A requested lock waits for saves, stays open on failure and asks before discarding manual changes or an entry draft. Idle lock immediately removes the workspace, clears live keys and restores Gate defaults. An active automatic write and at most one final snapshot can finish behind the disabled Gate. Closing the activity or clearing the ViewModel also allows this work to finish. The coordinator wipes its copied key buffers and releases snapshot references on completion, replacement or failure. `VaultCommit` retains the cancellation boundary for manual saves and key rotation. `VaultDocuments` records the outcome of writes that finish after lock in `SharedPreferences` alongside the recent-document pointer. `RevealNoteField` provides the shared scramble-reveal text/modifier animations and `DestinationEntrance` transitions across the UI.

### Desktop account lookup and editing

`account_detail.py` opens each account with **Recipe & Details** collapsed. The breadcrumb, service and stored password stay in view. Login, note and custom fields appear when present. Expanding the section shows the version, mode, preset, length, pools, entropy estimate and Key 2 source. Generated accounts show a profile name, Custom, Detached profile or Manual / Unsaved. The drawer never displays a Key 2 value. Manual entries show the version, mode and unavailable entropy status.

`account_editor.py` uses a single scrollable form with a fixed action row. The identifier suggestions, mode and password share the form with Key 2, its fingerprint, the preset and live entropy for generated modes. **Advanced Rules** opens the version, mode-specific controls and preset actions inline. **Extra Details** opens automatically for an existing note or custom fields. Both sections use `CollapsibleSection` in `widgets.py`. Toggling a section leaves the draft unchanged.

For new entries, `key2_source.py` selects the deterministic default profile if present, then the first profile, then temporary input. Existing entries prefer a nonempty custom key, followed by their own profile reference, then temporary input. An unmatched UUID stays selected as **Detached profile**. A note-only save preserves the UUID and stored password. Empty and detached keys disable generation.

The selector holds profile IDs. It resolves the selected key directly from the vault and shows its fingerprint. Custom and temporary keys use separate masked fields that clear when the editor reloads or the vault locks. A generated save writes only the chosen profile ID or nonempty custom key. Temporary input writes neither. A manual save preserves existing Key 2 fields. Profile changes refresh the open draft and detail drawer. A renamed profile keeps its preview. Changing or deleting the selected key cancels pending generation and drops unsaved previews. Deletion returns existing accounts to temporary input and new drafts to the remaining default choice.

`entry_password.py` keeps manual text separate from the read-only generated result and masks the field on mode changes. Manual accepts a nonempty password and hides generation controls. Generated previews are valid only for the matching recipe, ignoring minimums on disabled pools. Changing Key 2 invalidates the result. **Generate** previews a password. **Generate & Save** commits it through the same entry update as **Save Entry**. Each request belongs to the current form. Changes, navigation, loading another account and disposal invalidate outstanding callbacks.

Generated entries retain their original derivation at the saved version, including the distinction between an omitted field and an explicit Format 1. New entries, upgrades from Manual and version changes use Format 2. Versions above the editor limit survive until **Change Version** is selected. Saving Manual removes the derivation field and keeps a positive version. The workspace updates the account in place and preserves unknown account fields. The editor merges unrecognized config fields and each surviving custom field's original data into the saved values.

### Desktop trees and Notepad

The Accounts and Notepad toolbars keep creation actions beside a **⋯** button. `tree_actions.py` shares each selected item's menu with right-click and uses the same folder picker for both trees. `tree_move.py` handles drag-and-drop, ordering, cycle checks and depth limits. F2 renames the focused tree's selected non-root item. In the Accounts tree, Ctrl+C and Enter copy the stored password through the guarded clipboard. Ctrl+Shift+C copies a nonempty primary login. Enter toggles folders. Text fields retain their own key handling.

Ctrl+F selects the active explorer's query. From Settings it opens Accounts search. `note_search.py` matches note titles, bodies and folder names case-insensitively. A matching folder keeps its branch visible. Search expands ancestors and restores the earlier expansion state when cleared. Hiding the selected note flushes pending edits and clears the editor.

Notepad keeps the active note editable when its body stops matching the search and reapplies the filter on query changes, item switches and tree mutations. It uses Qt's native undo and redo for the current note. The reveal animation only paints the viewport. Edits, undo and redo update the vault text through the same document change handler and use the normal save debounce. Qt represents paragraph breaks uniformly, so `note_separators.py` keeps a snapshot of all separators for each undo step. Loading another note, clearing the editor or disposing the vault clears both Qt history stacks and the separator history.

### Desktop save lifecycle

`workspace.py` keeps Accounts, Notepad and Settings beside the status indicator, vault menu and Lock. Ctrl+S and the menu's Save Vault action write the committed vault and leave open drafts untouched. Turning Auto-Save off reveals the toolbar save button and leaves the setting itself pending until a save. Turning it on saves outstanding edits. Both entry save actions mark the vault dirty and trigger a background write when Auto-Save is on. Profile changes follow the same save lifecycle. Typing in the account editor only changes its draft. Saving or deleting an account or deleting a folder refreshes the profile counts.

`vault_saves.py` tracks the current edit version, the version being written and the last successful version. Discrete changes request an immediate snapshot. Notepad text restarts a 1,600 ms timer that flushes on note or tab changes, lock and close. The worker encrypts a private copy while the UI stays editable. Later edits share a single follow-up snapshot using the previous commit's returned revision. The worker clears its snapshot and key buffer on every exit. A failed write leaves the status Unsaved, reports the error and pauses automatic writes until manual retry or re-enabling Auto-Save.

`window.py` serializes writes, key rotation and generation. A requested lock or close waits for saves, keeps the workspace open on failure and asks before discarding remaining changes or drafts. Idle lock immediately clears the workspace and live keys. An outstanding automatic write can finish behind the disabled Gate with at most one final snapshot. If the first write fails, the queued copy is wiped and the Gate reports the error. Key rotation and cancellable manual operations retain the commit boundary in `vault_commit.py`.

## Parity checks

Both engine suites use [vectors.json](spec/vectors.json) for deterministic outputs, validation and vault fixtures. With `NAZPASS_PC_PYTHON` set, `LiveVaultRoundTripTest` calls [round_trip.py](spec/round_trip.py) to create a desktop vault. The exchange includes generated and manual accounts, profile and custom Key 2 overrides, and unknown fields at every supported level. Kotlin edits a setting, profile name, custom field and note, rotates Key 1 and rejects the old key. Python checks the data and exact decrypted JSON bytes, saves again, and Kotlin reopens the result. See [verification commands](AGENTS.md#verification).
