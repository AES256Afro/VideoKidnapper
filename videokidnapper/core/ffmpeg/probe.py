# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Read-only queries against media files: metadata, single frames, waveform.

Nothing in here emits a new video — everything just extracts
information from an existing file. Keeps the encode path (``encode.py``)
free of ffprobe plumbing.
"""

import json
import subprocess
import threading

from videokidnapper.core.ffmpeg._internals import (
    _get_ffmpeg, _get_ffprobe, _run_kwargs,
)
from videokidnapper.utils.coerce import coerce_int


class ProbeError(RuntimeError):
    """ffprobe failed to read the file (missing binary, bad media, timeout)."""


class ProbeUnavailable(ProbeError):
    """ffprobe could not do its job at all (missing, blocked, timed out):
    nothing is known about the file, which may be fine."""


_info_cache = {}
_info_lock = threading.Lock()


def get_video_info(input_path):
    """Return a metadata dict for ``input_path``.

    Raises :class:`ProbeError` with a user-facing message when ffprobe
    can't read the file — callers (TrimTab._load_path, CLI) already
    catch the old generic-Exception path, so this is wire-compatible
    while giving the error funnel something actionable to surface.

    Results are cached per file version (path, size, modification time):
    loading one clip asked ffprobe about it eight times, about 45 ms each,
    from the editor, the preview colour filter, the waveform and the
    export. Each caller gets its own copy.
    """
    import os

    try:
        st = os.stat(input_path)
        key = (os.path.abspath(str(input_path)), st.st_size, st.st_mtime_ns)
    except (OSError, TypeError, ValueError):
        key = None
    if key is not None:
        with _info_lock:
            cached = _info_cache.get(key)
        if cached is not None:
            return dict(cached)
    info = _probe(input_path)
    if key is not None:
        with _info_lock:
            if len(_info_cache) >= 64:
                _info_cache.clear()
            _info_cache[key] = dict(info)
    return info


def _probe(input_path):
    cmd = [
        _get_ffprobe(),
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        # Bare, a relative path such as "-report" was read as an option.
        "-i", str(input_path),
    ]
    # A corrupt file / missing codec / killed process used to land here
    # as a naked JSONDecodeError and propagate to the Tk event loop. Wrap
    # every failure mode in ProbeError with a short, human-readable reason.
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, **_run_kwargs(),
        )
    except FileNotFoundError as exc:
        raise ProbeUnavailable(f"ffprobe not found on PATH: {exc}") from exc
    except OSError as exc:
        # Blocked by antivirus, no permission to run it, and the like.
        raise ProbeUnavailable(f"ffprobe could not run: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProbeUnavailable(
            f"ffprobe timed out after 10s reading {input_path!r}",
        ) from exc
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-1:] or ["(no stderr)"]
        raise ProbeError(
            f"ffprobe exited {result.returncode}: {tail[0]}",
        )
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError(
            f"ffprobe returned non-JSON output for {input_path!r}: {exc}",
        ) from exc
    if not isinstance(data, dict):
        raise ProbeError(f"ffprobe returned no media details for {input_path!r}")
    video_stream = None
    audio_stream = None
    for s in data.get("streams") or []:
        if not isinstance(s, dict):
            continue
        # Embedded cover art (an MP3/M4A thumbnail, a podcast's episode
        # image) is reported as a video stream, and some files list it
        # first. Taking it would describe a 600x600 still instead of the
        # real picture: wrong size for every geometry decision and the
        # wrong colour tags for the colour pipeline.
        if (s.get("codec_type") == "video" and video_stream is None
                and not (s.get("disposition") or {}).get("attached_pic")):
            video_stream = s
        elif s.get("codec_type") == "audio" and audio_stream is None:
            audio_stream = s
    # Some containers/streams (image inputs, certain HLS/live captures)
    # report duration as the literal string "N/A"; float() would raise a
    # naked ValueError that escapes the ProbeError funnel this function
    # promises. Fall back to 0.0 instead.
    try:
        duration = float((data.get("format") or {}).get("duration", 0))
    except (TypeError, ValueError, AttributeError):
        duration = 0.0
    if duration != duration or duration in (float("inf"), float("-inf")):
        duration = 0.0
    # The picture's own length; the file's can be longer when the sound
    # runs on. 0.0 when the container does not say (MKV, WebM).
    try:
        video_duration = float((video_stream or {}).get("duration", 0))
    except (TypeError, ValueError):
        video_duration = 0.0
    if not 0 < video_duration < float("inf"):
        video_duration = 0.0
    width = coerce_int(video_stream.get("width"), 0) if video_stream else 0
    height = coerce_int(video_stream.get("height"), 0) if video_stream else 0
    # Phone footage is usually stored landscape with a Display Matrix
    # telling players to rotate it. ffmpeg honours that on decode (so the
    # preview and the export frames come out portrait), but the raw
    # width/height above describe the stored frame, not the displayed
    # one. Everything downstream that reasons about geometry — aspect
    # presets, the crop tool's clamping, blur fill — was therefore
    # working in the wrong orientation: a 9:16 preset on an already-9:16
    # phone clip computed a crop wider than the frame and ffmpeg
    # produced a mangled 720x1284. Report the displayed dimensions.
    if video_stream and _display_rotation(video_stream) in (90, 270):
        width, height = height, width
    fps_str = video_stream.get("r_frame_rate", "30/1") if video_stream else "30/1"
    try:
        num, den = str(fps_str).split("/")
        fps = float(num) / float(den)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    if not (0 < fps < 1000):
        fps = 30.0
    return {
        "duration": duration,
        "video_duration": video_duration,
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": audio_stream is not None,
        "has_video": video_stream is not None,
        # Colour description of the source, consumed by
        # videokidnapper.core.ffmpeg.color. Absent or "unknown" values
        # are normal (plenty of files are untagged) and handled there.
        "pix_fmt": _stream_str(video_stream, "pix_fmt"),
        "color_range": _stream_str(video_stream, "color_range"),
        "color_space": _stream_str(video_stream, "color_space"),
        "color_transfer": _stream_str(video_stream, "color_transfer"),
        "color_primaries": _stream_str(video_stream, "color_primaries"),
    }


def _stream_str(stream, key):
    """``stream[key]`` as a lower-case string, or ``""`` when absent."""
    if not stream:
        return ""
    value = stream.get(key)
    return str(value).strip().lower() if value is not None else ""


def _display_rotation(stream):
    """Rotation ffmpeg will apply on decode, normalised to 0/90/180/270.

    Modern files carry it as Display Matrix side data; older ones as a
    ``rotate`` stream tag (ffmpeg >= 5 ignores the tag, but ffprobe still
    reports it and some players honour it, so it is checked second).
    Anything unparseable counts as no rotation.
    """
    rotation = None
    for side in stream.get("side_data_list") or []:
        if not isinstance(side, dict):
            continue
        if side.get("side_data_type") == "Display Matrix" and "rotation" in side:
            rotation = side["rotation"]
            break
    if rotation is None:
        rotation = (stream.get("tags") or {}).get("rotate")
    try:
        return int(round(float(rotation))) % 360 if rotation is not None else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def extract_frame(input_path, timestamp_seconds, max_height=None):
    """Pull a single frame at ``timestamp_seconds`` (sent as PPM).

    Used by the preview cache and thumbnail strip. Returns a PIL
    ``Image`` or ``None`` on failure. No exception on missing frames —
    the caller just shows a placeholder.

    ``max_height`` scales the frame down inside ffmpeg (never up), for
    thumbnails: a 4K frame is 25 MB decoded, a filmstrip cell a few KB.
    """
    from PIL import Image
    import io

    # Six decimals: at 29.97 fps, three put -ss past the frame's start
    # about half the time, so frame stepping skipped and repeated frames.
    cmd = [
        _get_ffmpeg(),
        "-ss", f"{_last_frame_clamp(input_path, timestamp_seconds):.6f}",
        "-i", str(input_path),
        "-vframes", "1",
    ]
    vf = preview_color_filter(input_path)
    if max_height:
        shrink = f"scale=-2:'min({int(max_height)},ih)':flags=bilinear"
        vf = f"{vf},{shrink}" if vf else shrink
    if vf:
        cmd += ["-vf", vf]
    cmd += [
        "-f", "image2pipe",
        # PPM, not PNG: the frame is decoded again at once, and PNG's
        # compression cost 25 to 35% of every scrubbed frame.
        "-vcodec", "ppm",
        "-",
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=10, **_run_kwargs())
    if (result.returncode != 0 or not result.stdout) and vf:
        from videokidnapper.core.ffmpeg import color
        if color.uses_tonemap(vf) and color.disable_tonemap():
            # zscale rejected the HDR conversion on this ffmpeg build;
            # show the frame with the plain conversion instead of none.
            _preview_filter_cache.clear()
            return extract_frame(input_path, timestamp_seconds, max_height)
    if result.returncode != 0 or not result.stdout:
        return None
    return Image.open(io.BytesIO(result.stdout))


def _last_frame_clamp(input_path, timestamp_seconds):
    """``timestamp_seconds``, held no later than the last frame's start.

    ``-ss`` returns the first frame at or after the time, so a seek past
    the last frame's start (Whole video, End here, stepping to the end)
    came back empty and the preview kept showing the previous frame.
    """
    import math

    t = max(0.0, float(timestamp_seconds))
    try:
        info = get_video_info(input_path)
    except Exception:
        return t
    end = info.get("video_duration") or info.get("duration") or 0.0
    fps = info.get("fps") or 0.0
    if end <= 0 or fps <= 0:
        return t
    # Floored, so rounding to six decimals cannot land past the frame.
    last_start = math.floor(max(0.0, end - 1.0 / fps) * 1e6) / 1e6
    return min(t, last_start)


def extract_waveform(input_path, buckets=400, duration=None):
    """Return a list of ``buckets`` RMS amplitudes in [0, 1].

    Streams mono s16le PCM from ffmpeg at 4 kHz, then buckets by window.
    Empty list if the file has no audio or ffmpeg fails.
    """
    try:
        info = get_video_info(input_path)
    except Exception:
        return []
    if not info.get("has_audio"):
        return []
    duration = duration or info["duration"]
    if duration <= 0:
        return []

    sample_rate = 4000
    cmd = [
        _get_ffmpeg(),
        "-i", str(input_path),
        "-ac", "1",
        "-ar", str(sample_rate),
        "-f", "s16le",
        "-loglevel", "error",
        "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=60, **_run_kwargs())
    except Exception:
        return []
    if result.returncode != 0 or not result.stdout:
        return []

    # Bucketed against the timeline's length, not the audio's: 2 s of
    # sound under an 8 s video was stretched across the whole timeline.
    return _peaks(result.stdout, buckets,
                  total_samples=int(round(duration * sample_rate)))


def _peaks(raw, buckets, total_samples=None):
    """Peak level per bucket of signed 16-bit little-endian samples.

    ``array`` plus the built-in ``max``/``min`` keep the scan in C. The
    old per-sample generator took seconds for an hour of audio (14
    million samples at 4 kHz) on the thread that feeds the timeline.

    ``total_samples`` is how many samples the buckets span; buckets past
    the end of ``raw`` are silent and samples past it are left out.
    Defaults to the length of ``raw``.
    """
    import sys
    from array import array

    samples = array("h")
    samples.frombytes(raw[: len(raw) - len(raw) % 2])
    if sys.byteorder != "little":
        samples.byteswap()
    if total_samples is None:
        total_samples = len(samples)
    if total_samples < buckets:
        return []
    window = total_samples // buckets
    peaks = []
    for i in range(buckets):
        chunk = samples[i * window:(i + 1) * window]
        if not chunk:
            peaks.append(0.0)
            continue
        # -32768 has no positive twin in 16 bits; the min() caps it.
        peak = max(max(chunk), -min(chunk)) / 32767.0
        peaks.append(min(1.0, peak))
    return peaks


_preview_filter_cache = {}


def preview_color_filter(input_path):
    """The colour chain the preview decodes ``input_path`` through.

    The export's colour normalisation plus an RGB conversion with the
    right matrix (see ``core.ffmpeg.color``), so the preview shows the
    colours the export will have. HDR phone footage in particular used
    to preview as flat and dark as it exported. Cached per file version:
    scrubbing asks for this on every frame, and a probe per frame would
    double the cost of each one. Returns ``None`` if the file can't be
    probed, and the caller decodes the old way.
    """
    import os

    from videokidnapper.core.ffmpeg.color import preview_filter

    try:
        st = os.stat(input_path)
        key = (str(input_path), st.st_mtime_ns, st.st_size)
    except OSError:
        return None
    if key in _preview_filter_cache:
        return _preview_filter_cache[key]
    try:
        vf = preview_filter(get_video_info(input_path))
    except Exception:
        vf = None
    if len(_preview_filter_cache) > 64:
        _preview_filter_cache.clear()
    _preview_filter_cache[key] = vf
    return vf
