"""Deterministic secret generation and recipe validation."""

import hashlib
import math

if __package__:
    from .vault_crypto import VaultError
    from .wordlist import WORDS
else:
    from vault_crypto import VaultError
    from wordlist import WORDS


LIMITS = {
    "password_length": (4, 64), "min_pool": (0, 64), "pattern_length": (1, 64),
    "word_count": (3, 12), "pin_length": (4, 12), "version": (1, 999),
}
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
SYMBOLS = "!@#$%^&*_-+=?"
POOLS = {"upper": UPPER, "lower": LOWER, "digits": DIGITS, "symbols": SYMBOLS}


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise VaultError(f"{label} must be an integer from {minimum} to {maximum}.")


def _version(value):
    # Existing vault recipes can exceed the editable version range.
    if type(value) is not int or value < LIMITS["version"][0]:
        raise VaultError("Version must be a positive integer.")


DEFAULTS = {
    "password": {
        "length": 16, **dict.fromkeys(POOLS, True), "custom_symbols": SYMBOLS,
        "exclude_chars": "", "exclude_lookalikes": False, "start_with_letter": False,
        **{f"min_{name}": 1 for name in POOLS},
    },
    "pattern": {"pattern": "Ulll-dddd-Slll", "custom_symbols": SYMBOLS,
                "exclude_chars": "", "exclude_lookalikes": False},
    "passphrase": {"word_count": 4, "separator": "-", "capitalize": True, "append_number": True},
    "pin": {"length": 6, "no_repeats": False},
}
TOKENS = {"U": "upper", "l": "lower", "d": "digits", "S": "symbols"}


def _settings(mode, config):
    if not isinstance(mode, str) or mode not in DEFAULTS:
        raise VaultError("Unknown generator mode.")
    defaults = DEFAULTS[mode]
    if not isinstance(config, dict) or config.keys() - defaults.keys():
        raise VaultError("Invalid generator settings.")
    settings = defaults | config
    for name, value in settings.items():
        if type(value) is not type(defaults[name]):
            raise VaultError(f"Invalid setting for {name}.")
        if isinstance(value, str):
            _text(value)
    if mode == "pin":
        _integer(settings["length"], *LIMITS["pin_length"], "PIN length")
    if mode == "passphrase":
        _integer(settings["word_count"], *LIMITS["word_count"], "Word count")
    return settings


def _filtered_pools(config, active):
    excluded = set(config["exclude_chars"])
    if config["exclude_lookalikes"]:
        excluded.update("0O1lI|")
    pools = {}
    for name in active:
        source = config["custom_symbols"] if name == "symbols" else POOLS[name]
        pool = "".join(c for c in dict.fromkeys(source) if c not in excluded)
        if not pool:
            raise VaultError(f"The {name} pool is empty after exclusions.")
        pools[name] = pool
    return pools


def _password_pools(c):
    _integer(c["length"], *LIMITS["password_length"], "Password length")
    pools = _filtered_pools(c, [name for name in POOLS if c[name]])
    if not pools:
        raise VaultError("Enable at least one character pool.")
    for name in POOLS:
        _integer(c[f"min_{name}"], *LIMITS["min_pool"], f"Minimum {name}")
    reserved = sum(c[f"min_{name}"] for name in pools)
    if reserved > c["length"]:
        raise VaultError("The active minimum counts exceed the password length.")
    if c["start_with_letter"]:
        if not ({"upper", "lower"} & pools.keys()):
            raise VaultError("Enable a letter pool to start with a letter.")
        if reserved == c["length"] and not any(
            c[f"min_{name}"] and any(ch in UPPER + LOWER for ch in pool)
            for name, pool in pools.items()
        ):
            raise VaultError("Leave room in the minimum counts for a starting letter.")
    return pools


def _pattern_pools(c):
    pattern = c["pattern"]
    active = dict.fromkeys(TOKENS[ch] for ch in pattern if ch in TOKENS)
    _integer(len(pattern), *LIMITS["pattern_length"], "Pattern length")
    if not active:
        raise VaultError("Use at least one generator token in the pattern.")
    pools = _filtered_pools(c, active)
    return {ch: pools[name] for ch, name in TOKENS.items() if name in pools}


def _alphabet(pools):
    return "".join(dict.fromkeys("".join(pools.values())))


def estimate_entropy(mode: str, config: dict) -> tuple[float, str]:
    """Ideal pool-size estimate. Password minima and byte-mapping bias are not modeled."""
    c = _settings(mode, config)
    if mode == "password":
        size = len(_alphabet(_password_pools(c)))
        return c["length"] * math.log2(size), f"{size} characters in pool"
    if mode == "pattern":
        pools = _pattern_pools(c)
        bits = [math.log2(len(pools[ch])) for ch in c["pattern"] if ch in pools]
        return sum(bits), f"{len(bits)} generated positions"
    if mode == "passphrase":
        extra = math.log2(100) if c["append_number"] else 0
        return c["word_count"] * 8.0 + extra, "256 words" + (" + 2 digits" if extra else "")
    following = 9 if c["no_repeats"] else 10
    return math.log2(10) + (c["length"] - 1) * math.log2(following), (
        "10 digits, no adjacent repeats" if c["no_repeats"] else "10 digits"
    )


def _width(size):
    return max(1, ((size - 1).bit_length() + 7) // 8)


def _draw(pool, stream):
    # Original single-byte mapping for ordinary pools. Wider alphabets need more bytes.
    index = int.from_bytes(bytes(next(stream) for _ in range(_width(len(pool)))), "big")
    return pool[index % len(pool)]


def _password(c, pools, alphabet, stream):
    # Default minima preserve the original pool order, fill order and Fisher-Yates bytes.
    slots = [pool for name, pool in pools.items() for _ in range(c[f"min_{name}"])]
    slots.extend([alphabet] * (c["length"] - len(slots)))
    chars = [_draw(pool, stream) for pool in slots]
    letters = UPPER + LOWER
    if c["start_with_letter"] and not any(ch in letters for ch in chars):
        # Replace only a slot whose original pool permits the replacement.
        pos = next(i for i, pool in enumerate(slots) if any(ch in letters for ch in pool))
        chars[pos] = _draw("".join(ch for ch in slots[pos] if ch in letters), stream)
    for i in range(len(chars) - 1, 0, -1):
        j = next(stream) % (i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    if c["start_with_letter"] and chars[0] not in letters:
        pos = next(i for i, ch in enumerate(chars) if ch in letters)
        chars[0], chars[pos] = chars[pos], chars[0]
    return "".join(chars)


def fingerprint(key2):
    return hashlib.sha256(key2.encode("utf-8")).hexdigest()[:4] if key2 else "----"


def generate_secret(key2, label, identifier, version, mode, config):
    if not isinstance(key2, str) or not key2:
        raise VaultError("Enter Key 2 to generate a password.")
    _text(label)
    _text(identifier)
    _version(version)
    c = _settings(mode, config)
    if mode == "password":
        pools = _password_pools(c)
        alphabet = _alphabet(pools)
        required = c["length"] * _width(len(alphabet)) + c["length"] - 1
        if c["start_with_letter"]:
            required += 1  # at most 52 possible ASCII letters
    elif mode == "pattern":
        tokens = _pattern_pools(c)
        required = sum(_width(len(tokens[ch])) for ch in c["pattern"] if ch in tokens)
    elif mode == "passphrase":
        required = c["word_count"] + int(c["append_number"])
    else:
        required = c["length"]
    dklen = max(128, 32 * ((required + 31) // 32))
    salt = f"{label}|{identifier}|v{version}".encode("utf-8")
    stream = iter(hashlib.pbkdf2_hmac("sha256", key2.encode("utf-8"), salt, 100_000, dklen))
    if mode == "password":
        return _password(c, pools, alphabet, stream)
    if mode == "pattern":
        return "".join(_draw(tokens[ch], stream) if ch in tokens else ch for ch in c["pattern"])
    if mode == "passphrase":
        words = [WORDS[next(stream)] for _ in range(c["word_count"])]
        if c["capitalize"]:
            words = [word.title() for word in words]
        phrase = c["separator"].join(words)
        return phrase + (f"{next(stream) % 100:02d}" if c["append_number"] else "")
    digits = []
    for _ in range(c["length"]):
        pool = DIGITS.replace(digits[-1], "") if digits and c["no_repeats"] else DIGITS
        digits.append(_draw(pool, stream))
    return "".join(digits)


def generate_password(key2: str, label: str, email: str, version: int,
                      length: int, rules: dict) -> str:
    """Original public API for standard passwords."""
    if not isinstance(rules, dict) or rules.keys() != POOLS.keys():
        raise VaultError("Supply all four character rules.")
    return generate_secret(key2, label, email, version, "password", {"length": length, **rules})


def _text(value):
    if not isinstance(value, str):
        raise VaultError("Invalid text field in vault.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise VaultError("Invalid UTF-8 text in vault.") from None
