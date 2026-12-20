# Changelog

All notable changes to NazPass are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates for the
milestones below come from their repository checkpoints.

> **Archived Experiment Branch (`feat/autofill`):** Preserved for historical reference as of 2026-12-21. Superseded by a clean manual-first branch cut from `main` (`1e902a0`) without AutofillService, Auto-Type, background listeners, or account URIs.

## [4.2.0] - 2026-12-21

> Branch release candidate on `feat/autofill` (not yet published on `main`).

### Added

- Added locked Windows Global Auto-Type ephemeral quick-unlock: locking resets
  the active Windows hotkey listener in RAM to `Ctrl+Alt+A` (zero new
  `QSettings` keys) and retains the last vault path in RAM on the Gate until
  close; pressing `Ctrl+Alt+A` while locked captures the foreground window,
  restores and focuses `VaultWindow` (`ShowWindow(SW_RESTORE)` when minimized +
  `SetForegroundWindow`), opens `AutoTypePicker` (hiding **Open Vault**) after
  Key 1 unlock if the target is still valid, and immediately re-locks with
  `0 ms` teardown when Auto-Type completes or cancels, the picker closes, or
  Copy Password completes (preserving a copied password until the vault's
  `clipboard_clear_seconds` timer expires or the app closes). Creating a new
  vault, pressing Escape on the Gate, or closing clears pending ephemeral
  state.
- Added an **Open Vault** button to `AutoTypePicker` when invoked while
  unlocked to dismiss the picker and restore `VaultWindow` while staying
  unlocked, and routed expired unlocked hotkey presses directly into locked
  ephemeral wake.
- Added Android manual Force Autofill (`FillRequest.FLAG_MANUAL_REQUEST`
  forwarded via `EXTRA_MANUAL_REQUEST`), bypassing `IMPORTANT_FOR_AUTOFILL_NO*`
  checks and falling back to the deepest focused visible, enabled,
  non-assist-blocked `AUTOFILL_TYPE_TEXT` field (`manual = true`,
  `saveAllowed = false`, no `SaveInfo`) while preserving all origin and
  own-package defenses.
- Added `FillMode` filter chips (**Login + Password**, **Login only**,
  **Password only**) to `AutofillPicker` (single-value modes only on
  single-field or manual forms, defaulting to **Password only** for single
  password fields) with inline validation rejecting empty single-value picks
  before closing `EphemeralUnlock`.
- Added the encrypted in-vault `reveal_animation` boolean setting (default
  `true`, omitted from serialized JSON when `true` and ordered before extension
  fields) with a **Decryption Reveal Animation** toggle in Appearance settings
  across Desktop and Android, centrally cancelling or skipping reveal
  animations (`pc/ui/reveal.py` and `LocalRevealAnimation` in
  `ThemePalette.kt`) when disabled, with live round-trip coverage in
  `spec/round_trip.py` and `LiveVaultRoundTripTest`.

### Changed

- Extended Android `CredentialFields.kt` login detection to recognize explicit
  student, school, member, employee, account, and user ID labels (including
  plain numeric inputs only when those explicit ID labels match), and updated
  `FillForm.kt` multi-focus tracking to resolve parent-container and
  child-input focus chains to the deepest focused node while still rejecting
  conflicting sibling focus.
- Updated `EphemeralUnlock` and `AutofillScreen` to load `VaultSettings`
  strictly after unlock and apply the unlocked vault's theme and custom colors
  to the Android Autofill picker and save review while keeping the locked Gate
  on `gate_theme`, preserving `FLAG_SECURE`, and clearing settings on close.
- Aligned Desktop and Android versions to `4.2.0` (`versionCode = 14`), updated
  packaging tests (`pc/tests/test_build_apps.py`) and `README.md` artifact
  filenames, and updated the `SECURITY.md` supported versions table to `4.2.x`.
- Updated `ARCHITECTURE.md`, `README.md`, and `SECURITY.md` to document locked
  Windows Global Auto-Type ephemeral quick-unlock, Android manual Force
  Autofill, fill-mode chips, ID field detection, post-unlock Autofill theming,
  and the `reveal_animation` setting.

## [4.1.0] - 2026-12-21

> Branch release candidate on `feat/autofill` (not yet published on `main`).

### Added

- Added optional encrypted account `uris` lists, local URI matching helpers
  (`account_uris.py` / `AccountUris.kt`), and the shared top-level `Auto-Saved`
  folder helper (`account_folders.py` / `AccountFolders.kt`) across Desktop and
  Android, with URI editing in **Extra Details**, display and managed copy in
  Account Detail, Accounts search matching, and `spec/vectors.json` /
  `spec/round_trip.py` coverage.
- Added opt-in hardware-backed Android Quick-Unlock using AndroidX Biometric
  (`BIOMETRIC_STRONG` with per-operation `CryptoObject`), an Android Keystore
  AES-256-GCM key, and an atomic `noBackupFilesDir/quick-unlock` record bound to
  the persistent SAF document URI as GCM associated data.
- Added Android `AutofillService` credential filling (`BIND_AUTOFILL_SERVICE`)
  with a single locked **Unlock NazPass** prompt (dropdown and API 30+ inline
  suggestion support), exact browser allowlist origin checks, `androidapp://`
  matching for other apps, a `FLAG_SECURE` picker, and fresh ephemeral unlock
  against the saved vault revision.
- Added Android `AutofillService` auto-save (`onSaveRequest`) with an
  in-process single-use handoff slot, `FLAG_SECURE` review screen, origin-checked
  URI editing, Manual entry creation in `Auto-Saved` (confirmation required to
  replace Generated entries), and immediate revision-checked journaled writes
  via `VaultDocuments`.
- Added Windows PC Global Auto-Type with encrypted `auto_type_hotkey` setting
  (default `Ctrl+Alt+A`, empty to disable), native hotkey registration,
  foreground target inspection and match ranking, a `protect_screenshots`-aware
  picker (copy-only for elevated/UIPI or unchecked targets), modifier-release
  waiting, per-step focus/PID/idle checks, and `0 ms` cancellation on lock, idle
  expiry, or close.
- Added bundled Carbon app icons: `pc/assets/nazpass.ico` for the Qt app and
  Windows PyInstaller executable (`--icon` and `--add-data`), and Android
  adaptive, round, and Android 13+ monochrome launcher icon XML resources.
- Added optional `--release` signed APK packaging support to `build_apps.py`
  and `android/app/build.gradle.kts` (`NAZPASS_KEYSTORE_PATH`,
  `NAZPASS_KEYSTORE_PASSWORD`, `NAZPASS_KEY_ALIAS`, `NAZPASS_KEY_PASSWORD`) with
  signing-variable exclusion for PyInstaller and debug Gradle builds.

### Changed

- Aligned Desktop and Android versions to `4.1.0` (`versionCode = 13`), updated
  packaging tests and `README.md` artifact filenames, and updated the
  `SECURITY.md` supported versions table to `4.1.x`.
- Updated `AGENTS.md`, `ARCHITECTURE.md`, `README.md`, and `SECURITY.md` to
  document account URIs, Quick-Unlock, Autofill filling/auto-save, Windows
  Global Auto-Type, launcher icons, and signed APK packaging boundaries.

## [4.0.1] - 2026-12-18

### Fixed

- Enforced a monotonic desktop idle auto-lock deadline before accepting input
  and on activation, preventing sleep/wake or queued input bursts from
  extending an expired session. Shortening `idle_lock_minutes` now accounts
  for inactivity already elapsed.
- Added Windows clipboard `CanIncludeInClipboardHistory` and
  `CanUploadClipboardDataToCloud` opt-out formats alongside monitor exclusion.
- Retained the Windows clipboard owner `HWND` from the copy operation so
  clipboard clearing uses the same owner across `WinIdChange` events.
- Cleared Android `SecretClipboard` ownership tokens and wiped content digests
  when the foreground clipboard is empty, while preserving retry state when
  background clipboard access is unavailable.
- Flushed pending valid desktop Theme Studio JSON edits on manual Lock, idle
  Lock, and Close before applying the normal vault save policy.
- Flushed pending valid Android Theme Studio JSON edits before Key 1 rotation,
  manual Lock, and idle Lock, and included them in unsaved-change detection.
- Kept the desktop Theme Studio unsupported-token warning visible after the
  180 ms debounced commit.
- Guarded desktop Key 1 unlock, creation, and rotation, plus the Key 2 Profile
  dialog, against unpaired UTF-8 surrogates.
- Matched profile UUIDs without regard to case in desktop `Key2Source.refresh()`.
- Preserved the just-pushed Android Notepad undo/redo snapshot by evicting
  opposite-stack history first when enforcing the two-million-character cap.

## [4.0.0] - 2026-12-17

### Added

- Added the forward-compatible v4 vault schema with unknown extension-field
  preservation across all levels and automatic in-memory migration of legacy
  vaults on unlock.
- Added encrypted Multi-Key 2 profiles and per-account custom Key 2 overrides
  with live profile management, fingerprints, reference counts, and
  non-destructive profile detachment across Desktop and Android.
- Added Manual password mode alongside deterministic Password, Pattern,
  Passphrase, and PIN recipes on both platforms.
- Added in-vault settings for Auto-Save (background write queue with 1,600 ms
  Notepad debounce), configurable Idle Auto-Lock (`1–60` min), configurable
  Clipboard Auto-Clear (`5–300` s), and `Protect Screenshots`.
- Added 6 curated built-in themes (`Carbon`, `Pure Black`, `Midnight Slate`,
  `Clean Light`, `Cool Slate Light`, `Warm Paper`), Live Custom Theme Studio
  (11 interactive swatches, desktop color dialog / Android RGB + hex sheet,
  live debounced JSON editor, saved custom themes inside the vault), and a
  persistent local Gate Light/Dark toggle (`QSettings` / `SharedPreferences`).
- Added Windows `SetWindowDisplayAffinity` screenshot protection
  (`WDA_EXCLUDEFROMCAPTURE` with `WDA_MONITOR` fallback) and live
  `protect_screenshots` toggling on both Windows and Android (always enabled on
  the Gate and immediately restored on lock or idle timeout).
- Added Android collapsible account and note trees, touch drag-and-drop
  reordering, item action menus, Notepad search and undo/redo history,
  workspace keyboard shortcuts, and adaptive `720 dp+` tablet split-pane layout.
- Added contributor governance documentation (`AGENTS.md`, `ARCHITECTURE.md`)
  and the `scripts/check_comments.py` source hygiene gate.

### Changed

- Overhauled Desktop and Android UIs for visual and kinetic parity: single-flow
  account editor, progressive disclosure drawers (**Recipe & Details**,
  **Advanced Rules**, **Extra Details**), 128-bit entropy gauge, shared 24-unit
  tree iconography, animated tab indicator, copy confirmation, search clear
  button, and instant `0 ms` lock and idle-timeout teardown.
- Updated `build_apps.py` to verify matching Desktop/Android versions and write
  versioned artifacts into `app/` (`app/NazPass-PC-v4.0.0.exe` and
  `app/NazPass-Android-v4.0.0.apk`).

### Fixed

- Hardened memory hygiene by zeroing transient UTF-8 decode, JSON encode, and
  SHA-256 fingerprint buffers on Android and clearing custom-field cell widgets
  synchronously on desktop disposal/removal.
- Enforced `VaultError` on unpaired UTF-8 surrogates in Key 2 on desktop for
  parity with Android, and guarded fingerprint display against invalid key text.
- Fixed desktop search clear button staying visible after signal-blocked clear,
  banner dismissal resurrection when clipboard countdown clears during
  slide-out, entropy pill tooltip reset on resize, and stale `"Copied"` state
  across Manual/Generated mode switches.
- Fixed Android drag-pointer reset across gestures, zero-height row hit-test
  division guard, preset save/delete checks on failed `session.edit`, and
  countdown bar restarts on recopy or timeout changes.

## [3.1.0] - 2026-12-03

### Added

- Added a build script that packages the desktop executable and Android debug
  APK into `apps/`.
- Added a security policy and documented the vault format and project setup.

### Changed

- Licensed NazPass under the GNU General Public License, version 3 only
  (`GPL-3.0-only`).

### Fixed

- Kept the selected account and detail pane in sync after a move on desktop
  and retained selection after reordering on Android.
- Stopped the desktop clipboard progress animation when its countdown expired.
- Rejected whitespace-only saved identifiers on both platforms.

## [3.0.0] - 2026-12-03

### Added

- Added a live desktop–Android vault round trip covering all four generator
  modes, Unicode content, Key 1 rotation, and exact decrypted JSON bytes.

### Changed

- Refined secret reveals, clipboard expiry, and account recipe presentation
  across both apps.

### Fixed

- Coordinated vault saves and Key 1 rotation with manual and idle locking.
- Added verification and recovery for interrupted Android document writes.

## [2.6.0] - 2026-12-03

### Added

- Expanded the shared generator and vault interoperability fixtures.

### Fixed

- Improved legacy vault and recipe compatibility on desktop and Android.
- Fixed Android vault opening and document handling.
- Fixed account editing and folder navigation issues across both apps.

## [2.5.0] - 2026-12-03

### Added

- Added length-prefixed derivation for new recipes and retained legacy
  derivation for existing recipes at their saved version.

### Changed

- Refined secret reveal behavior and vault file saving across both apps.

## [2.4.0] - 2026-12-02

### Added

- Added a private reveal field for notes on Android.

### Changed

- Refined the Android workspace and folder browser.

## [2.3.0] - 2026-12-02

### Changed

- Updated the Android theme and workspace layout.

## [2.2.0] - 2026-12-02

### Added

- Added a folder browser to the Android workspace.

## [2.1.0] - 2026-12-02

### Changed

- Refined the Android account editor, workspace, and theme.

## [2.0.0] - 2026-12-01

### Added

- Added recipe and entropy details to the Android account view.

### Fixed

- Corrected Android account editing and vault session behavior.

## [0.1.0] - 2026-12-01

### Added

- Introduced the Android app with a Compose workspace, a Kotlin vault and
  generator engine, and shared compatibility vectors.

## [Desktop v1] - 2026-11-30

### Added

- Established the PyQt6 desktop vault and modular Python engine as the
  baseline for the Android port.

[4.0.0]: https://github.com/BBDuort/naz-pass/compare/cd03a61...v4.0.0
[3.1.0]: https://github.com/BBDuort/naz-pass/commit/53a82693c60d2c929977d3c852fcfd7bff1e4320
[3.0.0]: https://github.com/BBDuort/naz-pass/compare/fb91148...62e1fbd
[2.6.0]: https://github.com/BBDuort/naz-pass/compare/b5d89ac...fb91148
[2.5.0]: https://github.com/BBDuort/naz-pass/compare/aeaef7e...b5d89ac
[2.4.0]: https://github.com/BBDuort/naz-pass/compare/a0bd498...aeaef7e
[2.3.0]: https://github.com/BBDuort/naz-pass/compare/8dcf9d0...a0bd498
[2.2.0]: https://github.com/BBDuort/naz-pass/compare/3d422c0...8dcf9d0
[2.1.0]: https://github.com/BBDuort/naz-pass/compare/dc1ff9f...3d422c0
[2.0.0]: https://github.com/BBDuort/naz-pass/compare/ecd8877...dc1ff9f
[0.1.0]: https://github.com/BBDuort/naz-pass/compare/7a20214...ecd8877
[Desktop v1]: https://github.com/BBDuort/naz-pass/tree/pc-v1-working
