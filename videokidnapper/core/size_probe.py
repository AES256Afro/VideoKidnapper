# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Measure an export's size by encoding a short sample of it.

The formula in ``utils.size_estimator`` knows the frame size and rate but
not the picture: a talking head and confetti at the same preset differ
several times over, and the hardware encoders size files their own way.
Encoding a few seconds with the export's own function, encoder and
options, then scaling by length, measures all of that.
"""

import os
import tempfile
from typing import Optional, Sequence, Tuple

from videokidnapper.config import TEMP_DIR

# Three 2 s samples spread over what is exported. On real footage
# (2026-12-03) one sample from the middle missed a clip's quiet or busy
# stretches by up to 37%; three were within 5% for MP4 and mostly within
# 5% for GIF (one clip +16%). 1 s GIF samples ran up to 23% high. A
# selection no longer than the samples together is encoded whole, so its
# number is the file's real size.
SAMPLE_SECONDS = 2.0
SAMPLE_POINTS = (1 / 6, 3 / 6, 5 / 6)


def sample_windows(ranges: Sequence[Tuple[float, float]],
                   ) -> Tuple[Tuple[float, float], ...]:
    """The stretches to encode, spread over all the ranges in order."""
    spans = [(float(s), float(e)) for s, e in ranges if float(e) > float(s)]
    total = sum(e - s for s, e in spans)
    if not spans:
        return ()
    length = SAMPLE_SECONDS
    if total <= length * len(SAMPLE_POINTS):
        return tuple((round(s, 3), round(e, 3)) for s, e in spans)
    windows = []
    for point in SAMPLE_POINTS:
        offset = point * total
        for s, e in spans:
            if offset <= e - s:
                break
            offset -= e - s
        half = min(length, e - s) / 2
        mid = min(max(s + offset, s + half), e - half)
        windows.append((round(mid - half, 3), round(mid + half, 3)))
    return tuple(windows)


def measure_bytes_per_second(input_path, windows, preset_name, fmt,
                             text_layers=None, image_layers=None,
                             options=None, cancel_event=None) -> Optional[float]:
    """Encode each window of the source as the export would and return
    the output's bytes per second of source. ``None`` when it cannot be
    measured (stopped, failed, empty); the caller keeps the formula."""
    total_bytes = 0
    total_seconds = 0.0
    for start, end in windows:
        if cancel_event is not None and cancel_event.is_set():
            return None
        size = _encode_sample(input_path, start, end, preset_name, fmt,
                              text_layers, image_layers, options, cancel_event)
        if size is None:
            return None
        total_bytes += size
        total_seconds += end - start
    return total_bytes / total_seconds if total_seconds > 0 else None


def _encode_sample(input_path, start, end, preset_name, fmt, text_layers,
                   image_layers, options, cancel_event) -> Optional[int]:
    # Imported here: the backend pulls in ffmpeg discovery, which the
    # formula-only callers (batch, history) never need.
    from videokidnapper.core.ffmpeg_backend import trim_to_gif, trim_to_video

    if end <= start:
        return None
    is_gif = fmt.upper() == "GIF"
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    fd, out = tempfile.mkstemp(prefix="size-sample-",
                               suffix=".gif" if is_gif else ".mp4",
                               dir=TEMP_DIR)
    os.close(fd)
    result = None
    try:
        encode = trim_to_gif if is_gif else trim_to_video
        # A sample is measured at the settings as they stand; fitted to
        # the limit, two seconds would say nothing about the whole clip.
        sample_options = {k: v for k, v in dict(options or {}).items()
                          if k != "export_target_mb"}
        result = encode(input_path, start, end, preset_name, out,
                        text_layers=text_layers, image_layers=image_layers,
                        options=sample_options,
                        cancel_event=cancel_event)
        if not result or (cancel_event is not None and cancel_event.is_set()):
            return None
        size = os.path.getsize(result)
        return size if size > 0 else None
    except Exception:
        return None
    finally:
        for path in {out, str(result or out)}:
            try:
                os.remove(path)
            except OSError:
                pass
