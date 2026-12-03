"""Color palette randomization for the launcher and clients (Launcher Settings > Color palette).

* off: the normal Slotlock colors.
* normal: a new color scheme on every start that stays readable: a dark background (so nobody gets blinded playing in
  the dark), text colors that all contrast with it without glowing, every text color clearly different from the
  others, and red/green kept for "not found"/"found" so hints still read at a glance.
* cursed: anything goes.
* custom: the player's own colors, picked in Launcher Settings (colors they didn't pick stay the normal ones).
"""
from __future__ import annotations

import colorsys
import dataclasses
import random
import re
import typing

import Utils

MODES = ("off", "normal", "cursed", "custom")
MODE_LABELS = {"off": "Off", "normal": "Normal", "cursed": "Cursed", "custom": "Custom"}
STORAGE_CATEGORY = "launcher"
STORAGE_KEY = "palette"
CUSTOM_STORAGE_KEY = "custom_palette"

DEFAULT_BACKGROUND = "071B2B"  # Slotlock navy
DEFAULT_ACCENT = "167D8D"  # Slotlock teal


@dataclasses.dataclass(frozen=True)
class CustomField:
    key: str
    label: str
    default: str  # "rrggbb", the normal color
    names: tuple[str, ...] = ()  # text color names it sets


# What a custom palette can change, in the order Launcher Settings shows it.
CUSTOM_FIELDS: tuple[CustomField, ...] = (
    CustomField("background", "Background", DEFAULT_BACKGROUND),
    CustomField("accent", "Accent (buttons, titles, highlights)", DEFAULT_ACCENT),
    CustomField("text", "Normal text", "FFFFFF", ("white", "default")),
    CustomField("own_slot", "Your slot name", "EE00EE", ("magenta",)),
    CustomField("other_players", "Other players", "FAFAD2", ("yellow",)),
    CustomField("progression", "Progression items", "FFC500", ("wothcolor", "gold", "plum")),
    CustomField("useful", "Useful items", "6D8BE8", ("slateblue", "usefulcolor", "limegreen")),
    CustomField("normal_item", "Normal items", "00EEEE", ("cyan",)),
    CustomField("trap", "Trap items", "FA8072", ("salmon", "trapcolor")),
    CustomField("location", "Locations", "00FF7F", ("green",)),
    CustomField("entrance", "Entrances and extra info", "6495ED", ("blue", "entrancecolor")),
    CustomField("found", "Found hints", "00C51B", ("foundcolor",)),
    CustomField("not_found", "Not found hints and errors", "EE0000", ("notfoundcolor", "red")),
    CustomField("junk", "Junk and filler", "B2B2B2", ("junkcolor", "lightgray", "lightgrey")),
    CustomField("command", "Commands you sent", "FF7700", ("orange", "bcastcolor")),
)
_HEX_COLOR = re.compile(r"^#?([0-9A-Fa-f]{6})$")


def normalize_hex(value: object) -> str | None:
    """'#a1b2c3' or 'A1B2C3' -> 'A1B2C3'; None if it isn't a color."""
    match = _HEX_COLOR.match(str(value).strip()) if value is not None else None
    return match.group(1).upper() if match else None


def get_custom_colors() -> dict[str, str]:
    """The colors the player picked for their custom palette, by CustomField key."""
    stored = Utils.persistent_load().get(STORAGE_CATEGORY, {}).get(CUSTOM_STORAGE_KEY, {})
    keys = {field.key for field in CUSTOM_FIELDS}
    colors = {}
    if isinstance(stored, dict):
        for key, value in stored.items():
            color = normalize_hex(value)
            if key in keys and color:
                colors[key] = color
    return colors


def set_custom_colors(colors: dict[str, str]) -> None:
    keys = {field.key for field in CUSTOM_FIELDS}
    cleaned = {key: normalize_hex(value) for key, value in colors.items() if key in keys and normalize_hex(value)}
    Utils.persistent_store(STORAGE_CATEGORY, CUSTOM_STORAGE_KEY, cleaned)

# Material color schemes KivyMD builds the widget colors from. All of them keep text readable on their surfaces.
SCHEMES = ("TONAL_SPOT", "VIBRANT", "EXPRESSIVE", "FIDELITY", "CONTENT", "RAINBOW", "FRUIT_SALAD")

# Text color names (data/client.kv TextColors and NetUtils' color codes), grouped by meaning. Names in one group share
# a color, like they do in the default palette.
SOFT_WHITE = ("white", "default")
GRAYS = ("junkcolor", "lightgray", "lightgrey")
NOT_FOUND = ("notfoundcolor", "red")
FOUND = ("foundcolor",)
FREE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("friendcolor", "lightblue"),
    ("entrancecolor", "blue"),
    ("playercolor",),
    ("usefulcolor", "limegreen"),
    ("wothcolor", "gold", "plum"),
    ("trapcolor",),
    ("bcastcolor", "orange"),
    ("green",),
    ("yellow",),
    ("magenta",),
    ("cyan",),
    ("slateblue",),
    ("salmon",),
)
TEXT_COLOR_NAMES: tuple[str, ...] = (SOFT_WHITE + GRAYS + NOT_FOUND + FOUND +
                                     tuple(name for group in FREE_GROUPS for name in group))

# Limits for "normal": the background stays dark and text stays readable on it without being glaring.
MIN_TEXT_CONTRAST = 4.5  # WCAG AA for normal text
MAX_TEXT_LUMINANCE = 0.62  # pure white is 1.0
MAX_BACKGROUND_LIGHTNESS = 0.12

RGB = tuple[float, float, float]


@dataclasses.dataclass
class Palette:
    mode: str
    theme_style: str
    primary_palette: str  # "#rrggbb"
    dynamic_scheme_name: str
    dynamic_scheme_contrast: float
    background: list[float]  # rgba
    kivycolors: dict[str, list[float]]  # see kvui.kivycolors
    text_colors: dict[str, str]  # name -> "rrggbb"


def get_mode() -> str:
    mode = Utils.persistent_load().get(STORAGE_CATEGORY, {}).get(STORAGE_KEY, "off")
    return mode if mode in MODES else "off"


def set_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError(f"Unknown color palette mode {mode!r}")
    Utils.persistent_store(STORAGE_CATEGORY, STORAGE_KEY, mode)


def relative_luminance(rgb: RGB) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(value) for value in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(first: RGB, second: RGB) -> float:
    lighter, darker = sorted((relative_luminance(first), relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def to_hex(rgb: RGB) -> str:
    return "".join(f"{round(max(0.0, min(1.0, value)) * 255):02X}" for value in rgb)


def from_hls(hue: float, lightness: float, saturation: float) -> RGB:
    return colorsys.hls_to_rgb(hue % 1.0, lightness, saturation)


def readable_text_color(hue: float, saturation: float, lightness: float, background: RGB) -> RGB:
    """The color closest to the requested lightness that is readable on the background but not glaring."""
    candidates = [lightness + step * 0.01 * direction for step in range(0, 60) for direction in (1, -1)]
    for candidate in candidates:
        if not 0.0 <= candidate <= 1.0:
            continue
        rgb = tuple(round(value * 255) / 255 for value in from_hls(hue, candidate, saturation))  # as written in hex
        if contrast_ratio(rgb, background) >= MIN_TEXT_CONTRAST and relative_luminance(rgb) <= MAX_TEXT_LUMINANCE:
            return rgb
    return from_hls(hue, 0.75, min(saturation, 0.3))  # unreachable for a dark background, kept as a safe fallback


def _assign(text_colors: dict[str, str], names: typing.Iterable[str], rgb: RGB) -> None:
    for name in names:
        text_colors[name] = to_hex(rgb)


RESERVED_HUES = ((-0.06, 0.06), (0.27, 0.43))  # around red (not found) and green (found)
FREE_HUE_SEGMENTS = ((0.06, 0.27), (0.43, 0.94))


def free_hue(position: float) -> float:
    """Map a position on [0, 1) onto the hues left after RESERVED_HUES, keeping even spacing."""
    total = sum(end - start for start, end in FREE_HUE_SEGMENTS)
    distance = position * total
    for start, end in FREE_HUE_SEGMENTS:
        if distance < end - start:
            return start + distance
        distance -= end - start
    return FREE_HUE_SEGMENTS[-1][1]


def generate_normal(rng: random.Random) -> Palette:
    hue = rng.random()
    background = from_hls(hue, rng.uniform(0.06, MAX_BACKGROUND_LIGHTNESS - 0.02), rng.uniform(0.3, 0.6))
    secondary = from_hls(hue, colorsys.rgb_to_hls(*background)[1] + 0.06, rng.uniform(0.3, 0.55))
    button = from_hls(hue + rng.uniform(-0.05, 0.05), rng.uniform(0.32, 0.4), rng.uniform(0.45, 0.65))
    accent = from_hls(hue + rng.uniform(-0.08, 0.08), rng.uniform(0.75, 0.82), rng.uniform(0.35, 0.55))
    primary = from_hls(hue, rng.uniform(0.45, 0.55), rng.uniform(0.55, 0.75))

    text_colors: dict[str, str] = {}
    _assign(text_colors, SOFT_WHITE, readable_text_color(hue, 0.12, 0.86, background))
    _assign(text_colors, GRAYS, readable_text_color(hue, 0.08, 0.66, background))
    # Red and green keep meaning "not found" and "found", only their shade changes.
    _assign(text_colors, NOT_FOUND,
            readable_text_color(rng.uniform(-0.03, 0.02), rng.uniform(0.7, 0.9), 0.6, background))
    _assign(text_colors, FOUND,
            readable_text_color(rng.uniform(0.3, 0.4), rng.uniform(0.6, 0.85), 0.55, background))
    # The other groups get hues spread evenly around the color wheel, so no two of them look alike, leaving out the
    # reds and greens of "not found" and "found".
    offset = rng.random()
    hues = [free_hue((offset + index / len(FREE_GROUPS)) % 1.0) for index in range(len(FREE_GROUPS))]
    rng.shuffle(hues)
    for group, group_hue in zip(FREE_GROUPS, hues):
        _assign(text_colors, group,
                readable_text_color(group_hue, rng.uniform(0.55, 0.85), rng.uniform(0.6, 0.72), background))

    return Palette(
        mode="normal",
        theme_style="Dark",
        primary_palette="#" + to_hex(primary),
        dynamic_scheme_name=rng.choice(SCHEMES),
        dynamic_scheme_contrast=0.0,
        background=[*background, 1.0],
        kivycolors={"basecolor": [*background, 1.0], "secondarycolor": [*secondary, 1.0],
                    "buttoncolor": [*button, 1.0], "accentcolor": [*accent, 1.0]},
        text_colors=text_colors,
    )


def generate_cursed(rng: random.Random) -> Palette:
    def anything() -> RGB:
        return rng.random(), rng.random(), rng.random()

    background = anything()
    return Palette(
        mode="cursed",
        theme_style=rng.choice(("Dark", "Light")),
        primary_palette="#" + to_hex(anything()),
        dynamic_scheme_name=rng.choice(SCHEMES + ("MONOCHROME", "NEUTRAL")),
        dynamic_scheme_contrast=rng.uniform(-1.0, 1.0),
        background=[*background, 1.0],
        kivycolors={name: [*anything(), 1.0] for name in ("basecolor", "secondarycolor", "buttoncolor",
                                                          "accentcolor")},
        text_colors={name: to_hex(anything()) for name in TEXT_COLOR_NAMES},
    )


def hex_to_rgb(code: str) -> RGB:
    return int(code[0:2], 16) / 255, int(code[2:4], 16) / 255, int(code[4:6], 16) / 255


def shifted(rgb: RGB, amount: float) -> RGB:
    """Lighter (positive amount) or darker (negative), keeping the hue."""
    hue, lightness, saturation = colorsys.rgb_to_hls(*rgb)
    return from_hls(hue, max(0.0, min(1.0, lightness + amount)), saturation)


def generate_custom(colors: dict[str, str]) -> Palette:
    background = hex_to_rgb(colors.get("background", DEFAULT_BACKGROUND))
    accent = hex_to_rgb(colors.get("accent", DEFAULT_ACCENT))
    light_background = relative_luminance(background) > 0.4
    text_colors: dict[str, str] = {}
    for field in CUSTOM_FIELDS:
        if field.names and field.key in colors:
            for name in field.names:
                text_colors[name] = colors[field.key]
    return Palette(
        mode="custom",
        theme_style="Light" if light_background else "Dark",
        primary_palette="#" + to_hex(accent),
        # FIDELITY keeps the widgets closest to a color the player picked; the normal look uses EXPRESSIVE
        dynamic_scheme_name="FIDELITY" if "accent" in colors else "EXPRESSIVE",
        dynamic_scheme_contrast=0.0,
        background=[*background, 1.0],
        kivycolors={"basecolor": [*background, 1.0],
                    "secondarycolor": [*shifted(background, -0.06 if light_background else 0.06), 1.0],
                    "buttoncolor": [*accent, 1.0],
                    "accentcolor": [*shifted(accent, 0.3), 1.0]},
        text_colors=text_colors,
    )


def generate(mode: str, rng: random.Random | None = None) -> Palette | None:
    rng = rng or random.Random()
    if mode == "normal":
        return generate_normal(rng)
    if mode == "cursed":
        return generate_cursed(rng)
    if mode == "custom":
        return generate_custom(get_custom_colors())
    return None


_active: Palette | None = None
_active_loaded = False


def active() -> Palette | None:
    """This program's palette: picked once per start, so every window of one launcher or client matches."""
    global _active, _active_loaded
    if not _active_loaded:
        _active_loaded = True
        try:
            _active = generate(get_mode())
        except Exception:  # never keep a client from opening over its colors
            import logging
            logging.exception("Could not randomize the color palette, using the normal colors.")
            _active = None
    return _active
