# NazPass architecture

Two offline engines share one encrypted v4 vault; no telemetry/network service. Governance: [AGENTS.md](AGENTS.md).

| Path | Responsibility |
| --- | --- |
| `pc/` | Python/PyQt6; pytest `tests/` |
| `android/` | Kotlin/Compose `app/src/main/java/com/nazpass/`; JVM/Robolectric `app/src/test/` |
| `spec/` | `vectors.json`, live exchange `round_trip.py` |
| `scripts/` | Hygiene `check_comments.py`; gate `verify.py` |
| `.github/workflows/` | GitHub Actions: `ci.yml` (parallel Windows PC/Ubuntu JDK 21 Android checks and artifact uploads) and `release.yml` (`v*` tag validation, clean-room builds, optional `--release` signing, `SHA256SUMS.txt`, GitHub Release publish) |
| `build_apps.py` | Versioned PyInstaller (with bundled Carbon `pc/assets/nazpass.ico`)/APK → `app/`; reads desktop version without UI import, checks Android matches, optional fail-closed `--release` APK signing via `NAZPASS_KEYSTORE_PATH`, `NAZPASS_KEYSTORE_PASSWORD`, `NAZPASS_KEY_ALIAS`, `NAZPASS_KEY_PASSWORD` (stripped from desktop/debug builds) |

Packaging removes `build/desktop/` in `finally` even on failure/interruption, then empty `build/`. Successful output creation prunes other numeric-version NazPass binaries per platform, skipping directories/symlinks/unrelated files/vaults; failure retains old binaries. Never modify/move/delete user data `app/vault.json`.

## Engine and v4 vault contracts

- **Validation:** `vault_schema.py`/`VaultSchema.kt`; JSON: `vault_json.py`/`VaultJson.kt`; Android mapping/helpers/errors: `VaultData.kt`/`Encoding.kt`/`VaultError.kt` (desktop errors re-exported by `vault_crypto.py`).
- **Key 1:** `vault_crypto.py` / `VaultCrypto.kt`: UTF-8 key; PBKDF2-HMAC-SHA256, 600,000 iterations, 32 bytes; fresh 16-byte salt/12-byte IV per write; AES-256-GCM, compact UTF-8 JSON, no AAD. Exactly three Base64 envelope fields: `salt`, `iv`, `data` (ciphertext + 16-byte tag).
- **Key 2:** `generator.py` / `Generator.kt`: UTF-8 key; PBKDF2-HMAC-SHA256, 100,000 iterations; ordered `wordlist.py` / `Wordlist.kt`. Format 1: UTF-8 `label|identifier|vN`. Format 2: ASCII `NazPass recipe v2` + NUL, then label, identifier, decimal version, each prefixed by decimal UTF-8 byte length + `:`. Preserve format/mode/settings/word order to reproduce passwords, patterns, passphrases and PINs.
- **Schema:** required `identifiers` (strings), `accounts`/`notes` trees, named mode/config `presets`. Tree `root` names: `Accounts`/`Notes`; depth ≤20; descendant UUID v4 IDs unique per tree ignoring case. Folder/note/preset/profile names nonblank.
- **Migration:** encrypted data/settings/themes/profiles; unlock never writes, next save writes v4 without separate schema version/`saved_key2`. Flat accounts/notes → trees. Older trees missing either v4 block: account note → `key2_hint` → empty; v4 requires `note`, preserves extra `key2_hint`.
- **Extensions:** preserve unknown root/settings/theme/profile/folder/account/note/custom-field/preset fields/both config kinds. Python dictionaries/Kotlin extension-map copies retain them; generation reads recognized mode settings; field edits preserve others.
- **Strictness:** reject duplicate keys, non-JSON constants, malformed UTF-8/unpaired surrogates even in extensions; enforce known types/ranges. Unknown nested arrays/objects/nulls/precise decimals survive; compact cross-client encoding preserves fractional tokens.

### Settings and local state

`vault_fields.py`/`VaultSettings.kt` default missing blocks/fields; reject explicit null.

| Field | Default | Accepted values |
| --- | --- | --- |
| `theme` | `carbon` | Built-in ID, saved-theme UUID, or preserved unknown string |
| `custom_themes` | `[]` | Ordered objects: case-insensitively unique UUID v4 `id`, nonblank `name`, string-to-string `colors` |
| `protect_screenshots` | `true` | Boolean |
| `reveal_animation` | `true` | Optional boolean; omitted on save when `true`, serialized right after `protect_screenshots` when `false` |
| `confirm_password_copy` | `true` | Optional boolean; omitted on save when `true`, serialized right after `protect_screenshots` (and `reveal_animation` if present) when `false` |
| `custom_colors` | `{}` | UTF-8 string token names and values |
| `auto_save` | `true` | Boolean |
| `idle_lock_minutes` | `5` | Integer 1–60 |
| `clipboard_clear_seconds` | `20` | Integer 5–300 |

Only local state: non-secret `gate_theme` (`carbon` default/`clean_light`) in Qt `QSettings`/Android `SharedPreferences`; desktop `recent_vault_path` in Qt `QSettings` (Gate prefill + **Clear recent vault**); Android SAF recent URI/post-lock notice in `SharedPreferences`, transient encrypted journal and optional biometric Quick-Unlock record in `noBackupFilesDir`. No external settings/secondary vault. Gate toggle selects palette; unlock applies vault palette/timers; lock/idle restores Gate defaults/stops idle timer.

- **Biometric Quick-Unlock (Android):** `MainActivity` (`FragmentActivity`), `BiometricHost.kt` (`AndroidBiometricHost`), `QuickUnlock.kt`, `QuickUnlockKeys.kt` (`HardwareKeys`), `QuickUnlockStore.kt`. Opt-in per persistent SAF vault; strictly `BIOMETRIC_STRONG` + per-use Android Keystore AES-256-GCM `CryptoObject` (TEE/StrongBox hardware-backed verified via `KeyInfo`, `setInvalidatedByBiometricEnrollment(true)`, zero PIN/pattern/`DEVICE_CREDENTIAL` fallback). Persists URI-bound AES-256-GCM AAD record via `AtomicFile` + fsync + read-back verification in `noBackupFilesDir/quick-unlock`. Zeroizes transient UTF-8 master-key byte/char buffers in `finally`. Automatically cancels/clears on disable, Key 1 rotation, vault switch/create, forget-recent, biometric enrollment invalidation, or `INCORRECT_VAULT_KEY` rejection, surfacing incomplete cleanup until resolved.

- **Idle:** desktop monotonic last-activity deadline checks activation/before input; sleep-wake/queued input cannot renew expired sessions. Android `IdleTimer` uses elapsed real time. Timer edits apply immediately, counting elapsed inactivity; overdue shorter deadlines lock immediately.
- **Clipboard:** expiry/timeout edits count from original copy. Windows writes `ExcludeClipboardContentFromMonitorProcessing`, zero DWORDs `CanIncludeInClipboardHistory`/`CanUploadClipboardDataToCloud`; clearing checks sequence, caching copy-owner `HWND` across `WinIdChange`. Android `SecretClipboard` checks marker + digest; empty foreground clipboard releases token/wipes digest; unavailable background access retains both for retry. Persistent `Copy`/`Copied` ownership (`clipboard_source`/`activeSource` for account password, username, custom field, account note, editor password, Theme Studio JSON) clears on expiry, lock, external overwrite (`dataChanged` + `windows_clipboard_matches` on Windows; `OnPrimaryClipChangedListener` + `OWNER` marker check on Android), or value edit. Account password copy honors `confirm_password_copy` (default `true`, `"Copy password?"` prompt) across tree rows, detail view, item menus, and shortcuts. Shorter expiry may clear immediately.
- **Capture:** Gate always protected; unlocked window/dialogs follow setting immediately. Windows best-effort `SetWindowDisplayAffinity`: `WDA_EXCLUDEFROMCAPTURE` → `WDA_MONITOR` fallback, disabled `WDA_NONE`. Android activity `FLAG_SECURE` matches Compose dialog policy.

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
| Session | `pc/main.py` → `window`, `gate`, `workspace` | `MainActivity` → `NazPass`, `VaultSession`, `IdleTimer`, `BiometricHost`, `QuickUnlock`, `QuickUnlockKeys`, `QuickUnlockStore` |
| Settings/saves | `settings`, `key2_profiles`, `vault_saves`, `vault_commit` | `Settings`, `Key2Profiles`, `VaultSaves`, `VaultCommit`, `VaultDocuments` |
| Themes | `theme_studio`, `theme_swatches`, `gate_icons` | `ThemeStudio`, `ThemeDraft`, `GateToggle` |
| Trees/notes | `accounts_tree`, `tree_move`, `notepad`, `note_search` | `ExplorerTree`, `TreeController`, `VaultTree`, `NoteHistory` |
| Accounts | `account_detail`, `account_editor`, `key2_source`, `entry_password` | `AccountDetail`, `EntryEditor`, `EntryDraft`, `Key2Source` |
| Reveal/copy | `reveal*`, `system`, `window` | `PrivateContent`, `SecretClipboard` |
| Presentation | `theme`, `motion`, `transitions`, `disclosure`, `controls`, `banner` | `ThemePalette`, `Motion`, `EditorTransitions`, `Disclosure`, `Controls`, `Banners` |

### Session and presentation

- Android Done submits Key 1/creation Next focuses confirmation; locked SAF URI/clear and biometric Quick-Unlock (when enrolled) available. Disable private Compose saveable state. Independent tabs/browsers; desktop status/menu/Lock beside tabs. Bundled Carbon app icons: `pc/assets/nazpass.ico` (loaded via `pc/main.py:application_icon`) and Android adaptive `ic_launcher`/`ic_launcher_round` with monochrome layer.
- Lock/reset: 0 ms live-key/timer/reveal/effect cleanup, direct Gate switch. Android theme/private content/dialogs/banners use `VaultSession.generation`; drop old generation/animations next composition. No animation callback gates disposal/close/clipboard clearing.
- Interruptible OutCubic: Gate disc rotation/resize/crescent/eight rays share 220 ms fraction; swatches 1.06×/90 ms; search clear fade/0.6×→1/150 ms, restores focus. Palette/icons immediate.
- Desktop Settings/Gate: 220 ms fade of in-memory mouse-transparent old-window image; release on finish/navigation/resize/hide/reset. Tweens restart current/settle hidden; offsets move paint only. One directional transition/window + tab indicator; replace old effects. Page fade gates scramble; rename reuses reveal. Dialogs: 165 ms entrance except headless/Wayland, synchronous dismissal.
- Android palette: eleven tokens/220 ms, Gate/workspace boundary one frame. Sheets 165 ms/0.96×/10 dp lift; borders 1 dp. Pages fade/slide 18 dp/220 ms by tab/depth; ≥720 dp selection animates detail only/tree anchored, tabs/editor still transition. Replace cancels entrance; completion gates sweep.
- Scramble: opened values/note bodies/edit/confirmation only, never Gate/tree. `reveal_animation` (default `true`) disables scramble immediately: desktop `set_reveal_animations_enabled` cancels active animations; Android `LocalRevealAnimation` skips scramble. Disclosure height/opacity/chevron share reversible fraction; release constraints/effect at rest, load state immediately; completed user expansion alone scrolls recipe into view.
- Hover/press/copy feedback on demand; persistent `Copy`/`Copied` button latch tracks managed clipboard ownership (one-shot feedback remains for `Save Theme`/`Update`), repeat renews hold; Android change/disable/dispose clears feedback. Android tab accent 3 dp; status breathes during write only; repeated Gate errors advance `errorTick`, validation restarts damped shake. Gauge: 128 bits, colors 32/64/96, display only.
- Banners slide vertically; clipboard owner controls expiry/replacement/brief zero. Android samples deadline fraction/frame, accessibility seconds; recopy/timeout edits use current deadline. Desktop clock/ownership clears clipboard at minimized Gate too.

### Account details and editing

- Recipe & Details collapsed; breadcrumb/title/password/Username (JSON key `"identifier"`)/note/custom fields accessible. Drawer: version/mode, generated preset/length/pools/entropy/source (profile/Custom/Detached profile/Manual / Unsaved), never keys; Manual entropy unavailable. Desktop hide clears/conceals, return repopulates masked; Android tab/selection/editor disposes visibility, inline copy/item actions, pinned Edit/Delete with confirmation.
- Scrolling form/fixed actions; desktop shared label width/username suggestions, Android pinned Back. Generated Key 2/fingerprint/preset/entropy; Advanced Rules: version/mode settings/presets; Extra Details auto-opens existing note/custom fields. Drawers leave draft clean. Separate Manual/generated buffers; mode change masks; Manual nonempty/hides generation controls.
- Source: new default → first → temporary; existing custom → own reference → temporary. Unmatched UUID stays Detached; note-only save retains UUID/password; empty/detached disables generation. Resolve selected ID live/show fingerprint. Separate masked custom/temporary buffers clear on replace/reload/close/lock. Save generated ID/nonempty custom, temporary neither; Manual retains Key 2.
- Profile refresh updates draft/detail; rename keeps preview; selected key change/deletion cancels generation/drops preview. Delete selects existing temporary/new default. Android untouched temporary draft adopts first profile added.
- Generate previews; Generate & Save shares Save Entry update. Match recipe/key, ignore disabled-pool minimums. Draft requests invalidate on change/navigation/load/dispose/lock. Android background work wipes copied key in `finally`, checks draft/idle deadline on main thread before apply.
- Retain original-version derivation/omitted-versus-explicit Format 1. New/Manual-upgrade/version-change: Format 2. Above-range versions survive until Change Version. Manual save removes derivation (Android recipe settings too), retains positive version/Key 2. Update in place/merge account/config/surviving custom-field extensions.

### Trees, search and Notepad

- Independent Accounts/Notepad expansion/scroll/search/selection; desktop shared spacing/splitters. Android folder/chevron toggles/counts immediate children; ≥720 dp side detail, narrower Back to tree. Back: draft → item → query → lock.
- Creation/menu toolbars; Android root **+**, row **⋯**/long press match header; folder creates inside/explains depth limit. Desktop right-click shares menus/picker. Guarded copy (Android `VaultSession.copy`); Android unselected hover tint, selected checkmark `accent_text`, else `success`.
- Themed folder/open-folder/key/page icons; Android 48 dp target/24-unit artboard, tap opens; branches/disclosures expand/fade/turn 200 ms. Drag before/after, folder middle/root appends; Android scale/tint/shadow lift, edge/destination feedback, cancel on exit/tab/lock. Move To: Earlier/Later/folders. Reject cycles/whole-branch excess depth, adjust sibling indices; Android commits note/moves by ID in latest tree/expands destination.
- Ctrl+S save/L lock/N new Accounts/F active explorer (Settings → Accounts). Android confirms changed-entry discard before Accounts search. Desktop F2 non-root rename, Accounts Ctrl+C/Enter copy password, Ctrl+Shift+C nonempty username, Enter folder toggle; text fields keep native keys. UI labels use `Username` across detail, editor, saved suggestions, search placeholder, and tree actions while preserving `"identifier"` in JSON.
- Case-insensitive title/body/folder search includes matching descendants, temporarily expands ancestors/restores on clear. Active note editable after mismatch/background saves; query/item/tree changes refilter; commit draft before hide/clear.
- Android `NoteDraft`: exact strings, ≤100 combined undo/redo steps/≤2,000,000 UTF-16 units, session memory. Save keeps history; Ctrl+Z/Y/Shift+Z interrupt reveal/use typing dirty/debounce. Note switch/close, leaving Notepad, lock/idle clears draft/stacks.
- Desktop Qt current-note undo/redo; reveal paints viewport only; all document changes use save debounce. `note_separators.py` snapshots separators/undo step for exact paragraph breaks. Load/clear/vault disposal clears Qt/separator histories; hiding note flushes edits.

## Parity checks

`verify.py`: active Python hygiene/packaging help/PC tests → Gradle `testDebugUnitTest` (resolved child `NAZPASS_PC_PYTHON`) → live XML (≥1 test, zero skips/failures/errors) → `git diff --check`. Missing tools/invalid reports fail. In GitHub Actions, `.github/workflows/ci.yml` enforces the same desktop, Android JDK 21, and non-skipped `LiveVaultRoundTripTest` XML gates.

Both engines use [vectors.json](spec/vectors.json). `LiveVaultRoundTripTest` drives [round_trip.py](spec/round_trip.py): desktop creates generated/manual accounts, profile/custom overrides, extensions at every level; Kotlin verifies default omission of `reveal_animation`/`confirm_password_copy`, sets both `false`, edits setting/profile/custom field/note, rotates Key 1/rejects old key; Python checks data/exact decrypted JSON bytes/saves; Kotlin reopens. Skipped is not passed. Gate instructions: [AGENTS.md](AGENTS.md#verification).
