# Security policy

## Supported versions

| Version | Security updates |
| --- | --- |
| 4.1.x | Supported |
| Earlier versions | Unsupported |

This policy covers the desktop and Android apps, the shared vault format,
and deterministic generation.

## Threat model

- Authenticated encryption protects vault contents at rest, including when
  someone obtains a copy. An attacker with the file can try to guess Key 1
  offline. Use a strong, unique Key 1 and keep it separate from the vault.
  Losing Key 1 prevents vault recovery.
- Use separate strong Key 2 values. Someone who obtains a Key 2 and knows the
  recipe inputs can reproduce the associated generated secrets. Saving Key 2
  profiles, per-account custom Key 2 overrides, or manually entered passwords
  inside the vault makes them accessible to anyone who can decrypt that vault
  with Key 1.
- The apps rely on a trusted device and operating system during use.
  Malware, keyloggers, someone with access to an unlocked session, and a
  compromised OS can capture keys or decrypted data.
- NazPass has no backend, telemetry, or built-in sync. Storage and document
  providers you choose can retain copies of the encrypted file. A valid
  older copy can still be opened with its original Key 1. Keep a trusted
  encrypted backup to recover from damage or loss.

## Cryptography and memory hygiene

- Key 1 derives a 256-bit encryption key through PBKDF2-HMAC-SHA256 with
  600,000 iterations and a random 16-byte salt. AES-256-GCM authenticates
  the ciphertext with a 16-byte tag and a fresh random 12-byte nonce per
  write. See the [vault and derivation specification](README.md#vault-format-and-deterministic-derivation).
- Both apps overwrite mutable session key buffers they control when those
  buffers are discarded. Android also clears temporary derived-key and
  plaintext byte arrays. Immutable strings, UI copies, crypto provider
  internals, and operating-system copies may remain in memory.
- Both apps default to locking after 5 minutes of inactivity and clearing
  secrets copied to the clipboard after 20 seconds. Both intervals are
  configurable per vault (`1–60` minutes for idle auto-lock and `5–300` seconds
  for clipboard auto-clear) and stored inside the encrypted vault. Desktop
  checks a monotonic idle deadline on activation and before accepting input,
  preventing sleep/wake or queued input from renewing an expired session.
  Shortening the idle interval accounts for inactivity already elapsed.
- Windows clipboard writes request monitor exclusion and opt out of history
  and cloud upload through `CanIncludeInClipboardHistory` and
  `CanUploadClipboardDataToCloud`. Clearing retains the copy operation's
  owner `HWND` across window ID changes and checks the clipboard sequence.
  Android checks its ownership token and content digest before clearing;
  an empty foreground clipboard releases the token and wipes the digest,
  while unavailable background access preserves retry state. Persistent
  `Copy`/`Copied` ownership indicators clear on expiry, lock, external clipboard
  overwrite, or edited values. Account password copies prompt `"Copy password?"`
  by default (controlled by in-vault `confirm_password_copy`). Clipboard
  managers and other apps can retain copies made before expiry.
- Pending valid Theme Studio JSON edits are flushed before desktop manual
  lock, idle lock and close, and before Android Key 1 rotation, manual lock
  and idle lock. They follow the vault's normal save policy.
- Both apps request OS screenshot and screen-recording protection whenever the
  Gate is shown. While a vault is unlocked, protection follows the in-vault
  `protect_screenshots` setting (default `true`) and is immediately restored on
  manual lock or idle timeout. Android toggles `FLAG_SECURE` on the activity
  window and applies matching Compose `SecureFlagPolicy` settings to dialogs.
  Windows requests `SetWindowDisplayAffinity` (`WDA_EXCLUDEFROMCAPTURE` with a
  `WDA_MONITOR` fallback, and `WDA_NONE` when disabled) on the main window and
  dialogs on a best-effort basis depending on OS support. Linux and macOS do not
  provide equivalent Qt-level capture blocking.
- Local persistence outside the encrypted vault is strictly limited to
  non-secret operational state: on desktop Qt `QSettings`, `gate_theme`
  (`carbon` or `clean_light`) and `recent_vault_path`; on Android
  `SharedPreferences`, `gate_theme`, the Storage Access Framework (SAF)
  recent-document URI pointer, and post-lock write status notice; and in
  Android `noBackupFilesDir`, the transient encrypted write-recovery journal
  and the optional hardware-backed biometric Quick-Unlock wrapped-key record
  (`noBackupFilesDir/quick-unlock`). Android disables app backup
  (`allowBackup="false"`, `fullBackupContent="false"`, and
  `data_extraction_rules.xml`). Vault documents saved through a storage
  provider follow that provider's policies.
- Android biometric Quick-Unlock is opt-in per persistent SAF vault and uses
  strictly `BIOMETRIC_STRONG` with a per-use hardware-backed Android Keystore
  AES-256-GCM `CryptoObject` (TEE or StrongBox verified via `KeyInfo`,
  invalidated on biometric enrollment change, with zero PIN, pattern, or
  `DEVICE_CREDENTIAL` fallback). The wrapped Key 1 record is bound to the
  document URI via AES-256-GCM AAD and written atomically in
  `noBackupFilesDir/quick-unlock`, excluded from backup. Transient master-key
  byte and character buffers are wiped in `finally`, and enrollment is
  automatically cancelled or deleted on disable, Key 1 rotation, vault switch
  or creation, clearing the recent vault, enrollment invalidation, or a
  rejected unlock (`INCORRECT_VAULT_KEY`). While Quick-Unlock is enabled,
  anyone with a strong biometric enrolled on the device can open that vault;
  keep Key 1 for recovery.

## Reporting a vulnerability

Use the [private vulnerability report form on GitHub](https://github.com/BBDuort/naz-pass/security/advisories/new).
If private reporting is unavailable, open a [GitHub issue](https://github.com/BBDuort/naz-pass/issues/new)
asking for a private contact method. Keep vulnerability details out of the
public issue.

In the private report, include the NazPass version, platform and OS version,
the affected feature, the impact, and steps to reproduce with a synthetic
vault. Remove credentials, keys, personal data, and real vault contents
from all attachments and logs. Give the maintainer time to investigate and
coordinate disclosure.
