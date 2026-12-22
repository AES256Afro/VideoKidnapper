# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Rough output-size estimates, from the frame size and rate alone.

The Export page replaces these with a measured size once a short sample
has been encoded (``core.size_probe``); Batch and History use them as
they are. Real files vary about two times either way with the picture,
so the constants below are fitted to the middle of real footage.
"""

from typing import Tuple

from videokidnapper.config import effective_preset, export_fps, fit_short_side


def _scaled_resolution(
    preset_name: str, input_width: int, input_height: int,
    options: object = None,
) -> Tuple[int, int]:
    """Return ``(w, h)`` after preset scaling, preserving aspect ratio."""
    return fit_short_side(input_width, input_height,
                          effective_preset(preset_name, options)["short_side"])


def estimate_gif_bytes(
    duration_s: float, preset_name: str,
    input_width: int, input_height: int, options: object = None,
) -> int:
    preset = effective_preset(preset_name, options)
    w, h = _scaled_resolution(preset_name, input_width, input_height, options)
    fps = preset["gif_fps"]
    frames = duration_s * fps
    # Bayer-dithered frames of real footage (phone, screen, social clips,
    # 2026-12-03) ran 0.10 to 0.27 bytes per pixel, about the same at 64
    # and 128 colours: the dither noise, not the palette, sets the size.
    per_frame = w * h * 0.13
    return int(frames * per_frame)


def estimate_mp4_bytes(
    duration_s: float, preset_name: str,
    input_width: int, input_height: int, source_fps: object = None,
    options: object = None,
) -> int:
    preset = effective_preset(preset_name, options)
    w, h = _scaled_resolution(preset_name, input_width, input_height, options)
    # The rate the export uses; the cap alone doubled a 30 fps clip's
    # estimate at High and set off the Discord warning for nothing.
    fps = export_fps(preset, source_fps)
    crf = preset["video_crf"]
    # Bits per pixel halve for every 6 CRF steps. The constant is the
    # median of real footage through libx264 and VideoToolbox
    # (2026-12-03); the old 0.18 came out about three times too big.
    bits_per_pixel = 0.06 * (2 ** ((23 - crf) / 6))
    bitrate_bps = w * h * fps * bits_per_pixel
    audio_bps = 128_000  # AAC 128k
    return int((bitrate_bps + audio_bps) * duration_s / 8)


def estimate_mp3_bytes(duration_s: float) -> int:
    return int(192_000 * duration_s / 8)


def estimate_bytes(
    duration_s: float, preset_name: str, fmt: str,
    input_width: int, input_height: int,
    audio_only: bool = False, source_fps: object = None,
    options: object = None,
) -> int:
    if duration_s <= 0:
        return 0
    if audio_only:
        return estimate_mp3_bytes(duration_s)
    if fmt.upper() == "GIF":
        return estimate_gif_bytes(duration_s, preset_name, input_width, input_height,
                                  options)
    return estimate_mp4_bytes(duration_s, preset_name, input_width, input_height,
                              source_fps, options)


def human_bytes(n: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    size = float(n)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
