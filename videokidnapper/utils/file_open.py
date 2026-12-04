# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Open a file or folder, or show a file in its folder, with the system's
own file manager.

macOS has no ``xdg-open``; it has ``open`` and ``open -R``.
"""

import os
import subprocess
import sys


def open_path(path):
    """Open a file in its default app, or a folder in the file manager."""
    path = str(path)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - the user's own file or folder
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def reveal_path(path):
    """Show a file selected in its folder. Linux file managers have no
    common way to select a file, so there it opens the folder."""
    path = str(path)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) or "."])
