#!/usr/bin/env python3
"""Generate the BGApi pixel-art banner.

The source image is drawn at 640x170 and scaled 2x with nearest-neighbor
sampling. That keeps the blocks and lettering crisp at 1280x340.

Requires Pillow. Install the dev extra or `python -m pip install pillow`.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "banner.png"

W, H = 640, 170
SCALE = 2

SKY = [
    (7, 11, 22),
    (9, 14, 28),
    (12, 20, 38),
    (15, 26, 48),
    (18, 32, 58),
]
BAYER = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]
STAR = (207, 228, 255)
MOON = (232, 241, 255)
MOON_SHADE = (198, 213, 236)
CLOUD = (223, 233, 255)
CLOUD_SHADE = (184, 201, 230)
BACK_HILL = (24, 48, 62)
BACK_TOP = (31, 68, 78)
GRASS = ((90, 159, 59), (79, 142, 51), (68, 128, 44))
DIRT = ((139, 90, 60), (114, 74, 50), (94, 61, 42))
STONE = ((122, 127, 136), (95, 100, 112), (77, 81, 90))
TRUNK = ((107, 74, 47), (85, 58, 37), (64, 43, 28))
LEAF = ((59, 127, 58), (47, 106, 48), (36, 84, 38))
TEXT = (244, 248, 255)
TEXT_SHADE = (8, 16, 32)
MUTED = (159, 179, 209)
ACCENT = (126, 240, 178)
PILL = (11, 19, 36)
PILL_EDGE = (42, 59, 92)

TITLE = {
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}
TITLE_OFFSET = {"p": 2}

SMALL = {
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["111", "010", "010", "010", "111"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["101", "111", "111", "101", "101"],
    "N": ["101", "111", "111", "111", "101"],
    "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"],
    "R": ["110", "101", "110", "101", "101"],
    "T": ["111", "010", "010", "010", "010"],
    "Y": ["101", "101", "010", "010", "010"],
    "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"],
    "3": ["111", "001", "011", "001", "111"],
    "+": ["000", "010", "111", "010", "000"],
    "/": ["001", "001", "010", "100", "100"],
    ".": ["000", "000", "000", "000", "010"],
    " ": ["000", "000", "000", "000", "000"],
}


def sky_image() -> Image.Image:
    image = Image.new("RGB", (W, H))
    pixels = image.load()
    for y in range(H):
        position = y / H * (len(SKY) - 1)
        base = int(position)
        fraction = position - base
        for x in range(W):
            threshold = (BAYER[y % 4][x % 4] + 0.5) / 16
            index = min(len(SKY) - 1, base + (1 if fraction > threshold else 0))
            pixels[x, y] = SKY[index]
    return image


def draw_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y: int,
    scale: int,
    color: tuple[int, int, int],
    font: dict[str, list[str]],
    spacing: int = 1,
    offsets: dict[str, int] | None = None,
) -> int:
    cursor = x
    for char in text:
        glyph = font.get(char, font[" "])
        offset = offsets.get(char, 0) if offsets else 0
        for row, line in enumerate(glyph):
            for column, bit in enumerate(line):
                if bit == "1":
                    left = cursor + column * scale
                    top = y + (row + offset) * scale
                    draw.rectangle(
                        (left, top, left + scale - 1, top + scale - 1),
                        fill=color,
                    )
        cursor += (len(glyph[0]) + spacing) * scale
    return cursor


def draw_block(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    size: int,
    material: str,
    rng: random.Random,
) -> None:
    if material == "grass":
        base, shade, dark = GRASS
        draw.rectangle((x, y, x + size - 1, y + size - 1), fill=DIRT[0])
        draw.rectangle((x, y, x + size - 1, y + 2), fill=base)
        draw.rectangle((x, y, x + size - 1, y), fill=shade)
        for _ in range(3):
            px = x + rng.randint(1, size - 2)
            py = y + rng.randint(4, size - 2)
            draw.point((px, py), fill=dark)
    elif material == "dirt":
        base, shade, dark = DIRT
        draw.rectangle((x, y, x + size - 1, y + size - 1), fill=base)
        draw.rectangle((x, y, x + size - 1, y), fill=shade)
        for _ in range(4):
            px = x + rng.randint(1, size - 2)
            py = y + rng.randint(1, size - 2)
            draw.point((px, py), fill=dark)
    else:
        base, shade, dark = STONE
        draw.rectangle((x, y, x + size - 1, y + size - 1), fill=base)
        draw.rectangle((x, y, x + size - 1, y), fill=shade)
        for _ in range(4):
            px = x + rng.randint(1, size - 2)
            py = y + rng.randint(1, size - 2)
            draw.point((px, py), fill=dark)


def draw_cloud(draw: ImageDraw.ImageDraw, x: int, y: int, width: int, height: int) -> None:
    draw.rectangle((x, y + 5, x + width, y + height), fill=CLOUD)
    draw.rectangle((x + 8, y, x + width - 12, y + 6), fill=CLOUD)
    draw.rectangle((x + width - 18, y + 2, x + width - 4, y + 7), fill=CLOUD)
    draw.rectangle((x, y + height, x + width, y + height), fill=CLOUD_SHADE)


def draw_tree(draw: ImageDraw.ImageDraw, x: int, ground: int, rng: random.Random) -> None:
    trunk_x = x + 1
    draw.rectangle((trunk_x, ground - 17, trunk_x + 5, ground), fill=TRUNK[0])
    draw.rectangle((trunk_x, ground - 17, trunk_x + 1, ground), fill=TRUNK[1])
    draw.rectangle((trunk_x + 4, ground - 17, trunk_x + 5, ground), fill=TRUNK[2])

    left, top = x - 8, ground - 40
    draw.rectangle((left, top + 8, left + 23, top + 23), fill=LEAF[0])
    draw.rectangle((left + 8, top, left + 15, top + 8), fill=LEAF[0])
    draw.rectangle((left, top + 8, left + 23, top + 10), fill=LEAF[1])
    draw.rectangle((left, top + 19, left + 23, top + 23), fill=LEAF[2])
    for _ in range(10):
        px = left + rng.randint(1, 22)
        py = top + rng.randint(9, 22)
        draw.point((px, py), fill=LEAF[2])


def build() -> Image.Image:
    rng = random.Random(7)
    image = sky_image()
    draw = ImageDraw.Draw(image)

    for _ in range(38):
        x = rng.randint(310, W - 6)
        y = rng.randint(8, 95)
        draw.point((x, y), fill=STAR)
    for x, y in ((338, 24), (352, 24), (345, 17), (345, 31)):
        draw.point((x, y), fill=STAR)

    # Moon with two craters.
    for dy in range(-10, 11):
        for dx in range(-10, 11):
            if dx * dx + dy * dy <= 100:
                draw.point((600 + dx, 30 + dy), fill=MOON)
    draw.rectangle((595, 25, 602, 30), fill=MOON_SHADE)
    draw.rectangle((603, 34, 607, 37), fill=MOON_SHADE)

    draw_cloud(draw, 356, 39, 54, 10)
    draw_cloud(draw, 474, 66, 44, 8)
    draw_cloud(draw, 528, 28, 60, 10)

    # Background ridge.
    for i in range(46):
        t = i / 45
        height = 2 + round(3.0 * math.exp(-((t - 0.55) / 0.3) ** 2))
        height += 1 if (i * 7) % 5 == 0 else 0
        height = max(1, min(6, height))
        x = 300 + i * 8
        for level in range(height):
            y = 152 - (level + 1) * 8
            draw.rectangle((x, y, x + 7, y + 7), fill=BACK_HILL)
        draw.rectangle((x, 152 - height * 8, x + 7, 152 - height * 8 + 1), fill=BACK_TOP)

    # Foreground hill.
    heights: list[int] = []
    for i in range(43):
        t = i / 42
        height = 2.0
        height += 5.0 * math.exp(-((t - 0.54) / 0.22) ** 2)
        height += 2.2 * math.exp(-((t - 0.87) / 0.12) ** 2)
        height += rng.uniform(-0.55, 0.55)
        heights.append(max(1, min(9, round(height))))

    for i, height in enumerate(heights):
        x = 304 + i * 8
        for level in range(height):
            y = 158 - (level + 1) * 8
            if level == height - 1:
                material = "grass"
            elif level >= height - 3:
                material = "dirt"
            else:
                material = "stone"
            draw_block(draw, x, y, 8, material, rng)

    # A cave near the base.
    cave_x = 304 + 27 * 8
    cave_y = 158 - 3 * 8
    draw.rectangle((cave_x, cave_y, cave_x + 15, cave_y + 15), fill=(12, 15, 22))
    draw.rectangle((cave_x, cave_y, cave_x + 15, cave_y + 1), fill=(58, 61, 70))
    draw.rectangle((cave_x, cave_y + 15, cave_x + 15, cave_y + 15), fill=(58, 61, 70))

    # Trees and flowers on the hill.
    for i in (7, 19, 31, 37):
        x = 304 + i * 8
        ground = 158 - heights[i] * 8
        draw_tree(draw, x, ground, rng)

    for i, color in ((4, (229, 91, 91)), (12, (244, 206, 92)), (23, (229, 91, 91)), (34, (244, 206, 92))):
        x = 304 + i * 8 + 3
        ground = 158 - heights[i] * 8
        draw.rectangle((x, ground - 3, x, ground - 1), fill=GRASS[0])
        draw.point((x - 1, ground - 4), fill=color)
        draw.point((x + 1, ground - 4), fill=color)

    # Left wordmark.
    draw.rectangle((20, 24, 23, 120), fill=ACCENT)
    draw_text(draw, "BGApi", 39, 29, 6, TEXT_SHADE, TITLE, offsets=TITLE_OFFSET)
    draw_text(draw, "BGApi", 36, 26, 6, TEXT, TITLE, offsets=TITLE_OFFSET)
    draw.rectangle((36, 84, 208, 85), fill=ACCENT)

    draw_text(draw, "A PYTHON CLIENT FOR", 36, 96, 3, MUTED, SMALL)
    draw_text(draw, "THE BLOCKMAN GO API", 36, 116, 3, MUTED, SMALL)

    draw.rectangle((36, 140, 206, 160), fill=PILL)
    draw.rectangle((36, 140, 206, 140), fill=PILL_EDGE)
    draw.rectangle((36, 160, 206, 160), fill=PILL_EDGE)
    draw.rectangle((20 + 12, 150, 20 + 15, 153), fill=ACCENT)
    draw_text(draw, "PYTHON 3.10+ / MIT", 58, 146, 2, (185, 203, 230), SMALL)

    return image.resize((W * SCALE, H * SCALE), Image.Resampling.NEAREST)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    banner = build()
    banner.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(ROOT)} ({banner.width}x{banner.height})")
