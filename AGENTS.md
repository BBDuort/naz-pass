# NazPass contributor rules

NazPass is an offline-first password manager and deterministic secret generator licensed `GPL-3.0-only`.
Desktop (`pc/`) uses Python 3.13 and PyQt6. Android (`android/`) uses Kotlin and Jetpack Compose (`minSdk 26`, `targetSdk 36`).

**Protect user data.** Never modify, move or delete `app/vault.json`.

## Non-negotiable invariants

- Keep both clients offline-first with zero telemetry. Never send vault data or usage events to a service.
- Store all vault data, settings, themes and Multi-Key 2 profiles in one encrypted v4 `{salt, iv, data}` vault. Never create an external `settings.json` or secondary vault.
- Outside the vault, persist only non-secret operational state: on desktop Qt `QSettings`, `gate_theme` (`carbon` or `clean_light`) and `recent_vault_path`; on Android `SharedPreferences`, `gate_theme`, the SAF recent-document URI pointer and post-lock write notice; and in Android `noBackupFilesDir`, the transient encrypted write-recovery journal and the optional hardware-backed biometric Quick-Unlock wrapped-key record (`noBackupFilesDir/quick-unlock`, URI-bound AES-256-GCM AAD, Android Keystore `BIOMETRIC_STRONG` per-use key with zero PIN/pattern/`DEVICE_CREDENTIAL` fallback).
- On lock or idle timeout, wipe live session secrets immediately (0 ms) without exit animations or delayed disposal. Preserve [save coordination and private worker-buffer cleanup](ARCHITECTURE.md).
- Both clients must match [spec/vectors.json](spec/vectors.json) and exchange live vaults through [spec/round_trip.py](spec/round_trip.py). A skipped `LiveVaultRoundTripTest` never counts as a pass.

## Source hygiene

- All `.py` and `.kt` files, including scripts and tests, require zero comments and zero docstrings. Verify with `scripts/check_comments.py`. Use descriptive names and put design context in `ARCHITECTURE.md`.
- No magic numbers. Name constants for timeouts, limits and byte sizes. Use shared UI design tokens.
- Keep modules small and single-purpose. Separate crypto, schema validation, generation, storage and UI. Maintain automated tests for security and storage invariants.
- Update `ARCHITECTURE.md`, `SECURITY.md` and/or `README.md` in the same task when contracts, structure, security boundaries or setup change.

## Branches and releases

- Confirm feature branches are based on `main`. Work on `main` requires explicit approval and confirmation of the requested base commit.
- Stop normal work locally. Each of `git add`, `git commit`, `git tag`, `git push`, `gh release` and edits to `CHANGELOG.md` is forbidden without explicit user approval in the current turn.
- Pure docs and plumbing (`AGENTS.md`, `ARCHITECTURE.md`, `README.md`, `SECURITY.md`, `scripts/`, `.github/workflows/`, `build_apps.py`, `.gitignore` and focused plumbing tests) require explicit approval on `main` and no version bump. Approval excludes app changes and releases.
- Public `main` accepts app changes (`pc/`, `android/`, `spec/`) only through one atomic SemVer 2.0.0 release. Use `vMAJOR.MINOR.PATCH` with optional prerelease suffixes such as `-alpha.1` or `-beta.2`. Never invent a release or tag.
- Edit `CHANGELOG.md` only for an explicitly requested release, using `git log` and `git diff` evidence. Prepare the version bump, sync docs, verify and rebuild binaries. Always stop locally for user review, even for atomic `main` releases.
- Ship only in a later turn after explicit approval of the reviewed candidate. Commit, create an annotated tag, push and publish a GitHub Release with SHA-256-verified assets. Tag pushes matching `v*` trigger `.github/workflows/release.yml` for automated verification, clean-room `.exe`/`.apk` builds, `SHA256SUMS.txt` generation, and GitHub Release publishing once approved. Never force-push or rewrite public `main`.

## Verification

Install the [development prerequisites](README.md) and run the gate from the repository root before reporting completion.

```powershell
.\.venv\Scripts\python.exe scripts/verify.py
```

On Linux/macOS, run `.venv/bin/python scripts/verify.py`. The gate sets `NAZPASS_PC_PYTHON` to the active interpreter for Android tests and checks the live round-trip XML.
In GitHub Actions, `.github/workflows/ci.yml` runs parallel Windows desktop and Ubuntu JDK 21 Android checks (including non-skipped `LiveVaultRoundTripTest` XML verification) and uploads downloadable build artifacts on pushes and pull requests.
Report skipped or unavailable checks. Only checks that ran successfully count as passes.
