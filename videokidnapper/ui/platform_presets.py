# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Platform export presets.

Each preset snaps three existing knobs at once — ``quality`` (PRESETS key),
``format`` (``"MP4"`` or ``"GIF"``), and ``aspect`` (an ASPECT_CHOICES key
from ``export_options``) — to values that fit a specific destination
(YouTube Shorts, Discord free tier, Slack, etc.). Users can still tweak
each knob afterward; the preset is a starting point, not a lock.

The ``None`` entry for ``"Custom"`` means "do not touch the current
selection" — selecting Custom leaves quality/format/aspect alone.
"""

from __future__ import annotations

from typing import Any, Optional, TypedDict


class _PlatformPresetBase(TypedDict):
    quality: str
    format: str
    aspect: str


class PlatformPreset(_PlatformPresetBase, total=False):
    # The upload limit in megabytes. The export is fitted to it
    # (core.fit_size) instead of being encoded at ``quality``.
    target_mb: float
    # Presets the user saved carry the rest of the Export page too.
    export_fps: int
    export_crf: int
    export_gif_colors: int
    export_short_side: int
    audio_only: bool


PLATFORM_PRESETS: dict[str, Optional[PlatformPreset]] = {
    "Custom":             None,
    "YouTube 1080p":      {"quality": "High",   "format": "MP4", "aspect": "16:9"},
    "YouTube Shorts":     {"quality": "High",   "format": "MP4", "aspect": "9:16"},
    "Instagram Reel":     {"quality": "High",   "format": "MP4", "aspect": "9:16"},
    "Instagram Post":     {"quality": "High",   "format": "MP4", "aspect": "1:1"},
    "Instagram Story":    {"quality": "High",   "format": "MP4", "aspect": "9:16"},
    "TikTok":             {"quality": "High",   "format": "MP4", "aspect": "9:16"},
    "Twitter / X":        {"quality": "Medium", "format": "MP4", "aspect": "16:9"},
    "Bluesky":            {"quality": "Medium", "format": "MP4", "aspect": "16:9"},
    "Discord (10 MB)":    {"quality": "Medium", "format": "MP4", "aspect": "Source",
                           "target_mb": 10},
    "Discord Nitro (50 MB)": {"quality": "High", "format": "MP4", "aspect": "Source",
                              "target_mb": 50},
    "Slack GIF":          {"quality": "Low",    "format": "GIF", "aspect": "Source"},
    "Web Embed":          {"quality": "Medium", "format": "MP4", "aspect": "16:9"},
}

PLATFORM_CHOICES: list[str] = list(PLATFORM_PRESETS.keys())

# Discord's limits were 8 and 25 MB when these presets were named; a
# saved choice, a project or a batch row may still say so.
RENAMED = {
    "Discord (8 MB)": "Discord (10 MB)",
    "Discord (25 MB)": "Discord (10 MB)",
}

USER_PRESET_LIMIT = 8
_USER_NUMBERS = ("export_fps", "export_crf", "export_gif_colors", "export_short_side")


def clean_user_preset(data: Any) -> Optional[dict]:
    """One saved preset from settings, or None when it is unusable.

    Settings are hand-editable JSON, so nothing here is trusted.
    """
    from videokidnapper.config import PRESETS

    if not isinstance(data, dict):
        return None
    name = " ".join(str(data.get("name", "")).split())[:24]
    if not name or name in PLATFORM_PRESETS:
        return None
    quality = data.get("quality")
    fmt = data.get("format")
    out: dict = {
        "name": name,
        "quality": quality if quality in PRESETS else "Medium",
        "format": fmt if fmt in ("MP4", "GIF") else "MP4",
        "aspect": str(data.get("aspect") or "Source"),
        "audio_only": bool(data.get("audio_only")),
    }
    for key in _USER_NUMBERS:
        try:
            out[key] = max(0, int(float(data.get(key) or 0)))
        except (TypeError, ValueError):
            out[key] = 0
    try:
        out["target_mb"] = max(0.0, float(data.get("target_mb") or 0))
    except (TypeError, ValueError):
        out["target_mb"] = 0.0
    return out


def user_presets() -> list[dict]:
    """The presets the user saved on the Export page, oldest first."""
    from videokidnapper.utils import settings

    stored = settings.get("user_presets", [])
    seen: set = set()
    out = []
    for item in stored if isinstance(stored, list) else []:
        preset = clean_user_preset(item)
        if preset and preset["name"] not in seen:
            seen.add(preset["name"])
            out.append(preset)
    return out[:USER_PRESET_LIMIT]


def save_user_preset(preset: dict) -> Optional[str]:
    """Add or replace a saved preset. Returns why not, or None when saved."""
    from videokidnapper.utils import settings

    clean = clean_user_preset(preset)
    if clean is None:
        name = " ".join(str((preset or {}).get("name", "")).split())
        return ("That name belongs to a built-in preset." if name in PLATFORM_PRESETS
                else "Give the preset a name.")
    kept = [p for p in user_presets() if p["name"] != clean["name"]]
    if len(kept) >= USER_PRESET_LIMIT:
        return f"{USER_PRESET_LIMIT} presets is the most. Remove one first."
    settings.set("user_presets", kept + [clean])
    return None


def remove_user_preset(name: str) -> None:
    from videokidnapper.utils import settings

    settings.set("user_presets", [p for p in user_presets() if p["name"] != name])


def size_limit_mb(name: str) -> float:
    """``name``'s upload limit in megabytes, 0 when it has none."""
    preset = get_preset(name)
    return float(preset.get("target_mb") or 0) if preset else 0.0


def size_warning(name: str, estimated_bytes: float) -> Optional[str]:
    """What to say when the estimate is over ``name``'s upload limit, else None."""
    limit = size_limit_mb(name)
    if not limit or not estimated_bytes:
        return None
    if estimated_bytes <= limit * 1024 * 1024:
        return None
    site = name.split(" (")[0]
    return (f"Probably over {site}'s {limit:g} MB limit. Choose a shorter part "
            f"or a lower quality.")


def get_preset(name: str) -> Optional[PlatformPreset]:
    """Return the preset dict for ``name``, or ``None`` for Custom / unknown.

    Unknown names resolve to ``None`` instead of raising so a stale
    settings value doesn't crash the app at startup. A preset the user
    saved is found by its name too.
    """
    name = RENAMED.get(name, name)
    if name in PLATFORM_PRESETS:
        return PLATFORM_PRESETS[name]
    for preset in user_presets():
        if preset["name"] == name:
            return preset  # type: ignore[return-value]
    return None
