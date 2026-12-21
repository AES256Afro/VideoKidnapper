# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""High-level encode entry points.

Each function in this module produces a new output file:

- :func:`trim_to_video` — MP4 / MP3 from a trim range, with text layers,
  image overlays, color grade, speed change, rotate, crop, etc.
- :func:`trim_to_gif` — GIF via the ``palettegen`` + ``paletteuse`` two
  pass (better color than single-pass gif encoding).
- :func:`frames_to_video` / :func:`frames_to_gif` — turn a directory
  of PNG frames into a video / GIF. Used by the screen-record flow.

The actual filter-graph construction lives in :mod:`filters`; this
module's job is just to wire filters + options into an ffmpeg argv and
manage the subprocess lifecycle (progress parsing, cancellation, exit
codes).
"""

import subprocess
from pathlib import Path

from videokidnapper.config import effective_preset, export_fps
from videokidnapper.core import fit_size
from videokidnapper.core.ffmpeg._internals import (
    _bitrate_args, _encoder_preference, _encoder_quality_args, _fit_kbps, _get_ffmpeg,
    _log_ffmpeg_failure, _mkstemp_path, _parse_progress, _run_kwargs,
    pick_video_encoder, was_cancelled,
)
from videokidnapper.core.ffmpeg import color as _color
from videokidnapper.core.ffmpeg.color import OUTPUT_COLOR_ARGS, TAG_WORKING_FILTER
from videokidnapper.core.ffmpeg.filters import (
    _assemble_video_filters, _build_audio_speed, _build_even_size,
    _build_final_scale, _build_image_overlay_chain, _build_palettegen_filter,
    _build_paletteuse_filter, _build_scale_filter, _gif_loop_flag,
    coerce_speed,
)
from videokidnapper.core.ffmpeg.layer_timing import layers_for_range
from videokidnapper.core.ffmpeg.probe import get_video_info
from videokidnapper.utils.animated_media import (
    cleanup_transcode, resolve_overlay_inputs,
)


# ---------------------------------------------------------------------------
# Trim entry points — the app's primary export paths
# ---------------------------------------------------------------------------

class NoVideoTrackError(ValueError):
    """The source has sound but no picture, and a video export was asked for."""


def _ts(seconds):
    """A time for ffmpeg's argv. ``str()`` writes 1e-05, which it rejects."""
    return f"{float(seconds):.6f}"


def _video_rate(preset, source_fps):
    """The MP4 frame rate: the source's own, capped by the preset.

    MP4s were written at the GIF rate (15 fps at Medium), so a 30 fps
    clip lost every other frame and looked choppy next to the preview.
    An unknown or nonsense source rate falls back to the cap.
    """
    return f"{export_fps(preset, source_fps):.3f}".rstrip("0").rstrip(".")


def _output_duration(start, end, speed):
    """How long the exported file is: the range, sped up or slowed down.

    The speed change (``setpts``/``atempo``) runs before the output's
    ``-t``, so ``-t`` measures the output. Given the range length instead,
    a 2x export ran on past the end of the range and a 0.5x export
    stopped halfway through it.
    """
    return max(0.001, (end - start) / coerce_speed(speed))


def _palette_pass(cmd, duration, progress_callback, cancel_event):
    """Run a GIF's first pass (palettegen) with progress and Stop.

    It used to be a blocking ``subprocess.run`` with a 180 s timeout: Stop
    did nothing until the pass finished, and a long or high-resolution
    GIF hit the timeout and failed with a raw TimeoutExpired. Its share
    of the progress bar is the first 30 %.

    Returns ``(returncode, stderr tail)``. A failure used to be left for
    the second pass, which then read the empty palette file and was
    explained as a damaged video, whatever the real cause.
    """
    def progress(p):
        if progress_callback:
            progress_callback(p * 0.3)

    process = subprocess.Popen(
        cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", **_run_kwargs(),
    )
    tail = _parse_progress(process, duration, progress, cancel_event)
    process.wait()
    return process.returncode, tail


def _palette_failed(cmd, palette_path, returncode, tail, cancel_event):
    """True when the first pass left no usable palette; logs why."""
    if was_cancelled(cancel_event):
        return True
    try:
        empty = Path(palette_path).stat().st_size == 0
    except OSError:
        empty = True
    if returncode == 0 and not empty:
        return False
    _log_ffmpeg_failure(cmd, returncode, tail)
    return True


def _discard(path):
    """Remove what a failed or cancelled ffmpeg left at ``path``."""
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def trim_to_video(input_path, start, end, preset_name, output_path,
                  text_layers=None, image_layers=None,
                  progress_callback=None, cancel_event=None,
                  options=None):
    options = options or {}
    if fit_size.target_bytes(options) and not options.get("audio_only"):
        return fit_size.run_fit(
            trim_to_video, input_path, start, end, preset_name, output_path,
            fmt="MP4", options=options, text_layers=text_layers,
            image_layers=image_layers, progress_callback=progress_callback,
            cancel_event=cancel_event)
    info = get_video_info(input_path)
    preset = effective_preset(preset_name, options)

    audio_only = bool(options.get("audio_only"))
    mute_audio = bool(options.get("mute"))
    speed = coerce_speed(options.get("speed", 1.0))
    out_duration = _output_duration(start, end, speed)

    if audio_only:
        cmd = [
            _get_ffmpeg(), "-y",
            "-ss", _ts(start),
            "-i", str(input_path),
            "-t", _ts(out_duration),
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
        ]
        audio_tempo = _build_audio_speed(speed)
        if audio_tempo:
            cmd += ["-filter:a", audio_tempo]
        cmd += [str(output_path)]
        process = subprocess.Popen(
            cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            **_run_kwargs(),
        )
        tail = _parse_progress(process, out_duration, progress_callback, cancel_event)
        process.wait()
        if process.returncode != 0:
            # A user Stop kills ffmpeg (rc -9); that is not a failure
            # worth dumping a full error report for.
            if not was_cancelled(cancel_event):
                _log_ffmpeg_failure(cmd, process.returncode, tail)
            _discard(output_path)
            return None
        return output_path

    if not info.get("has_video", True):
        raise NoVideoTrackError(
            "This file has sound but no picture. Turn on Audio only to "
            "export it as an MP3.")

    # Layers are timed on the source clock; ffmpeg's filters run on the
    # output clock (see core.ffmpeg.layer_timing). New names, so the
    # tone-map retry below starts again from the caller's layers.
    timed_text = layers_for_range(text_layers, start, end, speed)
    valid_images = layers_for_range(
        [L for L in (image_layers or []) if (L or {}).get("path")],
        start, end, speed,
    )

    # If there are image overlays we switch from -vf to -filter_complex
    # and add one -i per image. The existing video filter chain becomes
    # the first stage; the overlay chain composes on top of its output,
    # and the final downscale runs last, after the overlays.
    filters = _assemble_video_filters(preset_name, info, timed_text, options)
    # An odd-sized frame (a manual crop with no downscale after it) would
    # make the encoder refuse the whole export.
    even_size = _build_even_size(preset_name, info, options)

    fit_kbps = _fit_kbps(options)
    encoder = "libx264" if fit_kbps else pick_video_encoder(
        _encoder_preference(preset_name, options))
    cmd = [
        _get_ffmpeg(), "-y",
        "-ss", _ts(start),
        "-i", str(input_path),
    ]
    # Image overlay inputs land after the main video input. They're NOT
    # -ss'd because an overlay has no timeline of its own — ffmpeg loops
    # it and the per-layer enable='between(t,...)' decides when it shows.
    #
    # The loop flag differs by source. `-loop 1` is an image2-demuxer
    # option that holds one still frame; handing it a .gif makes ffmpeg
    # abort with "Option loop not found." before writing a frame, which
    # is how animated stickers silently killed exports. Animated sources
    # need `-stream_loop -1` instead, and animated WebP additionally
    # needs transcoding because ffmpeg cannot decode it. resolve_overlay_
    # inputs() sorts all of that out; see utils/animated_media.py.
    #
    # The overlay chain is built first: when it comes out empty, the
    # images are not added as inputs at all. Unmapped, an extra input
    # could be the stream ffmpeg picks as "the" video.
    overlay_chain = final_label = None
    if valid_images:
        overlay_chain, final_label, _inputs = _build_image_overlay_chain(
            valid_images, base_label="vbase", video_dur=out_duration,
        )
    if not overlay_chain:
        valid_images = []
    overlay_media, overlay_temps = resolve_overlay_inputs(valid_images)
    for media in overlay_media:
        cmd += media.input_args() + ["-i", media.path]

    cmd += [
        "-t", _ts(out_duration),
        "-r", _video_rate(preset, info.get("fps")),
        "-c:v", encoder,
    ]
    cmd += (_bitrate_args(fit_kbps, fit_size.CAPPED_CRF) if fit_kbps
            else _encoder_quality_args(encoder, preset["video_crf"]))
    # 8-bit BT.709 limited range, stated explicitly: plays everywhere,
    # and no player has to guess the colour from the frame size.
    cmd += list(OUTPUT_COLOR_ARGS)

    if mute_audio or not info.get("has_audio"):
        cmd += ["-an"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
        audio_tempo = _build_audio_speed(speed)
        if audio_tempo:
            cmd += ["-filter:a", audio_tempo]

    if valid_images:
        # filter_complex path: pipe the video chain into a labelled
        # output, overlay each image on top, then downscale. Overlays go
        # BEFORE the scale so a sticker's size and dragged position are
        # in the same layout-frame pixels the preview uses. After the
        # scale (the old order) a sticker came out up to 4x larger
        # relative to the frame at the Low preset.
        pre_scale = _assemble_video_filters(
            preset_name, info, timed_text, options, include_scale=False,
        )
        final_scale = _build_final_scale(preset_name, info, options)
        base_chain = ",".join(pre_scale) if pre_scale else "null"
        fc = f"[0:v]{base_chain}[vbase];{overlay_chain}"
        # Final scale, then label the frames as the working colour
        # space (see the -vf branch below for why).
        tail = [f for f in (final_scale, even_size) if f]
        fc += f";[{final_label}]{','.join(tail + [TAG_WORKING_FILTER])}[vout]"
        cmd += [
            "-filter_complex", fc,
            "-map", "[vout]",
        ]
        # Explicitly map audio from input 0 (optional — ``?`` lets
        # ffmpeg skip when the source has no audio).
        cmd += ["-map", "0:a?"]
    else:
        # Label the frames as BT.709 limited. ffmpeg 7 and later take the
        # file's colour tags from the frames and ignore -colorspace and
        # friends when the frames say "unspecified", which left SDR
        # exports untagged. The output flags stay for older versions.
        tail = [even_size] if even_size else []
        cmd += ["-vf", ",".join(filters + tail + [TAG_WORKING_FILTER])]
    cmd += ["-movflags", "+faststart", str(output_path)]

    retry = False
    try:
        process = subprocess.Popen(
            cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            **_run_kwargs(),
        )
        tail = _parse_progress(process, out_duration, progress_callback, cancel_event)
        process.wait()
        if process.returncode != 0:
            # A user Stop kills ffmpeg (rc -9); that is not a failure
            # worth dumping a full error report for.
            if not was_cancelled(cancel_event):
                _log_ffmpeg_failure(cmd, process.returncode, tail)
                if _color.uses_tonemap(cmd) and _color.disable_tonemap():
                    # This ffmpeg's zscale rejected the HDR conversion.
                    # Export again with the plain conversion rather
                    # than hand the user nothing.
                    retry = True
            if not retry:
                _discard(output_path)
                return None
        else:
            return output_path
    finally:
        # Any WebP sticker we transcoded to a temp GIF. ffmpeg has read
        # it by now (success, failure, or cancel), so it always goes.
        for temp_path in overlay_temps:
            cleanup_transcode(temp_path)
    return trim_to_video(
        input_path, start, end, preset_name, output_path,
        text_layers=text_layers, image_layers=image_layers,
        progress_callback=progress_callback, cancel_event=cancel_event,
        options=options,
    )


def trim_to_gif(input_path, start, end, preset_name, output_path,
                text_layers=None, image_layers=None,
                progress_callback=None, cancel_event=None,
                options=None):
    options = options or {}
    if fit_size.target_bytes(options):
        return fit_size.run_fit(
            trim_to_gif, input_path, start, end, preset_name, output_path,
            fmt="GIF", options=options, text_layers=text_layers,
            image_layers=image_layers, progress_callback=progress_callback,
            cancel_event=cancel_event)
    info = get_video_info(input_path)
    preset = effective_preset(preset_name, options)
    speed = coerce_speed(options.get("speed", 1.0))
    out_duration = _output_duration(start, end, speed)

    # Image overlays → filter_complex. The GIF two-pass (palettegen +
    # paletteuse) already does a ton of filter-graph wrangling, and
    # threading overlays through both passes cleanly while keeping
    # stream indices straight is fiddly. Shortcut: encode an
    # intermediate MP4 with the overlays baked in, then palette-pass
    # that. Costs an extra libx264 pass (~1-2× the GIF encode time) but
    # keeps the code simple and overlay quality good because the
    # dominant quality loss in GIFs is the palette reduction, not a
    # single extra lossy pass before it.
    valid_images = [L for L in (image_layers or []) if (L or {}).get("path")]
    if valid_images:
        intermediate = _mkstemp_path(".mp4")

        def intermediate_progress(p):
            if progress_callback:
                # Intermediate encode gets the first half of the bar.
                progress_callback(p * 0.5)

        try:
            mp4_options = dict(options)
            # Force libx264 for the intermediate — the final GIF is
            # palette-reduced anyway, so HW encoder speed > quality.
            mp4_options["hw_encoder"] = "off"
            # A fitted GIF's plan has no bitrate; one left in the options
            # by a caller would starve the intermediate.
            mp4_options.pop("export_video_kbps", None)
            result = trim_to_video(
                str(input_path), start, end, preset_name, str(intermediate),
                text_layers=text_layers,
                image_layers=image_layers,
                progress_callback=intermediate_progress,
                cancel_event=cancel_event,
                options=mp4_options,
            )
            if not result or (cancel_event and cancel_event.is_set()):
                return None

            # Now GIF-encode the intermediate. Re-invoke trim_to_gif
            # without image_layers and pointing at the new input. Text
            # layers are already baked in, so skip them too. The
            # intermediate is already sped up, so it is out_duration
            # long and the GIF pass runs at normal speed.
            def gif_half_progress(p):
                if progress_callback:
                    progress_callback(0.5 + p * 0.5)

            return trim_to_gif(
                str(intermediate),
                start=0.0,
                end=out_duration,
                preset_name=preset_name,
                output_path=output_path,
                text_layers=None,
                image_layers=None,
                progress_callback=gif_half_progress,
                cancel_event=cancel_event,
                options={k: v for k, v in options.items()
                         if k not in (
                             "aspect_preset", "crop", "rotate", "speed",
                             # The intermediate MP4 already baked these in;
                             # keeping them would double-apply the eq= color
                             # grade (and re-run the text fade) on the GIF pass.
                             "color_brightness", "color_contrast",
                             "color_saturation", "color_gamma", "text_fade",
                         )},
            )
        finally:
            intermediate.unlink(missing_ok=True)

    if not info.get("has_video", True):
        raise NoVideoTrackError("This file has sound but no picture, so it cannot become a GIF.")

    filters = _assemble_video_filters(
        preset_name, info, layers_for_range(text_layers, start, end, speed),
        options, include_scale=False,
    )
    # The GIF rate is taken after the speed change. Taken before it, a
    # 0.5x GIF kept half the frames and played at half the rate.
    filters.append(f"fps={preset['gif_fps']}")
    # Label the frames with their real colour space before the final
    # scale, which is where ffmpeg converts to RGB for the palette.
    # Untagged video was otherwise converted with the SD matrix,
    # shifting every hue.
    filters.append(TAG_WORKING_FILTER)
    final_scale = _build_final_scale(preset_name, info, options)
    if final_scale:
        filters.append(final_scale)
    else:
        # No scale to do the RGB conversion: the one ffmpeg inserts for
        # palettegen ignores the tag above, and an untagged HD source
        # came out 3 levels brighter. Convert explicitly instead.
        filters.append(_color.rgb_filter("bgra"))
    filter_str = ",".join(filters)

    palettegen = _build_palettegen_filter(
        preset["gif_colors"], options.get("gif_stats_mode", "full"))
    paletteuse = _build_paletteuse_filter(options.get("gif_dither", "bayer"))

    palette_path = _mkstemp_path(".png")
    try:
        cmd1 = [
            _get_ffmpeg(), "-y",
            "-ss", _ts(start),
            "-i", str(input_path),
            "-t", _ts(out_duration),
            "-vf", f"{filter_str},{palettegen}",
            str(palette_path),
        ]
        rc, tail = _palette_pass(cmd1, out_duration, progress_callback, cancel_event)
        if _palette_failed(cmd1, palette_path, rc, tail, cancel_event):
            if was_cancelled(cancel_event) or not (
                    _color.uses_tonemap(filter_str) and _color.disable_tonemap()):
                return None
            # zscale rejected the HDR conversion: retry below with the
            # plain conversion, as for the second pass.
        else:
            if progress_callback:
                progress_callback(0.3)

            cmd2 = [
                _get_ffmpeg(), "-y",
                "-ss", _ts(start),
                "-i", str(input_path),
                "-i", str(palette_path),
                "-t", _ts(out_duration),
                "-lavfi", f"{filter_str} [x]; [x][1:v] {paletteuse}",
                "-loop", str(_gif_loop_flag(options.get("gif_loop", 0))),
                str(output_path),
            ]
            process = subprocess.Popen(
                cmd2, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                **_run_kwargs(),
            )

            def gif_progress(p):
                if progress_callback:
                    progress_callback(0.3 + p * 0.7)

            tail = _parse_progress(process, out_duration, gif_progress, cancel_event)
            process.wait()
            if process.returncode != 0:
                # A user Stop kills ffmpeg (rc -9); that is not a failure
                # worth dumping a full error report for.
                if was_cancelled(cancel_event):
                    _discard(output_path)
                    return None
                _log_ffmpeg_failure(cmd2, process.returncode, tail)
                if not (_color.uses_tonemap(filter_str) and _color.disable_tonemap()):
                    _discard(output_path)
                    return None
                # This ffmpeg's zscale rejected the HDR conversion: retry
                # with the plain conversion (see color.disable_tonemap).
            else:
                return output_path
    finally:
        palette_path.unlink(missing_ok=True)
    return trim_to_gif(
        input_path, start, end, preset_name, output_path,
        text_layers=text_layers, image_layers=image_layers,
        progress_callback=progress_callback, cancel_event=cancel_event,
        options=options,
    )


# ---------------------------------------------------------------------------
# Frame-directory helpers (screen-record export path)
# ---------------------------------------------------------------------------

def frames_to_video(frame_dir, fps, preset_name, output_path,
                    progress_callback=None, cancel_event=None):
    preset = effective_preset(preset_name)
    frame_dir = Path(frame_dir)
    frames = sorted(frame_dir.glob("frame_*.png"))
    if not frames:
        return None

    duration = len(frames) / fps

    filters = []
    scale = _build_scale_filter(preset_name)
    if scale:
        filters.append(scale)
    # Screen frames are RGB. Convert with the HD matrix and say so;
    # the default conversion used the SD matrix, which players showing
    # HD video then decoded with the HD one, shifting every colour.
    filters.append("scale=out_color_matrix=bt709:out_range=tv")
    filters.append(TAG_WORKING_FILTER)

    cmd = [
        _get_ffmpeg(), "-y",
        "-framerate", str(fps),
        "-i", str(frame_dir / "frame_%06d.png"),
        "-r", _video_rate(preset, fps),
        "-c:v", "libx264",
        "-crf", str(preset["video_crf"]),
        "-preset", "medium",
        *OUTPUT_COLOR_ARGS,
    ]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    cmd += ["-movflags", "+faststart", str(output_path)]

    process = subprocess.Popen(
        cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
        **_run_kwargs(),
    )
    tail = _parse_progress(process, duration, progress_callback, cancel_event)
    process.wait()
    if process.returncode != 0:
        # A user Stop kills ffmpeg (rc -9); that is not a failure
        # worth dumping a full error report for.
        if not was_cancelled(cancel_event):
            _log_ffmpeg_failure(cmd, process.returncode, tail)
        return None
    return output_path


def frames_to_gif(frame_dir, fps, preset_name, output_path,
                  progress_callback=None, cancel_event=None,
                  options=None):
    preset = effective_preset(preset_name, options)
    frame_dir = Path(frame_dir)
    frames = sorted(frame_dir.glob("frame_*.png"))
    if not frames:
        return None

    duration = len(frames) / fps
    options = options or {}
    palette_path = _mkstemp_path(".png")

    filters = [f"fps={preset['gif_fps']}"]
    scale = _build_scale_filter(preset_name)
    if scale:
        filters.append(scale)
    filter_str = ",".join(filters)

    palettegen = _build_palettegen_filter(
        preset["gif_colors"], options.get("gif_stats_mode", "full"))
    paletteuse = _build_paletteuse_filter(options.get("gif_dither", "bayer"))

    try:
        cmd1 = [
            _get_ffmpeg(), "-y",
            "-framerate", str(fps),
            "-i", str(frame_dir / "frame_%06d.png"),
            "-vf", f"{filter_str},{palettegen}",
            str(palette_path),
        ]
        rc, tail = _palette_pass(cmd1, duration, progress_callback, cancel_event)
        if _palette_failed(cmd1, palette_path, rc, tail, cancel_event):
            return None

        if progress_callback:
            progress_callback(0.3)

        cmd2 = [
            _get_ffmpeg(), "-y",
            "-framerate", str(fps),
            "-i", str(frame_dir / "frame_%06d.png"),
            "-i", str(palette_path),
            "-lavfi", f"{filter_str} [x]; [x][1:v] {paletteuse}",
            "-loop", str(_gif_loop_flag(options.get("gif_loop", 0))),
            str(output_path),
        ]
        process = subprocess.Popen(
            cmd2, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            **_run_kwargs(),
        )

        def gif_progress(p):
            if progress_callback:
                progress_callback(0.3 + p * 0.7)

        tail = _parse_progress(process, duration, gif_progress, cancel_event)
        process.wait()
        if process.returncode != 0:
            # A user Stop kills ffmpeg (rc -9); that is not a failure
            # worth dumping a full error report for.
            if not was_cancelled(cancel_event):
                _log_ffmpeg_failure(cmd2, process.returncode, tail)
            return None
        return output_path
    finally:
        palette_path.unlink(missing_ok=True)
