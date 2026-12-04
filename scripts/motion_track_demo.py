#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Make assets/screenshots/motion_track.png from a real export.

Runs the app's own object tracker ("Follow an object from here") on the
bunny's face in the demo clip, exports the shot with a caption on that
path, and stacks three frames of the exported file. The image therefore
shows what the export produces, not a mock-up.

    python scripts/motion_track_demo.py

Needs FFmpeg and OpenCV (pip install "videokidnapper[track]").
"""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from capture_screenshots import DEMO_VIDEO, SHOTS_DIR  # noqa: E402

# One continuous shot in the demo clip (cuts at 4.27 s and 9.87 s): the
# bunny walks in from the right until it fills the frame at about 7 s.
SHOT_START, SHOT_END = 4.4, 6.9
# The bunny's face at SHOT_START, in source pixels (x, y, w, h).
FACE_BOX = (1585, 700, 95, 100)
# Put the caption above the face rather than over it.
CAPTION_OFFSET = (-70, -150)
MOMENTS = (4.6, 5.7, 6.55)
FRAME_W = 640
GAP = 8


def main():
    from PIL import Image, ImageDraw, ImageFont

    from videokidnapper.core import tracker
    from videokidnapper.core.ffmpeg.encode import trim_to_video
    from videokidnapper.ui.text_layers import _find_font_path
    from videokidnapper.utils.ffmpeg_check import find_ffmpeg

    ok, hint = tracker.tracking_available()
    if not ok:
        print(hint)
        return 1
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("FFmpeg not found.")
        return 1

    path = tracker.track_region(DEMO_VIDEO, FACE_BOX, SHOT_START, SHOT_END)
    dx, dy = CAPTION_OFFSET
    keyframes = [{"t": k["t"], "x": k["x"] + dx, "y": k["y"] + dy} for k in path]
    caption = {
        "text": "this guy", "fontsize": 104, "fontcolor": "white",
        "borderw": 7, "bordercolor": "black", "box": False,
        "start": SHOT_START, "end": SHOT_END, "keyframes": keyframes,
    }

    with tempfile.TemporaryDirectory(prefix="vk-motion-") as temp:
        out = Path(temp) / "tracked.mp4"
        if not trim_to_video(str(DEMO_VIDEO), SHOT_START, SHOT_END, "High",
                             str(out), text_layers=[caption],
                             options={"hw_encoder": "off", "mute": True}):
            print("Export failed; see the log above.")
            return 1
        frames = []
        for i, t in enumerate(MOMENTS):
            png = Path(temp) / f"m{i}.png"
            subprocess.run([str(ffmpeg), "-v", "error", "-y",
                            "-ss", f"{t - SHOT_START:.3f}", "-i", str(out),
                            "-frames:v", "1", "-vf", f"scale={FRAME_W}:-2",
                            str(png)], check=True)
            frames.append(Image.open(png).convert("RGB"))

    font = ImageFont.truetype(_find_font_path("Arial", bold=True), 26)
    height = sum(f.height for f in frames) + GAP * (len(frames) - 1)
    sheet = Image.new("RGB", (FRAME_W, height), (20, 20, 24))
    y = 0
    for frame, t in zip(frames, MOMENTS):
        draw = ImageDraw.Draw(frame)
        label = f"{t - SHOT_START:.1f} s"
        draw.rectangle((10, 10, 24 + draw.textlength(label, font=font), 48),
                       fill=(0, 0, 0))
        draw.text((17, 12), label, font=font, fill=(255, 255, 255))
        sheet.paste(frame, (0, y))
        y += frame.height + GAP
    target = SHOTS_DIR / "motion_track.png"
    sheet.save(target, "PNG", optimize=True)
    print(f"Wrote {target} ({len(keyframes)} keyframes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
