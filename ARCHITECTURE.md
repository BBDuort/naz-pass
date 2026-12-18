# NazPass architecture

NazPass has two offline clients. They exchange one encrypted vault file and share test fixtures. Each client implements its own engine.

| Path | Responsibility |
| --- | --- |
| `pc/` | Python engine, PyQt6 UI and pytest suites under `tests/` |
| `android/` | Gradle project with Kotlin engine and Compose UI under `app/src/main/java/com/nazpass/`, JVM and Robolectric tests under `app/src/test/` |
| `spec/` | Shared test vectors and Python side of the live vault exchange |
| `scripts/` | Source hygiene checks |
| `build_apps.py` | Packages the PyInstaller desktop executable and Android debug APK into `app/` with versioned filenames; reads the desktop version without importing the UI and verifies the Android version matches |

Desktop packaging removes `build/desktop/` in a `finally` block, including after failure or interruption, and removes `build/` when empty. After a successful build produces its output, each target prunes other numeric-version NazPass binaries for that platform from `app/`. Pruning skips directories, symbolic links and unrelated files, including the vault; failed builds retain earlier binaries.

## Shared engine contracts

- **Vault data** — `vault_schema.py` and `VaultSchema.kt` validate the decrypted model and migrate older vaults in memory. `vault_json.py` and `VaultJson.kt` handle strict JSON. Android maps typed objects to JSON in `VaultData.kt`, shares UTF-8 and PBKDF2 helpers in `Encoding.kt`, and defines `VaultError` in `VaultError.kt` (`vault_json.py` on desktop, re-exported by `vault_crypto.py`).
- **Key 1** — `vault_crypto.py` and `VaultCrypto.kt` derive a 32-byte key with PBKDF2-HMAC-SHA256 (600,000 iterations). Each write uses a fresh 16-byte salt and 12-byte IV. AES-256-GCM encrypts compact UTF-8 JSON without additional authenticated data. The JSON envelope holds Base64 `salt`, `iv` and `data` (ciphertext followed by the 16-byte tag).
- **Key 2** — `generator.py` and `Generator.kt` use PBKDF2-HMAC-SHA256 (100,000 iterations) with the shared word list in `wordlist.py` and `Wordlist.kt`. Legacy salts encode `label|identifier|vN`. Format 2 starts with `NazPass recipe v2` and a NUL byte, then frames the label, identifier and decimal version with each field’s decimal UTF-8 byte length and a colon. Preserve the saved format, mode, settings and word-list order to reproduce passwords, patterns, passphrases and PINs.

## v4 vault contract

The encrypted file holds all vault data, vault settings, saved themes and Key 2 profiles. Unlocking an older vault leaves its file untouched. The next manual or automatic save writes the v4 shape without a separate schema version or `saved_key2` field.

### Structure and compatibility

- The root requires `identifiers` (strings), `accounts` and `notes` (folder trees), and `presets` (named mode and config objects). Each tree starts at `root`, named `Accounts` or `Notes`. Folders nest up to 20 levels. Descendant UUID v4 IDs are unique within each tree, ignoring case. Folder, note, preset and profile names must contain non-whitespace text.
- v4 preserves unknown JSON fields on the root, settings, custom themes, profiles, folders, accounts, notes, custom fields, presets and both kinds of config. Python retains the dictionaries. Kotlin carries extension maps through data-class copies. Configs retain their original fields while generation uses only settings recognized for the selected mode. A client editing one field must carry the other fields through unchanged.
- Both readers reject duplicate JSON keys, non-JSON numeric constants, malformed UTF-8 and unpaired surrogates, including in extensions. Known fields keep their type and range checks. Unknown values may contain nested arrays, objects, nulls and precise decimal numbers. Compact encoding preserves fractional number tokens across clients. The outer envelope still requires exactly its three fields.
- Old flat accounts and notes migrate to trees. Older tree vaults without either v4 block use an existing account note, then the legacy `key2_hint`, then empty text. In v4, `note` is required and an extra `key2_hint` is preserved.

### Settings

`vault_fields.py` and `VaultSettings.kt` fill missing `settings` or individual missing fields from these defaults. Explicit nulls are invalid.

| Field | Default | Accepted values |
| --- | --- | --- |
| `theme` | `carbon` | Built-in ID, saved theme UUID or an unrecognized string preserved for future clients |
| `custom_themes` | `[]` | Ordered objects with a UUID v4 `id` unique within the list ignoring case, a nonblank `name` and a string-to-string `colors` map |
| `protect_screenshots` | `true` | Boolean controlling capture protection while unlocked |
| `custom_colors` | `{}` | UTF-8 string token names mapped to UTF-8 string values |
| `auto_save` | `true` | Boolean |
| `idle_lock_minutes` | `5` | Integer from 1 through 60 |
| `clipboard_clear_seconds` | `20` | Integer from 5 through 300 |

The Gate header switches between Carbon (`carbon`, the default) and Clean Light (`clean_light`). Desktop stores the local `gate_theme` preference in Qt `QSettings` and Android uses `SharedPreferences`. Unlock applies the vault palette and timers. Lock and idle expiry restore the local Gate palette and stop the idle timer. Changing clipboard expiry recalculates the time left from the original copy. Expiry still checks clipboard ownership.

Desktop tracks the last activity with a monotonic clock and checks the idle deadline on activation and before accepting input, so sleep/wake or queued input cannot renew an expired session. Shortening `idle_lock_minutes` schedules the remaining time against inactivity already elapsed and locks immediately if overdue.

Windows clipboard writes include `ExcludeClipboardContentFromMonitorProcessing` plus zero-valued DWORDs for `CanIncludeInClipboardHistory` and `CanUploadClipboardDataToCloud`. Clearing checks the clipboard sequence and retains the copy operation's owner `HWND` across `WinIdChange` events.

The Gate always requests screenshot protection. The unlocked window and its dialogs follow `protect_screenshots` immediately. On Windows, `SetWindowDisplayAffinity` requests `WDA_EXCLUDEFROMCAPTURE` with a fallback to `WDA_MONITOR`, and uses `WDA_NONE` when disabled. This is best effort and depends on platform support. On Android the activity toggles `FLAG_SECURE` and Compose dialogs use the matching secure policy.

### Shared color tokens

`palettes.py` and `PaletteResolver.kt` define six presets in the same order. These are Carbon (`carbon`), Pure Black (`pure_black`), Midnight Slate (`midnight_slate`), Clean Light (`clean_light`), Cool Slate Light (`cool_slate_light`) and Warm Paper (`warm_paper`). A saved theme resolves its colors over Carbon. Unknown IDs also fall back to Carbon. Both clients apply `custom_colors` last. Rendering accepts case-sensitive token names and exactly six hexadecimal digits after `#`. Unsupported keys and malformed strings have no visual effect.

| Tokens | Purpose |
| --- | --- |
| `background`, `surface`, `surface_alt` | Window and input wells, panels and lists, secondary controls and alternate rows |
| `border` | Panel outlines and dividers |
| `text`, `text_muted` | Main content and supporting text |
| `accent`, `accent_text` | Primary actions, selection and focus, plus ink on filled actions and selections |
| `danger`, `success`, `warning` | Destructive controls and message severity |

`theme.py` applies the resolved palette to Qt, the window stylesheet and custom checkbox drawing. Hover, disabled and badge colors derive from the shared tokens. `ThemePalette.kt` maps the same colors to solid Material 3 surfaces and controls. Banners and status pills use the semantic colors directly. The vault stores preset edits as differences from the base palette.

### Live Custom Theme Studio

The selector lists the six presets followed by saved themes in vault order. Three dots preview background, surface and accent. Unsaved overrides on a preset or an unknown ID display **Custom**. Selecting a theme clears overrides. The eleven labeled swatches open a desktop `QColorDialog` with live preview or an Android sheet with RGB sliders and hex input. Cancel leaves the stored colors unchanged.

The monospace editor starts with the resolved palette as two-space-indented JSON. Each edit must parse as an object with unique keys and string values. Invalid text stays in the field with inline feedback and cancels pending application. After a 180 ms pause, a valid edit updates only differences from the base, including extra keys. The usual vault save policy applies. **Reset** discards the draft and overrides. **Copy JSON** uses the managed clipboard.

Desktop flushes pending valid JSON on manual lock, idle lock and close; Android flushes it before Key 1 rotation, manual lock and idle lock. These edits follow the usual vault save policy. Desktop keeps unsupported-token feedback after the debounced commit.

**Save Theme** proposes the first available numbered name and selects the new UUID. **Update** writes changes to the selected saved theme. Both store a resolved palette, clear overrides and draw a confirmation checkmark. **Rename** preserves the ID and list position. Confirmed deletion of the active theme returns to Carbon.

The Gate glyph uses one fraction to rotate and resize the disc, slide the crescent cutout and reveal eight rays over 220 ms. Swatches grow to 1.06× over 90 ms on hover or press. Accounts and Notepad share a trailing search control that fades and scales from 0.6× to full size over 150 ms. Clearing restores input focus. These transitions use interruptible OutCubic easing. Lock and idle timeout have no exit animation or delay.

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
| Theme Studio and Gate icon | `theme_studio`, `theme_swatches`, `gate_icons` | `ThemeStudio`, `ThemeDraft`, `ThemeSwatches`, `ColorPickerSheet`, `GateToggle` |
| Navigation and notes | `search`, `accounts_tree`, `tree_actions`, `tree_move`, `account_detail`, `notepad`, `note_search`, `note_separators` | `Workspace`, `WorkspaceState`, `ExplorerTree`, `TreeActions`, `TreeController`, `TreeDrag`, `VaultTree`, `AccountDetail`, `NoteSearch`, `NoteHistory` |
| Editing and generation | `account_editor`, `key2_source`, `entry_password`, `extra_details`, `generator_panel`, `recipe_presentation` | `EntryEditor`, `EntryDraft`, `Key2Source`, `AdvancedRules`, `RecipePresentation` |
| Reveal and clipboard | `reveal*`, `system`, `window` | `PrivateContent`, `RevealNoteField`, `SecretClipboard` |
| Shared presentation | `palettes`, `theme`, `theme_morph`, `widgets`, `buttons`, `controls`, `disclosure`, `motion`, `transitions`, `tree_icons`, `banner` | `Ui`, `PaletteResolver`, `ThemePalette`, `Components`, `Motion`, `Buttons`, `Controls`, `SlidingTabBar`, `Disclosure`, `EditorTransitions`, `TreeIcons`, `Banners` |

### Android workspace and settings

`NazPass` reads the theme from the open vault. Done submits the master key, with Next moving to confirmation during creation. The SAF recent-document pointer and its clear action remain available without unlocking. The Compose saveable state registry stays disabled for private fields.

`WorkspaceState` tracks Accounts, Notepad and Settings separately from the two folder browsers. `Settings` copies individual fields on the current `VaultSettings`, preserving extensions. `ThemeDraft` validates text with `VaultJson.parse` and `readSettings`. A save or tab switch applies pending valid changes. Session teardown clears the draft. Valid timer input takes effect immediately. `IdleTimer` measures inactivity from the last interaction using elapsed real time. `SecretClipboard` measures from the original copy and checks both its ownership marker and the content digest before clearing. An empty foreground clipboard releases the token and wipes the digest; unavailable background access retains them for retry. Shortening either interval can expire it immediately.

### Android presentation and motion

`NazPass` keys the theme, private content, dialogs and banners together by `VaultSession.generation`. `ThemePalette` animates all eleven tokens over 220 ms within the Gate or workspace. Keying the animated state by `settings == null` installs the new palette in one frame when crossing that boundary. `Sheet` fades in over 165 ms, scaling from 0.96× and lifting 10 dp. The same palette supplies Material surfaces, 1 dp pane borders, semantic ink and custom Canvas controls. Lock and idle expiry synchronously clear live session state. The next composition drops the entire previous generation, including any unfinished animation. No exit transition or completion callback participates in key disposal.

`Motion` centralizes shared timings and OutCubic easing. `EditorTransitions` compares the incoming tab and page depth with the previous destination. The incoming page fades and slides horizontally by 18 dp over 220 ms. At 720 dp and wider, item selection animates only the detail pane. The tree stays anchored while tabs and the full-screen editor retain page transitions. Replacing the destination cancels the previous entrance. `LocalEntranceComplete` gates the text sweep in `RevealNoteField`. Scrambling is confined to opened account values, note bodies, editing and confirmation. Gate keys and tree rows skip it.

`SlidingTabBar` moves a 3 dp accent line independently of page content. `Controls` draws the save status, generator gauge and toggle switches. The status breathes only during a write. `Buttons` shares press feedback and draws a checkmark after a successful copy. Changing the copied field or disabling or disposing the button drops the feedback. A repeated tap restarts the hold. Gate failures advance `errorTick` even for identical notices, and validation failures can restart a damped shake.

`Banners` slides notices and clipboard status vertically. The countdown samples remaining time each frame while accessibility progress follows the seconds label. Only `SecretClipboard` owns expiry, replacement checks and the brief zero display. Changing the timeout or copying again changes the displayed fraction from the current deadline.

### Android trees and Notepad

Accounts and Notepad each keep a rooted tree with independent expansion, scrolling, search and selection. Tapping a folder or its chevron toggles its children in place. The count includes all immediate children. Opening a leaf shows the detail beside the tree at 720 dp and wider. On narrower screens Back returns to the tree. Back handles an entry draft first, followed by the selected item, the query and finally a lock request.

The top **+** creates at the root. A row’s **⋯** button and long press open the same actions as the detail header. Folder actions create inside that folder and explain the nesting limit at maximum depth. Account copy actions use `VaultSession.copy`. Hover tints unselected rows. The quick-copy checkmark uses `onPrimary` (`accent_text`) on a selected row and `success` elsewhere. Settings counts profile references from the current account tree after each edit or deletion.

The leading 48 dp touch target contains a folder, key or folded page drawn by `TreeIcons` on the desktop’s 24-unit artboard. Tapping the icon opens the item. Folder branches and disclosures share a 200 ms expansion, fade and chevron turn. Drag the icon to place an item before or after another row, or drop in the middle of a folder or on the root heading to append there. `TreeDrag` tracks the source, lifts it with scale, tint and shadow, and animates the insertion edge or destination frame. Leaving the tree, switching tabs or locking cancels the gesture. **Move To...** offers Earlier, Later and eligible folders. Both paths use `VaultTree` to reject cycles, check the entire branch against the depth limit and adjust same-parent indices. `TreeController` commits pending note text before applying a move by ID to the latest tree, then expands the destination path.

Ctrl+S saves the vault, Ctrl+L requests lock, Ctrl+N opens a new account entry in Accounts, and Ctrl+F focuses Notepad search on that tab and Accounts search elsewhere. Opening Accounts search asks before discarding a changed entry. `NoteSearch` folds case across titles, bodies and folder names. Matching folders include all descendants. Search uses temporary expansion state so clearing the query restores the original branches. A selected note remains visible during typing and background saves. Query changes check the live draft, committing it before hiding the editor. Closing or switching notes and changing the tree reapply the filter.

`NoteDraft` keeps exact strings for up to 100 undo and redo steps combined, with a budget of two million UTF-16 code units. Saving updates the committed text while keeping the active history. Undo (Ctrl+Z) and Redo (Ctrl+Y or Ctrl+Shift+Z) interrupt the reveal and follow the same dirty-state and debounce rules as typing. Switching or closing notes, leaving Notepad and locking or timing out clear both stacks and release the draft. History stays in session memory.

### Android account details, editing and Key 2

`AccountDetail` opens each account with **Recipe & Details** collapsed. The breadcrumb, title, item actions, login and masked stored password are available above it, along with any custom fields and note. The drawer shows the version and mode. Generated accounts also show the preset, length, pools, entropy and Key 2 source name. Manual accounts show unavailable entropy. The drawer never displays a key. Expanding it scrolls the recipe into view. Inline copy actions sit beside values. Edit and Delete stay pinned below the scroll area. Edit opens the draft and Delete goes through the existing confirmation. Changing the tab or selection or opening the editor disposes the stored password’s visibility state.

`EntryEditor` (composable `Editor`) keeps Back and the Generate and Save actions fixed around one scrolling form. Identity and mode precede the Key 2 source, fingerprint, preset and entropy estimate for generated entries. The gauge fills up to 128 bits and changes color at 32, 64 and 96 bits. The password and copy control share a row above the drawers. The same `Disclosure` component opens **Advanced Rules** for generated modes and **Extra Details** for any mode. Notes or custom fields open Extra Details automatically. Drawer state does not affect the draft's change tracking. Manual mode accepts nonempty UTF-8 text in a separate masked buffer. Switching modes conceals the password.

`EntryDraft` matches generated previews against the active recipe and key, ignoring minimums for disabled pools. **Generate** previews the result. **Generate & Save** passes the result through the same account update as **Save Entry**. Each generation runs on a background dispatcher with a copied key that is wiped in a finally block. Recipe or source changes, leaving the editor and locking cancel pending work. The main thread checks the draft and idle deadline again before applying a result.

Generated entries retain the saved derivation at the original version, including explicit Format 1. New entries, upgrades from Manual and version changes use Format 2. Versions above the editor range survive until **Change Version**. Saving Manual removes recipe settings and derivation while retaining the version and existing Key 2 fields. All saves preserve account extensions, unknown config fields and the extensions of surviving custom fields.

`Key2Profiles` counts references throughout the current account tree by case-insensitive UUID, including Manual accounts and custom overrides. Settings shows names, fingerprints and counts. Editing preserves each profile's ID, position and extensions. Confirmed deletion calls `VaultData.deleteKey2Profile`. The sheet clears its input on save, cancel or lock.

`Key2Source` selects the default profile for new entries and honors custom keys, profile references and unmatched IDs for existing entries. Generated entries save only the selected profile ID or custom key. Temporary input stays in the draft. Custom and temporary inputs have separate buffers that clear on replacement, close or lock. Profile renames keep previews, while changes to the selected key or deletion discard unsaved previews. Deletion selects temporary input for existing accounts and the remaining default for new drafts. A new draft with untouched temporary input adopts the first added profile.

### Android save lifecycle

`VaultSession` hands immutable vault versions to `VaultSaves`. With Auto-Save enabled, committed edits, settings changes and Key 2 profile updates request a background write. Notepad typing stays in a local draft and restarts a 1,600 ms timer. Changing notes or tabs, explicit saving, locking and closing flush the draft. An entry draft stays separate until the user saves the entry. Turning Auto-Save off leaves the setting pending and reveals Save. Save Vault and Ctrl+S work in either mode.

The coordinator tracks the edited, active and saved versions. One follow-up snapshot can wait for the active write. New automatic edits replace that snapshot. Each write uses the previous verified revision and shares an I/O mutex with opening, creation and rotation. Those foreground operations block interaction. Saving leaves the workspace editable and disables rotation. A failed write drops the queue, shows Unsaved and pauses automatic writes until a manual retry or re-enabling Auto-Save.

A requested lock waits for saves, stays open on failure and asks before discarding manual changes or an entry draft. Idle lock immediately removes the workspace, clears live keys and restores Gate defaults. An active automatic write and at most one final snapshot can finish behind the disabled Gate. Closing the activity or clearing the ViewModel also allows this work to finish. The coordinator wipes its copied key buffers and releases snapshot references on completion, replacement or failure. `VaultCommit` retains the cancellation boundary for manual saves and key rotation. `VaultDocuments` records the outcome of writes that finish after lock in `SharedPreferences` alongside the recent-document pointer.

### Desktop presentation and motion

`theme.py` supplies shared sizes, timing and focus styles. The palette resolver supplies semantic colors to the stylesheet and custom painters. Choosing a preset or applying custom colors updates the live palette and both icon sets immediately. While Settings or the Gate is visible, `theme_morph.py` fades out a mouse-transparent image of the previous window over 220 ms. The Gate icon animates independently. This image stays in memory and is released on completion, navigation, resize, hide or session reset.

`motion.py` uses Qt's animation clock. Each `Tween` can restart from the current visual value and settles on hide. `OffsetEffect` translates the painted surface without moving layout children. `transitions.py` keeps one directional page transition per window and a separate sliding tab indicator. Switching pages removes the previous effect first. `remaining_page_fade` coordinates the scramble start with the incoming page. Reveals stay on opened account values, note bodies and edit or confirmation surfaces. Tree text remains stable. A rename dialog reuses its line reveal if shown again. `reveal_dialogs.py` fades in supported dialog windows over 165 ms, skipping headless platforms and Wayland. Dialog dismissal remains synchronous.

`disclosure.py` drives section height, opacity and chevron rotation from one fraction. A reversal starts at the current fraction. At rest the section releases its height limit and removes the opacity effect. Loading an entry restores section state immediately. Only completing a user expansion scrolls Recipe & Details into view.

`buttons.py` creates hover, press and copy feedback on demand. Copy confirmation follows a successful managed clipboard write. Repeat clicks renew its hold. `controls.py` draws the checkbox switches, save indicator and entropy gauge. The gauge maps the existing recipe estimate onto a 128-bit display scale with color changes at 32, 64 and 96 bits. These display thresholds do not affect generation or validation.

`banner.py` animates notifications and the clipboard progress bar. The elapsed clock and ownership check in `window.py` determine when to clear the clipboard. A minimized Gate still receives the result. The session stack switches directly to the Gate. Reset wipes the live key buffers, stops UI timers, cancels reveals and releases effects synchronously. No animation completion callback controls lock, close, clipboard clearing or key disposal.

### Desktop account lookup and editing

`account_detail.py` opens each account with **Recipe & Details** collapsed. The breadcrumb, service and stored password stay in view. Hiding the detail clears and conceals the password field. Returning to the detail repopulates it from the selected account while masked. Login, note and custom fields appear when present. Expanding the section shows the version, mode, preset, length, pools, entropy estimate and Key 2 source. Generated accounts show a profile name, Custom, Detached profile or Manual / Unsaved. The drawer never displays a Key 2 value. Manual entries show the version, mode and unavailable entropy status.

`account_editor.py` uses a single scrollable form with a shared label column width and a fixed action row. The identifier suggestions, mode and password share the form with Key 2, its fingerprint, the preset and live entropy for generated modes. **Advanced Rules** opens the version, mode-specific controls and preset actions inline. **Extra Details** opens automatically for an existing note or custom fields. Both sections use `CollapsibleSection` in `disclosure.py`. Toggling a section leaves the draft unchanged.

For new entries, `key2_source.py` selects the deterministic default profile if present, then the first profile, then temporary input. Existing entries prefer a nonempty custom key, followed by their own profile reference, then temporary input. An unmatched UUID stays selected as **Detached profile**. A note-only save preserves the UUID and stored password. Empty and detached keys disable generation.

The selector holds profile IDs. It resolves the selected key directly from the vault and shows its fingerprint. Custom and temporary keys use separate masked fields that clear when the editor reloads or the vault locks. A generated save writes only the chosen profile ID or nonempty custom key. Temporary input writes neither. A manual save preserves existing Key 2 fields. Profile changes refresh the open draft and detail drawer. A renamed profile keeps its preview. Changing or deleting the selected key cancels pending generation and drops unsaved previews. Deletion returns existing accounts to temporary input and new drafts to the remaining default choice.

`entry_password.py` keeps manual text separate from the read-only generated result and masks the field on mode changes. Manual accepts a nonempty password and hides generation controls. Generated previews are valid only for the matching recipe, ignoring minimums on disabled pools. Changing Key 2 invalidates the result. **Generate** previews a password. **Generate & Save** commits it through the same entry update as **Save Entry**. Each request belongs to the current form. Changes, navigation, loading another account and disposal invalidate outstanding callbacks.

Generated entries retain their original derivation at the saved version, including the distinction between an omitted field and an explicit Format 1. New entries, upgrades from Manual and version changes use Format 2. Versions above the editor limit survive until **Change Version** is selected. Saving Manual removes the derivation field and keeps a positive version. The workspace updates the account in place and preserves unknown account fields. The editor merges unrecognized config fields and each surviving custom field's original data into the saved values.

### Desktop trees and Notepad

Accounts and Notepad share explorer spacing and splitter widths. `tree_icons.py` paints theme-aware folder, open folder, account key and note icons at the display scale. The toolbars keep creation actions beside a **⋯** button. `tree_actions.py` shares each selected item's menu with right-click and uses the same folder picker for both trees. `tree_move.py` handles drag-and-drop, ordering, cycle checks and depth limits. F2 renames the focused tree's selected non-root item. In the Accounts tree, Ctrl+C and Enter copy the stored password through the guarded clipboard. Ctrl+Shift+C copies a nonempty primary login. Enter toggles folders. Text fields retain their own key handling.

Ctrl+F selects the active explorer's query. From Settings it opens Accounts search. `note_search.py` matches note titles, bodies and folder names case-insensitively. A matching folder keeps its branch visible. Search expands ancestors and restores the earlier expansion state when cleared. Hiding the selected note flushes pending edits and clears the editor.

Notepad keeps the active note editable when its body stops matching the search and reapplies the filter on query changes, item switches and tree mutations. It uses Qt's native undo and redo for the current note. The reveal animation only paints the viewport. Edits, undo and redo update the vault text through the same document change handler and use the normal save debounce. Qt represents paragraph breaks uniformly, so `note_separators.py` keeps a snapshot of all separators for each undo step. Loading another note, clearing the editor or disposing the vault clears both Qt history stacks and the separator history.

### Desktop save lifecycle

`workspace.py` keeps Accounts, Notepad and Settings beside the status indicator, vault menu and Lock. Ctrl+S and the menu's Save Vault action write the committed vault and leave open drafts untouched. Turning Auto-Save off reveals the toolbar save button and leaves the setting itself pending until a save. Turning it on saves outstanding edits. Both entry save actions mark the vault dirty and trigger a background write when Auto-Save is on. Profile changes follow the same save lifecycle. Typing in the account editor only changes its draft. Saving or deleting an account or deleting a folder refreshes the profile counts.

`vault_saves.py` tracks the current edit version, the version being written and the last successful version. Discrete changes request an immediate snapshot. Notepad text restarts a 1,600 ms timer that flushes on note or tab changes, lock and close. The worker encrypts a private copy while the UI stays editable. Later edits share a single follow-up snapshot using the previous commit's returned revision. The worker clears its snapshot and key buffer on every exit. A failed write leaves the status Unsaved, reports the error and pauses automatic writes until manual retry or re-enabling Auto-Save.

`window.py` serializes writes, key rotation and generation. A requested lock or close waits for saves, keeps the workspace open on failure and asks before discarding remaining changes or drafts. Idle lock immediately clears the workspace and live keys. An outstanding automatic write can finish behind the disabled Gate with at most one final snapshot. If the first write fails, the queued copy is wiped and the Gate reports the error. A failed write after idle lock also cancels a pending close so the error stays visible. Key rotation and cancellable manual operations retain the commit boundary in `vault_commit.py`.

## Parity checks

Both engine suites use [vectors.json](spec/vectors.json) for deterministic outputs, validation and vault fixtures. With `NAZPASS_PC_PYTHON` set, `LiveVaultRoundTripTest` calls [round_trip.py](spec/round_trip.py) to create a desktop vault. The exchange includes generated and manual accounts, profile and custom Key 2 overrides, and unknown fields at every supported level. Kotlin edits a setting, profile name, custom field and note, rotates Key 1 and rejects the old key. Python checks the data and exact decrypted JSON bytes, saves again, and Kotlin reopens the result. See [verification commands](AGENTS.md#verification).
