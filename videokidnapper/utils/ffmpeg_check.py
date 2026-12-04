# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
import os
import sys
from pathlib import Path


def _bundled_candidates(binary_name):
    """Places a bundled ffmpeg/ffprobe may live, in priority order.

    - Next to the app executable when frozen (PyInstaller). This is how
      the MSIX package ships ffmpeg: PATH inside the MSIX container is
      unreliable (the activation broker does not rebuild it from the
      registry), so PATH-based discovery cannot be the only route.
    - The repo/_MEIPASS-relative ``assets/ffmpeg/bin`` dir — the
      historical location the Setup dialog installs into for source
      checkouts.
    """
    exe = f"{binary_name}.exe" if os.name == "nt" else binary_name
    roots = []
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
    roots.append(Path(__file__).resolve().parent.parent.parent)
    for root in roots:
        yield root / "assets" / "ffmpeg" / "bin" / exe
        yield root / exe


def _which_on_path(binary_name):
    """``binary_name`` from an absolute PATH folder, or ``None``.

    ``shutil.which`` on Windows looks in the current folder before PATH,
    so an ``ffmpeg.exe`` left in Downloads would run when the CLI starts
    there. Relative PATH entries are skipped for the same reason.
    """
    exe = f"{binary_name}.exe" if os.name == "nt" else binary_name
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder or not os.path.isabs(folder):
            continue
        candidate = Path(folder) / exe
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    return None


def _find_binary(binary_name):
    bundled = [c for c in _bundled_candidates(binary_name) if c.exists()]
    # A frozen build trusts its own copy over whatever PATH holds.
    if getattr(sys, "frozen", False) and bundled:
        return bundled[0]
    return _which_on_path(binary_name) or (bundled[0] if bundled else None)


def find_ffmpeg():
    return _find_binary("ffmpeg")


def find_ffprobe():
    return _find_binary("ffprobe")


def check_ffmpeg():
    """Return ``(ffmpeg, ffprobe)`` path strings, or ``(None, None)``.

    Existence on disk is the gate — the same signal the Setup dialog
    uses, so boot and Setup can never disagree (that mismatch trapped
    users on the "Prerequisites Missing" landing while Setup insisted
    everything was installed).

    It used to run ``ffmpeg -version`` too and ignore the answer: a
    windowed PyInstaller build has flaky subprocess stdio, so a probe
    hiccup must not hide a working install. That cost about 40 ms before
    the window appeared for nothing; the encode path surfaces any real
    ffmpeg error.
    """
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe()
    if not (ffmpeg and ffprobe):
        return None, None
    return str(ffmpeg), str(ffprobe)
