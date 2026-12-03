# Security policy

## Supported versions

| Version | Security updates |
| --- | --- |
| 3.1.x | Supported |
| Earlier versions | Unsupported |

This policy covers the desktop and Android apps, the shared vault format,
and deterministic generation.

## Threat model

- Authenticated encryption protects vault contents at rest, including when
  someone obtains a copy. An attacker with the file can try to guess Key 1
  offline. Use a strong, unique Key 1 and keep it separate from the vault.
  Losing Key 1 prevents vault recovery.
- Use a separate strong Key 2. Someone who obtains it and knows the recipe
  inputs can reproduce the associated secrets. Saving Key 2 in the vault
  makes it accessible to anyone who can decrypt that vault.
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
- Both apps lock after five minutes of inactivity and attempt to clear
  secrets they copy to the clipboard after 20 seconds. Clipboard managers
  and other apps can retain copies made before expiry.
- Android sets `FLAG_SECURE` for screenshot and screen-recording protection
  and disables app backup. Vault documents saved through a storage provider
  follow that provider's policies.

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
