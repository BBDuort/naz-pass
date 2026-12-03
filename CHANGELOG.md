# Changelog

All notable changes to NazPass are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates for the
milestones below come from their repository checkpoints.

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
