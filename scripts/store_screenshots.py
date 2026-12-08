#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Turn the raw captures from capture_screenshots.py into Store images.

The Microsoft Store wants a fixed size; the guide standardises on
1920x1080. Captures come out at the app's own window size, so each one
is centred on a 1920x1080 canvas filled with the active theme's base
colour rather than stretched: a scaled-up Tk window looks blurry, and
a letterbox in the theme colour reads as intentional.

Images that show the demo footage carry its CC BY credit in the bottom
margin. The motion-tracking image is laid out differently: the three
exported frames on the left, a short explanation on the right.

Usage:  python scripts/store_screenshots.py [--theme light]
Reads assets/screenshots/*.png, writes assets/store/NN-name-1920x1080.png.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SRC = ROOT / "assets" / "screenshots"
OUT = ROOT / "assets" / "store"
SIZE = (1920, 1080)

#: Store order (first is the hero shot) -> source capture. The setup
#: screen is left out: the Store build bundles FFmpeg, so Store users
#: never see it.
SEQUENCE = [
    ("01-edit",     "studio_loaded.png"),
    ("02-export",   "studio_export.png"),
    ("03-captions", "studio_text.png"),
    ("04-motion",   "motion_track.png"),
    ("05-import",   "studio_link.png"),
    ("06-history",  "history.png"),
]

#: Captures with the demo footage in them, which need its credit.
SHOWS_FOOTAGE = {"studio_loaded.png", "studio_text.png", "motion_track.png",
                 "history.png"}
CREDIT = "Footage: Big Buck Bunny, © Blender Foundation, CC BY 3.0"

MOTION_TITLE = "Captions that follow the action"
MOTION_BODY = (
    "Pick a subject and the caption tracks it\n"
    "through the shot, or drag the path by hand.\n"
    "These are frames from an exported file."
)


def _font(size, bold=False):
    from PIL import ImageFont

    from videokidnapper.ui.text_layers import _find_font_path
    for family in ("Segoe UI", "Arial"):
        try:
            return ImageFont.truetype(_find_font_path(family, bold=bold), size)
        except Exception:
            continue
    return ImageFont.load_default()


def _place_window(canvas, shot):
    from PIL import Image
    if shot.width > SIZE[0] or shot.height > SIZE[1]:
        shot.thumbnail(SIZE, Image.LANCZOS)
    canvas.paste(shot, ((SIZE[0] - shot.width) // 2, (SIZE[1] - shot.height) // 2))


def _place_motion(canvas, shot, palette):
    from PIL import Image, ImageDraw
    target_h = SIZE[1] - 120
    shot = shot.resize((round(shot.width * target_h / shot.height), target_h),
                       Image.LANCZOS)
    left = 200
    canvas.paste(shot, (left, 60))
    draw = ImageDraw.Draw(canvas)
    x = left + shot.width + 110
    draw.text((x, 380), MOTION_TITLE, font=_font(54, bold=True),
              fill=palette["TEXT"])
    draw.multiline_text((x, 470), MOTION_BODY, font=_font(34),
                        fill=palette["TEXT_MUTED"], spacing=14)


def main():
    from PIL import Image, ImageDraw

    from videokidnapper.ui.theme import PALETTES

    ap = argparse.ArgumentParser()
    ap.add_argument("--theme", default="light", choices=sorted(PALETTES))
    args = ap.parse_args()
    palette = PALETTES[args.theme]

    OUT.mkdir(parents=True, exist_ok=True)
    # The sequence is the whole set: drop images from an older one so a
    # renamed shot can't linger and get uploaded twice.
    keep = {f"{stem}-1920x1080.png" for stem, _source in SEQUENCE}
    for old in OUT.glob("*-1920x1080.png"):
        if old.name not in keep:
            old.unlink()
    written = 0
    for stem, source in SEQUENCE:
        src = SRC / source
        if not src.exists():
            print(f"  skip {stem}: {source} not captured")
            continue
        shot = Image.open(src).convert("RGB")
        canvas = Image.new("RGB", SIZE, palette["BG_BASE"])
        if source == "motion_track.png":
            _place_motion(canvas, shot, palette)
        else:
            _place_window(canvas, shot)
        if source in SHOWS_FOOTAGE:
            draw = ImageDraw.Draw(canvas)
            font = _font(18)
            width = draw.textlength(CREDIT, font=font)
            draw.text((SIZE[0] - width - 24, SIZE[1] - 34), CREDIT, font=font,
                      fill=palette["TEXT_DIM"])
        target = OUT / f"{stem}-1920x1080.png"
        canvas.save(target, "PNG", optimize=True)
        print(f"  {target.name}  <- {source} {shot.size}")
        written += 1
    print(f"{written} store image(s) in {OUT}")
    return 0 if written else 1


if __name__ == "__main__":
    sys.exit(main())
