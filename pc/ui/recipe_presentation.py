from dataclasses import dataclass

from . import engine


STANDARD_PASSWORD_LENGTH = engine.DEFAULTS["password"]["length"]
MAX_ENTROPY_PRESET_LENGTH = 24
DEFAULT_PIN_LENGTH = engine.DEFAULTS["pin"]["length"]
BUILTINS = (
    (f"Standard ({STANDARD_PASSWORD_LENGTH})", "password", {}),
    (f"Max Entropy ({MAX_ENTROPY_PRESET_LENGTH})", "password", {"length": MAX_ENTROPY_PRESET_LENGTH}),
    (f"No Look-Alikes ({STANDARD_PASSWORD_LENGTH})", "password", {"exclude_lookalikes": True}),
    (f"Alphanumeric ({STANDARD_PASSWORD_LENGTH})", "password", {"symbols": False}),
    ("Memorable Passphrase", "passphrase", {}),
    (f"{DEFAULT_PIN_LENGTH}-Digit PIN", "pin", {}),
)
POOL_LABELS = {"upper": "A–Z", "lower": "a–z", "digits": "0–9", "symbols": "#"}
CUSTOM_PRESET_INDEX = 0
MODE_NAMES = {"password": "Password", "pattern": "Pattern", "passphrase": "Passphrase", "pin": "PIN",
              engine.MANUAL: "Manual"}


def known_settings(mode, config):
    return {key: config.get(key, default) for key, default in engine.DEFAULTS.get(mode, {}).items()}


def preset_options(presets):
    entries = [(item["name"], item["mode"], item["config"]) for item in presets]
    return tuple((name, mode, known_settings(mode, config)) for name, mode, config in (*BUILTINS, *entries))


@dataclass(frozen=True)
class RecipePresentation:
    preset_index: int
    preset_name: str
    mode: str
    length: str
    pools: str
    bits: float | None
    summary: str

    @property
    def detail_entropy(self):
        return "Entropy unavailable" if self.bits is None else f"≈ {self.bits:.1f} bits"

    @property
    def editor_entropy(self):
        return f"Entropy: — · {self.summary}" if self.bits is None else f"Entropy: {self.bits:.1f} bits · {self.summary}"


def describe_recipe(mode, config, options, preferred_index=CUSTOM_PRESET_INDEX):
    settings = known_settings(mode, config)
    matches = {index: name for index, (name, preset_mode, preset_config) in enumerate(options, start=1)
               if (preset_mode, preset_config) == (mode, settings)}
    index = preferred_index if preferred_index in matches else next(iter(matches), CUSTOM_PRESET_INDEX)
    preset = matches.get(index, "Custom")
    label = MODE_NAMES[mode]
    try:
        bits, summary = engine.estimate_entropy(mode, settings)
    except engine.VaultError as exc:
        return RecipePresentation(index, preset, label, "—", "—", None, str(exc))

    if mode == engine.MANUAL:
        return RecipePresentation(index, "", label, "", "", None, summary)
    if mode == "pattern":
        pattern = settings["pattern"]
        length = f"{len(pattern)} characters"
        pools = dict.fromkeys(engine.TOKENS[token] for token in pattern if token in engine.TOKENS)
    elif mode == "passphrase":
        length = f"{settings['word_count']} words"
        pools = ("Words", "digits") if settings["append_number"] else ("Words",)
    else:
        length = f"{settings['length']} characters"
        pools = ("digits",) if mode == "pin" else [pool for pool in engine.POOLS if settings[pool]]
    pool_summary = " · ".join(POOL_LABELS.get(pool, pool) for pool in pools)
    return RecipePresentation(index, preset, label, length, pool_summary, bits, summary)
