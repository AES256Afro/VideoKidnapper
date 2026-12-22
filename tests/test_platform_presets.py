# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Platform-preset registry contract.

These presets are referenced by settings (``platform_preset`` key) and by
the TrimTab Platform dropdown, so every entry must resolve to a valid
Quality / Format / aspect triple that the downstream code already
understands — otherwise picking one in the dropdown silently corrupts
the export options.
"""

import pytest

from videokidnapper.config import EXPORT_FORMATS, PRESETS
from videokidnapper.ui.export_options import ASPECT_CHOICES
from videokidnapper.ui.platform_presets import (
    PLATFORM_CHOICES,
    PLATFORM_PRESETS,
    get_preset,
)


def test_custom_is_first_and_noop():
    assert PLATFORM_CHOICES[0] == "Custom"
    assert PLATFORM_PRESETS["Custom"] is None
    assert get_preset("Custom") is None


def test_unknown_preset_returns_none():
    assert get_preset("NotAPreset") is None
    assert get_preset("") is None


@pytest.mark.parametrize("name", [n for n in PLATFORM_CHOICES if n != "Custom"])
def test_preset_fields_are_valid(name):
    preset = get_preset(name)
    assert preset is not None, name
    assert preset["quality"] in PRESETS, f"{name} quality"
    assert preset["format"] in EXPORT_FORMATS, f"{name} format"
    assert preset["aspect"] in ASPECT_CHOICES, f"{name} aspect"


def test_shorts_reels_and_tiktok_are_vertical():
    for name in ("YouTube Shorts", "Instagram Reel", "Instagram Story", "TikTok"):
        assert get_preset(name)["aspect"] == "9:16", name


def test_instagram_post_is_square():
    assert get_preset("Instagram Post")["aspect"] == "1:1"


def test_discord_presets_carry_their_upload_limit():
    # The export is fitted to the limit, so the quality is only what
    # the page falls back to when the limit is switched off.
    assert get_preset("Discord (10 MB)")["target_mb"] == 10
    assert get_preset("Discord Nitro (50 MB)")["target_mb"] == 50
    assert "target_mb" not in get_preset("YouTube 1080p")


def test_old_discord_names_still_resolve():
    # Saved settings, projects and batch rows from before the rename.
    assert get_preset("Discord (8 MB)") is get_preset("Discord (10 MB)")
    assert get_preset("Discord (25 MB)") is get_preset("Discord (10 MB)")


def test_slack_uses_gif():
    assert get_preset("Slack GIF")["format"] == "GIF"


def test_no_duplicate_names():
    assert len(PLATFORM_CHOICES) == len(set(PLATFORM_CHOICES))


def test_discord_presets_warn_when_the_clip_is_too_big():
    from videokidnapper.ui.platform_presets import size_warning

    mb = 1024 * 1024
    assert size_warning("Discord (10 MB)", 14 * mb) == (
        "Probably over Discord's 10 MB limit. Choose a shorter part or a lower quality.")
    assert size_warning("Discord (10 MB)", 7 * mb) is None
    assert "50 MB" in size_warning("Discord Nitro (50 MB)", 60 * mb)
    assert size_warning("YouTube 1080p", 900 * mb) is None
    assert size_warning("Custom", 900 * mb) is None
    assert size_warning("Discord (10 MB)", 0) is None
