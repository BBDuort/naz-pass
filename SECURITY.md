# Security policy

## Supported versions

| Version | Security updates |
| --- | --- |
| 4.2.x | Supported |
| Earlier versions | Unsupported |

This policy covers the desktop and Android apps, the shared vault format,
and deterministic generation.

## Threat model

- Authenticated encryption protects vault contents at rest, including when
  someone obtains a copy. An attacker with the file can try to guess Key 1
  offline. Use a strong, unique Key 1 and keep it separate from the vault.
  NazPass has no Key 1 recovery service.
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
  while unavailable background access preserves retry state. Clipboard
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
- Outside the vault, Qt `QSettings` on desktop and `SharedPreferences` on Android
  store the non-secret Gate theme (`gate_theme`, either `carbon` or `clean_light`).
  Android preferences also hold the Storage Access Framework (SAF) recent
  document pointer and post-lock write notice. Android keeps the transient
  encrypted recovery journal and any opt-in Quick-Unlock record in
  `noBackupFilesDir`. Android disables app backup (`allowBackup="false"`,
  `fullBackupContent="false"`, and `data_extraction_rules.xml`). Vault
  documents saved through a storage provider follow that provider's policies.

## Windows Global Auto-Type

Desktop unlock still requires the Key 1 password. While unlocked, Windows
registers the encrypted vault's `auto_type_hotkey` (default `Ctrl+Alt+A`,
empty to disable). On lock, NazPass always resets the active Windows hotkey
listener to `Ctrl+Alt+A` in RAM only (zero new `QSettings` keys) and retains
the last vault path in RAM on the Gate until close so locked quick-unlock
goes straight to Key 1. A locked hotkey press checks for modal dialogs or
active workers, captures the foreground target, and wakes the window for
ephemeral quick-unlock. After unlocking, NazPass opens the picker and re-locks
immediately with 0 ms teardown once Auto-Type finishes/cancels, the picker
closes, or Copy Password completes. If Copy Password succeeded during ephemeral
locked mode, the copied password stays on the clipboard only for the vault's
`clipboard_clear_seconds` auto-clear countdown and clears immediately on app
close. The picker follows `protect_screenshots` and shows the captured title
and executable. It never lists passwords. Verify the site, application,
focused field and Tab order before choosing Auto-Type. Titles and executable
names can be spoofed. Matching only ranks suggestions.

NazPass rejects its own process and checks the idle deadline before opening
the picker. Elevated targets, including those subject to Windows UIPI, and
targets whose elevation cannot be checked allow only explicit managed copy.
The picker closes before focus restoration. Typing waits for both sides of
Ctrl, Alt, Shift and Win to be released. Each step checks the unlocked session,
idle deadline, foreground `HWND` and process ID. Timeouts, detected focus
loss, new modifiers or incomplete input stop the sequence without retry or
automatic copy. Lock, idle expiry and close cancel immediately. Cancellation
clears pending input and wipes mutable buffers with 0 ms added delay.

Windows can change focus between a check and delivery. The same window can
also change tabs, fields or content. Already delivered input cannot be
recalled, and a target or keyboard monitor can retain it.

## Android Quick-Unlock

Quick-Unlock is off by default. Enabling it lets anyone with a strong
biometric already enrolled on this device open the selected vault. Use it
only on a trusted device. Keep Key 1 separately for password entry, device
loss and transfer. Windows PC remains strictly Key 1 password-only.

Android requires persistent SAF access and a hardware-backed Android Keystore
AES-256-GCM key with hardware-enforced authentication. Each wrap and unwrap
requires a fresh `BIOMETRIC_STRONG` prompt with the operation's `CryptoObject`.
There is no device PIN, pattern, device password or timed authorization.
Changing biometric enrollment invalidates the key. Cancellation, lockout or
unavailable hardware leaves Key 1 entry usable.

The app-private, non-backed-up record contains only the visible document URI,
GCM IV and authenticated ciphertext of Key 1. The URI also authenticates the
binding as associated data. Copying the file alone does not transfer the
Keystore key. Key 1 becomes available in app memory during unlock, so a
compromised device or process remains a risk.

NazPass deletes the record and Keystore alias on disable, clearing the recent
document, switching vaults, or a committed Key 1 change, including completion
after lock. It also clears them on detected invalidation, missing enrollment,
corrupt or mismatched records, or failed unwrap. A stale Key 1 rejected after
an external rotation requires password entry and fresh opt-in.

## Android Autofill

Android binds the service with `BIND_AUTOFILL_SERVICE`. NazPass ignores its
own package. For filling it reads only form metadata before unlock and offers
one **Unlock NazPass** entry. No vault lookup, account name, identifier,
password or match count goes into the dropdown, keyboard chip or launch
intent. Android adds the form to an explicit mutable authentication intent.

To guard against AutoFail-style origin confusion, only the exact browser
packages in [FillForm.kt](android/app/src/main/java/com/nazpass/autofill/FillForm.kt)
can supply web origins. All other apps, including embedded WebViews, match
only their case-sensitive `androidapp://` package. This trusts Android's
package attribution and the listed browser's metadata. NazPass performs
no online ownership or signing-certificate checks.

Browser fields can inherit an origin from an ancestor. Missing, malformed
or conflicting origins disable suggestions and trigger a warning. Manual
selection then fills only the focused field or a sole credential field.
On API 28+, HTTP matches only explicit HTTP entries. API 26–27 omit
`webScheme`, so NazPass assumes HTTPS and cannot detect cleartext pages.
Check the destination and requested fields before selecting an account.
Manual search can release an unrelated account to the requesting app or site.

The private picker always uses `FLAG_SECURE` and requires a fresh Key 1
or Quick-Unlock operation. Unlocked vault theme colors are loaded into
`EphemeralUnlock.settings` strictly after unlock and cleared on close, keeping
the locked Gate on `gate_theme` with zero pre-unlock theme leak even when
`protect_screenshots` is off. Manual Force Autofill (`FLAG_MANUAL_REQUEST`)
preserves all *AutoFail* defenses (own-package rejection, trusted-browser
`webDomain` allowlist, missing/conflicting origin clearing, cleartext `http://`
no-match, and visibility/enabled/assist-blocked checks) and never attaches
`SaveInfo` on manual fallback or without a verified password field. Empty
single-value `FillMode` picks are rejected before closing the session. It
clears mutable key buffers after reading, disables Compose state saving and
drops decrypted account references and settings on selection, cancellation,
idle expiry, backgrounding the unlocked picker or destruction. A cancelled
worker clears its private buffer as it exits. Android receives only the
selected field values. The memory limits above also apply to the picker,
framework copies and the receiving app.

Saving requires an unambiguous password form with a verified destination.
`onSaveRequest` rejects unlisted apps claiming web origins, mixed packages
or origins, and missing or empty final passwords. A login may come from
an earlier step at the same origin. The private save activity receives
only a random single-use token. The in-process slot clears its buffers on
claim, replacement, discard or one-minute expiry. Process death loses the
submission. The system document picker runs before claim if needed.

Save review requires fresh authentication and always uses `FLAG_SECURE`.
URI edits must preserve the origin. A Generated (Key 2) match defaults to
a separate Manual entry in `Auto-Saved`. Conversion requires explicit
confirmation. Save immediately uses the revision-checked, journaled
`VaultDocuments` writer under `vaultIo`, regardless of Auto-Save settings.
Success, cancellation, stop, idle expiry and destruction clear mutable
review buffers and release vault references. A worker clears its private
key on exit. The same limits on immutable and system copies apply.

## Build and signing boundaries

The launcher artwork is bundled locally. Neither client fetches icons for
account URIs. The Android app requests no network permission.

Use [the packaging script](README.md#package-local-builds) for signed APKs.
It checks the signing environment before building and excludes those four
variables from PyInstaller and debug Gradle processes. Only run release
builds with trusted tools and plugins, which can read the signing environment.
Direct Gradle builds without a signing configuration can produce an unsigned
APK. The wrapper never copies that file. Debug and release builds share an
output name, so check the signing certificate before distribution.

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
