# NazPass contributor rules

## Project identity

NazPass is an offline-first password manager and deterministic secret generator licensed `GPL-3.0-only`. Desktop (`pc/`) uses Python 3.13 and PyQt6; Android (`android/`) uses Kotlin and Jetpack Compose (`minSdk 26`, `targetSdk 36`). Both clients share one encrypted v4 vault, [spec/vectors.json](spec/vectors.json) and [spec/round_trip.py](spec/round_trip.py).

`app/vault.json` is user data: never modify, move or delete it.

## Non-negotiable invariants

- Keep both clients offline-first with zero telemetry. Never send vault data or usage events to a service.
- Store all vault data, settings, themes and Multi-Key 2 profiles in one encrypted `{salt, iv, data}` vault. Never create an external `settings.json` or secondary vault.
- Local persistence outside the vault is limited to the non-secret `gate_theme` (`carbon` or `clean_light`) preference in desktop Qt `QSettings` or Android `SharedPreferences`; Android additionally permits the SAF recent-document URI pointer and post-lock write notice in `SharedPreferences`, and the transient encrypted write-recovery journal in `noBackupFilesDir`.
- Lock/idle teardown wipes live session secrets immediately (0 ms), without exit animations or delayed disposal. Preserve the documented save coordination and private worker-buffer cleanup in [ARCHITECTURE.md](ARCHITECTURE.md).
- Preserve parity with `spec/vectors.json` on both platforms and the live exchange through `spec/round_trip.py`. A skipped `LiveVaultRoundTripTest` never counts as a pass.

## Mandatory source hygiene

- All project `.py` and `.kt` files, including tests and scripts, must contain zero comments and zero docstrings, verified by `scripts/check_comments.py`. Use descriptive names; put design context in `ARCHITECTURE.md`.
- Use named constants for timeouts, limits and byte sizes, and shared design tokens for UI values. Leave no magic numbers in code.
- Keep modules focused on one responsibility. Separate crypto, schema validation, generation, storage and UI; extract focused modules before screens or services become monoliths.
- Maintain automated tests for security and storage invariants.

## Mandatory Git, versioning and release governance

- Never auto-push, tag or publish a release unless the user explicitly instructs that action in the current turn. Confirm the active feature branch is based on `main`; for explicitly approved work on `main`, confirm the requested base commit.
- Never auto-edit `CHANGELOG.md` during normal work. Update it only for an explicitly requested release, using real `git diff` / `git log` evidence.
- Public `main` accepts shipping app code (`pc/`, `android/`, `spec/`) strictly through one atomic SemVer release: version bump, `CHANGELOG.md`, synchronized docs, full verification, rebuilt binaries, commit, annotated tag, push and GitHub Release with SHA-256-verified assets. Pure repo plumbing/docs (`AGENTS.md`, `ARCHITECTURE.md`, `README.md`, `SECURITY.md`, `scripts/`, `build_apps.py`, `.gitignore`, and focused plumbing tests) may land on `main` only with explicit user approval and no version bump. Approval for plumbing does not authorize shipping app changes or a release.
- Follow Semantic Versioning 2.0.0 with a leading `v`: `vMAJOR.MINOR.PATCH`, with prereleases such as `-alpha.1` or `-beta.2` when appropriate. Never invent a release or tag.
- Update `ARCHITECTURE.md`, `SECURITY.md` and/or `README.md` in the same task whenever contracts, structure, security boundaries or setup change.

## Verification discipline

Install the [development prerequisites](README.md) and run the single-command gate from the repository root before reporting completion:

```powershell
.\.venv\Scripts\python.exe scripts/verify.py
```

On Linux/macOS, run `.venv/bin/python scripts/verify.py`. The gate runs source hygiene, packaging CLI help, PC tests, Android tests with `NAZPASS_PC_PYTHON` set to the resolved active interpreter, a mandatory non-skipped live round-trip XML check, and `git diff --check`, failing fast on errors.

Inspect `git status --short`, `git diff --stat` and `git diff --check`. Keep temporary artifacts out of the working tree. Never claim a check passed unless it actually ran; explicitly report anything unavailable or skipped.
