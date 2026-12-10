"""
Draws the SpeakCircle app icons (PNG) used by "Add to Home Screen".

The mark: five people (white dots) around a circle, one voice (marigold) in the middle.
It matches static/icons/mark.svg. Run this again after changing the brand colours:

    pip install pillow
    python scripts/make_icons.py
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw

INK_VIOLET = (59, 42, 145)
MARIGOLD = (224, 144, 31)
WHITE = (255, 255, 255)

OUT = Path(__file__).resolve().parent.parent / "static" / "icons"
SCALE = 4  # draw 4x bigger, then shrink: smooth edges without extra libraries


def draw_mark(size: int, maskable: bool) -> Image.Image:
    big = size * SCALE
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    if maskable:
        # Phones crop maskable icons into circles or squircles: fill everything, keep the mark in the middle
        draw.rectangle((0, 0, big, big), fill=INK_VIOLET)
        unit = big / 32 * 0.72
    else:
        draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 8 / 32, fill=INK_VIOLET)
        unit = big / 32

    centre = big / 2
    radius = 10 * unit

    # The faint ring goes on its own layer so it blends (Pillow would otherwise replace the pixels)
    ring = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse(
        (centre - radius, centre - radius, centre + radius, centre + radius),
        outline=(*WHITE, 85),
        width=round(1.2 * unit),
    )
    image = Image.alpha_composite(image, ring)
    draw = ImageDraw.Draw(image)

    def dot(x, y, r, colour):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    for i in range(5):
        angle = math.radians(-90 + i * 72)
        dot(centre + radius * math.cos(angle), centre + radius * math.sin(angle), 2.7 * unit, WHITE)
    dot(centre, centre, 4.6 * unit, MARIGOLD)

    return image.resize((size, size), Image.LANCZOS)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        draw_mark(size, maskable=False).save(OUT / f"icon-{size}.png")
        draw_mark(size, maskable=True).save(OUT / f"icon-maskable-{size}.png")
    draw_mark(180, maskable=True).convert("RGB").save(OUT / "apple-touch-icon.png")  # iPhones add their own corners
    print("Icons written to", OUT)


if __name__ == "__main__":
    main()
