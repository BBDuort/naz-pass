# Security policy

## Supported versions

| Version | Security updates |
| --- | --- |
| 3.1.x | Supported |
| Earlier releases | Unsupported |

## Vault and keys

NazPass uses a zero-knowledge local model. The encrypted `vault.json` stays
in storage you choose. NazPass has no cloud service that receives your keys,
decrypted data, or telemetry. Keep a backup of the encrypted vault and keep
Key 1 somewhere safe. Losing Key 1 prevents vault recovery.

PBKDF2-HMAC-SHA256 derives a 256-bit vault key from Key 1 and a random salt
using 600,000 iterations. AES-256-GCM encrypts and authenticates the payload
with a random nonce. The deterministic generator uses a separate Key 2 and
PBKDF2-HMAC-SHA256 with 100,000 iterations in all four modes. If you choose
to save Key 2, it is stored inside the encrypted vault.

The apps zero mutable key buffers when they are discarded. Android also
zeroes temporary derived-key and plaintext byte arrays. Memory zeroing
covers buffers the app controls. Immutable strings, UI copies, and runtime
or operating-system copies may persist. The apps lock after inactivity and
attempt to clear copied secrets after 20 seconds.
Clipboard managers and other apps can retain copies made before expiry.

## Report a vulnerability

Send a [private vulnerability report on GitHub](https://github.com/BBDuort/naz-pass/security/advisories/new).
If private reporting is unavailable, open a GitHub issue requesting a private
contact method and omit the vulnerability details. In the private report,
include the NazPass version and platform, the impact, and enough information
to reproduce the issue with a synthetic vault. Keep real vaults, credentials,
keys, and personal data out of the report. Please allow the maintainers time
to investigate and coordinate disclosure.
