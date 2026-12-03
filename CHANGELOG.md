# Changelog

## [3.1.0] Current working checkpoint

- Synchronized the desktop account selection and detail pane after a move and
  the Android selection after reordering an item.
- Stopped the desktop clipboard progress animation when the countdown reaches
  zero.
- Rejected whitespace-only saved identifiers on desktop and Android.
- Added `build_apps.py` to package the desktop executable and Android APK into
  `apps/`.
- Added open-source documentation, the MIT license, and ignore rules for local
  vaults and build artifacts.

## [3.0.0]

- Added a live desktop–Android vault round trip covering all generator modes,
  key rotation, Unicode content, and exact decrypted JSON bytes.
- Refined privacy reveals, clipboard expiry, and account recipe presentation.
- Improved vault save and key rotation handling when a lock request overlaps
  a write. Android verifies document writes and can reopen a recovery copy.

## [2.6.0]

- Improved legacy vault compatibility and expanded shared generator and vault
  fixtures.
- Improved Android vault opening and document handling and fixed account
  editing and folder navigation issues across the two clients.
