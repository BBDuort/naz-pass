# Changelog

All notable changes to NazPass are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates for the
milestones below come from their repository checkpoints.

## [4.1.1] - 2026-12-21

### Added

- Added a latched `Copy`/`Copied` Account Note button to Desktop Account Detail
  that tracks managed clipboard ownership and clears on note edits, matching
  Android.
- Added descriptive prompt copy to Android password copy and Key 2 profile
  deletion sheets, plus a `"Settings are stored inside this encrypted vault."`
  hint in Android Settings.
- Added a `"Remembered vault selection cleared."` confirmation banner when
  clearing the recent vault on Desktop Gate.
- Added GitHub Actions CI (`.github/workflows/ci.yml`) running parallel
  Windows desktop tests/PyInstaller builds and Ubuntu JDK 21 Android
  unit/round-trip tests (with non-skipped `LiveVaultRoundTripTest` XML
  verification) and APK builds with downloadable artifacts.
- Added tag-triggered release automation (`.github/workflows/release.yml`)
  that validates `v*` tags against `build_apps.py`, runs clean-room desktop
  and Android verification and builds, switches Android to fail-closed
  `--release` signing when all four keystore secrets are set (failing on
  partial configuration and otherwise building the default debug-key APK),
  generates `SHA256SUMS.txt`, and publishes the GitHub Release.

### Changed

- Aligned UI labels, accessibility names, search placeholder text, and
  destructive button styling (`Delete Profile`) across Desktop and Android.
- Reordered Desktop Account Detail to display Custom Fields above Account Note.
- Singularized Desktop Theme Studio's unsupported-token feedback for a single
  ignored entry.

### Removed

- Removed the Desktop Accounts tree `Ctrl+C` and `Ctrl+Shift+C` copy shortcuts
  while keeping native `Ctrl+C` copy inside text fields.

### Fixed

- Preserved Desktop Accounts tree expansion state across searches and restored
  it when clearing the search query.
- Cleared editor password clipboard ownership when reloading/switching accounts
  in Desktop `AccountEditor.load` and when `WorkspaceState.entry` changes on
  Android.
- Cleared Android `SecretClipboard` ownership when `primaryClipDescription` is
  null while the window has focus.
- Used `trim { it.isWhitespace() }` for Android search query trimming in
  `NoteSearch.kt`.
- Normalized the expected path with `os.path.realpath` in the desktop
  overwrite-confirmation test (`pc/tests/test_ui.py`) for Windows short-path
  compatibility in CI.

## 4.1.0 - 2026-12-21

### Added

- Added Android hardware-backed biometric Quick-Unlock (`BIOMETRIC_STRONG` +
  per-use Android Keystore AES-256-GCM `CryptoObject`, TEE/StrongBox check via
  `KeyInfo`, biometric enrollment invalidation, zero PIN/pattern/`DEVICE_CREDENTIAL`
  fallback, URI-bound GCM AAD record in `noBackupFilesDir/quick-unlock`,
  Settings enrollment/disable controls, Gate unlock button, transient master-key
  buffer wiping, and automatic cleanup on disable, Key 1 rotation, vault
  switch/create, clearing the recent vault, enrollment invalidation, or
  `INCORRECT_VAULT_KEY` rejection).
- Added optional encrypted in-vault settings `reveal_animation` (Decryption
  Reveal Animation) and `confirm_password_copy` (Confirm Password Copy),
  defaulting to `true`, omitted on save when default, serialized right after
  `protect_screenshots` when `false`, and verified in the live
  desktop–Android round trip.
- Added the `"Copy password?"` confirmation safeguard across tree rows, detail
  view, item menus, and shortcuts on Desktop and Android (controlled by
  `confirm_password_copy`).
- Added persistent `Copy`/`Copied` clipboard ownership indicators across
  account passwords, usernames, custom fields, Android account notes, editor
  password preview, and Theme Studio JSON, resetting automatically on expiry,
  lock, external clipboard overwrite, or edited values.
- Added Desktop recent vault path persistence (`recent_vault_path` in Qt
  `QSettings`) with Gate prefill when the file exists and a **Clear recent
  vault** button.
- Added bundled Carbon app icons: desktop `pc/assets/nazpass.ico` (loaded from
  source and PyInstaller bundle) and Android adaptive launcher icons
  (`ic_launcher`, `ic_launcher_round`, monochrome layer).
- Added optional fail-closed Android `--release` APK signing in
  `build_apps.py` and `android/app/build.gradle.kts` via
  `NAZPASS_KEYSTORE_PATH`, `NAZPASS_KEYSTORE_PASSWORD`, `NAZPASS_KEY_ALIAS`,
  and `NAZPASS_KEY_PASSWORD`, with signing variables stripped for desktop and
  debug builds.
- Added the single-command verification gate `scripts/verify.py` with unit
  tests (`pc/tests/test_verify.py`, `pc/tests/test_build_apps.py`).

### Changed

- Relabeled login UI fields, menus, saved suggestions, and search placeholders
  to `Username` across Desktop and Android while preserving the `"identifier"`
  JSON key in v4 vaults.
- Hardened `build_apps.py` to remove `build/desktop/` in `finally` and prune
  superseded numeric-version NazPass binaries per platform while preserving
  `app/vault.json` and unrelated files.

### Fixed

- Matched Desktop account tree shortcut filtering against the watched tree
  widget (`watched is not self.tree`) in `pc/ui/tree_actions.py`.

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

[4.1.1]: https://github.com/BBDuort/naz-pass/compare/v4.0.1...v4.1.1
[4.0.1]: https://github.com/BBDuort/naz-pass/compare/v4.0.0...v4.0.1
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
