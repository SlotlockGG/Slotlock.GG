import colorsys
import random
import unittest

import kvui_palette


def rgb(code: str) -> tuple[float, float, float]:
    code = code.lstrip("#")
    return int(code[0:2], 16) / 255, int(code[2:4], 16) / 255, int(code[4:6], 16) / 255


class TestPalette(unittest.TestCase):
    def test_off_keeps_the_normal_colors(self) -> None:
        self.assertIsNone(kvui_palette.generate("off"))

    def test_normal_palettes_are_readable_and_dark(self) -> None:
        for seed in range(300):
            palette = kvui_palette.generate("normal", random.Random(seed))
            background = tuple(palette.background[:3])
            self.assertEqual(palette.theme_style, "Dark")
            self.assertLessEqual(colorsys.rgb_to_hls(*background)[1], kvui_palette.MAX_BACKGROUND_LIGHTNESS)
            self.assertEqual(set(palette.text_colors), set(kvui_palette.TEXT_COLOR_NAMES))
            for name, code in palette.text_colors.items():
                color = rgb(code)
                self.assertGreaterEqual(kvui_palette.contrast_ratio(color, background), kvui_palette.MIN_TEXT_CONTRAST,
                                        f"seed {seed}: {name} #{code} is hard to read")
                self.assertLessEqual(kvui_palette.relative_luminance(color), kvui_palette.MAX_TEXT_LUMINANCE,
                                     f"seed {seed}: {name} #{code} is too bright")

    def test_normal_text_groups_look_different(self) -> None:
        for seed in range(100):
            palette = kvui_palette.generate("normal", random.Random(seed))
            hues = [colorsys.rgb_to_hls(*rgb(palette.text_colors[group[0]]))[0] for group in kvui_palette.FREE_GROUPS]
            for first in range(len(hues)):
                for second in range(first + 1, len(hues)):
                    distance = abs(hues[first] - hues[second])
                    self.assertGreater(min(distance, 1 - distance), 0.045, f"seed {seed}")
            for hue in hues:  # nothing else looks like "not found" red or "found" green
                self.assertFalse(hue < 0.05 or hue > 0.95 or 0.28 < hue < 0.42, f"seed {seed}: hue {hue}")
            # aliases share their color
            self.assertEqual(palette.text_colors["gold"], palette.text_colors["plum"])
            # not found stays red, found stays green
            self.assertTrue(colorsys.rgb_to_hls(*rgb(palette.text_colors["notfoundcolor"]))[0] < 0.05
                            or colorsys.rgb_to_hls(*rgb(palette.text_colors["notfoundcolor"]))[0] > 0.95)
            self.assertTrue(0.25 < colorsys.rgb_to_hls(*rgb(palette.text_colors["foundcolor"]))[0] < 0.45)

    def test_custom_palette_uses_picked_colors_only(self) -> None:
        palette = kvui_palette.generate_custom({"background": "F0F0F0", "accent": "AA00FF", "trap": "123456"})
        self.assertEqual(palette.theme_style, "Light")
        self.assertEqual(palette.primary_palette, "#AA00FF")
        self.assertEqual(palette.text_colors, {"salmon": "123456", "trapcolor": "123456"})
        self.assertEqual(kvui_palette.to_hex(tuple(palette.background[:3])), "F0F0F0")

    def test_custom_palette_defaults_look_normal(self) -> None:
        palette = kvui_palette.generate_custom({})
        self.assertEqual(palette.theme_style, "Dark")
        self.assertEqual(palette.primary_palette, "#" + kvui_palette.DEFAULT_ACCENT)
        self.assertEqual(palette.text_colors, {})

    def test_custom_colors_are_stored_cleaned(self) -> None:
        import Utils
        storage: dict = {}
        original_load, original_store = Utils.persistent_load, Utils.persistent_store
        Utils.persistent_load = lambda: storage
        Utils.persistent_store = lambda category, key, value: storage.setdefault(category, {}).__setitem__(key, value)
        try:
            kvui_palette.set_custom_colors({"accent": "#abcdef", "trap": "nope", "unknown": "#000000"})
            self.assertEqual(kvui_palette.get_custom_colors(), {"accent": "ABCDEF"})
            kvui_palette.set_mode("custom")
            self.assertEqual(kvui_palette.get_mode(), "custom")
        finally:
            Utils.persistent_load, Utils.persistent_store = original_load, original_store

    def test_cursed_palettes_are_complete(self) -> None:
        palette = kvui_palette.generate("cursed", random.Random(1))
        self.assertEqual(set(palette.text_colors), set(kvui_palette.TEXT_COLOR_NAMES))
        self.assertEqual(len(palette.kivycolors), 4)
        self.assertRegex(palette.primary_palette, r"^#[0-9A-F]{6}$")
