# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Detect + install prerequisites: FFmpeg, Python packages, updates.

Install helpers run in the caller's thread so the dialog can show progress.
Nothing here raises — all errors flow back as ``(ok, message)`` tuples so the
UI can display them next to the relevant row.
"""

import base64
import importlib
import hashlib
import hmac
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path


# Current Windows essentials build and its publisher-provided digest.
_FFMPEG_WIN_URL = (
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
)
_FFMPEG_WIN_SHA256_URL = _FFMPEG_WIN_URL + ".sha256"
FFMPEG_DOWNLOAD_SOURCE = "gyan.dev (official Windows FFmpeg builds)"

# macOS: the same static builds the notarized .dmg bundles (see
# .github/workflows/macos.yml). The publisher does not post checksums,
# so the digests are pinned here for one release tag and were computed
# from the published files. Bumping the tag means re-pinning all four.
_FFMPEG_MAC_TAG = "b6.1.1"
_FFMPEG_MAC_BASE = (
    "https://github.com/eugeneware/ffmpeg-static/releases/download/"
    + _FFMPEG_MAC_TAG
)
_FFMPEG_MAC_SHA256 = {
    ("arm64", "ffmpeg"):  "a90e3db6a3fd35f6074b013f948b1aa45b31c6375489d39e572bea3f18336584",
    ("arm64", "ffprobe"): "bb2db6f5d8cef919da12fbf592119a987202a8c060a886f3cab091f9cab90b64",
    ("x64", "ffmpeg"):    "ebdddc936f61e14049a2d4b549a412b8a40deeff6540e58a9f2a2da9e6b18894",
    ("x64", "ffprobe"):   "fa3add0ce901f7241abe0dfc0155d958fc834aca3f8ce61f87cc712ae669c1e0",
}
FFMPEG_DOWNLOAD_SOURCE_MAC = (
    f"eugeneware/ffmpeg-static {_FFMPEG_MAC_TAG} on GitHub "
    "(the build the Mac app bundles)"
)


def can_auto_install_ffmpeg():
    """True where the app can fetch a verified FFmpeg itself."""
    return sys.platform in ("win32", "darwin")


def ffmpeg_download_source():
    """Where FFmpeg comes from on this platform, for the consent text."""
    if sys.platform == "darwin":
        return FFMPEG_DOWNLOAD_SOURCE_MAC
    return FFMPEG_DOWNLOAD_SOURCE


def _mac_arch():
    """Asset suffix for this Mac: ``arm64`` or ``x64``, else ``None``."""
    import platform
    machine = platform.machine().lower()
    if machine == "arm64":
        return "arm64"
    if machine in ("x86_64", "amd64"):
        return "x64"
    return None


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

REQUIRED_PACKAGES = [
    # (import name, display name, description, optional?)
    ("customtkinter", "customtkinter", "UI framework",           False),
    ("PIL",           "Pillow",        "Image processing",       False),
    ("yt_dlp",        "yt-dlp",        "Video downloads",        False),
    ("mss",           "mss",           "Screen recording",       False),
    ("tkinterdnd2",   "tkinterdnd2",   "Drag-and-drop (optional)", True),
]


def check_python_package(import_name):
    try:
        mod = importlib.import_module(import_name)
        version = getattr(mod, "__version__", None) or getattr(mod, "VERSION", "installed")
        return {"installed": True, "version": str(version)}
    except ImportError:
        return {"installed": False, "version": None}


def check_ffmpeg():
    """Delegates to the existing detector; returns same shape as others."""
    from videokidnapper.utils.ffmpeg_check import find_ffmpeg, find_ffprobe
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe()
    return {
        "installed": bool(ffmpeg and ffprobe),
        "path":      str(ffmpeg) if ffmpeg else None,
        "probe":     str(ffprobe) if ffprobe else None,
    }


def check_all():
    """Run every check and return a uniform dict keyed by display name."""
    results = {"FFmpeg": check_ffmpeg()}
    for import_name, display, desc, optional in REQUIRED_PACKAGES:
        status = check_python_package(import_name)
        status["optional"] = optional
        status["description"] = desc
        results[display] = status
    results["FFmpeg"]["optional"] = False
    results["FFmpeg"]["description"] = "Video/GIF encoding"
    return results


def has_any_missing(required_only=True):
    results = check_all()
    for name, info in results.items():
        if info.get("optional") and required_only:
            continue
        if not info.get("installed"):
            return True
    return False


# ---------------------------------------------------------------------------
# FFmpeg portable installer (Windows-first, falls back to terminal guidance)
# ---------------------------------------------------------------------------

def install_ffmpeg_portable(dest_dir, progress_cb=None):
    """Download a verified FFmpeg into ``dest_dir``; ``(ok, message)``.

    Windows: the gyan.dev essentials archive, checked against the
    publisher's SHA-256. macOS: the static builds the Mac app bundles,
    checked against digests pinned in this file. Linux: not automatic;
    the message names the package manager.
    """
    if sys.platform == "darwin":
        return _install_ffmpeg_macos(Path(dest_dir), progress_cb)
    if sys.platform != "win32":
        return False, (
            "Automatic install is not available on this system. Install "
            "FFmpeg with your package manager (for example "
            "`sudo apt-get install ffmpeg`) and relaunch."
        )

    dest_dir = Path(dest_dir)
    zip_path = None
    try:
        if progress_cb:
            progress_cb(0.01, "Fetching the publisher checksum...")
        expected = _fetch_expected_sha256(_FFMPEG_WIN_SHA256_URL)

        fd, temp_name = tempfile.mkstemp(suffix="-ffmpeg.zip")
        os.close(fd)
        zip_path = Path(temp_name)
        actual = _download_with_sha256(_FFMPEG_WIN_URL, zip_path, progress_cb)
        if not hmac.compare_digest(actual, expected):
            return False, (
                "FFmpeg download failed its SHA-256 integrity check. "
                "Nothing was installed. Please retry."
            )

        if progress_cb:
            progress_cb(0.92, "Verified. Preparing ffmpeg.exe and ffprobe.exe...")

        dest_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".videokidnapper-ffmpeg-", dir=dest_dir,
        ) as staging:
            staged = _extract_ffmpeg_binaries(zip_path, Path(staging))
            _install_staged_binaries(staged, dest_dir)

        if progress_cb:
            progress_cb(1.0, "FFmpeg verified and installed")
        return True, f"Verified SHA-256 and installed to {dest_dir}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        if zip_path is not None:
            zip_path.unlink(missing_ok=True)


_MACHO_MAGICS = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")  # 64-bit, universal


def _install_ffmpeg_macos(dest_dir, progress_cb=None):
    arch = _mac_arch()
    if arch is None:
        return False, "Unrecognised Mac architecture; run `brew install ffmpeg`."
    staged = {}
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".videokidnapper-ffmpeg-", dir=dest_dir,
        ) as staging:
            for i, name in enumerate(("ffmpeg", "ffprobe")):
                expected = _FFMPEG_MAC_SHA256[(arch, name)]
                target = Path(staging) / name

                def note(p, _text, i=i, name=name):
                    if progress_cb:
                        progress_cb(0.02 + (i + p) * 0.45,
                                    f"Downloading {name}... {int(p * 100)}%")

                actual = _download_with_sha256(
                    f"{_FFMPEG_MAC_BASE}/{name}-darwin-{arch}", target,
                    progress_cb=lambda p, text, note=note: note(
                        max(0.0, (p - 0.05) / 0.84), text),
                )
                if not hmac.compare_digest(actual, expected):
                    return False, (
                        f"{name} failed its SHA-256 integrity check. "
                        "Nothing was installed. Please retry."
                    )
                with open(target, "rb") as fh:
                    magic = fh.read(4)
                if magic not in _MACHO_MAGICS or target.stat().st_size < 1024 * 1024:
                    return False, f"Downloaded {name} is not a Mac executable."
                os.chmod(target, 0o755)
                staged[name] = target
            if progress_cb:
                progress_cb(0.95, "Verified. Installing ffmpeg and ffprobe...")
            _install_staged_binaries(staged, dest_dir)
        if progress_cb:
            progress_cb(1.0, "FFmpeg verified and installed")
        return True, f"Verified SHA-256 and installed to {dest_dir}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _parse_sha256(text):
    """Return the first SHA-256 digest in publisher checksum text."""
    match = re.search(r"(?i)(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", text or "")
    if not match:
        raise ValueError("Publisher checksum response did not contain SHA-256")
    return match.group(0).lower()


def _fetch_expected_sha256(url):
    from videokidnapper.utils.certs import ssl_context
    request = urllib.request.Request(
        url, headers={"User-Agent": "VideoKidnapper prerequisite installer"},
    )
    with urllib.request.urlopen(request, timeout=15, context=ssl_context()) as response:
        return _parse_sha256(response.read(4096).decode("ascii", errors="replace"))


def _download_with_sha256(url, target, progress_cb=None):
    from videokidnapper.utils.certs import ssl_context
    request = urllib.request.Request(
        url, headers={"User-Agent": "VideoKidnapper prerequisite installer"},
    )
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=30, context=ssl_context()) as response, \
            open(target, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        downloaded = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            digest.update(chunk)
            downloaded += len(chunk)
            if progress_cb and total > 0:
                frac = min(1.0, downloaded / total)
                progress_cb(
                    0.05 + frac * 0.84,
                    f"Downloading FFmpeg... {int(frac * 100)}%",
                )
    return digest.hexdigest()


def _extract_ffmpeg_binaries(archive, staging_dir):
    """Extract only the two required PE files into a private directory."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    wanted = {"ffmpeg.exe", "ffprobe.exe"}
    found = {}
    with zipfile.ZipFile(archive, "r") as zf:
        for member in zf.infolist():
            name = os.path.basename(member.filename).lower()
            if name not in wanted or name in found:
                continue
            target = staging_dir / name
            with zf.open(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if target.stat().st_size < 1024 * 1024:
                raise ValueError(f"Archive contained an invalid {name}")
            with open(target, "rb") as executable:
                if executable.read(2) != b"MZ":
                    raise ValueError(f"Archive contained an invalid {name}")
            found[name] = target
    missing = wanted.difference(found)
    if missing:
        raise ValueError("Archive was missing: " + ", ".join(sorted(missing)))
    return found


def _install_staged_binaries(staged, dest_dir):
    """Replace the required binaries as one recoverable transaction."""
    dest_dir = Path(dest_dir)
    backups = {}
    installed = []
    try:
        for name in sorted(staged):
            target = dest_dir / name
            if not target.exists():
                continue
            fd, backup_name = tempfile.mkstemp(
                prefix=f".{name}.", suffix=".previous", dir=dest_dir,
            )
            os.close(fd)
            Path(backup_name).unlink()
            backup = Path(backup_name)
            os.replace(target, backup)
            backups[name] = backup
        for name in sorted(staged):
            os.replace(staged[name], dest_dir / name)
            installed.append(name)
    except Exception:
        for name in installed:
            try:
                (dest_dir / name).unlink(missing_ok=True)
            except OSError:
                pass
        for name, backup in backups.items():
            if backup.exists():
                os.replace(backup, dest_dir / name)
        raise
    else:
        for backup in backups.values():
            backup.unlink(missing_ok=True)


def default_ffmpeg_install_dir():
    """A directory ``ffmpeg_check`` will find again on the next launch.

    Frozen builds must NOT use ``videokidnapper.__file__`` — that lives in
    PyInstaller's per-run temp extraction dir, so anything installed there
    evaporates on restart. The resolver checks next to the executable for
    frozen apps, so install there instead.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "assets" / "ffmpeg" / "bin"
    import videokidnapper
    return Path(videokidnapper.__file__).resolve().parent.parent / "assets" / "ffmpeg" / "bin"


# ---------------------------------------------------------------------------
# pip installs
# ---------------------------------------------------------------------------

def in_virtualenv():
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def pip_command(package, user=True, upgrade=False):
    """The pip argv for ``package``. ``--user`` is left out in a virtualenv,
    where pip refuses it and the install would always fail."""
    cmd = [sys.executable, "-m", "pip", "install"]
    if upgrade:
        cmd.append("--upgrade")
    if user and not in_virtualenv():
        cmd.append("--user")
    cmd.append(package)
    return cmd


def pip_install_streaming(package, line_cb=None, user=True, upgrade=False, timeout=600):
    """``pip install`` with each output line reported live via ``line_cb``.

    Returns ``(ok, tail)`` like :func:`pip_install`. In a frozen build
    there is no pip (and every Python dep is already bundled), so this
    fails fast with an explanation instead of re-invoking the app exe.
    """
    if getattr(sys, "frozen", False):
        return False, (
            "pip is unavailable in the packaged app — Python packages are "
            "already bundled inside it. Only FFmpeg can need installing."
        )
    cmd = pip_command(package, user=user, upgrade=upgrade)
    if line_cb:
        line_cb("$ " + " ".join(cmd))
    lines = []
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                lines.append(line)
                if line_cb:
                    line_cb(line)
        proc.wait(timeout=timeout)
        ok = proc.returncode == 0
        return ok, "\n".join(lines[-10:]) or ("installed" if ok else "failed")
    except subprocess.TimeoutExpired:
        proc.kill()
        return False, f"pip install {package} timed out"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def missing_required():
    """Keys of REQUIRED prereqs not currently present, in install order.

    FFmpeg first (it's the common one and needs no restart), then any
    required Python packages. Optional extras (tkinterdnd2) are excluded
    — the app runs without them, so they must never gate startup.
    """
    keys = []
    if not check_ffmpeg()["installed"]:
        keys.append("ffmpeg")
    name_to_key = {"customtkinter": "customtkinter", "Pillow": "PIL",
                   "yt-dlp": "yt_dlp", "mss": "mss"}
    for import_name, display, _desc, optional in REQUIRED_PACKAGES:
        if optional:
            continue
        if not check_python_package(import_name)["installed"]:
            keys.append(name_to_key.get(display, import_name))
    return keys


def install_missing(keys, line_cb=None, progress_cb=None):
    """Install each key in ``keys``; return ``(installed, failures)``.

    ``installed`` / ``failures`` are lists of keys. Pure orchestration
    over the existing installers so the boot landing and the Setup
    dialog share one code path.
    """
    installed, failures = [], []
    total = max(1, len(keys))
    for i, key in enumerate(keys):
        if progress_cb:
            progress_cb(i / total, f"Installing {key}…")
        if key == "ffmpeg":
            ok, msg = install_ffmpeg_portable(
                default_ffmpeg_install_dir(),
                progress_cb=(lambda p, note: (
                    line_cb and note and line_cb(note),
                    progress_cb and progress_cb((i + p) / total, note),
                )) if (line_cb or progress_cb) else None,
            )
        else:
            ok, msg = pip_install_streaming(_pip_name_for(key), line_cb=line_cb)
        (installed if ok else failures).append(key if ok else (key, msg))
        if line_cb:
            line_cb(f"{'✓' if ok else '✗'} {key}"
                    + ("" if ok else f" — {msg}"))
    if progress_cb:
        progress_cb(1.0, "Done")
    return installed, failures


def install_needs_restart(installed_keys):
    """True if any installed key requires a process restart to take effect.

    FFmpeg is a subprocess binary — usable immediately, no restart. A
    Python package that was missing must be re-imported in a fresh
    process. In a frozen build every Python dep is bundled, so only
    FFmpeg is ever installable there → never a restart.
    """
    if getattr(sys, "frozen", False):
        return False
    return any(k != "ffmpeg" for k in installed_keys)


def describe_install_plan(keys):
    """One human line saying what installing ``keys`` will actually do.

    Pure — drives the "here's what will happen" label in the Setup
    dialog before the user commits to anything.
    """
    parts = []
    for key in keys:
        if key == "ffmpeg":
            parts.append("FFmpeg (portable download, no admin)")
        else:
            parts.append(f"{_pip_name_for(key)} (pip)")
    return ", ".join(parts)


def pip_install(package, user=True, upgrade=False, timeout=240):
    cmd = pip_command(package, user=user, upgrade=upgrade)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        ok = result.returncode == 0
        tail = "\n".join(
            (result.stdout or "").splitlines()[-10:]
            + (result.stderr or "").splitlines()[-10:]
        )
        return ok, tail or ("installed" if ok else "failed")
    except subprocess.TimeoutExpired:
        return False, f"pip install timed out after {timeout}s"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def pip_install_all_missing(progress_cb=None):
    """Install every required package reported missing. Returns list of results."""
    results = []
    missing = [
        (import_name, display)
        for (import_name, display, _, optional) in REQUIRED_PACKAGES
        if not optional and not check_python_package(import_name)["installed"]
    ]
    if not missing:
        return results
    for i, (import_name, display) in enumerate(missing, 1):
        if progress_cb:
            progress_cb(i / (len(missing) + 1), f"Installing {display}...")
        ok, msg = pip_install(_pip_name_for(import_name))
        results.append({"package": display, "ok": ok, "msg": msg})
    return results


def _pip_name_for(import_name):
    """Map import name to the canonical pip name (they differ for Pillow)."""
    return {"PIL": "Pillow", "yt_dlp": "yt-dlp"}.get(import_name, import_name)


# ---------------------------------------------------------------------------
# Elevated terminal
# ---------------------------------------------------------------------------
#
# Quoting contract for ``open_admin_terminal``: the joined command string
# is treated as *data* at every layer — never interpolated raw into a
# shell, AppleScript, or PowerShell string. Each platform wraps it in an
# injection-proof encoding:
#
# - Windows: the inner command is Base64-encoded and run via PowerShell's
#   ``-EncodedCommand``; the outer argv only ever contains [A-Za-z0-9+/=].
# - macOS:   the command is ``shlex.quote``d for bash, then escaped for
#   the AppleScript string literal (backslash + double-quote).
# - Linux:   the command is ``shlex.quote``d for bash.
#
# If you add a new interpolated value to any of these paths, it must pass
# through the same helpers — tests/test_prereq_check.py pins the emitted
# bytes for hostile inputs.

def _powershell_encoded(command):
    """Encode a command for PowerShell ``-EncodedCommand`` (UTF-16LE Base64).

    The encoded form contains only Base64 characters, so it survives every
    quoting layer between this process and the elevated shell unchanged.
    """
    return base64.b64encode(command.encode("utf-16-le")).decode("ascii")


def _applescript_do_script(command):
    """Build a Terminal.app ``do script`` AppleScript for ``command``.

    ``command`` must already be a safe *bash* command line (shlex-quoted).
    This helper only handles the AppleScript string-literal layer: inside
    a double-quoted AppleScript string, backslash and double-quote are the
    only characters that need escaping.
    """
    escaped = command.replace("\\", "\\\\").replace('"', '\\"')
    return f'tell application "Terminal" to do script "{escaped}"'


def build_install_commands(missing_ffmpeg=True, missing_pip=None):
    """Return a list of shell commands appropriate for the host OS."""
    missing_pip = missing_pip or []
    lines = []
    if sys.platform == "win32":
        if missing_ffmpeg:
            lines.append("winget install --accept-source-agreements --accept-package-agreements -e --id Gyan.FFmpeg")
        for pkg in missing_pip:
            lines.append(f"python -m pip install {pkg}")
    elif sys.platform == "darwin":
        if missing_ffmpeg:
            lines.append("brew install ffmpeg")
        for pkg in missing_pip:
            lines.append(f"python3 -m pip install --user {pkg}")
    else:
        if missing_ffmpeg:
            lines.append("sudo apt-get update && sudo apt-get install -y ffmpeg")
        for pkg in missing_pip:
            lines.append(f"pip3 install --user {pkg}")
    return lines


def open_admin_terminal(commands):
    """Open a privileged terminal pre-populated with install commands.

    Returns ``(ok, message)``. On failure, callers typically fall back to
    copying the commands to the clipboard and asking the user to run them.
    """
    if not commands:
        return False, "No commands to run."

    joined = " ; ".join(commands)

    try:
        if sys.platform == "win32":
            # RunAs triggers the UAC prompt. -NoExit keeps the window open so
            # the user can review the output. The command itself travels as
            # -EncodedCommand Base64 so no quoting layer can reinterpret it.
            encoded = _powershell_encoded(joined)
            argv = [
                "powershell", "-NoProfile",
                "-Command",
                "Start-Process powershell -Verb RunAs "
                f"-ArgumentList '-NoExit','-EncodedCommand','{encoded}'",
            ]
            subprocess.Popen(argv, creationflags=subprocess.CREATE_NO_WINDOW)
            return True, "Launched elevated PowerShell."
        if sys.platform == "darwin":
            # shlex.quote neutralizes the command for bash; the AppleScript
            # helper then escapes the string-literal layer on top.
            bash_cmd = "sudo bash -c " + shlex.quote(joined)
            subprocess.Popen(["osascript", "-e", _applescript_do_script(bash_cmd)])
            return True, "Launched Terminal with sudo."
        # Linux: try common terminals in order.
        bash_cmd = "sudo bash -c " + shlex.quote(joined)
        for term in ("gnome-terminal", "konsole", "xfce4-terminal", "xterm"):
            if shutil.which(term):
                if term == "gnome-terminal":
                    subprocess.Popen([term, "--", "bash", "-c", f"{bash_cmd}; exec bash"])
                else:
                    subprocess.Popen([term, "-e", bash_cmd])
                return True, f"Launched {term} with sudo."
        return False, "No supported terminal emulator found."
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


# ---------------------------------------------------------------------------
# Relaunch
# ---------------------------------------------------------------------------

def relaunch():
    """Restart the current Python process with the same argv."""
    os.execv(sys.executable, [sys.executable] + sys.argv)
