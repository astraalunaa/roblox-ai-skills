"""Draw the symbolic icons instead of generating them.

    python glyphs.py --out icons/ --size 256

WHY THIS FILE EXISTS. On a 38-icon batch, the generator handled every pictorial
noun well - a carrot, a chest, a tractor, a cow - and failed on almost every
SYMBOL. Measured: "one bold red X cross symbol" returned a scribbled starburst,
"one bold green check mark" returned a DOWN ARROW in a grey circle, "one single
red love heart" returned a games controller with a heart on it, and the star came
back as five stars scattered across the frame.

That is not bad luck and rerolling does not fix it. A close cross, a tick, a
heart, a star, a plus and a padlock are not artwork, they are GEOMETRY - and
geometry is the thing a diffusion model is worst at and a drawing routine is
perfect at. Drawing them is free, instant, deterministic, and gives a set that is
consistent by construction rather than by prompt discipline.

This also matches the split in references/ui-recipes.md section 9: functional
glyphs are a different asset class from content icons, and should be white and
tintable so one asset serves every state. `--white` does that.

THE OUTLINE IS A ROUND (EUCLIDEAN) DILATION, NOT A STROKE. PIL's polygon outline joins badly at
sharp corners - a five-pointed star grows spikes at every point. Rendering the
silhouette as a mask and dilating it gives a uniform-width outline that follows
any shape, which is also what makes these match the generated icons, whose outline
is uniform because a person drew it that way.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

SS = 4                      # supersample; the mask is downscaled at the end
OUTLINE = (35, 31, 60)
PALETTE = {
    "red": (236, 90, 76), "green": (89, 201, 60), "gold": (247, 188, 46),
    "blue": (76, 166, 232), "purple": (158, 99, 226), "grey": (183, 186, 199),
    "cream": (255, 248, 233),
}


# ------------------------------------------------------------------ shape helpers

def _bar(d, cx, cy, length, thick, angle):
    """A rounded bar through (cx, cy)."""
    a = math.radians(angle)
    dx, dy = math.cos(a) * length / 2, math.sin(a) * length / 2
    d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=255,
           width=int(thick), joint="curve")
    for px, py in ((cx - dx, cy - dy), (cx + dx, cy + dy)):
        r = thick / 2
        d.ellipse([px - r, py - r, px + r, py + r], fill=255)


def _star_points(cx, cy, outer, inner, points=5, rot=-90):
    pts = []
    for i in range(points * 2):
        r = outer if i % 2 == 0 else inner
        a = math.radians(rot + i * 180 / points)
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


# ------------------------------------------------------------------ the glyphs

def close(d, S):
    for angle in (45, -45):
        _bar(d, S / 2, S / 2, S * 0.52, S * 0.17, angle)


def tick(d, S):
    d.line([(S * 0.26, S * 0.53), (S * 0.44, S * 0.70), (S * 0.76, S * 0.31)],
           fill=255, width=int(S * 0.17), joint="curve")
    for px, py in ((0.26, 0.53), (0.76, 0.31)):
        r = S * 0.085
        d.ellipse([S * px - r, S * py - r, S * px + r, S * py + r], fill=255)


def plus(d, S):
    _bar(d, S / 2, S / 2, S * 0.56, S * 0.19, 0)
    _bar(d, S / 2, S / 2, S * 0.56, S * 0.19, 90)


def minus(d, S):
    _bar(d, S / 2, S / 2, S * 0.56, S * 0.19, 0)


def heart(d, S):
    r = S * 0.19
    d.ellipse([S * 0.5 - r * 2, S * 0.28 - r, S * 0.5, S * 0.28 + r], fill=255)
    d.ellipse([S * 0.5, S * 0.28 - r, S * 0.5 + r * 2, S * 0.28 + r], fill=255)
    d.polygon([(S * 0.5 - r * 2, S * 0.34), (S * 0.5 + r * 2, S * 0.34),
               (S * 0.5, S * 0.78)], fill=255)


def star(d, S):
    d.polygon(_star_points(S / 2, S * 0.52, S * 0.40, S * 0.17), fill=255)


def lock(d, S):
    # shackle: an arc drawn as a thick ring, then the lower half cut away
    w = S * 0.10
    d.arc([S * 0.30, S * 0.16, S * 0.70, S * 0.56], 180, 360,
          fill=255, width=int(w))
    d.rectangle([S * 0.30, S * 0.36, S * 0.30 + w, S * 0.50], fill=255)
    d.rectangle([S * 0.70 - w, S * 0.36, S * 0.70, S * 0.50], fill=255)
    d.rounded_rectangle([S * 0.22, S * 0.44, S * 0.78, S * 0.84],
                        radius=S * 0.09, fill=255)


def arrow(d, S):
    _bar(d, S / 2, S * 0.56, S * 0.40, S * 0.16, 90)
    d.polygon([(S * 0.5, S * 0.18), (S * 0.74, S * 0.46), (S * 0.26, S * 0.46)],
              fill=255)


# --- game-menu glyphs (added 2026-11-08, Balloon Wars U3: a lobby button stack
# and an achievements page needed a trophy, gear, eye, bag, shield, moon, burst,
# medal and shark fin; all simple geometry, so drawn for the reason above).

def _hole(d, box):
    d.ellipse(box, fill=0)


def trophy(d, S):
    d.pieslice([S * 0.24, S * -0.06, S * 0.76, S * 0.62], 0, 180, fill=255)   # bowl
    d.rectangle([S * 0.24, S * 0.12, S * 0.76, S * 0.28], fill=255)
    for x0 in (0.10, 0.70):                                                   # handles
        d.ellipse([S * x0, S * 0.14, S * (x0 + 0.20), S * 0.40], outline=255, width=int(S * 0.06))
    d.rectangle([S * 0.45, S * 0.58, S * 0.55, S * 0.74], fill=255)           # stem
    d.rounded_rectangle([S * 0.30, S * 0.72, S * 0.70, S * 0.86], radius=S * 0.03, fill=255)


def gear(d, S):
    cx = cy = S / 2
    for i in range(4):                       # 8 square teeth
        _bar(d, cx, cy, S * 0.66, S * 0.17, i * 45)   # caps add 0.085: stay inside
    d.ellipse([S * 0.20, S * 0.20, S * 0.80, S * 0.80], fill=255)
    _hole(d, [S * 0.37, S * 0.37, S * 0.63, S * 0.63])


def eye(d, S):
    # almond = the overlap of two big circles, then iris ring and pupil
    a = Image.new("L", (S, S), 0)
    b = Image.new("L", (S, S), 0)
    ImageDraw.Draw(a).ellipse([S * 0.06, S * 0.26, S * 0.94, S * 1.30], fill=255)
    ImageDraw.Draw(b).ellipse([S * 0.06, S * -0.30, S * 0.94, S * 0.74], fill=255)
    lens = np.minimum(np.asarray(a), np.asarray(b))
    d.bitmap((0, 0), Image.fromarray(lens), fill=255)
    _hole(d, [S * 0.33, S * 0.33, S * 0.67, S * 0.67])
    d.ellipse([S * 0.42, S * 0.42, S * 0.58, S * 0.58], fill=255)


def bag(d, S):
    # a shopping bag: tapered body and one thin wide handle (a lock's shackle is
    # thick and narrow; two side-by-side handles read as a letter M)
    d.polygon([(S * 0.20, S * 0.36), (S * 0.80, S * 0.36), (S * 0.88, S * 0.88),
               (S * 0.12, S * 0.88)], fill=255)
    d.arc([S * 0.30, S * 0.12, S * 0.70, S * 0.56], 180, 360, fill=255, width=int(S * 0.05))


def shield(d, S):
    d.polygon([(S * 0.50, S * 0.08), (S * 0.84, S * 0.20), (S * 0.80, S * 0.52),
               (S * 0.50, S * 0.92), (S * 0.20, S * 0.52), (S * 0.16, S * 0.20)], fill=255)


def moon(d, S):
    d.ellipse([S * 0.14, S * 0.14, S * 0.86, S * 0.86], fill=255)
    d.ellipse([S * 0.36, S * 0.02, S * 1.02, S * 0.68], fill=0)


def burst(d, S):
    d.polygon(_star_points(S / 2, S / 2, S * 0.44, S * 0.26, points=9, rot=-90), fill=255)


def medal(d, S):
    d.polygon([(S * 0.26, S * 0.06), (S * 0.42, S * 0.06), (S * 0.56, S * 0.44),
               (S * 0.40, S * 0.44)], fill=255)
    d.polygon([(S * 0.58, S * 0.06), (S * 0.74, S * 0.06), (S * 0.60, S * 0.44),
               (S * 0.44, S * 0.44)], fill=255)
    d.ellipse([S * 0.24, S * 0.40, S * 0.76, S * 0.92], fill=255)
    _hole(d, [S * 0.38, S * 0.54, S * 0.62, S * 0.78])
    d.polygon(_star_points(S / 2, S * 0.66, S * 0.10, S * 0.045), fill=255)


def fin(d, S):
    d.polygon([(S * 0.20, S * 0.66), (S * 0.56, S * 0.10), (S * 0.62, S * 0.36),
               (S * 0.80, S * 0.66)], fill=255)
    pts = [(S * (0.06 + 0.88 * i / 24), S * (0.76 + 0.05 * math.sin(i / 24 * math.pi * 4)))
           for i in range(25)]
    d.line(pts, fill=255, width=int(S * 0.08), joint="curve")


def arrow_left(d, S):
    d.polygon([(S * 0.20, S * 0.50), (S * 0.62, S * 0.14), (S * 0.62, S * 0.86)], fill=255)


def arrow_right(d, S):
    d.polygon([(S * 0.80, S * 0.50), (S * 0.38, S * 0.14), (S * 0.38, S * 0.86)], fill=255)


def person(d, S):
    # head + shoulders (a profile / account glyph)
    d.ellipse([S * 0.32, S * 0.08, S * 0.68, S * 0.44], fill=255)
    d.pieslice([S * 0.14, S * 0.50, S * 0.86, S * 1.22], 180, 360, fill=255)
    d.rectangle([S * 0.14, S * 0.84, S * 0.86, S * 0.86], fill=255)


def calendar(d, S):
    # a page with two binder rings and a 2x2 grid of BIG day holes (a white
    # render's outline fills any hole narrower than twice the outline)
    d.rounded_rectangle([S * 0.12, S * 0.18, S * 0.88, S * 0.88], radius=S * 0.08, fill=255)
    for x in (0.32, 0.68):
        d.rounded_rectangle([S * (x - 0.06), S * 0.06, S * (x + 0.06), S * 0.30],
                            radius=S * 0.05, fill=255)
    for r in range(2):
        for c in range(2):
            x0, y0 = 0.20 + c * 0.34, 0.40 + r * 0.25
            d.rounded_rectangle([S * x0, S * y0, S * (x0 + 0.26), S * (y0 + 0.19)],
                                radius=S * 0.03, fill=0)


def cog(d, S):
    # a settings cog with SQUARE teeth (gear()'s rounded bars read as a flower)
    cx = cy = S / 2
    for i in range(8):
        a = math.radians(i * 45)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        w, r0, r1 = S * 0.085, S * 0.20, S * 0.42
        d.polygon([(cx + ux * r0 + px * w, cy + uy * r0 + py * w),
                   (cx + ux * r1 + px * w * 0.8, cy + uy * r1 + py * w * 0.8),
                   (cx + ux * r1 - px * w * 0.8, cy + uy * r1 - py * w * 0.8),
                   (cx + ux * r0 - px * w, cy + uy * r0 - py * w)], fill=255)
    d.ellipse([S * 0.18, S * 0.18, S * 0.82, S * 0.82], fill=255)
    _hole(d, [S * 0.34, S * 0.34, S * 0.66, S * 0.66])


def coin(d, S):
    d.ellipse([S * 0.10, S * 0.10, S * 0.90, S * 0.90], fill=255)
    d.ellipse([S * 0.22, S * 0.22, S * 0.78, S * 0.78], outline=0, width=int(S * 0.05))
    d.rounded_rectangle([S * 0.44, S * 0.32, S * 0.56, S * 0.68], radius=S * 0.04, fill=0)


GLYPHS = {
    "close": (close, "red"), "tick": (tick, "green"), "plus": (plus, "green"),
    "minus": (minus, "red"), "heart": (heart, "red"), "star": (star, "gold"),
    "lock": (lock, "gold"), "arrow": (arrow, "blue"),
    "trophy": (trophy, "gold"), "gear": (gear, "grey"), "eye": (eye, "blue"),
    "bag": (bag, "green"), "shield": (shield, "blue"), "moon": (moon, "purple"),
    "burst": (burst, "red"), "medal": (medal, "gold"), "fin": (fin, "blue"),
    "arrow_left": (arrow_left, "cream"),
    "person": (person, "blue"), "calendar": (calendar, "purple"), "coin": (coin, "gold"), "cog": (cog, "grey"), "arrow_right": (arrow_right, "cream"),
}


def simple_sheet(paths, dest, bg=(46, 51, 92, 255)):
    """A contact sheet with PIL only (icon_cutout's needs cv2, often absent)."""
    imgs = [Image.open(p).convert("RGBA") for p in paths]
    s = max(i.width for i in imgs)
    cols = min(8, len(imgs))
    rows = (len(imgs) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * (s + 12) + 12, rows * (s + 12) + 12), bg)
    for k, im in enumerate(imgs):
        sheet.alpha_composite(im, (12 + (k % cols) * (s + 12), 12 + (k // cols) * (s + 12)))
    sheet.save(dest)


# ------------------------------------------------------------------ rendering

def render(fn, colour, size: int, white: bool, outline_frac: float = 0.055):
    S = size * SS
    mask_img = Image.new("L", (S, S), 0)
    fn(ImageDraw.Draw(mask_img), S)
    mask = np.asarray(mask_img) > 127
    if not mask.any():
        raise ValueError("glyph drew nothing")
    if mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any():
        raise ValueError(f"{fn.__name__}: the SHAPE itself reaches the canvas edge")

    # Uniform outline by dilation. A stroke-based outline mitres badly at a star's
    # points; a dilation follows any silhouette at constant width.
    t = max(1, int(S * outline_frac))
    # ROOM FOR THE OUTLINE (2026-11-26). Shapes are drawn to fill the canvas and
    # the outline grows OUTWARD by t, so it was cut off wherever a shape came
    # within t of the edge: gear and fin lost their outline on the rim, burst and
    # medal touched it. Pad by the outline plus a hair of air BEFORE dilating, and
    # downscale the padded square, so no glyph can clip and all keep one scale.
    P = t + max(1, int(S * 0.02))
    mask = np.pad(mask, P)
    S = mask.shape[0]
    # ROUND, NOT OCTAGONAL (2026-11-26). Iterating a 3x3 binary dilation grows
    # by the CHESSBOARD distance, so every outline came out octagonal: star and
    # heart points blunted into flat facets, round shapes ringed by an octagon -
    # the "cut out with scissors" look a user flagged. The Euclidean distance
    # gives a true constant-width, round-cornered outline, like a hand-drawn one.
    grown = ndimage.distance_transform_edt(~mask) <= t

    rgb = np.zeros((S, S, 3), np.uint8)
    fill = (255, 255, 255) if white else PALETTE[colour]
    rgb[grown] = OUTLINE if not white else (255, 255, 255)
    rgb[mask] = fill

    if not white:
        # The same top-lit shading the depth stack uses, so a drawn glyph sits
        # beside a generated icon without looking flatter than it.
        ramp = np.linspace(1.14, 0.90, S)[:, None]
        shaded = np.clip(rgb.astype(np.float32) * ramp[:, :, None], 0, 255)
        rgb = np.where(mask[:, :, None], shaded, rgb).astype(np.uint8)

    alpha = (grown * 255).astype(np.uint8)
    out = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")
    return out.resize((size, size), Image.LANCZOS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--white", action="store_true",
                    help="render white so ImageColor3 can tint at runtime")
    ap.add_argument("--only", default=None)
    ap.add_argument("--sheet", default=None)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    wanted = {n.strip() for n in args.only.split(",")} if args.only else None

    made = []
    for name, (fn, colour) in GLYPHS.items():
        if wanted and name not in wanted:
            continue
        img = render(fn, colour, args.size, args.white)
        dest = out / f"{name}.png"
        img.save(dest)
        made.append(dest)
        a = np.asarray(img)[:, :, 3]
        print(f"  {name:<8} {colour:<7} coverage={float((a > 127).mean()):.3f}")

    if args.sheet and made:
        try:
            from icon_cutout import contact_sheet
            contact_sheet(made, Path(args.sheet))
        except ImportError:          # icon_cutout needs cv2
            simple_sheet(made, Path(args.sheet))
        print(f"[sheet] {args.sheet}")
    print(f"\n{len(made)} glyphs -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
