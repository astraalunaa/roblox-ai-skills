"""badge_icon.py - turn a game icon (transparent PNG) into a 512x512 Roblox badge image.

Written 2026-11-14 for Balloon Wars U7 (store badges). Roblox shows a badge
CROPPED TO A CIRCLE, so anything near the square's corners is lost: a raw UI
icon uploaded as a badge either loses its edges or floats small on nothing.
This draws a filled circle with a ring, scales the icon's visible bounding box
to --fill of the circle's diameter and centres it on the circle, so every badge
of a set reads at the same size.

    python badge_icon.py --icon IconTrophy.png --out FirstWin.png \
        [--top 8fd3ff --bottom 3d8be0 --ring ffcf3f --fill 0.6]

Self-check: exits 1 if the icon's scaled box pokes outside the circle's inner
radius (a corner would be cropped by Roblox).
"""

import argparse
import math
import sys

from PIL import Image, ImageDraw

SIZE = 512


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--icon", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", default="8fd3ff")
    ap.add_argument("--bottom", default="3d8be0")
    ap.add_argument("--ring", default="ffcf3f")
    ap.add_argument("--ring-width", type=int, default=26)
    ap.add_argument("--fill", type=float, default=0.6, help="icon box / circle diameter")
    a = ap.parse_args()

    top, bot, ring = hex_rgb(a.top), hex_rgb(a.bottom), hex_rgb(a.ring)
    bg = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    grad = Image.new("RGBA", (SIZE, SIZE))
    px = grad.load()
    for y in range(SIZE):
        t = y / (SIZE - 1)
        c = tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        for x in range(SIZE):
            px[x, y] = (*c, 255)
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, SIZE - 1, SIZE - 1), fill=255)
    bg.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(bg)
    rw = a.ring_width
    d.ellipse((rw // 2, rw // 2, SIZE - 1 - rw // 2, SIZE - 1 - rw // 2), outline=(*ring, 255), width=rw)

    icon = Image.open(a.icon).convert("RGBA")
    box = icon.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        print(f"FAIL {a.icon}: icon is empty")
        return 1
    icon = icon.crop(box)
    inner = SIZE - 2 * rw
    scale = a.fill * inner / max(icon.size)
    icon = icon.resize((max(1, round(icon.width * scale)), max(1, round(icon.height * scale))), Image.LANCZOS)
    ox, oy = (SIZE - icon.width) // 2, (SIZE - icon.height) // 2
    bg.alpha_composite(icon, (ox, oy))
    bg.save(a.out)

    half_diag = math.hypot(icon.width, icon.height) / 2
    verdict = "PASS" if half_diag <= inner / 2 else "LOOK - icon corners exceed the circle"
    print(f"{verdict} {a.out} icon {icon.width}x{icon.height} half-diagonal {half_diag:.0f} <= {inner / 2:.0f}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
