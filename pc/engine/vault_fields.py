from string import ascii_uppercase, digits
import uuid

from .generator import _integer
from .vault_json import VaultError, _text


ITEM_UUID_VERSION = 4
THEME_CARBON = "carbon"
THEME_PURE_BLACK = "pure_black"
THEME_MIDNIGHT_SLATE = "midnight_slate"
THEME_CLEAN_LIGHT = "clean_light"
THEME_COOL_SLATE_LIGHT = "cool_slate_light"
THEME_WARM_PAPER = "warm_paper"
BUILTIN_THEMES = (
    THEME_CARBON, THEME_PURE_BLACK, THEME_MIDNIGHT_SLATE,
    THEME_CLEAN_LIGHT, THEME_COOL_SLATE_LIGHT, THEME_WARM_PAPER,
)
IDLE_LOCK_MINUTES_RANGE = (1, 60)
CLIPBOARD_CLEAR_SECONDS_RANGE = (5, 300)
DEFAULT_AUTO_SAVE = True
DEFAULT_AUTO_TYPE_HOTKEY = "Ctrl+Alt+A"
HOTKEY_MODIFIERS = ("Ctrl", "Alt", "Shift", "Win")
LAST_FUNCTION_KEY = 24
DEBUGGER_KEY = "F12"
HOTKEY_KEYS = set(ascii_uppercase + digits) | {
    f"F{number}" for number in range(1, LAST_FUNCTION_KEY + 1)
} - {DEBUGGER_KEY}
DEFAULT_IDLE_LOCK_MINUTES = 5
DEFAULT_CLIPBOARD_CLEAR_SECONDS = 20
DEFAULT_PROTECT_SCREENSHOTS = True
DEFAULT_REVEAL_ANIMATION = True
SETTINGS_ORDER = (
    "theme", "custom_colors", "auto_save", "idle_lock_minutes",
    "clipboard_clear_seconds", "protect_screenshots", "custom_themes", "reveal_animation",
)
CUSTOM_THEME_FIELDS = {"id", "name", "colors"}
CUSTOM_THEME_NAME_PREFIX = "Custom "
FIRST_CUSTOM_THEME_INDEX = 1
DEFAULT_KEY2_PROFILE_ID = "00000000-0000-4000-8000-000000000001"
DEFAULT_KEY2_PROFILE_NAME = "Default"


class Settings(dict):
    def __missing__(self, key):
        if key == "auto_type_hotkey":
            return DEFAULT_AUTO_TYPE_HOTKEY
        if key == "reveal_animation":
            return DEFAULT_REVEAL_ANIMATION
        raise KeyError(key)


def normalize_hotkey(value):
    _text(value)
    if not value:
        return ""
    if not value.isascii() or not value.isprintable():
        raise VaultError("Invalid Auto-Type shortcut.")
    *modifiers, key = (part.strip().upper() for part in value.split("+"))
    ordered = [name for name in HOTKEY_MODIFIERS if name.upper() in modifiers]
    if not ordered or len(ordered) != len(modifiers) or key not in HOTKEY_KEYS:
        raise VaultError("Use Ctrl, Alt, Shift or Win with a letter, digit or F1–F24 except F12.")
    return "+".join([*ordered, key])


def default_settings():
    return Settings(
        theme=THEME_CARBON,
        custom_colors={},
        auto_save=DEFAULT_AUTO_SAVE,
        idle_lock_minutes=DEFAULT_IDLE_LOCK_MINUTES,
        clipboard_clear_seconds=DEFAULT_CLIPBOARD_CLEAR_SECONDS,
        protect_screenshots=DEFAULT_PROTECT_SCREENSHOTS,
        custom_themes=[],
    )


def _read_color_map(raw, message):
    if not isinstance(raw, dict):
        raise VaultError(message)
    for token, value in raw.items():
        _text(token)
        _text(value)
    return raw


def _read_custom_themes(raw):
    if not isinstance(raw, list):
        raise VaultError("Invalid custom theme list.")
    seen = set()
    for item in raw:
        if not isinstance(item, dict) or not CUSTOM_THEME_FIELDS <= item.keys():
            raise VaultError("Invalid custom theme.")
        validate_id(item["id"], seen)
        _text(item["name"])
        if not item["name"].strip():
            raise VaultError("Custom theme names must contain text.")
        _read_color_map(item["colors"], "Invalid custom theme colors.")
    return raw


def next_custom_theme_name(custom_themes):
    taken = {item["name"].strip().casefold() for item in custom_themes}
    index = FIRST_CUSTOM_THEME_INDEX
    while f"{CUSTOM_THEME_NAME_PREFIX}{index}".casefold() in taken:
        index += 1
    return f"{CUSTOM_THEME_NAME_PREFIX}{index}"


def read_settings(raw):
    if not isinstance(raw, dict):
        raise VaultError("Invalid vault settings.")
    merged = default_settings()
    merged.update(raw)
    if "auto_type_hotkey" in merged:
        merged["auto_type_hotkey"] = normalize_hotkey(merged["auto_type_hotkey"])
    _text(merged["theme"])
    _read_color_map(merged["custom_colors"], "Invalid custom colors.")
    if not isinstance(merged["auto_save"], bool):
        raise VaultError("Invalid auto-save setting.")
    _integer(merged["idle_lock_minutes"], *IDLE_LOCK_MINUTES_RANGE, "Idle lock minutes")
    _integer(merged["clipboard_clear_seconds"], *CLIPBOARD_CLEAR_SECONDS_RANGE, "Clipboard clear seconds")
    if not isinstance(merged["protect_screenshots"], bool):
        raise VaultError("Invalid screenshot protection setting.")
    _read_custom_themes(merged["custom_themes"])
    if "reveal_animation" in merged and not isinstance(merged["reveal_animation"], bool):
        raise VaultError("Invalid reveal animation setting.")
    settings = Settings((key, merged[key]) for key in SETTINGS_ORDER if key in merged)
    settings.update(merged)
    return settings


def validate_id(value, seen=None):
    _text(value)
    try:
        identifier = uuid.UUID(value)
    except ValueError:
        raise VaultError("Invalid item UUID.") from None
    if identifier.version != ITEM_UUID_VERSION or str(identifier) != value.lower():
        raise VaultError("Invalid item UUID.")
    if seen is not None:
        if identifier in seen:
            raise VaultError("Duplicate item UUID.")
        seen.add(identifier)


def default_profile(key):
    return dict(id=DEFAULT_KEY2_PROFILE_ID, name=DEFAULT_KEY2_PROFILE_NAME, key=key)


def read_profiles(vault):
    legacy = vault.get("saved_key2", "")
    _text(legacy)
    if "key2_profiles" not in vault:
        return [default_profile(legacy)] if legacy else []
    profiles = vault["key2_profiles"]
    if not isinstance(profiles, list):
        raise VaultError("Invalid Key 2 profile list.")
    seen = set()
    for profile in profiles:
        if not isinstance(profile, dict) or not {"id", "name", "key"} <= profile.keys():
            raise VaultError("Invalid Key 2 profile.")
        validate_id(profile["id"], seen)
        _text(profile["name"])
        if not profile["name"].strip():
            raise VaultError("Key 2 profile names must contain text.")
        _text(profile["key"])
    return profiles


def _profile(profiles, profile_id):
    return next((item for item in profiles if item["id"].lower() == profile_id.lower()), None)


def _default_profile(profiles):
    return _profile(profiles, DEFAULT_KEY2_PROFILE_ID) or next(iter(profiles), None)


def saved_key2(vault):
    profile = _default_profile(vault["key2_profiles"])
    return profile["key"] if profile else ""


def set_saved_key2(vault, key):
    _text(key)
    profiles = vault["key2_profiles"]
    profile = _default_profile(profiles)
    if profile:
        profile["key"] = key
    elif key:
        profiles.append(default_profile(key))


def resolve_key2(vault, account, *, use_default=False):
    if account.get("custom_key2"):
        return account["custom_key2"]
    profile = _profile(vault["key2_profiles"], account.get("key2_profile_id", ""))
    if profile:
        return profile["key"]
    return saved_key2(vault) if use_default else ""


def delete_key2_profile(vault, profile_id):
    validate_id(profile_id)
    profiles = vault["key2_profiles"]
    profile = _profile(profiles, profile_id)
    if profile is None:
        return
    profiles.remove(profile)
    pending = [vault["accounts"]]
    while pending:
        node = pending.pop()
        if node["type"] == "folder":
            pending.extend(node["children"])
        elif node.get("key2_profile_id", "").lower() == profile_id.lower():
            del node["key2_profile_id"]
