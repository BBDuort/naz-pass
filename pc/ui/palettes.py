import re

from PyQt6.QtGui import QColor

from . import engine


fields = engine.vault_fields
DEFAULT_THEME = fields.THEME_CARBON
THEME_NAMES = {
    fields.THEME_CARBON: "Carbon",
    fields.THEME_PURE_BLACK: "Pure Black",
    fields.THEME_MIDNIGHT_SLATE: "Midnight Slate",
    fields.THEME_CLEAN_LIGHT: "Clean Light",
    fields.THEME_COOL_SLATE_LIGHT: "Cool Slate Light",
    fields.THEME_WARM_PAPER: "Warm Paper",
}
PRESETS = {
    fields.THEME_CARBON: dict(
        background="#141516", surface="#202123", surface_alt="#303235", border="#505357",
        text="#f1f2f3", text_muted="#bcbfc4", accent="#c4ccd4", accent_text="#181b1e",
        danger="#ffaaa4", success="#99dab7", warning="#f0cd91",
    ),
    fields.THEME_PURE_BLACK: dict(
        background="#09090b", surface="#131417", surface_alt="#1e2025", border="#383b42",
        text="#f4f5f7", text_muted="#a8adb8", accent="#d4dce6", accent_text="#09090b",
        danger="#ff9e99", success="#8de0b5", warning="#f2cc84",
    ),
    fields.THEME_MIDNIGHT_SLATE: dict(
        background="#101822", surface="#1a2634", surface_alt="#243445", border="#42566b",
        text="#e9f0f8", text_muted="#afc0d3", accent="#91b9e3", accent_text="#102031",
        danger="#ffa7a2", success="#8dd9bb", warning="#edc887",
    ),
    fields.THEME_CLEAN_LIGHT: dict(
        background="#eff1f4", surface="#ffffff", surface_alt="#e4e7ec", border="#b8c0cc",
        text="#181b20", text_muted="#525a66", accent="#2c3542", accent_text="#ffffff",
        danger="#b42336", success="#1e6b4b", warning="#8a5a14",
    ),
    fields.THEME_COOL_SLATE_LIGHT: dict(
        background="#c6d1dc", surface="#e5edf2", surface_alt="#d2dfe8", border="#839aac",
        text="#1d303f", text_muted="#43586a", accent="#275879", accent_text="#f7fbff",
        danger="#92314a", success="#28624b", warning="#74511c",
    ),
    fields.THEME_WARM_PAPER: dict(
        background="#eee7d9", surface="#fffaf0", surface_alt="#f3ebdc", border="#b4a68f",
        text="#332e28", text_muted="#655b4e", accent="#795332", accent_text="#fffaf1",
        danger="#963f34", success="#416340", warning="#805515",
    ),
}
COLOR_TOKENS = tuple(PRESETS[DEFAULT_THEME])
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
HOVER_MIX = 0.12
EDGE_MIX = 0.22
DISABLED_MIX = 0.65


def supported_color(token, value):
    return token in COLOR_TOKENS and isinstance(value, str) and HEX_COLOR.fullmatch(value) is not None


def _overlay_colors(target, overrides):
    if isinstance(overrides, dict):
        target.update((key, value) for key, value in overrides.items() if supported_color(key, value))


def resolve_colors(theme=DEFAULT_THEME, custom_colors=None, custom_themes=None):
    if theme in PRESETS:
        colors = PRESETS[theme].copy()
    else:
        colors = PRESETS[DEFAULT_THEME].copy()
        if isinstance(theme, str) and isinstance(custom_themes, (list, tuple)):
            target = theme.lower()
            custom = next(
                (item for item in custom_themes if isinstance(item, dict) and str(item.get("id", "")).lower() == target),
                None,
            )
            if custom is not None:
                _overlay_colors(colors, custom.get("colors"))
    _overlay_colors(colors, custom_colors)
    return colors


def blend(base, tint, amount):
    channels = zip(QColor(base).getRgb(), QColor(tint).getRgb())
    return QColor(*(round(a + (b - a) * amount) for a, b in channels)).name()


def control_colors(colors):
    text, muted = colors["text"], colors["text_muted"]
    accent, ink = colors["accent"], colors["accent_text"]
    alt, border = colors["surface_alt"], colors["border"]
    hover = blend(accent, ink, HOVER_MIX)
    return colors | dict(
        edge=blend(border, text, EDGE_MIX), control_hover=blend(alt, accent, HOVER_MIX),
        accent_hover=hover, badge=blend(alt, accent, EDGE_MIX),
        disabled_text=blend(alt, muted, DISABLED_MIX), disabled_mark=border,
    )
