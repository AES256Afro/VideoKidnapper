# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Joining multiple clips into one output.

Two public entry points:

- :func:`concat_clips` — lossless ``-c copy`` via ffmpeg's concat
  demuxer. Fast; requires every input to share codec + resolution + fps
  (which our trim pipeline guarantees).
- :func:`concat_clips_with_transition` — drop-in super-set. Delegates
  to :func:`concat_clips` when ``transition="cut"`` (keeps the lossless
  path); otherwise re-encodes via ``filter_complex`` using ``xfade`` for
  video + chained ``acrossfade`` for audio.

The ``xfade`` offset math is cumulative across N clips so a 5-clip
crossfade lines up perfectly: transition k starts at
``sum(durations[0..k-1]) - k * transition_duration``.
"""

import json
import os
import subprocess
import threading

from videokidnapper.config import PRESETS, effective_preset
from videokidnapper.core.ffmpeg.color import OUTPUT_COLOR_ARGS, TAG_WORKING_FILTER
from videokidnapper.core.ffmpeg._internals import (
    _encoder_preference, _encoder_quality_args, _get_ffmpeg, _get_ffprobe,
    _mkstemp_path, _run_kwargs, pick_video_encoder,
    _bitrate_args, _fit_kbps,
)
from videokidnapper.core.ffmpeg.probe import get_video_info


def _wait_for_concat(process, cancel_event, progress_callback):
    """Wait for an ffmpeg concat process without busy-spinning.

    A background thread drains ``stderr`` so a chatty ffmpeg can't fill the
    OS pipe buffer (~64 KB) and deadlock against a parent that never reads
    it. The main thread blocks on ``wait(timeout=...)`` — checking the
    cancel flag and ticking progress between waits instead of pegging a CPU
    core at 100%. Returns ``True`` on clean exit, ``False`` on cancel.
    """
    drain = threading.Thread(
        target=lambda p: [None for _ in iter(p.readline, "")],
        args=(process.stderr,), daemon=True,
    )
    drain.start()
    while True:
        if cancel_event and cancel_event.is_set():
            process.kill()
            process.wait()
            drain.join(timeout=1.0)
            return False
        try:
            process.wait(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if progress_callback:
                progress_callback(0.5)
    drain.join(timeout=1.0)
    return True


def _finish_concat(process, output_path, cancel_event, progress_callback):
    """Wait for a join; the joined file, or None with no half-written file left.

    A stopped or failed join used to leave its partial output on disk.
    """
    ok = _wait_for_concat(process, cancel_event, progress_callback)
    if ok and process.returncode == 0:
        if progress_callback:
            progress_callback(1.0)
        return output_path
    try:
        os.remove(output_path)
    except OSError:
        pass
    return None


# Supported transition kinds for ``concat_clips_with_transition``:
#   - "cut"       : no transition (lossless concat demuxer path)
#   - "fade"      : fade-to-black between clips (xfade transition=fade)
#   - "crossfade" : dissolve blend (xfade transition=dissolve)
#   - "fadeblack" : alias for "fade", explicit in the UI for clarity
#   - "fadewhite" : fade through white between clips
CONCAT_TRANSITIONS = ("cut", "fade", "fadeblack", "fadewhite", "crossfade")


def _xfade_transition_name(kind):
    """Map our UI name to the ffmpeg ``xfade=transition=`` value."""
    return {
        "fade":       "fade",
        "fadeblack":  "fadeblack",
        "fadewhite":  "fadewhite",
        "crossfade":  "dissolve",
    }.get(kind, "fade")


def _probe_clip_duration(path):
    """Return the duration in seconds of an already-encoded clip.

    The picture's length where the file states it, else the file's. The
    transitions are timed on the picture, and each clip's sound is padded
    or cut to it (see ``_build_xfade_filter_complex``).

    Uses ffprobe with a short timeout. Falls back to 0.0 on any error —
    callers should treat 0.0 as "unknown, skip transitions to this clip".
    """
    try:
        result = subprocess.run(
            [
                _get_ffprobe(), "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=duration:format=duration",
                "-of", "json",
                "-i", str(path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            **_run_kwargs(),
        )
        if result.returncode != 0:
            return 0.0
        data = json.loads(result.stdout)
        for entry in [*(data.get("streams") or []), data.get("format") or {}]:
            try:
                value = float(entry.get("duration"))
            except (TypeError, ValueError):
                continue
            if 0 < value < float("inf"):
                return value
        return 0.0
    except (subprocess.TimeoutExpired, ValueError, FileNotFoundError,
            AttributeError):
        return 0.0


def _build_xfade_filter_complex(
    durations, has_audio, transition="fade", duration=0.5,
):
    """Build the ``-filter_complex`` string that joins N clips with transitions.

    xfade requires all inputs share codec / resolution / framerate — which
    our trim pipeline guarantees because every queued clip flows through
    the same preset. The offset for each transition is measured on the
    combined output timeline:

        transition k (between clip k-1 and clip k) starts at
        sum(durations[0..k-1]) - k * transition_duration

    Audio uses ``acrossfade`` chained pairwise. When ``has_audio`` is
    False we emit video-only chains and the caller passes ``-an``.
    """
    n = len(durations)
    if n < 2:
        return "", None, None
    t = max(0.05, float(duration))
    ffmpeg_kind = _xfade_transition_name(transition)

    parts = []
    last_v = "0:v"
    cumulative = 0.0
    for i in range(1, n):
        cumulative += durations[i - 1]
        offset = max(0.0, cumulative - i * t)
        out = f"v{i}" if i < n - 1 else "vout"
        parts.append(
            f"[{last_v}][{i}:v]xfade=transition={ffmpeg_kind}"
            f":duration={t:.3f}:offset={offset:.3f}[{out}]"
        )
        last_v = out

    if has_audio:
        # Each clip's sound is a little shorter than its picture, which
        # is rounded up to a whole frame. Chained as they were, the
        # crossfades pulled the sound earlier at every join (157 ms by
        # the fifth clip at 15 fps). Fit each to its picture first.
        for i, d in enumerate(durations):
            parts.append(
                f"[{i}:a]apad=whole_dur={d:.6f},atrim=end={d:.6f}[af{i}]"
            )
        last_a = "af0"
        for i in range(1, n):
            out = f"a{i}" if i < n - 1 else "aout"
            parts.append(
                f"[{last_a}][af{i}]acrossfade=d={t:.3f}[{out}]"
            )
            last_a = out

    # Label the joined frames as BT.709 limited so ffmpeg 7+ tags the
    # file (it takes tags from the frames, see color.TAG_WORKING_FILTER).
    parts[n - 2] = parts[n - 2].replace("[vout]", "[vjoin]")
    parts.insert(n - 1, f"[vjoin]{TAG_WORKING_FILTER}[vout]")
    filter_complex = ";".join(parts)
    v_map = "[vout]"
    a_map = "[aout]" if has_audio else None
    return filter_complex, v_map, a_map


def concat_clips_with_transition(
    input_paths, output_path, transition="cut", duration=0.5,
    progress_callback=None, cancel_event=None,
    preset_name=None, options=None,
):
    """Concatenate ``input_paths`` using the requested transition kind.

    ``transition="cut"`` → delegates to the existing lossless concat
    demuxer (``-c copy``). Any other value re-encodes via filter_complex
    with xfade + acrossfade. The re-encode path is slower but unavoidable
    — xfade needs decoded frames to blend.

    ``preset_name`` and ``options`` are the clips' own export settings:
    the re-encode then picks the encoder the way the clips did (hardware
    encoding off, Ultra's libx264) and uses the preset's quality. Without
    them it uses Auto at a fixed quality of 20.
    """
    if transition not in CONCAT_TRANSITIONS:
        transition = "cut"
    if transition == "cut" or len(input_paths) < 2:
        return concat_clips(
            input_paths, output_path,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

    durations = [_probe_clip_duration(p) for p in input_paths]
    if any(d <= 0 for d in durations):
        # One or more clips failed probe — safer to fall back to the
        # lossless cut path than emit a filter-graph that ffmpeg rejects.
        return concat_clips(
            input_paths, output_path,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

    # Any clip shorter than the transition can't sustain it — clamp the
    # effective transition duration to half the shortest clip.
    min_dur = min(durations)
    t = max(0.05, min(float(duration), min_dur / 2 - 0.01))

    # Assume audio presence from the first clip (they all share the same
    # source pipeline so this matches the other clips in practice).
    first_info = {}
    try:
        first_info = get_video_info(input_paths[0])
    except Exception:
        first_info = {}
    has_audio = bool(first_info.get("has_audio"))

    filter_complex, v_map, a_map = _build_xfade_filter_complex(
        durations, has_audio, transition=transition, duration=t,
    )
    if not filter_complex:
        return concat_clips(
            input_paths, output_path,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
        )

    encoder = pick_video_encoder(_encoder_preference(preset_name, options))
    crf = (effective_preset(preset_name, options)["video_crf"]
           if preset_name in PRESETS else 20)
    q_args = _encoder_quality_args(encoder, crf)
    fit_kbps = _fit_kbps(options)
    if fit_kbps:
        # A join fitted to a size: the parts were, so the re-encode
        # that adds the transitions has to hold the same rate.
        encoder, q_args = "libx264", _bitrate_args(fit_kbps, 18)

    cmd = [_get_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error"]
    for p in input_paths:
        cmd += ["-i", str(p)]
    cmd += ["-filter_complex", filter_complex]
    cmd += ["-map", v_map]
    if has_audio:
        cmd += ["-map", a_map, "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", encoder, *q_args, *OUTPUT_COLOR_ARGS,
            "-movflags", "+faststart", str(output_path)]

    process = subprocess.Popen(
        cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
        **_run_kwargs(),
    )
    return _finish_concat(process, output_path, cancel_event, progress_callback)


def concat_clips(input_paths, output_path, progress_callback=None, cancel_event=None):
    """Losslessly concatenate `input_paths` using ffmpeg's concat demuxer.

    Only works when every input shares the same codec, resolution, and fps —
    which our trim pipeline guarantees because all clips flow through the
    same preset. If that ever stops being true, switch to the concat filter
    (re-encode path) and drop the ``-c copy``.
    """
    if not input_paths:
        return None
    list_path = _mkstemp_path(".txt")
    try:
        with open(list_path, "w", encoding="utf-8") as fh:
            for p in input_paths:
                # ffmpeg's concat demuxer needs single-quoted paths with any
                # embedded single quotes escaped.
                safe = str(p).replace("\\", "/").replace("'", r"'\''")
                fh.write(f"file '{safe}'\n")

        cmd = [
            _get_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_path),
            "-c", "copy",
            "-movflags", "+faststart",
            str(output_path),
        ]
        process = subprocess.Popen(
            cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            **_run_kwargs(),
        )
        # No accurate progress for copy-only concat — just tick the bar.
        return _finish_concat(process, output_path, cancel_event, progress_callback)
    finally:
        list_path.unlink(missing_ok=True)
