# NazPass architecture

Two offline engines share one encrypted v4 vault; no telemetry/network service. Governance: [AGENTS.md](AGENTS.md).

| Path | Responsibility |
| --- | --- |
| `pc/` | Python/PyQt6; pytest `tests/` |
| `android/` | Kotlin/Compose `app/src/main/java/com/nazpass/`; JVM/Robolectric `app/src/test/` |
| `spec/` | `vectors.json`, live exchange `round_trip.py` |
| `scripts/` | Hygiene `check_comments.py`; gate `verify.py` |
| `build_apps.py` | Checks the desktop version via AST against Gradle and writes versioned desktop and Android artifacts to `app/` |

### Icons and packaging

- `pc/main.py` sets the Qt application icon inherited by `VaultWindow`. It resolves `assets/nazpass.ico` beside the source entry point or under `sys._MEIPASS` and keeps the platform default if absent. PyInstaller bundles the ICO via `--add-data` and embeds it as the Windows executable icon via `--icon`.
- `AndroidManifest.xml` selects `res/mipmap-anydpi-v26/ic_launcher.xml` and `ic_launcher_round.xml`. Both use the Carbon background, foreground and themed monochrome vectors in `res/drawable/ic_launcher_*.xml`.
- [Packaging flags](README.md#package-local-builds) select `assembleDebug` or `assembleRelease`. Python resolves the keystore path before changing Gradle's working directory. `android/app/build.gradle.kts` configures release signing only with all four inputs and an existing file. Release minification and resource shrinking are disabled. The wrapper copies only the selected `app-debug.apk` or `app-release.apk`.

Packaging removes `build/desktop/` in `finally` even on failure/interruption, then empty `build/`. Successful output creation prunes other numeric-version NazPass binaries per platform, skipping directories/symlinks/unrelated files/vaults; failure retains old binaries. Never modify/move/delete user data `app/vault.json`.

## Engine and v4 vault contracts

- **Validation:** `vault_schema.py`/`VaultSchema.kt`; JSON: `vault_json.py`/`VaultJson.kt`; Android mapping/helpers/errors: `VaultData.kt`/`Encoding.kt`/`VaultError.kt` (desktop errors re-exported by `vault_crypto.py`).
- **Key 1:** `vault_crypto.py` / `VaultCrypto.kt`: UTF-8 key; PBKDF2-HMAC-SHA256, 600,000 iterations, 32 bytes; fresh 16-byte salt/12-byte IV per write; AES-256-GCM, compact UTF-8 JSON, no AAD. Exactly three Base64 envelope fields: `salt`, `iv`, `data` (ciphertext + 16-byte tag).
- **Key 2:** `generator.py` / `Generator.kt`: UTF-8 key; PBKDF2-HMAC-SHA256, 100,000 iterations; ordered `wordlist.py` / `Wordlist.kt`. Format 1: UTF-8 `label|identifier|vN`. Format 2: ASCII `NazPass recipe v2` + NUL, then label, identifier, decimal version, each prefixed by decimal UTF-8 byte length + `:`. Preserve format/mode/settings/word order to reproduce passwords, patterns, passphrases and PINs.
- **Schema:** required `identifiers` (strings), `accounts`/`notes` trees, named mode/config `presets`. Tree `root` names: `Accounts`/`Notes`; depth ≤20; descendant UUID v4 IDs unique per tree ignoring case. Folder/note/preset/profile names nonblank.
- **Migration:** encrypted data/settings/themes/profiles; unlock never writes, next save writes v4 without separate schema version/`saved_key2`. Flat accounts/notes → trees. Older trees missing either v4 block: account note → `key2_hint` → empty; v4 requires `note`, preserves extra `key2_hint`.
- **Extensions:** preserve unknown root/settings/theme/profile/folder/account/note/custom-field/preset fields/both config kinds. Python dictionaries/Kotlin extension-map copies retain them; generation reads recognized mode settings; field edits preserve others.
- **Strictness:** reject duplicate keys, non-JSON constants, malformed UTF-8/unpaired surrogates even in extensions; enforce known types/ranges. Unknown nested arrays/objects/nulls/precise decimals survive; compact cross-client encoding preserves fractional tokens.

### Account URIs and folders

- Optional account `uris` holds ordered, nonblank UTF-8 strings. Missing means empty. Both writers omit empty lists and preserve original spelling, order and duplicates.
- `account_uris.py` and `AccountUris.kt` compare scheme, host and non-default port locally. HTTP requires a saved HTTP entry. Bare domains also match HTTPS. ASCII DNS names match themselves and dot-delimited subdomains. Single labels, IP addresses and case-sensitive `androidapp://` package names require exact matches. Malformed inputs never match.
- `ensure_auto_saved_folder` in `account_folders.py` and `VaultData.ensureAutoSavedFolder` in `AccountFolders.kt` reuse the first top-level Accounts folder named `Auto-Saved` ignoring case, or append one with a fresh UUID v4. Desktop updates the vault in place. Android returns the vault and folder.

### Settings and local state

`vault_fields.py`/`VaultSettings.kt` default missing blocks/fields; reject explicit null.

| Field | Default | Accepted values |
| --- | --- | --- |
| `theme` | `carbon` | Built-in ID, saved-theme UUID, or preserved unknown string |
| `custom_themes` | `[]` | Ordered objects: case-insensitively unique UUID v4 `id`, nonblank `name`, string-to-string `colors` |
| `protect_screenshots` | `true` | Boolean |
| `reveal_animation` | `true` | Boolean (omitted from serialized settings when `true`) |
| `custom_colors` | `{}` | UTF-8 string token names and values |
| `auto_save` | `true` | Boolean |
| `auto_type_hotkey` | `Ctrl+Alt+A` | Empty disables. Otherwise one or more distinct modifiers (`Ctrl`, `Alt`, `Shift`, `Win`) plus A–Z, 0–9 or F1–F24 except F12, joined with `+`. |
| `idle_lock_minutes` | `5` | Integer 1–60 |
| `clipboard_clear_seconds` | `20` | Integer 5–300 |

Outside the vault, Qt `QSettings` and Android `SharedPreferences` keep the non-secret `gate_theme` (`carbon` by default or `clean_light`). Android also keeps the recent SAF document pointer and post-lock notice in preferences, the transient encrypted journal in `noBackupFilesDir` and, on opt-in, the [Quick-Unlock record](#android-quick-unlock) and Keystore alias. There is no separate settings file or secondary vault. Unlock applies the vault palette and timers. Lock restores Gate defaults and stops the idle timer.

- **Idle:** desktop monotonic last-activity deadline checks activation/before input; sleep-wake/queued input cannot renew expired sessions. Android `IdleTimer` uses elapsed real time. Timer edits apply immediately, counting elapsed inactivity; overdue shorter deadlines lock immediately.
- **Clipboard:** expiry/timeout edits count from original copy. Windows writes `ExcludeClipboardContentFromMonitorProcessing`, zero DWORDs `CanIncludeInClipboardHistory`/`CanUploadClipboardDataToCloud`; clearing checks sequence, caching copy-owner `HWND` across `WinIdChange`. Android `SecretClipboard` checks marker + digest; empty foreground clipboard releases token/wipes digest; unavailable background access retains both for retry. Shorter expiry may clear immediately.
- **Capture:** Gate always protected; unlocked window/dialogs follow setting immediately. Windows best-effort `SetWindowDisplayAffinity`: `WDA_EXCLUDEFROMCAPTURE` → `WDA_MONITOR` fallback, disabled `WDA_NONE`. Android activity `FLAG_SECURE` matches Compose dialog policy.

### Windows Global Auto-Type

- Desktop `vault_fields.py` normalizes case, spacing and modifier order. Missing keys resolve to the default without inserting it. `vault_schema.py` omits an explicit default on save to preserve compact plaintext bytes. `reveal_animation` follows the same omission rule on both clients (serialized only when `false`, ordered before extension fields). Android retains custom and disabled hotkey values in `VaultSettings.extras`.
- In `pc/ui/`, `settings` uses the usual dirty and Auto-Save path. `window` owns the `auto_type` native event filter. It stays registered while `VaultWindow` runs on Windows: unlocked vaults use `auto_type_hotkey` (or disabled), while locking always resets the listener in RAM to `DEFAULT_AUTO_TYPE_HOTKEY` (`Ctrl+Alt+A`) with zero new `QSettings` keys. Manual lock retains the last vault path in RAM on `Gate` until close. Workspace shortcuts stay local. Settings reports registration conflicts and lock reset behavior.
- Pressing `Ctrl+Alt+A` while locked (no modal dialog, worker or disabled Gate) captures the target, enters ephemeral quick-unlock, restores/focuses `VaultWindow` via Win32 `ShowWindow(SW_RESTORE)` when minimized + `SetForegroundWindow`, and focuses Key 1 when a path is set. Unlocking opens `AutoTypePicker` (hiding **Open Vault**) for the captured target if still valid, and immediately re-locks with 0 ms teardown once Auto-Type completes/cancels, the picker is dismissed, or Copy Password completes (preserving the copied password for the vault's `clipboard_clear_seconds` countdown, cleared on expiry or close). Creating a new vault, Gate Escape or close clears pending ephemeral state. Pressing the hotkey while unlocked checks the idle deadline first, flowing directly into locked ephemeral wake if expired; otherwise it opens `AutoTypePicker` with an **Open Vault** button that dismisses the picker and restores `VaultWindow` while leaving the vault unlocked.
- `auto_type_windows` probes the foreground window before `auto_type_picker` opens. `auto_type_match` ranks exact web hosts, domain stems, executable names and labels, retaining tree order for ties. All accounts remain searchable. The picker uses the vault theme, dialog capture policy and managed clipboard.
- `auto_type_runner` waits up to one second for focus and two seconds for modifier release. A 10 ms Qt timer advances one Unicode character or Tab per step. `auto_type_input` builds the native input array and keeps both surrogate units in one call. See [Auto-Type security](SECURITY.md#windows-global-auto-type).

### Android Quick-Unlock

- `MainActivity` hosts AndroidX Biometric as a `FragmentActivity`. `BiometricHost.kt` requests a strong biometric for one cipher operation. `QuickUnlock.kt` accepts only the pending cipher. `VaultSession` checks the document, generation and idle deadline before using the live master key. Lock, rotation and host teardown cancel pending prompts.
- `QuickUnlockKeys.kt` requires hardware-backed Android Keystore AES-256-GCM and hardware-enforced authentication. `QuickUnlockStore.kt` atomically writes only the exact persistent SAF URI, IV and authenticated ciphertext of UTF-8 Key 1 to `noBackupFilesDir/quick-unlock`. The URI is also GCM associated data. The record determines opt-in without a preference or v4 schema change.
- Settings enables or deletes the binding. Gate keeps password entry and passes a temporary key through the existing open worker after biometric success. Both foreground and post-lock rotation success clear the binding. See [Quick-Unlock security](SECURITY.md#android-quick-unlock) for invalidation and trust limits.

### Android Autofill

- The manifest restricts `autofill/NazPassAutofillService` to `BIND_AUTOFILL_SERVICE`. `res/xml/autofill_service.xml` declares inline support, version-capped legacy Chrome compatibility and `MainActivity` settings. Vault Security in `ui/Settings.kt` checks Android's service status, opens the package-specific chooser and explains Chrome's separate third-party setting.
- `FillForm.kt` walks the latest Android structure. Multi-focus tracks ancestor chains and resolves parent container + child input focus to the deepest focused node while still rejecting conflicting sibling focus. `CredentialFields.kt` classifies visible text fields without reading values, including explicit student, school, member, employee, account and user ID labels (allowing non-password numeric inputs only when those explicit ID labels match). For `FillRequest.FLAG_MANUAL_REQUEST`, `NazPassAutofillService` forwards `EXTRA_MANUAL_REQUEST` when manual is set, bypassing `IMPORTANT_FOR_AUTOFILL_NO*` checks and falling back to the deepest focused visible, enabled, non-assist-blocked `AUTOFILL_TYPE_TEXT` node (`manual = true`, `saveAllowed = false`) when no credential field is classified. [Browser and app matching](SECURITY.md#android-autofill) uses `AccountUris.kt`. `FillDatasets.kt` offers one locked dropdown (`res/layout/autofill_item.xml`) plus a compatible AndroidX keyboard chip on API 30+. Eligible non-manual forms with a verified password field get `SaveInfo`.
- The private `AutofillAuthActivity` parses Android's authentication structure again (preserving `EXTRA_MANUAL_REQUEST`). `EphemeralUnlock.kt` opens the recent or newly selected SAF document with Key 1 or Quick-Unlock, stores unlocked `VaultSettings?` until `close()`, and shares `vaultIo` with saves and rotation through `VaultDocuments.readRevision`, so the picker sees the saved revision, independent of any open workspace or pending edits.
- `AutofillPicker.kt` passes `session.settings` and `session.gateTheme` to `VaultTheme`, keeping locked Gate strictly on `gateTheme` and switching both picker and save review immediately to the vault's theme and custom colors upon unlock while keeping `FLAG_SECURE` enforced. Unlocked `AutofillPicker` shows `FillMode` chips (`Login + Password`, `Login only`, `Password only` on two-field non-manual forms; `Login only` and `Password only` on single-field or manual forms, defaulting to `Password only` for single password fields). `authenticationResult(form, account, mode)` populates only the selected field(s). Selecting an empty single-value field shows an inline error before closing `EphemeralUnlock`. Filling never writes the vault.
- `onSaveRequest` rechecks all contexts through `FillForm.kt`. `SaveHandoff.kt` keeps one submission in process. Android receives a token through an immutable one-shot activity sender on API 28+ or a direct new-task launch on API 26–27. The private `AutofillSaveActivity` requests a document if needed, claims the submission and requires a fresh ephemeral unlock.
- `SaveScreen.kt` and `SaveReview.kt` match by URI and trimmed, case-folded identifier. A unique Manual match with a nonempty login defaults to update. Other cases default to a new Manual entry in `Auto-Saved`. Replacing a Generated entry requires separate confirmation.
- Save immediately calls `VaultDocuments.write` under `vaultIo` with the opened revision, even when `auto_save` is false. The normal journal and read-back checks apply. Conflicts and write errors keep the draft open. Closing cancels a pending write. A write past `VaultCommit.begin` finishes verification and records a post-lock notice.

### Palettes and Theme Studio

`palettes.py`/`PaletteResolver.kt` order: Carbon (`carbon`), Pure Black (`pure_black`), Midnight Slate (`midnight_slate`), Clean Light (`clean_light`), Cool Slate Light (`cool_slate_light`), Warm Paper (`warm_paper`). Saved themes overlay Carbon; unknown IDs use Carbon; `custom_colors` last. Render case-sensitive supported tokens, `#` + six hex digits; ignore others. Preset edits store base differences.

| Shared tokens | Use |
| --- | --- |
| `background`, `surface`, `surface_alt` | Window/input wells, panels/lists, secondary controls/alternate rows |
| `border` | Outlines/dividers |
| `text`, `text_muted` | Main/supporting text |
| `accent`, `accent_text` | Actions/selection/focus and their ink |
| `danger`, `success`, `warning` | Destructive actions and severity |

Qt `theme.py`: palette/stylesheet/checkboxes, derived hover/disabled/badge colors. Android `ThemePalette.kt`: solid Material 3 surfaces/controls. Banners/status use semantic colors directly.

- Selector: presets then vault-ordered themes, background/surface/accent dots. Unsaved preset overrides/unknown IDs: **Custom**; selection clears overrides. Eleven swatches: live `QColorDialog`/Android RGB-hex sheet; cancel preserves colors.
- JSON: resolved palette, two-space indent, unique object keys/string values. Invalid draft stays with inline error/cancels apply. Valid after 180 ms: store base differences/extra keys under normal save policy; desktop retains unsupported-token feedback. **Reset** clears draft/overrides; **Copy JSON** uses managed clipboard.
- Valid JSON flush: desktop manual/idle lock/close; Android rotation/manual/idle lock/save/tab switch; teardown clears draft. Android `ThemeDraft`: `VaultJson.parse`/`readSettings`; settings copies retain extensions.
- **Save Theme**: first unused numbered name/new UUID; **Update** selected theme. Both store resolved palette/clear overrides/checkmark. **Rename** retains ID/order; confirmed active deletion selects Carbon.

### Key 2 profiles and manual accounts

- Ordered `key2_profiles`: unique UUID v4 `id`, `name`, UTF-8 `key`. Missing list: nonempty `saved_key2` → `Default`/`00000000-0000-4000-8000-000000000001`; empty/missing key → none. Explicit list wins.
- `resolve_key2` (`vault_fields.py`)/`VaultData.resolveKey2` (`Key2Profiles.kt`): nonempty `custom_key2` → matching `key2_profile_id`; unmatched UUID detached, unresolved empty. Explicit fallback: deterministic default → first profile. Omit empty overrides on save.
- UI: names/four-character fingerprints/tree-wide case-insensitive UUID counts, including Manual/custom overrides. Trim names, mask keys; desktop edits in place, Android retains ID/order/extensions. Clear key inputs on completion/cancel/lock.
- Confirm referenced deletion with detachment count. Desktop `delete_key2_profile` mutates; Android `VaultData.deleteKey2Profile` copies. Remove matching references, retain overrides/passwords. Key edits retain passwords until regeneration. Refresh counts after account/folder edits/deletion.
- Manual: nonempty UTF-8 password, config object without required settings, positive integer version (default 1); omitted derivation stays omitted, explicit validates. Generation raises `VaultError`; entropy unavailable. Four generated modes retain matching/derivation rules.

## Write paths and save lifecycle

- **Desktop:** `vault_commit.py` cancellation; `vault_crypto.py` flush/fsync same-directory temp, expected SHA-256 check under per-path OS-temp `nazpass-<sha256>.lock`, `os.replace`. `system.py` new staged-file publish: non-overwriting rename/hard link.
- **Android:** `VaultCrypto` local sync/atomic replace for JVM/round-trip. App SAF `VaultDocuments`: revision check, journal original/replacement ciphertext in `noBackupFilesDir`, recheck, commit, verify read-back size/bytes/padding. Failure attempts verified restore; journal recovers interruptions.
- **Auto-Save:** `vault_saves.py`/`VaultSaves` track edited/active/saved versions. Committed edits/settings/profiles write; Notepad debounce 1,600 ms, flush on note/tab/lock/close (Android explicit save too). Entry typing stays draft until entry save. Off reveals Save/leaves setting pending; on saves outstanding edits. Save Vault/Ctrl+S work either mode; desktop leaves open drafts untouched.
- **Queue:** encrypt private snapshots off-thread, workspace editable; one replaceable follow-up/previous verified revision. Exit/replacement/failure wipes copied keys/releases snapshots. Failure drops queue/reports error/Unsaved/pauses Auto-Save until retry/re-enable.
- **Coordination:** desktop serializes writes/rotation/generation. Android immutable snapshots share I/O mutex with open/create/rotation; foreground operations block interaction, saving disables rotation. Manual save/rotation retain `VaultCommit` cancellation boundary.
- **Lock/close:** requested waits for saves, stays open on failure, confirms discard of changes/drafts. Idle: 0 ms workspace/live-key teardown, Gate defaults; active automatic write + ≤1 final snapshot may finish behind disabled Gate. First-write failure wipes queue. Desktop Gate error cancels pending close after idle-write failure. Android close/ViewModel clearing lets saves finish; `VaultDocuments` persists post-lock outcome beside recent URI.

## UI module map

| Area | Desktop (`pc/ui/`) | Android (`com/nazpass/ui/`) |
| --- | --- | --- |
| Session | `pc/main.py` → `window`, `gate`, `workspace` | `MainActivity` → `NazPass`, `VaultSession`, `IdleTimer` |
| Settings/saves | `settings`, `key2_profiles`, `vault_saves`, `vault_commit` | `Settings`, `Key2Profiles`, `VaultSaves`, `VaultCommit`, `VaultDocuments` |
| Themes | `theme_studio`, `theme_swatches`, `gate_icons` | `ThemeStudio`, `ThemeDraft`, `GateToggle` |
| Trees/notes | `accounts_tree`, `tree_move`, `notepad`, `note_search` | `ExplorerTree`, `TreeController`, `VaultTree`, `NoteHistory` |
| Accounts | `account_detail`, `account_editor`, `key2_source`, `entry_password` | `AccountDetail`, `EntryEditor`, `EntryDraft`, `Key2Source` |
| Reveal/copy | `reveal*`, `system`, `window` | `PrivateContent`, `SecretClipboard` |
| Presentation | `theme`, `motion`, `transitions`, `disclosure`, `controls`, `banner` | `ThemePalette`, `Motion`, `EditorTransitions`, `Disclosure`, `Controls`, `Banners` |

### Session and presentation

- Android Done submits Key 1/creation Next focuses confirmation; locked SAF URI/clear available. Disable private Compose saveable state. Independent tabs/browsers; desktop status/menu/Lock beside tabs.
- Lock/reset: 0 ms live-key/timer/reveal/effect cleanup, direct Gate switch. Android theme/private content/dialogs/banners use `VaultSession.generation`; drop old generation/animations next composition. No animation callback gates disposal/close/clipboard clearing.
- Interruptible OutCubic: Gate disc rotation/resize/crescent/eight rays share 220 ms fraction; swatches 1.06×/90 ms; search clear fade/0.6×→1/150 ms, restores focus. Palette/icons immediate.
- Desktop Settings/Gate: 220 ms fade of in-memory mouse-transparent old-window image; release on finish/navigation/resize/hide/reset. Tweens restart current/settle hidden; offsets move paint only. One directional transition/window + tab indicator; replace old effects. Page fade gates scramble; rename reuses reveal. Dialogs: 165 ms entrance except headless/Wayland, synchronous dismissal.
- Android palette: eleven tokens/220 ms, Gate/workspace boundary one frame. Sheets 165 ms/0.96×/10 dp lift; borders 1 dp. Pages fade/slide 18 dp/220 ms by tab/depth; ≥720 dp selection animates detail only/tree anchored, tabs/editor still transition. Replace cancels entrance; completion gates sweep.
- Scramble: opened values/note bodies/edit/confirmation only, never Gate/tree. Controlled centrally by `reveal_animation` (default `true`): desktop `pc/ui/reveal.py` tracks active reveals and immediately cancels/skips them when disabled (synced from `VaultWindow.apply_settings`); Android `LocalRevealAnimation` in `ThemePalette.kt` immediately settles/skips `rememberRevealElapsed` and `Modifier.revealText`. Disclosure height/opacity/chevron share reversible fraction; release constraints/effect at rest, load state immediately; completed user expansion alone scrolls recipe into view.
- Hover/press/copy feedback on demand; copy checkmark requires managed write, repeat renews hold; Android change/disable/dispose clears feedback. Android tab accent 3 dp; status breathes during write only; repeated Gate errors advance `errorTick`, validation restarts damped shake. Gauge: 128 bits, colors 32/64/96, display only.
- Banners slide vertically; clipboard owner controls expiry/replacement/brief zero. Android samples deadline fraction/frame, accessibility seconds; recopy/timeout edits use current deadline. Desktop clock/ownership clears clipboard at minimized Gate too.

### Account details and editing

- Recipe & Details collapsed; breadcrumb/title/password/login/note/custom fields accessible. Drawer: version/mode, generated preset/length/pools/entropy/source (profile/Custom/Detached profile/Manual / Unsaved), never keys; Manual entropy unavailable. Desktop hide clears/conceals, return repopulates masked; Android tab/selection/editor disposes visibility, inline copy/item actions, pinned Edit/Delete with confirmation.
- Scrolling form/fixed actions; desktop shared label width/identifier suggestions, Android pinned Back. Generated Key 2/fingerprint/preset/entropy; Advanced Rules: version/mode settings/presets; Extra Details auto-opens for URIs, notes or custom fields. Add, edit or remove individual URIs there. Account Detail shows saved URIs with managed copy. Accounts search includes URIs. Drawers leave draft clean. Separate Manual/generated buffers; mode change masks; Manual nonempty/hides generation controls.
- Source: new default → first → temporary; existing custom → own reference → temporary. Unmatched UUID stays Detached; note-only save retains UUID/password; empty/detached disables generation. Resolve selected ID live/show fingerprint. Separate masked custom/temporary buffers clear on replace/reload/close/lock. Save generated ID/nonempty custom, temporary neither; Manual retains Key 2.
- Profile refresh updates draft/detail; rename keeps preview; selected key change/deletion cancels generation/drops preview. Delete selects existing temporary/new default. Android untouched temporary draft adopts first profile added.
- Generate previews; Generate & Save shares Save Entry update. Match recipe/key, ignore disabled-pool minimums. Draft requests invalidate on change/navigation/load/dispose/lock. Android background work wipes copied key in `finally`, checks draft/idle deadline on main thread before apply.
- Retain original-version derivation/omitted-versus-explicit Format 1. New/Manual-upgrade/version-change: Format 2. Above-range versions survive until Change Version. Manual save removes derivation (Android recipe settings too), retains positive version/Key 2. Update in place/merge account/config/surviving custom-field extensions.

### Trees, search and Notepad

- Independent Accounts/Notepad expansion/scroll/search/selection; desktop shared spacing/splitters. Android folder/chevron toggles/counts immediate children; ≥720 dp side detail, narrower Back to tree. Back: draft → item → query → lock.
- Creation/menu toolbars; Android root **+**, row **⋯**/long press match header; folder creates inside/explains depth limit. Desktop right-click shares menus/picker. Guarded copy (Android `VaultSession.copy`); Android unselected hover tint, selected checkmark `accent_text`, else `success`.
- Themed folder/open-folder/key/page icons; Android 48 dp target/24-unit artboard, tap opens; branches/disclosures expand/fade/turn 200 ms. Drag before/after, folder middle/root appends; Android scale/tint/shadow lift, edge/destination feedback, cancel on exit/tab/lock. Move To: Earlier/Later/folders. Reject cycles/whole-branch excess depth, adjust sibling indices; Android commits note/moves by ID in latest tree/expands destination.
- Ctrl+S save/L lock/N new Accounts/F active explorer (Settings → Accounts). Android confirms changed-entry discard before Accounts search. Desktop F2 non-root rename, Accounts Ctrl+C/Enter copy password, Ctrl+Shift+C nonempty login, Enter folder toggle; text fields keep native keys.
- Case-insensitive title/body/folder search includes matching descendants, temporarily expands ancestors/restores on clear. Active note editable after mismatch/background saves; query/item/tree changes refilter; commit draft before hide/clear.
- Android `NoteDraft`: exact strings, ≤100 combined undo/redo steps/≤2,000,000 UTF-16 units, session memory. Save keeps history; Ctrl+Z/Y/Shift+Z interrupt reveal/use typing dirty/debounce. Note switch/close, leaving Notepad, lock/idle clears draft/stacks.
- Desktop Qt current-note undo/redo; reveal paints viewport only; all document changes use save debounce. `note_separators.py` snapshots separators/undo step for exact paragraph breaks. Load/clear/vault disposal clears Qt/separator histories; hiding note flushes edits.

## Parity checks

`verify.py`: active Python hygiene/packaging help/PC tests → Gradle `testDebugUnitTest` (resolved child `NAZPASS_PC_PYTHON`) → live XML (≥1 test, zero skips/failures/errors) → `git diff --check`. Missing tools/invalid reports fail.

Both engines use [vectors.json](spec/vectors.json). `LiveVaultRoundTripTest` drives [round_trip.py](spec/round_trip.py): desktop creates generated/manual accounts with and without URIs, profile/custom overrides, extensions at every level, and omitted default `reveal_animation`; Kotlin edits setting (including `reveal_animation: false`), profile, custom field and note, rotates Key 1 and rejects old key; Python checks data/exact decrypted JSON bytes/saves; Kotlin reopens and verifies re-enabling omits `reveal_animation`. Skipped is not passed. Gate instructions: [AGENTS.md](AGENTS.md#verification).
