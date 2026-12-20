# NazPass

NazPass is an offline password manager with a deterministic secret generator
and an encrypted vault file. The PyQt6 desktop app runs on Windows, Linux,
and macOS. The Jetpack Compose app runs on Android 8.0 or later. Both apps can
open, edit, and save the same vault format.

## Features and platform parity

| Feature | Desktop | Android |
| --- | --- | --- |
| Vault storage | Filesystem picker and atomic file replacement | Android document picker (SAF) and verified writes with an encrypted recovery journal in `noBackupFilesDir` |
| Account destinations | Edit, search and copy website and app URIs. Open the shared `Auto-Saved` folder. | Same URI tools. Autofill saves new logins in `Auto-Saved`. |
| Unlock | Key 1 password | Key 1 or optional biometric Quick-Unlock for the selected document |
| Sign-in | Windows Global Auto-Type while unlocked or locked (ephemeral quick-unlock) | Android `AutofillService` with dropdown, inline fill, manual Force Autofill, fill-mode chips, and Auto-Save review |
| App icon | Carbon emblem in Qt and the Windows executable | Adaptive and round launcher icons with an Android 13+ monochrome layer |
| Vault contents | Collapsible folder trees with drag-and-drop reordering and item menus, encrypted accounts (deterministic recipes and manual passwords), custom fields, encrypted notes with search and undo/redo, generator presets, and encrypted Multi-Key 2 profiles | Same format, trees, drag-and-drop, item menus, notes search/undo, and content types |
| Secret generation | Password, pattern, passphrase, and PIN recipes plus manual password mode; shared word list and entropy gauge | Same recipes, manual mode, word list, entropy gauge, and identical outputs |
| Session controls & security | Key 1 rotation, on-demand reveals, in-vault settings (Auto-Save, configurable Idle Auto-Lock `1–60` min, configurable Clipboard Auto-Clear `5–300` s, `Protect Screenshots` toggle), and OS screenshot protection (always on at the Gate; Windows `SetWindowDisplayAffinity` best-effort while unlocked) | Same in-vault settings, session controls, and `FLAG_SECURE` + Compose `SecureFlagPolicy` screenshot protection (always on at the Gate, toggleable while unlocked) |
| Themes & appearance | 6 built-in themes (`Carbon` default), Live Custom Theme Studio (11 swatches, color pickers, live auto-apply JSON, saved custom themes inside the vault), toggleable Decryption Reveal Animation, and persistent local Gate Light/Dark toggle | Same 6 built-in themes, Live Custom Theme Studio (RGB sliders + hex picker, live JSON, saved themes), toggleable Decryption Reveal Animation, and persistent local Gate Light/Dark toggle |
| Layout & navigation | Split-pane explorers, single-flow account editor, and keyboard shortcuts (`Ctrl+S`, `Ctrl+L`, `Ctrl+N`, `Ctrl+F`, `F2`, `Ctrl+C`, `Ctrl+Z`/`Ctrl+Y`) | Adaptive phone and side-by-side tablet layout (`720 dp+`), single-flow editor, and keyboard shortcuts (`Ctrl+S`, `Ctrl+L`, `Ctrl+N`, `Ctrl+F`, `Ctrl+Z`/`Ctrl+Y`) |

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

## Set up sign-in

In **Accounts**, edit an entry and open **Extra Details**. Add a website
such as `https://example.org` or an app such as `androidapp://com.example.app`.
Both clients preserve the encrypted `uris` list. Check the destination before
choosing an account, even when it appears first.

- **Windows.** Focus the target field and press `Ctrl+Alt+A` (or your custom
  unlocked shortcut). While locked, NazPass keeps `Ctrl+Alt+A` registered in
  RAM, restores and focuses the Gate for Key 1 (keeping the last vault path in
  RAM until close), opens the picker for the captured window, and immediately
  re-locks with 0 ms teardown when Auto-Type completes/cancels, the picker
  closes, or Copy Password completes (keeping the copied password until its
  vault auto-clear timer expires or the app closes). While unlocked, use
  **Open Vault** on the picker to restore NazPass and stay unlocked. Change or
  disable the unlocked shortcut under **Settings → Global Auto-Type**; locking
  resets the active listener to `Ctrl+Alt+A`. Elevated windows offer
  **Copy Password** only.
- **Android Quick-Unlock.** Open a document with persistent access and choose
  **Settings → Vault Security → Enable Quick-Unlock** on supported hardware.
  Anyone with a strong biometric enrolled on the device can unlock that vault.
  Keep Key 1 for password entry and transfers.
- **Android Autofill.** Choose **Enable Autofill** under **Vault Security** and
  select NazPass in Android. In Chrome, also select **Settings → Autofill
  services → Third-party autofill**. Choose **Unlock NazPass** in the dropdown
  or a compatible keyboard on Android 11+. Standard login detection also
  recognizes explicit student, school, member, employee, account, and user ID
  fields (including numeric inputs labeled as IDs). Manual Force Autofill
  requests (`FLAG_MANUAL_REQUEST`) bypass `IMPORTANT_FOR_AUTOFILL_NO*` flags
  and fall back to the deepest focused visible text field without saving.
  After unlocking, the picker and save review adopt the vault theme, and
  fill-mode chips let you pick **Login + Password**, **Login only**, or
  **Password only** (single-value modes only on manual or single-field forms).
  Unsaved workspace edits are unavailable here.
- **Android Autofill Auto-Save.** After a supported submission, authenticate
  again and review the destination. A unique Manual match with a nonempty login
  defaults to an update. New Manual entries go in the top-level `Auto-Saved`
  folder. Replacing a Generated entry requires confirmation. **Save** writes
  immediately even when workspace Auto-Save is off.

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
  (Auto-Save, idle lock, clipboard auto-clear, screenshot protection, reveal
  animation), and saved custom themes. Older vaults migrate automatically in memory without
  modifying the file on unlock, and unknown JSON extension fields are preserved
  across edits.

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
`app/NazPass-PC-v4.2.0.exe` on Windows and `app/NazPass-PC-v4.2.0` on Linux and macOS.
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

## Package local builds

From the repository root, use the virtual environment's Python to run
`build_apps.py`. With no flags it builds desktop first, then Android.
`--pc` and `--android` select individual targets. Android defaults to
`assembleDebug` and needs no release credentials.

For a signed APK, set `NAZPASS_KEYSTORE_PATH` to an existing keystore file
and supply `NAZPASS_KEYSTORE_PASSWORD`, `NAZPASS_KEY_ALIAS` and
`NAZPASS_KEY_PASSWORD` through the build environment. Keep the keystore and
secrets outside the repository. Run one of the following commands.

```powershell
.\.venv\Scripts\python.exe build_apps.py --android --release
```

```sh
.venv/bin/python build_apps.py --android --release
```

`--release` alone builds desktop and a signed APK. Missing or blank inputs
and missing keystore files stop packaging before either build starts.
Both Android variants write `app/NazPass-Android-v4.2.0.apk`, so the next
build replaces the previous APK. The script does not publish either build.

## License

NazPass is licensed under the GNU General Public License, version 3 only
(`GPL-3.0-only`). Copyright (c) 2026 BBDuort. See [LICENSE](LICENSE).

The bundled Gradle wrapper scripts carry their upstream Apache-2.0 notices.
PyQt6 is available under GPLv3 or a commercial license from Riverbank.
[PyQt licensing](https://www.riverbankcomputing.com/software/pyqt/intro)

See the [changelog](CHANGELOG.md) for release history.
