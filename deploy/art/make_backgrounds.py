from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "WebHostLib", "static", "static",
                    "backgrounds")
SCALE = 4

TILES = [(222, 207, 120), (196, 120, 104), (128, 176, 98), (128, 120, 150), (208, 152, 98), (196, 136, 156)]
ACCENT = (108, 200, 210)
NAVY = (6, 24, 40)
NAVY_DEEP = (4, 16, 28)
INK = (12, 15, 22)
INK_2 = (20, 26, 36)


def big(size):
    return size[0] * SCALE, size[1] * SCALE


def shrink(image, size):
    return image.resize(size, Image.LANCZOS)


def vertical_gradient(size, top, bottom):
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(size[1]):
        t = y / max(1, size[1] - 1)
        draw.line([(0, y), (size[0], y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return image


def page_tile() -> None:
    size = 126
    s = size * SCALE
    image = Image.new("RGBA", (s, s), NAVY + (255,))
    draw = ImageDraw.Draw(image)
    cell = s // 2
    tile = int(cell * 0.36)
    radius = int(tile * 0.24)
    width = SCALE
    tinted = {(0, 0): 0, (1, 1): 2}
    centres = []
    for row in range(2):
        for column in range(2):
            centres.append((column, row, column * cell + cell // 2 + (cell // 2 if row else 0), row * cell + cell // 2))
    for column, row, cx, cy in centres:
        for dx in (-s, 0, s):
            x0, y0 = cx + dx - tile // 2, cy - tile // 2
            box = [x0, y0, x0 + tile, y0 + tile]
            colour = tinted.get((column, row))
            if colour is None:
                draw.rounded_rectangle(box, radius, outline=(22, 46, 66, 255), width=width)
            else:
                fill = tuple(round(n * 0.13 + m * 0.87) for n, m in zip(TILES[colour], NAVY))
                draw.rounded_rectangle(box, radius, fill=fill + (255,), outline=(30, 56, 76, 255), width=width)
    for column, row, cx, cy in centres:
        x, y = cx + cell // 2, cy + cell // 2
        for dx in (-s, 0, s):
            for dy in (-s, 0, s):
                r = SCALE * 1.5
                draw.ellipse([x + dx - r, y + dy - r, x + dx + r, y + dy + r], fill=(18, 42, 60, 255))
    shrink(image, (size, size)).save(os.path.join(ROOT, "ocean.png"), optimize=True)


def tile_strip(draw, width, top, height, period=46, gap=4):
    radius = height // 2
    for index, x in enumerate(range(0, width, period * SCALE)):
        colour = TILES[index % len(TILES)]
        draw.rounded_rectangle([x + gap * SCALE // 2, top, x + period * SCALE - gap * SCALE // 2, top + height],
                               radius, fill=colour + (255,))


def reels(draw, width, top, bottom, period=46):
    for x in range(0, width, period * SCALE):
        draw.line([(x, top), (x, bottom)], fill=(255, 255, 255, 10), width=SCALE)


def header() -> None:
    size = (1656, 110)
    w, h = big(size)
    image = vertical_gradient((w, h), INK, INK_2).convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    reels(draw, w, 0, 100 * SCALE)
    draw.rectangle([0, 100 * SCALE, w, 102 * SCALE], fill=ACCENT + (255,))
    draw.rectangle([0, 102 * SCALE, w, h], fill=INK + (255,))
    tile_strip(draw, w, 104 * SCALE, 5 * SCALE)
    image = Image.alpha_composite(image, overlay)
    shrink(image, size).save(os.path.join(ROOT, "header", "ocean-header.png"), optimize=True)


def footer() -> None:
    size = (2484, 475)
    w, h = big(size)
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    top = 262 * SCALE
    draw.rectangle([0, top, w, top + 9 * SCALE], fill=INK + (255,))
    tile_strip(draw, w, top + 2 * SCALE, 5 * SCALE)
    draw.rectangle([0, top + 9 * SCALE, w, top + 11 * SCALE], fill=ACCENT + (255,))
    body = vertical_gradient((w, h - top - 11 * SCALE), INK_2, INK).convert("RGBA")
    image.paste(body, (0, top + 11 * SCALE))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    reels(ImageDraw.Draw(overlay), w, top + 11 * SCALE, h)
    image = Image.alpha_composite(image, overlay)
    shrink(image, size).save(os.path.join(ROOT, "footer", "footer-0001.png"), optimize=True)


if __name__ == "__main__":
    page_tile()
    header()
    footer()
    print("Backgrounds written to", os.path.abspath(ROOT))
