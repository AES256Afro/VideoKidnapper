# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Make the test run safe to start on someone's own computer.

- **A throwaway home folder.** Settings, the autosave and recent projects
  live in the home folder, and a test that builds the real app wrote to
  the developer's own settings file. The folder is set before any
  ``videokidnapper`` module computes its paths.
- **No visible windows.** Several tests need a mapped Tk window to get
  real widget sizes. Every root and toplevel is made fully transparent,
  moved off screen and kept off the taskbar the moment it exists, so a
  test run does not flash windows over whatever the developer is doing.
- **A second try at opening Tk.** GitHub's Windows runners now and then
  can't read one of Python's own Tcl files for a moment, which failed two
  unrelated runs. Only that error is retried; a missing display
  still fails at once.
"""

import os
import sys
import tempfile
import time
import tkinter

_HOME = tempfile.mkdtemp(prefix="videokidnapper-tests-home-")
os.environ["HOME"] = _HOME
os.environ["USERPROFILE"] = _HOME


def _hide(window):
    # Raw Tcl, not window.attributes(): CustomTkinter overrides those and
    # they fail before its own __init__ has finished.
    try:
        window.tk.call("wm", "attributes", window._w, "-alpha", 0.0)
        if sys.platform == "win32":
            window.tk.call("wm", "attributes", window._w, "-toolwindow", 1)
        window.tk.call("wm", "geometry", window._w, "+-4000+-4000")
    except tkinter.TclError:
        pass


def _hidden(init):
    def wrapper(self, *args, **kwargs):
        init(self, *args, **kwargs)
        _hide(self)
    return wrapper


def _retry_unreadable_tcl(init, attempts=3, pause=1.0):
    def wrapper(self, *args, **kwargs):
        for attempt in range(1, attempts + 1):
            try:
                return init(self, *args, **kwargs)
            except tkinter.TclError as exc:
                if attempt == attempts or "couldn't read file" not in str(exc):
                    raise
                time.sleep(pause)
    return wrapper


tkinter.Tk.__init__ = _hidden(_retry_unreadable_tcl(tkinter.Tk.__init__))
tkinter.Toplevel.__init__ = _hidden(tkinter.Toplevel.__init__)
