# NazPass

## PC and Android baseline

The PyQt desktop client in `pc/` and the Jetpack Compose client in `android/`
share an encrypted vault format, account and note trees, presets, and deterministic
password, pattern, passphrase, and PIN generation. Both clients support legacy
vaults, Key 1 rotation, clipboard expiry, and glyph-scramble reveals.

Save Vault and Key 1 rotation can be cancelled by lock before commit. After
commit starts, the write finishes and the lock screen reports the outcome.
Desktop saves use atomic file replacement. Android verifies document-provider
writes and can reopen an encrypted recovery copy for repair.

## Verification

Run the PC suite with `python -m pytest pc/tests`. From `android/`, run
`gradlew :app:testDebugUnitTest` using the platform's Gradle wrapper.

Set `NAZPASS_PC_PYTHON` to the absolute path of the Python executable with
`pc/requirements.txt` installed to enable the live round-trip test in the Android
suite. It creates a PC vault using all four generator modes, edits and rotates
it in the Android engine, and reopens and saves it in PC before checking it
again in Android. The test uses temporary files and checks compact decrypted
JSON bytes, including Unicode text and explicit legacy derivation.
