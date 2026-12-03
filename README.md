# NazPass v3.1.0

NazPass is a deterministic password manager and encrypted local vault for
Windows, Linux, macOS, and Android. The desktop and Android apps share a vault
format for accounts, notes, and generator presets. You can open the same
encrypted vault on either platform.

## Security

Key 1 derives the vault encryption key with PBKDF2-HMAC-SHA256 and 600,000
iterations. AES-256-GCM encrypts and authenticates the vault. The deterministic
generator uses Key 2 and PBKDF2-HMAC-SHA256 with 100,000 iterations across
`password`, `pattern`, `passphrase`, and `pin` modes. The same key and recipe
produce the same secret on both platforms. NazPass runs locally with zero cloud
telemetry. See the [security policy](SECURITY.md) for details.

## Repository layout

| Path | Contents |
| --- | --- |
| `pc/` | Python vault and generator engines, PyQt6 desktop UI, and tests |
| `android/` | Kotlin engines, Jetpack Compose Android UI, and tests |
| `spec/` | Shared test vectors and the interoperability fixture |
| `build_apps.py` | Desktop and Android packaging script |

## Run from source

For desktop, use Python 3.13 and run these commands from the repository root.
A virtual environment keeps the project dependencies isolated.

```sh
python -m pip install -r pc/requirements.txt
python -m pc.main
```

For Android, use JDK 21 with Android SDK Platform 36 and Build Tools 36.0.0.
Set `ANDROID_HOME` to the SDK directory or configure it in Android Studio.
Open `android/` in Android Studio and run the `app` configuration on an
emulator or device with Android 8.0 or later. With a device connected, run
`./gradlew installDebug` from `android/` (`.\gradlew.bat installDebug` in
PowerShell).

## Run tests

From the repository root, install pytest and run the desktop suite.

```sh
python -m pip install pytest
python -m pytest pc/tests
```

From `android/`, run `./gradlew :app:testDebugUnitTest` on Linux or macOS, or
`.\gradlew.bat :app:testDebugUnitTest` in PowerShell. Set `NAZPASS_PC_PYTHON`
to the absolute path of the Python executable with the desktop dependencies
installed to include the live interoperability test. Both suites check the
shared vectors in `spec/vectors.json`. The live test invokes `spec/round_trip.py`
to generate a desktop vault, edit and rotate its key on Android, then reopen and
save it on desktop before the final Android check.

## Build packages

With the desktop and Android prerequisites installed, run from the repository
root on the target desktop operating system.

```sh
python -m pip install pyinstaller
python build_apps.py
```

The script writes `apps/NazPass-PC.exe` on Windows or `apps/NazPass-PC` on
Linux and macOS. It also writes `apps/NazPass-Android.apk`, a debug APK signed
with the local Android debug key.

## License

NazPass source code is available under the [MIT License](LICENSE). The desktop
executable bundles PyQt6. Riverbank offers PyQt6 under GPLv3 or its commercial
license, so desktop binary distribution must account for those terms.
[PyQt licensing](https://www.riverbankcomputing.com/software/pyqt/intro)

See the [changelog](CHANGELOG.md) for release history.
