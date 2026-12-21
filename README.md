# NazPass

NazPass is an offline password manager with a deterministic secret generator
and an encrypted vault file. The PyQt6 desktop app runs on Windows, Linux,
and macOS. The Jetpack Compose app runs on Android 8.0 or later. Both apps can
open, edit, and save the same vault format.

## Features and platform parity

| Feature | Desktop | Android |
| --- | --- | --- |
| Vault storage | Filesystem picker, recent vault path (`QSettings`) with clear action, and atomic file replacement | Android document picker (SAF), verified writes with an encrypted recovery journal in `noBackupFilesDir`, and optional hardware-backed biometric Quick-Unlock (`BIOMETRIC_STRONG`) |
| Vault contents | Collapsible folder trees with drag-and-drop reordering and item menus, encrypted accounts (deterministic recipes and manual passwords), custom fields, encrypted notes with search and undo/redo, generator presets, and encrypted Multi-Key 2 profiles | Same format, trees, drag-and-drop, item menus, notes search/undo, and content types |
| Secret generation | Password, pattern, passphrase, and PIN recipes plus manual password mode; shared word list and entropy gauge | Same recipes, manual mode, word list, entropy gauge, and identical outputs |
| Session controls & security | Key 1 rotation, on-demand reveals, in-vault settings (Auto-Save, configurable Idle Auto-Lock `1–60` min, configurable Clipboard Auto-Clear `5–300` s, `Protect Screenshots`, `Decryption Reveal Animation`, `Confirm Password Copy`), persistent `Copy`/`Copied` clipboard ownership indicators, `"Copy password?"` safeguard (default on), and OS screenshot protection (always on at the Gate; Windows `SetWindowDisplayAffinity` best-effort while unlocked) | Same in-vault settings, session controls, persistent `Copy`/`Copied` indicators, `"Copy password?"` safeguard, optional biometric Quick-Unlock (`BIOMETRIC_STRONG`, zero PIN/pattern fallback), and `FLAG_SECURE` + Compose `SecureFlagPolicy` screenshot protection (always on at the Gate, toggleable while unlocked) |
| Themes & appearance | 6 built-in themes (`Carbon` default), Live Custom Theme Studio (11 swatches, color pickers, live auto-apply JSON, saved custom themes inside the vault), persistent local Gate Light/Dark toggle, and bundled Carbon desktop icon (`pc/assets/nazpass.ico`) | Same 6 built-in themes, Live Custom Theme Studio (RGB sliders + hex picker, live JSON, saved themes), persistent local Gate Light/Dark toggle, and Carbon adaptive launcher icons (with monochrome layer) |
| Layout & navigation | Split-pane explorers, single-flow account editor, and keyboard shortcuts (`Ctrl+S`, `Ctrl+L`, `Ctrl+N`, `Ctrl+F`, `F2`, `Ctrl+C`, `Ctrl+Shift+C`, `Ctrl+Z`/`Ctrl+Y`) | Adaptive phone and side-by-side tablet layout (`720 dp+`), single-flow editor, and keyboard shortcuts (`Ctrl+S`, `Ctrl+L`, `Ctrl+N`, `Ctrl+F`, `Ctrl+Z`/`Ctrl+Y`) |

To move between devices, save and close the vault on the first device, then
transfer the encrypted file and open it with Key 1 on the second device.
NazPass has no built-in sync, cloud account, or telemetry. Keep an encrypted
backup and store Key 1 separately.

> [!IMPORTANT]
> **Choose strong keys.** NazPass lets you choose the length of both keys.
> Short, common, or predictable keys can be guessed quickly. If someone gets
> a copy of your encrypted vault, they can try guesses for Key 1 offline.
> The key derivation makes each guess slower, but weak keys are still easy
> to guess. A weak Key 2 can also put other generated passwords at risk if
> someone knows a generated password and the recipe that produced it.
> Use two different, randomly generated passphrases, one for each key.

## Vault format and deterministic derivation

- **Vault encryption.** PBKDF2-HMAC-SHA256 derives a 32-byte AES key from
  UTF-8 Key 1 with 600,000 iterations and a fresh random 16-byte salt on each
  write. AES-256-GCM encrypts compact UTF-8 JSON with a fresh random 12-byte
  nonce, a 16-byte authentication tag, and no additional authenticated data.
  The JSON envelope contains Base64 `salt`, `iv`, and `data` fields. `data`
  contains the ciphertext followed by the tag.
- **Generator.** PBKDF2-HMAC-SHA256 uses UTF-8 Key 2 and 100,000 iterations.
  The recipe salt encodes the label, identifier, and recipe version. The
  selected mode and its settings control how the derived bytes map to
  characters, words, or digits. The same Key 2, label, identifier, recipe
  version, derivation format, mode, and settings reproduce the same output
  on both platforms.
- **Recipe formats.** Format 1 uses the UTF-8 bytes of `label|identifier|vN`,
  where `N` is the decimal recipe version. Format 2 starts with the ASCII
  bytes `NazPass recipe v2` and a NUL byte. It then encodes the label,
  identifier, and decimal recipe version in order. Each field is prefixed
  with its decimal byte length and an ASCII colon. New account recipes use
  format 2 and existing recipes retain their format at the saved version.
- **v4 vault model.** Encrypted vaults store Multi-Key 2 profiles (replacing
  the legacy single `saved_key2`), optional per-account custom Key 2 overrides,
  both deterministic and manual password accounts, per-vault settings
  (Auto-Save, idle lock, clipboard auto-clear, screenshot protection, optional
  `reveal_animation` and `confirm_password_copy` defaulting to `true` and
  omitted when default), and saved custom themes. UI labels use `Username`
  while preserving the `"identifier"` JSON key. Older vaults migrate
  automatically in memory without modifying the file on unlock, and unknown
  JSON extension fields are preserved across edits.

The [shared test vectors](spec/vectors.json) contain example inputs, outputs,
and vault envelopes. See the [architecture specification](ARCHITECTURE.md) for
the full v4 vault contract and cross-platform design, and the
[security policy](SECURITY.md) for the threat model and vulnerability reporting
instructions.

## Repository layout

| Path | Contents |
| --- | --- |
| `pc/` | Python engine, PyQt6 desktop UI, and pytest suite |
| `android/` | Kotlin engine, Jetpack Compose UI, Gradle wrapper, and JVM unit tests |
| `spec/` | Shared test vectors and the Python side of the live interoperability test |
| `scripts/` | Source hygiene (`check_comments.py`) and the single-command verification gate (`verify.py`) |
| `.github/workflows/` | GitHub Actions CI (`ci.yml`) and tag-triggered release (`release.yml`) workflows |
| `build_apps.py` | Desktop and Android packaging script |
| `ARCHITECTURE.md` | System architecture, v4 vault contract, and UI parity map |
| `SECURITY.md` | Security policy, threat model, and vulnerability reporting |

## Desktop setup, build, and tests

Use Python 3.13 and run these commands from the repository root. The
application needs a graphical session. The test suite configures Qt for
headless execution.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pc/requirements.txt
.\.venv\Scripts\python.exe -m pc.main

.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest pc/tests

.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe build_apps.py --pc
```

### Linux and macOS

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r pc/requirements.txt
.venv/bin/python -m pc.main

.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest pc/tests

.venv/bin/python -m pip install pyinstaller
.venv/bin/python build_apps.py --pc
```

Build on the target desktop operating system. The packaging script writes
`app/NazPass-PC-v4.1.1.exe` on Windows and `app/NazPass-PC-v4.1.1` on Linux and macOS.
Filenames use the current app version, and packaging checks that both clients' versions match.

## Android setup, build, and tests

Install JDK 21 and use Android Studio's SDK Manager to install Android SDK
Platform 36, Build-Tools 36.0.0, and Platform-Tools. Set `JAVA_HOME` to the
JDK directory and `ANDROID_HOME` to the SDK directory. To run the app,
start an emulator or connect an Android 8.0+ device with USB debugging enabled.
You can also open `android/` in Android Studio and run the `app` configuration.

Run the following from the repository root after setting up the desktop
virtual environment. `NAZPASS_PC_PYTHON` enables the live round-trip test.

### Windows PowerShell

```powershell
$env:NAZPASS_PC_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
Set-Location android
.\gradlew.bat testDebugUnitTest
.\gradlew.bat assembleDebug
.\gradlew.bat installDebug
```

### Linux and macOS

```sh
export NAZPASS_PC_PYTHON="$PWD/.venv/bin/python"
cd android
./gradlew testDebugUnitTest
./gradlew assembleDebug
./gradlew installDebug
```

`assembleDebug` writes `android/app/build/outputs/apk/debug/app-debug.apk`,
signed with the local Android debug key. The unit tests run on the JVM
without an emulator. The live test calls `spec/round_trip.py` to create a
synthetic vault on desktop, edit it and rotate Key 1 on Android, then reopen
and save it on desktop. It verifies the decrypted JSON bytes and checks that
Android can reopen the final vault.

From the repository root, run `build_apps.py --android` with the desktop virtual
environment's Python to copy the debug APK to `app/NazPass-Android-v4.1.1.apk`. Run the
script without flags to package both apps. Add `--release` (alone or with
`--android`) for a fail-closed signed release APK requiring nonblank
`NAZPASS_KEYSTORE_PATH` (existing file), `NAZPASS_KEYSTORE_PASSWORD`,
`NAZPASS_KEY_ALIAS`, and `NAZPASS_KEY_PASSWORD`; these signing variables are
stripped from desktop and debug builds.

## Continuous integration and releases

- **CI (`.github/workflows/ci.yml`).** Runs on pushes to `main` and `feat/**`,
  pull requests targeting `main`, and manual dispatch. It runs parallel
  Windows desktop tests and PyInstaller builds (uploading `app/NazPass-PC-v*.exe`)
  and Ubuntu JDK 21 Android unit/live round-trip tests (enforcing non-skipped
  `LiveVaultRoundTripTest` XML verification) and APK builds (uploading
  `app/NazPass-Android-v*.apk`).
- **Release (`.github/workflows/release.yml`).** Runs on `v*` tag pushes. It
  verifies the tag matches `build_apps.py`'s version, executes clean-room
  desktop and Android checks and builds, switches Android automatically to
  fail-closed `--release` signing only when all four repository secrets
  (`NAZPASS_KEYSTORE_BASE64`, `NAZPASS_KEYSTORE_PASSWORD`, `NAZPASS_KEY_ALIAS`,
  and `NAZPASS_KEY_PASSWORD`) are configured (failing on partial configuration
  and otherwise building the default debug-key APK), writes `SHA256SUMS.txt`,
  and publishes the GitHub Release.

## License

NazPass is licensed under the GNU General Public License, version 3 only
(`GPL-3.0-only`). Copyright (c) 2026 BBDuort. See [LICENSE](LICENSE).

The bundled Gradle wrapper scripts carry their upstream Apache-2.0 notices.
PyQt6 is available under GPLv3 or a commercial license from Riverbank.
[PyQt licensing](https://www.riverbankcomputing.com/software/pyqt/intro)

See the [changelog](CHANGELOG.md) for release history.
