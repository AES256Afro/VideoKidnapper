# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from typing import Dict, Optional, Tuple, TypedDict


class Preset(TypedDict):
    """Single-preset shape used by ``PRESETS`` below.

    ``short_side`` is the frame's shorter side after export, the number
    in "720p": 1920x1080 at 720 becomes 1280x720, and 1080x1920 becomes
    720x1280. It was once a width cap, which turned a landscape 1080p
    clip into 720x406 at Medium and 1080x608 at "High", far smaller and
    softer than the preview. ``None`` (Ultra) keeps the source size.

    ``gif_fps`` is the GIF frame rate. ``video_fps`` caps an MP4's frame
    rate; a source slower than the cap keeps its own rate, so a 30 fps
    clip no longer drops to the GIF rate in an MP4.
    """
    gif_fps: int
    video_fps: int
    short_side: Optional[int]
    gif_colors: int
    video_crf: int


PRESETS: Dict[str, Preset] = {
    "Low": {"gif_fps": 10, "video_fps": 24, "short_side": 480,
            "gif_colors": 64, "video_crf": 28},
    "Medium": {"gif_fps": 15, "video_fps": 30, "short_side": 720,
               "gif_colors": 128, "video_crf": 23},
    "High": {"gif_fps": 24, "video_fps": 60, "short_side": 1080,
             "gif_colors": 256, "video_crf": 18},
    "Ultra": {"gif_fps": 30, "video_fps": 60, "short_side": None,
              "gif_colors": 256, "video_crf": 15},
}


# Export options that replace one number of the Quality preset each, so
# the frame rate can drop without the picture being compressed harder
# (and the other way round). 0 or missing means "what the preset says".
FPS_RANGE = (1, 60)
CRF_RANGE = (10, 40)
GIF_COLOR_RANGE = (2, 256)
SHORT_SIDE_RANGE = (120, 4320)


def _override(options: object, key: str, bounds: Tuple[int, int]) -> int:
    """A user-set override clamped to ``bounds``, or 0 for none.

    Settings and project files are hand-editable JSON, so the value can
    be anything.
    """
    value = options.get(key) if isinstance(options, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return 0
    try:
        number = int(float(value))
    except (ValueError, OverflowError):
        return 0
    if number <= 0:
        return 0
    return max(bounds[0], min(bounds[1], number))


def effective_preset(name: str, options: object = None) -> Preset:
    """The preset ``name`` with the export's own overrides applied.

    ``export_fps`` sets the GIF rate and the MP4 cap, ``export_crf`` the
    MP4 compression, ``export_gif_colors`` the GIF palette size and
    ``export_short_side`` the frame's shorter side (never scaled up).
    """
    preset: Preset = dict(PRESETS[name])  # type: ignore[assignment]
    side = _override(options, "export_short_side", SHORT_SIDE_RANGE)
    if side:
        preset["short_side"] = side
    fps = _override(options, "export_fps", FPS_RANGE)
    if fps:
        preset["video_fps"] = fps
        # A GIF frame lasts a whole number of 1/100 s, so 60 fps is
        # written as 50 and plays slow.
        preset["gif_fps"] = min(fps, 50)
    crf = _override(options, "export_crf", CRF_RANGE)
    if crf:
        preset["video_crf"] = crf
    colors = _override(options, "export_gif_colors", GIF_COLOR_RANGE)
    if colors:
        preset["gif_colors"] = colors
    return preset


def fit_short_side(width: int, height: int,
                   short_side: Optional[int]) -> Tuple[int, int]:
    """``(w, h)`` after scaling so the shorter side is at most ``short_side``.

    Never scales up. The longer side follows the ratio, rounded to an
    even number the way ffmpeg's ``-2`` does, so this is the size the
    export's ``scale`` filter produces.
    """
    if not short_side or width <= 0 or height <= 0 or min(width, height) <= short_side:
        return width, height
    if width >= height:
        return max(2, int(width * short_side / height / 2 + 0.5) * 2), short_side
    return short_side, max(2, int(height * short_side / width / 2 + 0.5) * 2)


def export_fps(preset: "str | Preset", source_fps: object = None) -> float:
    """An MP4's frame rate: the source's own, capped by the preset (a
    name or a ``Preset``).

    An unknown or nonsense source rate gives the cap. The export and the
    size estimate both use this, so they agree.
    """
    cap = float((PRESETS[preset] if isinstance(preset, str) else preset)["video_fps"])
    if not isinstance(source_fps, (int, float, str)):
        return cap
    try:
        fps = float(source_fps)
    except ValueError:
        return cap
    return fps if 0 < fps <= cap else cap


def preset_summary(name: str, options: object = None) -> str:
    """One line for the Quality hint: "720p · MP4 up to 30 fps · GIF 15 fps".

    With ``options`` the rates are the ones the export will use.
    """
    p = effective_preset(name, options)
    size = f"{p['short_side']}p" if p["short_side"] else "Source size"
    return f"{size} · MP4 up to {p['video_fps']} fps · GIF {p['gif_fps']} fps"

DOWNLOADS_DIR = Path.home() / "Downloads"

SUPPORTED_VIDEO_EXTENSIONS = (
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv",
    ".gif",  # ffmpeg reads GIFs as input; useful for re-trimming existing GIFs
    ".m4v", ".mpeg", ".mpg", ".ts", ".mts", ".3gp",
)

EXPORT_FORMATS = ["GIF", "MP4"]

# Each platform's domains. A link belongs to a platform when its host is
# one of these or a subdomain of one (www., m., music., old., v., ...);
# see downloader.detect_platform.
SUPPORTED_PLATFORMS = {
    "YouTube":   ["youtube.com", "youtu.be", "youtube-nocookie.com"],
    "Instagram": ["instagram.com"],
    "Bluesky":   ["bsky.app", "bsky.social"],
    "Twitter/X": ["twitter.com", "x.com"],
    "Reddit":    ["reddit.com", "redd.it"],
    "Facebook":  ["facebook.com", "fb.watch", "fb.com"],
}

APP_NAME = "VideoKidnapper"
# Version is owned by `videokidnapper/__init__.py` so pyproject.toml
# (dynamic version) and the runtime agree. Do not hard-code it here.
from videokidnapper import __version__  # noqa: E402
APP_VERSION = __version__
# The Studio layout (media · preview · inspector over a timeline) wants
# room; App shrinks this to fit smaller screens.
WINDOW_SIZE = "1440x900"
MIN_WINDOW_SIZE = (1024, 640)

# Scratch space: partial downloads and screen-recording frames. What is
# left here is cleared on exit (see downloader.cleanup_temp), so nothing
# a project might point at may stay here.
TEMP_DIR = Path.home() / ".videokidnapper_temp"

# Media the app makes for you and keeps: finished downloads, and images
# pasted from the clipboard as stickers. Projects point at these files,
# so the app never deletes anything here. It lives in Downloads, beside
# where exports go by default, because a downloaded video is the user's
# own file: they should be able to find it, keep it or delete it. An
# app-data folder would hide it, and an uninstall would take it along.
MEDIA_DIR = DOWNLOADS_DIR / "VideoKidnapper"

THEME_COLOR = "#1a73e8"

# Caption sizes in TEXT_STYLES are pixels on a 540-line frame. drawtext
# draws in the frame's own pixels, so a fixed 24 was 2% of a 1080p frame
# and under 1% of 4K: unreadable. New captions scale by the short side.
CAPTION_REFERENCE_SIDE = 540


def caption_size(base: int, frame_short_side: int = 0) -> int:
    """A style's font size for a frame whose shorter side is given."""
    if frame_short_side <= CAPTION_REFERENCE_SIDE:
        return int(base)
    return int(round(base * frame_short_side / CAPTION_REFERENCE_SIDE))


TEXT_STYLES = {
    "Subtitle": {
        "position": "bottom_center",
        "fontsize": 24,
        "fontcolor": "white",
        "box": True,
        "boxcolor": "black@0.6",
        "boxborderw": 8,
    },
    "Caption": {
        # The social-media caption look: white text, black outline, no box.
        "position": "bottom_center",
        "fontsize": 28,
        "fontcolor": "white",
        "box": False,
        "borderw": 2,
        "bordercolor": "black",
    },
    "Title": {
        "position": "center",
        "fontsize": 48,
        "fontcolor": "white",
        "box": False,
    },
    "Watermark": {
        "position": "bottom_right",
        "fontsize": 14,
        "fontcolor": "white@0.5",
        "box": False,
    },
    "Custom": {
        "position": "bottom_center",
        "fontsize": 24,
        "fontcolor": "white",
        "box": False,
    },
}

POSITION_MAP = {
    "Bottom Center": "(w-tw)/2:h-th-20",
    "Top Center": "(w-tw)/2:20",
    "Center": "(w-tw)/2:(h-th)/2",
    "Top Left": "20:20",
    "Top Right": "w-tw-20:20",
    "Bottom Left": "20:h-th-20",
    "Bottom Right": "w-tw-20:h-th-20",
}

TEXT_COLORS = {
    "White": "white",
    "Black": "black",
    "Red": "#FF0000",
    "Yellow": "#FFFF00",
    "Cyan": "#00FFFF",
    "Green": "#00FF00",
    "Orange": "#FF8800",
    "Pink": "#FF69B4",
}
