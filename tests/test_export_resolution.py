# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Quality presets size the short side, and MP4s keep the source frame rate.

The presets used to cap the frame width: a 1080p clip exported at Medium
came out 720x406 at 15 fps, and "High" (and the "YouTube 1080p" platform
preset) 1080x608. Next to the preview that read as a shrunken, softer copy.
"""

import json
import shutil
import subprocess

import pytest

from videokidnapper.config import PRESETS, fit_short_side, preset_summary
from videokidnapper.core.ffmpeg.encode import _video_rate
from videokidnapper.core.ffmpeg.filters import _build_scale_filter
from videokidnapper.utils.size_estimator import _scaled_resolution


@pytest.mark.parametrize("w,h,short,expected", [
    (1920, 1080, 720, (1280, 720)),
    (1080, 1920, 720, (720, 1280)),
    (1920, 1080, 1080, (1920, 1080)),
    (3840, 2160, 1080, (1920, 1080)),
    (1920, 1080, 480, (854, 480)),
    (1440, 1080, 720, (960, 720)),
    (640, 360, 720, (640, 360)),      # never scaled up
    (1920, 1080, None, (1920, 1080)),
])
def test_fit_short_side(w, h, short, expected):
    assert fit_short_side(w, h, short) == expected


@pytest.mark.parametrize("w,h,expected", [
    (1920, 1080, "scale=-2:720"),
    (1080, 1920, "scale=720:-2"),
    (1280, 720, None),
    (800, 1000, "scale=720:-2"),
])
def test_scale_filter_targets_the_short_side(w, h, expected):
    assert _build_scale_filter("Medium", w, h) == expected


def test_size_estimate_uses_the_same_size_as_the_export():
    assert _scaled_resolution("High", 1920, 1080) == (1920, 1080)
    assert _scaled_resolution("Medium", 1920, 1080) == (1280, 720)


@pytest.mark.parametrize("preset,source,expected", [
    ("Medium", 30, "30"),
    ("Medium", 60, "30"),
    ("High", 60, "60"),
    ("High", 24, "24"),
    ("Medium", 29.97002997, "29.97"),
    ("Low", 30, "24"),
    ("High", 600, "60"),       # a bogus probe rate does not explode the file
    ("Medium", None, "30"),
    ("Medium", "nan?", "30"),
])
def test_video_rate_keeps_the_source_up_to_the_cap(preset, source, expected):
    assert _video_rate(PRESETS[preset], source) == expected


def test_quality_hint_names_the_resolution():
    assert preset_summary("Medium") == "720p · MP4 up to 30 fps · GIF 15 fps"
    assert preset_summary("Ultra").startswith("Source size")


ffmpeg_missing = shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None


def _stream(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate", "-of", "json", str(path)],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


@pytest.fixture
def hd_clip(tmp_path):
    path = tmp_path / "hd.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         "testsrc2=s=1920x1080:r=30:d=1.5", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True)
    return path


@pytest.mark.skipif(ffmpeg_missing, reason="ffmpeg / ffprobe not on PATH")
def test_medium_mp4_is_720p_at_the_source_rate(hd_clip, tmp_path):
    from videokidnapper.core.ffmpeg.encode import trim_to_video
    out = trim_to_video(str(hd_clip), 0.1, 1.2, "Medium", str(tmp_path / "o.mp4"),
                        options={"hw_encoder": "off"})
    st = _stream(out)
    assert (st["width"], st["height"]) == (1280, 720)
    assert st["r_frame_rate"] == "30/1"


@pytest.mark.skipif(ffmpeg_missing, reason="ffmpeg / ffprobe not on PATH")
def test_high_16_9_is_1080p(hd_clip, tmp_path):
    """The "YouTube 1080p" platform preset: High quality, 16:9."""
    from videokidnapper.core.ffmpeg.encode import trim_to_video
    out = trim_to_video(str(hd_clip), 0.1, 1.2, "High", str(tmp_path / "o.mp4"),
                        options={"hw_encoder": "off", "aspect_preset": "16:9"})
    st = _stream(out)
    assert (st["width"], st["height"]) == (1920, 1080)


@pytest.mark.skipif(ffmpeg_missing, reason="ffmpeg / ffprobe not on PATH")
def test_medium_gif_is_720p(hd_clip, tmp_path):
    from videokidnapper.core.ffmpeg.encode import trim_to_gif
    out = trim_to_gif(str(hd_clip), 0.1, 1.2, "Medium", str(tmp_path / "o.gif"))
    st = _stream(out)
    assert (st["width"], st["height"]) == (1280, 720)


@pytest.mark.skipif(ffmpeg_missing, reason="ffmpeg / ffprobe not on PATH")
@pytest.mark.parametrize("size,expected", [
    ("1920x1080", (1280, 720)),
    ("1080x1920", (720, 1280)),
    ("640x360", (640, 360)),
])
def test_size_expression_for_screen_frames(tmp_path, size, expected):
    """Screen-recording frames are scaled without knowing their size."""
    out = tmp_path / "o.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         f"testsrc2=s={size}:r=10:d=0.3", "-vf", _build_scale_filter("Medium"),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
        check=True, capture_output=True)
    st = _stream(out)
    assert (st["width"], st["height"]) == expected
