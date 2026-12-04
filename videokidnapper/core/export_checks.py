# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Checks shared by every export path: the editor, batch export and the CLI.

They lived in ``ui/trim_tab.py``, where the CLI could not use them
without importing Tk, so the CLI checked nothing.
"""

from pathlib import Path

from videokidnapper.core.ffmpeg.probe import ProbeUnavailable
from videokidnapper.core.ffmpeg_backend import get_video_info

# Shortest selection or saved range: the gap the timeline keeps between
# the in and out edges, and RangeStore's minimum.
MIN_SELECTION_S = 0.05


def clamp_range(start, end, duration):
    """``(start, end)`` limited to ``[0, duration]``, or None if too little
    of it is left to export.

    A project relinked to a shorter video kept its old selection and saved
    ranges, some of them wholly past the new end.
    """
    start = max(0.0, min(float(start), duration))
    end = max(start, min(float(end), duration))
    if end - start < MIN_SELECTION_S:
        return None
    return start, end


def export_output_ok(path, audio_only=False):
    """True when an export produced something playable.

    ffmpeg exits cleanly when a range holds no frames (an empty selection,
    a saved range past the end of the video) and leaves a stub behind: a
    few hundred bytes with no streams, or a millisecond of sound and no
    picture. That used to be reported as a successful export.

    Callers delete the file when this is False, so False means the probe
    saw no usable stream or could not parse the file. When ffprobe could
    not run at all (a timeout on a slow drive, blocked by antivirus) the
    file is kept: unchecked, not empty.
    """
    try:
        if Path(path).stat().st_size <= 0:
            return False
        info = get_video_info(path)
    except ProbeUnavailable:
        return True
    except Exception:  # noqa: BLE001 - unreadable output is a failed export
        return False
    if audio_only:
        return bool(info.get("has_audio")) and info.get("duration", 0) > 0
    return bool(info.get("has_video", True))
