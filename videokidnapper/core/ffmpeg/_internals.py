# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Cross-module private helpers shared by the ffmpeg subpackage.

- Binary resolution + cached paths (``_get_ffmpeg``, ``_get_ffprobe``).
- Windows ``Popen`` flags to hide the console window.
- Hardware encoder detection (``pick_video_encoder``) + quality args.
- Progress-stream parser and failure logger.

These are kept in one small file rather than scattered across modules
so every other submodule has exactly one import-site for "how do I
actually run ffmpeg". The previous ffmpeg_backend.py mixed these with
public API in a 1200-line wall of text.
"""

import os
import re
import subprocess
import sys
import tempfile
import threading
from collections import deque
from pathlib import Path

from videokidnapper.utils.ffmpeg_check import find_ffmpeg, find_ffprobe


def _mkstemp_path(suffix):
    """Create a closed, empty temp file and return its Path.

    ``tempfile.mktemp`` (the old approach) only reserved a *name*, so two
    concurrent exports — reachable since the Batch Export tab — could race
    to the same path. ``mkstemp`` creates the file atomically; ffmpeg's
    ``-y`` overwrites it happily. Callers own cleanup (``try/finally`` +
    ``unlink(missing_ok=True)``).
    """
    fd, name = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return Path(name)


# Module-level caches — lazy so import time stays cheap.
_ffmpeg = None
_ffprobe = None
_hw_encoders_cache = None


# Priority list: NVENC first (fastest on NVIDIA), then QSV (Intel),
# VideoToolbox (macOS), AMF (AMD). libx264 is the universal fallback.
_HW_H264_ENCODERS = ["h264_nvenc", "h264_qsv", "h264_videotoolbox", "h264_amf"]


# ---------------------------------------------------------------------------
# Binary paths
# ---------------------------------------------------------------------------

def _get_ffmpeg():
    global _ffmpeg
    if _ffmpeg is None:
        _ffmpeg = str(find_ffmpeg())
    return _ffmpeg


def _get_ffprobe():
    global _ffprobe
    if _ffprobe is None:
        _ffprobe = str(find_ffprobe())
    return _ffprobe


def _run_kwargs():
    """Hide the console window on Windows when we Popen ffmpeg."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


# ---------------------------------------------------------------------------
# Hardware encoder detection
# ---------------------------------------------------------------------------

def _probe_encoder(encoder):
    """Try a 0.1s dummy encode to confirm the encoder works on this hardware.

    Listing in ``ffmpeg -encoders`` means the binary was *built* with support
    — it does not mean the runtime can use it. NVENC, for example, shows up
    on any ffmpeg build with NVIDIA's SDK linked in, but fails at encoder
    init with ``CUDA_ERROR_NO_DEVICE`` on machines without an NVIDIA GPU.
    """
    try:
        cmd = [
            _get_ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=black:s=64x36:d=0.1:r=10",
            "-c:v", encoder,
            "-f", "null", "-",
        ]
        result = subprocess.run(
            cmd, capture_output=True, timeout=6, **_run_kwargs(),
        )
        return result.returncode == 0
    except Exception:
        return False


def detect_hardware_encoders():
    """Return the list of H.264 HW encoders that are ACTUALLY usable here."""
    global _hw_encoders_cache
    if _hw_encoders_cache is not None:
        return _hw_encoders_cache
    try:
        result = subprocess.run(
            [_get_ffmpeg(), "-hide_banner", "-encoders"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8,
            **_run_kwargs(),
        )
        out = result.stdout + result.stderr
    except Exception:
        out = ""
    listed = [enc for enc in _HW_H264_ENCODERS if enc in out]
    working = [enc for enc in listed if _probe_encoder(enc)]
    _hw_encoders_cache = working
    return working


def pick_video_encoder(preference="auto"):
    """Decide which encoder to pass to ``-c:v``.

    ``preference``:
      - ``"off"`` → always libx264
      - ``"auto"`` → first available HW encoder, or libx264
      - any other string → that encoder, if detected; else libx264
    """
    if preference == "off":
        return "libx264"
    encoders = detect_hardware_encoders()
    if preference == "auto":
        return encoders[0] if encoders else "libx264"
    if preference in encoders:
        return preference
    return "libx264"


def _encoder_preference(preset_name, options):
    """Encoder preference for an export: ``"auto"`` means speed, mostly.

    Ultra is the "keep it as close to the source as possible" preset, and
    there the hardware encoders fall short: on grainy footage macOS's
    VideoToolbox measured SSIM 0.907 against libx264's 0.969 at the same
    preset. So Auto picks libx264 for Ultra. An encoder the user chose
    by name is always honoured.

    Here rather than in encode.py so the clip join can share it.
    """
    preference = (options or {}).get("hw_encoder", "auto")
    if preset_name == "Ultra" and preference == "auto":
        return "off"
    return preference


def _bitrate_args(kbps, crf):
    """libx264 flags for an export fitted to a size (core.fit_size).

    Capped CRF: the picture is as good as ``crf`` where the bitrate
    allows and the rate never runs past ``kbps``, so a clip that fits
    easily is not padded out to the limit.
    """
    kbps = max(1, int(kbps))
    return ["-crf", str(crf), "-maxrate", f"{kbps}k", "-bufsize", f"{kbps}k",
            "-preset", "medium"]


def _fit_kbps(options):
    """The video bitrate a fitted export was planned at, or 0."""
    try:
        return max(0, int(float((options or {}).get("export_video_kbps") or 0)))
    except (TypeError, ValueError):
        return 0


def _encoder_quality_args(encoder, crf):
    """Map a CRF target to the right quality flag for the chosen encoder."""
    if encoder == "libx264":
        return ["-crf", str(crf), "-preset", "medium"]
    if encoder in ("h264_nvenc", "h264_amf"):
        # NVENC/AMF use `-cq` for constant quality; scale roughly 1:1 with CRF.
        return ["-cq", str(crf), "-preset", "p4"] if encoder == "h264_nvenc" \
               else ["-quality", "balanced"]
    if encoder == "h264_qsv":
        return ["-global_quality", str(crf), "-preset", "medium"]
    if encoder == "h264_videotoolbox":
        # VT doesn't take CRF; approximate via quality 0-100 (higher = better).
        q = max(10, min(100, 100 - crf * 2))
        return ["-q:v", str(q)]
    return ["-crf", str(crf)]


# ---------------------------------------------------------------------------
# Progress parsing + failure logging
# ---------------------------------------------------------------------------

_PROGRESS_RE = re.compile(r"time=(\d+):(\d+):(\d+)\.(\d+)")


def was_cancelled(cancel_event):
    """True when the caller asked to stop — used to suppress error logging.

    A cancelled encode exits non-zero (SIGKILL → rc -9), which is
    indistinguishable from a real failure at the return-code level.
    Without this check every user-initiated Stop dumped a full ffmpeg
    failure report into the Debug tab.
    """
    return bool(cancel_event is not None and cancel_event.is_set())


def _kill_on_cancel(process, cancel_event, done, poll_s=0.1):
    """Watchdog: kill ``process`` as soon as ``cancel_event`` is set.

    The stderr reader below blocks in ``readline()``, so it can only
    notice a cancel when ffmpeg happens to emit another line. ffmpeg
    that has stalled — a network source that stopped responding, a
    filter chain grinding on a single frame — emits nothing, and Stop
    then hung until the process moved on by itself. Polling from a
    separate thread makes cancellation independent of ffmpeg's output.

    ``done`` is set by the reader when stderr closes, so a normal encode
    doesn't pay the poll interval on the way out.
    """
    while not done.is_set():
        if cancel_event.wait(poll_s):
            try:
                process.kill()
            except OSError:
                pass  # already gone
            return
        if process.poll() is not None:
            return


def _parse_progress(process, duration, callback, cancel_event):
    """Stream ffmpeg's stderr, tracking progress and buffering diagnostic lines.

    Returns the tail of non-progress stderr output so callers can surface
    the actual error message when the process exits non-zero.
    """
    tail = deque(maxlen=40)
    watchdog = None
    done = threading.Event()
    if cancel_event is not None:
        watchdog = threading.Thread(
            target=_kill_on_cancel,
            args=(process, cancel_event, done),
            daemon=True,
        )
        watchdog.start()

    try:
        for line in iter(process.stderr.readline, ""):
            stripped = line.rstrip()
            # Fast path: react immediately when a line does arrive,
            # rather than waiting for the watchdog's next poll.
            if cancel_event is not None and cancel_event.is_set():
                process.kill()
                return "\n".join(tail)
            match = _PROGRESS_RE.search(stripped)
            if match and callback and duration > 0:
                h, m, s, cs = (int(match.group(i)) for i in (1, 2, 3, 4))
                current = h * 3600 + m * 60 + s + cs / 100
                callback(min(current / duration, 1.0))
            elif stripped:
                tail.append(stripped)
        return "\n".join(tail)
    except BaseException:
        # A progress callback that raises (its dialog already gone, say)
        # would otherwise leave ffmpeg running with nobody draining its
        # stderr; once the pipe fills it blocks forever, holding the
        # output file open.
        try:
            process.kill()
        except OSError:
            pass
        raise
    finally:
        done.set()
        if watchdog is not None:
            watchdog.join(timeout=1.0)


# The last failure's plain-words reason, per thread: each export runs on
# its own worker, and the editor asks right after a clip fails.
_last_failure = threading.local()

# What ffmpeg says when it fails (lower-cased), and what to tell a person.
_FAILURE_ADVICE = (
    (("no space left on device", "disk full"),
     "The drive is full. Free some space, or pick another Save to folder."),
    (("permission denied", "access is denied"),
     "Windows wouldn't let it save there. Pick another Save to folder, or "
     "close the file if another program has it open."),
    (("no such file or directory",),
     "A file it needed has gone: the video, a sticker, or the Save to "
     "folder. Check they are still there."),
    (("invalid data found when processing input", "moov atom not found"),
     "The video seems damaged or only partly downloaded. Try getting it "
     "again."),
    (("cannot allocate memory", "out of memory"),
     "The computer ran out of memory. Close other programs, or pick a "
     "lower quality."),
    (("nvenc", "_qsv", "_amf", "videotoolbox"),
     "The graphics card's encoder failed. Turn off hardware encoding in "
     "Export, More options, and export again."),
    (("not divisible by 2",),
     "The picture's width or height is odd. Change the crop slightly and "
     "export again."),
)


def explain_ffmpeg_failure(stderr_tail):
    """Plain words for why ffmpeg failed and what to try, from its output."""
    text = (stderr_tail or "").lower()
    for needles, advice in _FAILURE_ADVICE:
        if any(n in text for n in needles):
            return advice
    return "ffmpeg stopped with an error. Settings › Debug log has the details."


def take_failure_advice():
    """The reason the last ffmpeg run on this thread failed, once; or None."""
    advice = getattr(_last_failure, "advice", None)
    _last_failure.advice = None
    return advice


def _log_ffmpeg_failure(cmd, returncode, stderr_tail):
    """Print ffmpeg's actual error to stderr (which the Debug tab captures)."""
    _last_failure.advice = explain_ffmpeg_failure(stderr_tail)
    try:
        print(f"ffmpeg failed (rc={returncode})", file=sys.stderr)
        # Only the last portion of the command — full argv can be huge with filters.
        short_cmd = " ".join(str(a) for a in cmd[:3]) + "  [...]  " + str(cmd[-1])
        print(f"  cmd: {short_cmd}", file=sys.stderr)
        if stderr_tail:
            for line in stderr_tail.splitlines()[-12:]:
                print(f"  {line}", file=sys.stderr)
    except Exception:
        pass


_drawtext_modern_cache = None


def drawtext_is_modern():
    """True when this ffmpeg's drawtext uses the 6.1+ text layout.

    ffmpeg 6.1 rewrote drawtext (HarfBuzz shaping, ``text_align`` /
    ``y_align``) and changed how multi-line text is spaced: lines now
    advance by the font's own line height, where 6.0 and earlier
    advanced by the ink height of the tallest glyph. The preview must
    copy whichever one will render the export, and the new options are
    the reliable way to tell them apart. Defaults to modern when ffmpeg
    can't be asked, as current builds are.
    """
    global _drawtext_modern_cache
    if _drawtext_modern_cache is not None:
        return _drawtext_modern_cache
    try:
        result = subprocess.run(
            [_get_ffmpeg(), "-hide_banner", "-h", "filter=drawtext"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8, **_run_kwargs(),
        )
        out = (result.stdout or "") + (result.stderr or "")
        modern = "y_align" in out if "drawtext" in out.lower() else True
    except Exception:
        modern = True
    _drawtext_modern_cache = modern
    return modern
