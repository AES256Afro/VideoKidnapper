# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Export to a size limit: "at most 10 MB" instead of a quality.

A quality preset fixes the picture and lets the size fall where it may,
so a long clip at "Discord" quality still came out too big to upload.
Here the size is the fixed number. :func:`plan_fit` works out the frame
size, frame rate and (for MP4) bitrate that fit ``export_target_mb``,
keeping any of them the export options pin (``export_short_side``,
``export_fps``). :func:`run_fit` encodes with that plan, reads the real
file size back, and encodes again smaller while the file is over.

An MP4's size follows its bitrate closely, so the first try nearly
always fits. A GIF's size depends on the picture, so it is the retry
loop that makes the limit hold.
"""

import os
from typing import Any, Callable, Dict, List, Optional, Tuple

from videokidnapper.config import PRESETS, fit_short_side

MB = 1024 * 1024
TARGET_MB_RANGE = (0.5, 4000.0)
# Aim a little under: the container adds to what the bitrate predicts,
# and a file one kilobyte over the limit is still refused.
HEADROOM = 0.96
MAX_ATTEMPTS = 4

AUDIO_KBPS = 128
MIN_VIDEO_KBPS = 40
# Bits per pixel per frame. Under the first, libx264 smears motion at
# any frame size, so a smaller frame looks better. Over the second the
# extra bits are not seen (about CRF 17 on ordinary footage).
BPP_ENOUGH = 0.045
BPP_PLENTY = 0.14
# The quality ceiling of a fitted MP4: a short clip that fits easily
# stays this good instead of growing to fill the limit.
CAPPED_CRF = 18

GIF_BYTES_PER_PIXEL = 0.13   # as utils.size_estimator
GIF_MAX_SIDE = 720
GIF_FPS_STEPS = (15, 12, 10, 8)
SIDE_STEPS = (2160, 1440, 1080, 720, 480, 360, 240, 160, 120)


def target_bytes(options: object) -> int:
    """The size limit in bytes from ``export_target_mb``, or 0 for none."""
    value = options.get("export_target_mb") if isinstance(options, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return 0
    try:
        number = float(value)
    except ValueError:
        return 0
    if not number > 0:      # also catches NaN
        return 0
    low, high = TARGET_MB_RANGE
    return int(max(low, min(high, number)) * MB)


def _pinned(options: Dict[str, Any], key: str) -> int:
    try:
        return max(0, int(float(options.get(key) or 0)))
    except (TypeError, ValueError):
        return 0


def _frame(side: int, width: int, height: int, aspect: Optional[float]) -> Tuple[int, int]:
    """The exported frame for a shorter side of ``side``."""
    if aspect:
        short = min(side, min(width, height)) if width and height else side
        return (int(short * aspect), short) if aspect >= 1 else (short, int(short / aspect))
    return fit_short_side(width, height, side)


def _aspect_ratio(options: Dict[str, Any]) -> Optional[float]:
    from videokidnapper.core.ffmpeg.filters import _aspect_target

    name = options.get("aspect_preset")
    if not name or name == "Source" or options.get("crop"):
        return None
    return _aspect_target(name)


def _sides(width: int, height: int, pinned: int, ceiling: int) -> List[int]:
    if pinned:
        return [pinned]
    source = min(width, height) if width and height else ceiling
    top = min(source, ceiling)
    return [top] + [s for s in SIDE_STEPS if s < top]


def plan_fit(fmt: str, duration: float, width: int, height: int,
             source_fps: object, target: int, options: Optional[Dict[str, Any]] = None,
             has_audio: bool = True) -> Dict[str, Any]:
    """Settings that fit ``target`` bytes for ``duration`` seconds of output.

    Returns the option overrides to encode with (``export_short_side``,
    ``export_fps``, and ``export_video_kbps`` for MP4) plus ``fits``:
    False when even the smallest settings are expected to come out over.
    """
    options = options or {}
    duration = max(0.05, float(duration))
    try:
        fps_in = float(source_fps)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        fps_in = 30.0
    if not 0 < fps_in <= 240:
        fps_in = 30.0
    aspect = _aspect_ratio(options)
    pin_side = _pinned(options, "export_short_side")
    pin_fps = _pinned(options, "export_fps")
    budget = target * HEADROOM

    if fmt.upper() == "GIF":
        fps_steps = [pin_fps] if pin_fps else list(GIF_FPS_STEPS)
        best = None
        smallest = None
        for side in _sides(width, height, pin_side, GIF_MAX_SIDE):
            for fps in fps_steps:
                # A choppy large GIF reads worse than a smooth small one.
                if not pin_fps and not pin_side and side >= 360 and fps < 12:
                    continue
                w, h = _frame(side, width, height, aspect)
                rate = min(fps, fps_in, 50)
                size = w * h * rate * duration * GIF_BYTES_PER_PIXEL
                choice = (w * h * rate, {"export_short_side": min(w, h),
                                          "export_fps": int(round(rate)) or 1})
                if smallest is None or choice[0] < smallest[0]:
                    smallest = choice
                if size <= budget and (best is None or choice[0] > best[0]):
                    best = choice
        chosen = best or smallest
        assert chosen is not None
        return {**chosen[1], "fits": best is not None}

    audio = AUDIO_KBPS if has_audio and not options.get("mute") else 0
    # The encoder may spend up to a buffer (one second of bits) over the
    # rate on a clip's opening, which is a lot of a short clip.
    kbps = (budget * 8 / 1000 - audio * duration) / (duration + 0.5)
    fits = kbps >= MIN_VIDEO_KBPS
    kbps = max(MIN_VIDEO_KBPS, kbps)
    sides = _sides(width, height, pin_side, SIDE_STEPS[0])

    def rates_for(side):
        full = min(fps_in, 60.0)
        if pin_fps:
            return [float(pin_fps)]
        if pin_side:
            return [full, 30.0, 24.0, 15.0, 10.0]
        # The frame rate gives way before the frame gets small, but a
        # small frame at a slide-show rate is the last resort.
        if side > 720:
            return [full, 30.0]
        if side == 720:
            return [full, 30.0, 24.0]
        if side > 360:
            return [30.0, 24.0]
        if side > 240:
            return [24.0, 15.0]
        return [15.0, 10.0]

    def candidates():
        for side in sides:
            seen = set()
            for rate in rates_for(side):
                rate = min(rate, fps_in)
                if rate not in seen:
                    seen.add(rate)
                    yield side, rate

    picked = None
    for side, fps in candidates():
        w, h = _frame(side, width, height, aspect)
        picked = (w, h, fps)
        if kbps * 1000 / (w * h * fps) >= BPP_ENOUGH:
            break
    else:
        fits = fits and picked is not None and \
            kbps * 1000 / (picked[0] * picked[1] * picked[2]) >= BPP_ENOUGH / 2
    assert picked is not None
    w, h, fps = picked
    kbps = min(kbps, w * h * fps * BPP_PLENTY / 1000)
    return {"export_short_side": min(w, h), "export_fps": max(1, int(round(fps))),
            "export_video_kbps": max(MIN_VIDEO_KBPS, int(kbps)), "fits": fits}


def describe_plan(plan: Dict[str, Any], fmt: str) -> str:
    """"720p · 24 fps" for the Export page."""
    return f"{plan['export_short_side']}p · {plan['export_fps']} fps"


def fit_options(options: Dict[str, Any], plan: Dict[str, Any]) -> Dict[str, Any]:
    """``options`` for one encode under ``plan``.

    The limit itself is taken out, so the encoder does not start
    fitting again, and so is the graphics card: its encoders each size
    a file their own way, and only libx264's rate control is tested
    against the limit.
    """
    out = {k: v for k, v in options.items() if k != "export_target_mb"}
    out.update({k: v for k, v in plan.items() if k != "fits"})
    out["hw_encoder"] = "off"
    return out


def run_fit(encode: Callable[..., Any], input_path: Any, start: float, end: float,
            preset_name: str, output_path: Any, *, fmt: str,
            options: Dict[str, Any], text_layers: Any = None, image_layers: Any = None,
            progress_callback: Optional[Callable[[float], None]] = None,
            cancel_event: Any = None) -> Any:
    """Encode with ``encode`` (trim_to_video or trim_to_gif) until the
    file is within ``export_target_mb``, at most ``MAX_ATTEMPTS`` times.

    Returns what ``encode`` returns. The last attempt's file is kept
    even when it is still over: the smallest this clip gets is more use
    than nothing, and the caller reports the size.
    """
    from videokidnapper.core.ffmpeg.filters import coerce_speed
    from videokidnapper.core.ffmpeg.probe import get_video_info

    target = target_bytes(options)
    info = get_video_info(input_path) or {}
    duration = max(0.05, (float(end) - float(start)) / coerce_speed(options.get("speed", 1.0)))
    # A quality preset may carry no size (Ultra); the plan always sets one.
    preset_name = preset_name if preset_name in PRESETS else "Medium"
    # First try takes most of the bar; a retry is the exception.
    spans = [(0.0, 0.7), (0.7, 0.85), (0.85, 0.95), (0.95, 1.0)]
    aim = float(target)
    result = None
    tried = None
    for attempt in range(MAX_ATTEMPTS):
        plan = plan_fit(fmt, duration, int(info.get("width") or 0),
                        int(info.get("height") or 0), info.get("fps"), int(aim),
                        options, has_audio=bool(info.get("has_audio", True)))
        if plan == tried:
            break       # nothing smaller left to try
        tried = plan
        lo, hi = spans[min(attempt, len(spans) - 1)]

        def progress(p, lo=lo, hi=hi):
            if progress_callback:
                progress_callback(lo + (hi - lo) * max(0.0, min(1.0, float(p))))

        result = encode(input_path, start, end, preset_name, output_path,
                        text_layers=text_layers, image_layers=image_layers,
                        progress_callback=progress, cancel_event=cancel_event,
                        options=fit_options(options, plan))
        if not result or (cancel_event is not None and cancel_event.is_set()):
            return result
        try:
            size = os.path.getsize(result)
        except OSError:
            return result
        if size <= target:
            break
        # Aim as far under as this try came out over, and a bit more.
        aim = aim * target / size * 0.93
    if progress_callback:
        progress_callback(1.0)
    return result
