# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Command-line / GUI entry point.

This module lives inside the package so ``pip install videokidnapper``
can register a console script (``videokidnapper = ...cli:main``) that
users invoke as a plain shell command. The repo-root ``main.py`` stays
around as a thin shim so ``python main.py --url ...`` still works after
a ``git clone``.
"""

import argparse
import os
import sys
from pathlib import Path

from videokidnapper.config import CRF_RANGE, FPS_RANGE

# Legacy Windows consoles decode stdout as cp1252, which can't encode
# characters like "→" in progress lines — print() then raises
# UnicodeEncodeError and kills the CLI job (found via the MSIX
# container's attached-pipe console). Degrade to replacement chars
# instead of crashing; harmless everywhere else.
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(errors="replace")
        except Exception:
            pass


def _cli_main(args):
    """Run a single trim/download-and-trim operation without the GUI."""
    from videokidnapper.core.downloader import download_video
    from videokidnapper.core.export_checks import clamp_range, export_output_ok
    from videokidnapper.core.ffmpeg_backend import (
        get_video_info, trim_to_gif, trim_to_video,
    )
    from videokidnapper.utils.file_naming import generate_export_path

    if not args.url and not args.file:
        print("error: --url or --file is required", file=sys.stderr)
        return 2
    gif = args.format.upper() == "GIF"
    if gif and args.audio_only:
        print("error: --audio-only writes an MP3; it cannot be combined with --format GIF",
              file=sys.stderr)
        return 2
    # The editor offers 0.25x to 4x; the encoder would quietly treat 0 or
    # a negative number as normal speed.
    if not 0.25 <= args.speed <= 4.0:
        print("error: --speed must be between 0.25 and 4", file=sys.stderr)
        return 2

    src_path = args.file
    title = None
    if args.url:
        print(f"Downloading {args.url}...", flush=True)
        result = download_video(args.url)
        if result.get("error"):
            print(f"Download failed: {result['error']}", file=sys.stderr)
            return 1
        src_path = result["path"]
        title = result.get("title")

    if not src_path or not Path(src_path).exists():
        print(f"error: file not found: {src_path}", file=sys.stderr)
        return 1

    from videokidnapper.core.ffmpeg.probe import ProbeError
    try:
        info = get_video_info(src_path)
    except ProbeError as exc:
        print(f"error: cannot read {src_path}: {exc}", file=sys.stderr)
        return 1
    duration = float(info.get("duration") or 0.0)
    start = args.start if args.start is not None else 0.0
    end = args.end if args.end is not None else duration
    if duration > 0:
        kept = clamp_range(start, end, duration)
        if kept is None:
            print(f"error: nothing to export between {start}s and {end}s "
                  f"(the video is {duration:.2f}s long)", file=sys.stderr)
            return 2
        start, end = kept
    elif args.end is None or end - start <= 0:
        # Some files (a browser's WebM recording) carry no length. The
        # range cannot be checked against it, but an explicit one can run.
        print("error: this file does not say how long it is; give --start "
              "and an --end after it", file=sys.stderr)
        return 2

    out = args.out
    if not out:
        ext = "gif" if gif else ("mp3" if args.audio_only else "mp4")
        out = str(generate_export_path(
            "cli", ext, source_name=title or Path(src_path).stem))

    options = {
        "speed":         args.speed,
        "rotate":        args.rotate,
        "mute":          args.mute,
        "audio_only":    args.audio_only,
        "aspect_preset": args.aspect,
        "hw_encoder":    args.hw,
        "text_fade":     0.0,
        "export_fps":    args.fps,
        "export_crf":    args.crf,
        "export_short_side": args.height,
        "export_target_mb":  args.max_mb,
    }

    print(f"Encoding {start} to {end} s → {out} ...", flush=True)

    def progress(p, *a):
        pct = int(p * 100)
        print(f"  {pct:3d}%", end="\r", flush=True)

    from videokidnapper.core.ffmpeg.encode import NoVideoTrackError
    try:
        if gif:
            result = trim_to_gif(src_path, start, end, args.quality, out,
                                 progress_callback=progress, options=options)
        else:
            result = trim_to_video(src_path, start, end, args.quality, out,
                                   progress_callback=progress, options=options)
    except NoVideoTrackError as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        return 1
    print()
    if not result:
        print("error: encoding failed", file=sys.stderr)
        return 1
    if not export_output_ok(result, args.audio_only):
        try:
            Path(result).unlink()
        except OSError:
            pass
        print("error: the export came out empty", file=sys.stderr)
        return 1
    print(f"Wrote {result}")
    return 0


def _parse_args(argv):
    p = argparse.ArgumentParser(
        prog="videokidnapper",
        description=(
            "Trim a local file or download+trim a URL. "
            "With no flags, launches the GUI."
        ),
    )
    p.add_argument("--cli", action="store_true", help="Force CLI mode")
    p.add_argument("--url", help="URL to download (YouTube/IG/Bsky/X/Reddit/FB)")
    p.add_argument("--file", help="Local video file to trim")
    p.add_argument("--start", type=float, help="Start time in seconds")
    p.add_argument("--end",   type=float, help="End time in seconds")
    p.add_argument("--out",   help="Output path (auto-generated if omitted)")
    p.add_argument("--format", default="MP4", choices=["MP4", "GIF", "mp4", "gif"])
    p.add_argument("--quality", default="Medium",
                   choices=["Low", "Medium", "High", "Ultra"])
    p.add_argument("--fps", type=int, default=0, choices=range(0, FPS_RANGE[1] + 1),
                   metavar="N", help="Frame rate instead of the quality's own "
                   f"(up to {FPS_RANGE[1]}; an MP4 never goes above its source)")
    p.add_argument("--crf", type=int, default=0,
                   choices=[0, *range(CRF_RANGE[0], CRF_RANGE[1] + 1)], metavar="N",
                   help="MP4 compression instead of the quality's own "
                   f"({CRF_RANGE[0]} to {CRF_RANGE[1]}; higher is smaller and rougher)")
    p.add_argument("--height", type=int, default=0, metavar="N",
                   help="The frame's shorter side instead of the quality's own, "
                   "as in 720 for 720p (never scaled up)")
    p.add_argument("--max-mb", dest="max_mb", type=float, default=0, metavar="N",
                   help="Fit the file to at most N megabytes: the frame size, "
                   "frame rate and compression are chosen to fit, except "
                   "--height and --fps when given")
    p.add_argument("--speed",  type=float, default=1.0)
    p.add_argument("--rotate", type=int, default=0, choices=[0, 90, 180, 270])
    p.add_argument("--mute",   action="store_true")
    p.add_argument("--audio-only", dest="audio_only", action="store_true")
    p.add_argument("--aspect", default="Source",
                   choices=["Source", "1:1", "9:16", "16:9", "4:5", "3:4"])
    p.add_argument("--hw", default="auto", choices=["auto", "off"],
                   help="Hardware encoder preference")
    p.add_argument("--version", action="version",
                   version=_version_string())
    p.add_argument("--selftest", action="store_true",
                   help="Report bundled-capability status (ffmpeg, "
                        "auto-track) and exit; used by packaging CI.")
    return p.parse_args(argv)


def _version_string():
    from videokidnapper import __version__
    return f"videokidnapper {__version__}"


def _selftest():
    """Print bundled-capability status; exit non-zero if a REQUIRED one is
    missing. Auto-track is optional, so its absence is reported but does
    not fail — except in a frozen build, where it SHOULD have been
    bundled, so a frozen build without it is a packaging regression."""
    frozen = getattr(sys, "frozen", False)

    from videokidnapper.utils.ffmpeg_check import check_ffmpeg
    ffmpeg_ok = bool(check_ffmpeg()[0])
    print(f"ffmpeg: {'ok' if ffmpeg_ok else 'MISSING'}")

    from videokidnapper.core.tracker import tracking_available
    track_ok, hint = tracking_available()
    print(f"auto-track: {'ok' if track_ok else 'unavailable'}"
          + ("" if track_ok else f" ({hint})"))
    print(f"frozen: {frozen}")

    failed = False
    if frozen and not track_ok:
        print("FAIL: auto-track should be bundled in a packaged build")
        failed = True
    return 1 if failed else 0


def gui_open_path(argv):
    """The file to open in the GUI when ``argv`` is just one existing file.

    The Linux desktop entry passes the opened file as the only argument,
    and so does Windows for a file dropped on the exe. Those builds have
    no console, so treating it as CLI input exited with no window.
    """
    if len(argv) != 1 or argv[0].startswith("-"):
        return None
    path = Path(argv[0]).expanduser()
    return str(path.resolve()) if path.is_file() else None


def open_in_gui(app, path):
    """Open ``path`` in a started App: a project file as a project, any
    other file as the video to edit."""
    editor = getattr(app, "trim_tab", None)
    if editor is None:
        # The setup page is showing (no ffmpeg yet); there is no editor.
        return False
    from videokidnapper.utils.project_files import PROJECT_EXTENSION
    if Path(path).suffix.lower() == PROJECT_EXTENSION:
        return editor.open_project(path)
    editor._on_file_dropped(path)
    return True


def relaunch_as_new_instance():
    """Make every copy of the app started from this one unpack itself.

    The one-file build runs from a temp folder that is deleted when it
    exits, and passes that folder on in its environment. A copy started
    from here, directly ("Restart now", a portable update) or through the
    Setup installer, took itself for a helper process and used the same
    folder: "Failed to load Python DLL" once it was gone, or files going
    missing while the new copy ran. The app never starts itself as a
    helper, so this is set once, for everything it launches.
    """
    if getattr(sys, "frozen", False):
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"


def main():
    """Entry point for both ``python main.py`` and ``videokidnapper`` script.

    Any CLI argument (including ``--help`` / ``-h`` / ``--version``)
    routes through argparse; a bare launch opens the GUI, and so does a
    single existing file, which the GUI then opens.
    """
    # Before anything can reach the network: a python.org Python on
    # macOS has no certificate store, see utils.certs.
    from videokidnapper.utils.certs import ensure_ca_bundle
    ensure_ca_bundle()
    relaunch_as_new_instance()

    argv = sys.argv[1:]
    initial_path = gui_open_path(argv)
    if argv and initial_path is None:
        args = _parse_args(argv)
        if getattr(args, "selftest", False):
            sys.exit(_selftest())
        sys.exit(_cli_main(args))

    # A crash to the desktop used to leave nothing behind: the Debug log
    # lives in memory. This file survives it; see utils.crash_log.
    from videokidnapper import __version__
    from videokidnapper.utils import crash_log
    crash_log.start(__version__)
    crash_log.install_thread_hook()

    from videokidnapper.app import App
    try:
        app = App()
        if initial_path:
            app.after_idle(open_in_gui, app, initial_path)
        app.mainloop()
    except SystemExit:
        crash_log.finish()
        raise
    except BaseException:
        crash_log.record_exception(*sys.exc_info(), where="the main loop")
        raise
    crash_log.finish()


if __name__ == "__main__":
    main()
