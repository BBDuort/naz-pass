# NazPass contributor rules

## Code

- Keep all project Python and Kotlin files free of comments and docstrings, including tests and scripts. Use descriptive names and put design context in [ARCHITECTURE.md](ARCHITECTURE.md). Run `scripts/check_comments.py` before handoff.
- Use named constants for timeouts, limits and byte sizes. Put UI values in shared design tokens. Leave no magic numbers in code.
- Give each module one responsibility. Keep crypto, schema validation, generation, storage and UI separate. Extract focused modules before a screen or service grows into a monolith.

## Data and compatibility

- Keep both clients offline-first with zero telemetry. Never send vault data or usage events to a service.
- Store all vault data, settings, themes and Multi-Key 2 profiles in the single encrypted vault file. Never create an external `settings.json` or a secondary vault.
- Limit local persistence outside the vault to the non-secret local `gate_theme` (`carbon` or `clean_light`) preference (Qt `QSettings` on desktop, `SharedPreferences` on Android), plus on Android the Storage Access Framework (SAF) recent-document URI pointer and post-lock write notice in `SharedPreferences` and the transient encrypted write-recovery journal in `noBackupFilesDir`.
- Every milestone must pass the shared `spec/vectors.json` cases on both platforms and the live exchange through `spec/round_trip.py`. A skipped `LiveVaultRoundTripTest` does not count as a pass.

## Verification

Run from the repository root in PowerShell with the [development prerequisites](README.md) installed. Confirm the active feature branch is based on `main` and each command succeeds. For an explicitly requested uncommitted review on `main`, confirm the requested base commit instead.

```powershell
git branch --show-current
.\.venv\Scripts\python.exe scripts/check_comments.py
.\.venv\Scripts\python.exe build_apps.py --help
.\.venv\Scripts\python.exe -m pytest pc/tests
$env:NAZPASS_PC_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
Push-Location android
try {
    .\gradlew.bat testDebugUnitTest
} finally {
    Pop-Location
}
```

## Releases

Never edit `CHANGELOG.md` or commit to `main`. Get explicit user approval before running `git push` or creating a tag.
