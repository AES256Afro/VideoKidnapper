# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Persistent user preferences, stored as JSON next to the temp dir.

The `_version` key tracks the schema; see `_migrate` for the progression.
If the file is missing or malformed we return defaults — never crash the
app over preferences.
"""

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any


_SETTINGS_PATH = Path.home() / ".videokidnapper_settings.json"
_CURRENT_SCHEMA = 8

# In-process lock for the read-modify-write cycle. Two export threads
# finishing at the same moment both did `data = _read(); data[k] = v;
# _write(data)` — with no coordination, whichever wrote last stomped
# the other's update, and if the OS crashed mid-write the JSON file
# could be left truncated. The lock + atomic rename below fix both.
# Plain reads take it too: on Windows a reader holding the file open
# makes the writer's rename fail, which silently dropped the write.
_WRITE_LOCK = threading.RLock()

# Back-off for a rename or read that another process (a second copy of
# the app, an antivirus scan) blocks for a moment. About 0.4 s in all.
_RETRY_DELAYS = (0.01, 0.02, 0.05, 0.1, 0.2)

_DEFAULTS = {
    "_version":         _CURRENT_SCHEMA,
    "quality":          "Medium",
    "format":           "GIF",
    "output_folder":    str(Path.home() / "Downloads"),
    "last_export":      "",
    "cookies_browser":  "",
    "cookies_file":     "",
    "auto_update_check": True,
    "last_run_version": "",   # shows "Updated to vX" once after an update
    "onboarding_complete": False,
    "recent_projects": [],
    "mute_audio":       False,
    "audio_only":       False,
    "speed":            1.0,
    "rotate":           0,
    "crop":             None,
    "theme":            "light",        # a key of ui.theme.PALETTES
    "aspect_preset":    "Source",        # see ASPECT_PRESETS in config
    "concat_ranges":    False,
    "text_fade":        0.0,             # seconds
    "hw_encoder":       "auto",          # "auto" | "off" | specific encoder
    "history":          [],              # list[dict]: recent exports
    # Color grade (ffmpeg eq= filter). Neutral values below mean "no op".
    "color_brightness": 0.0,             # [-1.0, 1.0], neutral 0.0
    "color_contrast":   1.0,             # [0.1, 3.0],  neutral 1.0
    "color_saturation": 1.0,             # [0.0, 3.0],  neutral 1.0
    "color_gamma":      1.0,             # [0.1, 3.0],  neutral 1.0
    # Concat transition between queued ranges. "cut" preserves the fast
    # lossless concat demuxer path; anything else forces re-encode.
    "concat_transition":          "cut",
    "concat_transition_duration": 0.5,    # seconds
    # Persisted Batch Export queue. Empty by default. Each entry is a
    # serialised BatchJob dict (see utils/batch.BatchJob.to_dict); the
    # tab restores the queue on launch so a crash / force-quit mid-
    # batch doesn't lose the user's queue + per-row overrides.
    "batch_jobs":                 [],
    # GIF pipeline options. Defaults reproduce the historical hardcoded
    # behavior (bayer dither, full-frame palette stats, loop forever).
    "gif_dither":     "bayer",   # see filters.GIF_DITHER_PARAMS
    # Overrides of single numbers in the Quality preset; 0 follows the
    # preset. See config.effective_preset.
    "export_fps":        0,
    "export_crf":        0,
    "export_gif_colors": 0, "export_short_side": 0,
    "export_target_mb": 0, "user_presets": [],
    "gif_stats_mode": "full",    # "full" | "diff"
    "gif_loop":       0,         # 0 forever, -1 once, N>0 plays N times (see editor_options.gif_loop_flag)
    # How aspect-ratio presets reshape the frame: "crop" center-crops
    # (the historical behavior), "blur" fits the frame over a blurred
    # copy of itself (the Shorts / Reels fill look).
    "aspect_fill_mode": "crop",
}

_HISTORY_MAX = 25


def _migrate(data):
    """Bring the loaded dict up to `_CURRENT_SCHEMA`.

    Migrations should be idempotent and additive — renames or drops need a
    new schema bump so future readers can see the transition.
    """
    version = data.get("_version", 0)
    if isinstance(version, bool) or not isinstance(version, int):
        # A hand-edited "8" or null: run every migration. They only fill
        # in missing keys, so that is safe for any real schema.
        version = 0
    if version < 1:
        # Schema 1: introduced. Nothing to migrate from 0 (empty or brand-new).
        version = 1
    if version < 2:
        # Schema 2: added theme, aspect_preset, concat_ranges, text_fade,
        # hw_encoder, history.
        data.setdefault("theme", "dark")
        data.setdefault("aspect_preset", "Source")
        data.setdefault("concat_ranges", False)
        data.setdefault("text_fade", 0.0)
        data.setdefault("hw_encoder", "auto")
        data.setdefault("history", [])
        version = 2
    if version < 3:
        # Schema 3: added color grade (brightness / contrast / saturation /
        # gamma), plus concat transition (kind + duration). All neutral /
        # "cut" defaults so existing users see no behavior change.
        data.setdefault("color_brightness", 0.0)
        data.setdefault("color_contrast", 1.0)
        data.setdefault("color_saturation", 1.0)
        data.setdefault("color_gamma", 1.0)
        data.setdefault("concat_transition", "cut")
        data.setdefault("concat_transition_duration", 0.5)
        version = 3
    if version < 4:
        # Schema 4: added persisted Batch Export queue. Empty by default
        # so existing users see no behaviour change until they actually
        # add files to the new tab.
        data.setdefault("batch_jobs", [])
        version = 4
    if version < 5:
        # Schema 5: added GIF pipeline options (dither / palette stats
        # mode / loop count). Defaults match the previously-hardcoded
        # values so existing users' GIFs are byte-identical.
        data.setdefault("gif_dither", "bayer")
        data.setdefault("gif_stats_mode", "full")
        data.setdefault("gif_loop", 0)
        version = 5
    if version < 6:
        # Schema 6: added aspect fill mode. "crop" reproduces the
        # historical center-crop behavior.
        data.setdefault("aspect_fill_mode", "crop")
        version = 6
    if version < 7:
        data.setdefault("onboarding_complete", False)
        data.setdefault("recent_projects", [])
        version = 7
    if version < 8:
        # Schema 8: the Studio redesign. Installs on either earlier
        # default look (Dark before 1.8.2, Cream after) move to Studio
        # once; a theme someone went out of their way to pick stays.
        if data.get("theme") in ("dark", "cream"):
            data["theme"] = "light"
        version = 8
    data["_version"] = version
    return data


def _read():
    data = _read_for_update()
    return {} if data is None else data


def _read_for_update():
    """The stored settings, or None when the file exists but cannot be read.

    A missing file and a damaged one both read as ``{}``: writing over
    them loses nothing. A file that is there but locked or unreadable
    still holds every setting, so writers must not replace it with
    ``{}`` plus one key.
    """
    if not _SETTINGS_PATH.exists():
        return {}
    for delay in (*_RETRY_DELAYS, None):
        try:
            with open(_SETTINGS_PATH, encoding="utf-8") as fh:
                data = json.load(fh)
        except PermissionError:
            if delay is None:
                return None
            time.sleep(delay)
            continue
        except FileNotFoundError:
            return {}
        except OSError:
            return None
        except (ValueError, TypeError):
            # ValueError covers bad JSON and a file that is not UTF-8.
            return {}
        if not isinstance(data, dict):
            return {}
        return _drop_mistyped(_migrate(data))
    return None


_skipped_write_reported = False


def _load_for_write():
    """``_read_for_update`` for the writers, reporting a skipped write once."""
    global _skipped_write_reported
    data = _read_for_update()
    if data is None and not _skipped_write_reported:
        _skipped_write_reported = True
        print(f"Settings file {_SETTINGS_PATH} could not be read; "
              "changes this session are not saved to it.")
    return data


def _drop_mistyped(data):
    """Forget values whose type does not match the default's.

    The file is plain JSON that people edit by hand, and the UI trusts
    these types: ``"theme": ["dark"]`` or ``"history": 5`` stopped the app
    from starting. A dropped value falls back to its default. Whole
    numbers are fine where a decimal is expected.
    """
    for key, default in _DEFAULTS.items():
        if key not in data or default is None:
            continue
        value = data[key]
        if isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, float):
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif isinstance(default, int):
            ok = isinstance(value, int) and not isinstance(value, bool)
        else:
            ok = isinstance(value, type(default))
        if not ok:
            del data[key]
    return data


_write_failure_reported = False


def _write(data):
    """Atomically persist ``data`` as JSON.

    Writes to a temp file in the same directory, then ``os.replace``s
    it over the real settings file. ``os.replace`` is atomic on both
    POSIX and Windows, so a crash mid-write never leaves the real
    file truncated or partially-written. Caller should already hold
    ``_WRITE_LOCK``.
    """
    try:
        _SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        dir_ = str(_SETTINGS_PATH.parent)
        fd, tmp_path = tempfile.mkstemp(
            prefix=".videokidnapper_settings.",
            suffix=".tmp",
            dir=dir_,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            _replace_with_retry(tmp_path, _SETTINGS_PATH)
        except OSError:
            # Clean the temp file so we don't leak .tmp droppings in $HOME
            # if the rename fails (read-only FS, permission error, etc.).
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    except OSError as exc:
        # Once per run: otherwise every change and history entry vanished
        # without a trace when the folder was read-only or locked.
        global _write_failure_reported
        if not _write_failure_reported:
            _write_failure_reported = True
            print(f"Settings could not be saved to {_SETTINGS_PATH}: {exc}",
                  file=sys.stderr)


def _replace_with_retry(source, target):
    """``os.replace``, retried while another process holds ``target`` open.

    Windows refuses to replace a file that anything has open, and a
    second copy of the app reading its settings is enough. The write used
    to be dropped silently, losing the newest history entry.
    """
    for delay in _RETRY_DELAYS:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(delay)
    os.replace(source, target)


def get(key: str, default: "Any" = None) -> "Any":
    with _WRITE_LOCK:
        data = _read()
    if key in data:
        return data[key]
    if key in _DEFAULTS:
        return _DEFAULTS[key]
    return default


def set(key: str, value: "Any") -> None:   # noqa: A001 — deliberate shadow of builtin
    with _WRITE_LOCK:
        data = _load_for_write()
        if data is None:
            return
        data[key] = value
        data["_version"] = _CURRENT_SCHEMA
        _write(data)


def update(mapping):
    with _WRITE_LOCK:
        data = _load_for_write()
        if data is None:
            return
        data.update(mapping)
        data["_version"] = _CURRENT_SCHEMA
        _write(data)


def all_settings():
    merged = dict(_DEFAULTS)
    with _WRITE_LOCK:
        merged.update(_read())
    return merged


def is_first_run():
    """True only when this user has never created a settings file."""
    return not _SETTINGS_PATH.exists()


def add_recent_project(path, limit=8):
    """Put a project first, remove duplicates, and cap the recent list."""
    normalized = str(Path(path).expanduser().resolve())
    with _WRITE_LOCK:
        data = _load_for_write()
        if data is None:
            return
        recent = [
            item for item in list(data.get("recent_projects") or [])
            if str(item).lower() != normalized.lower()
        ]
        recent.insert(0, normalized)
        data["recent_projects"] = recent[:limit]
        data["_version"] = _CURRENT_SCHEMA
        _write(data)


def get_recent_projects(existing_only=True):
    recent = [str(item) for item in list(get("recent_projects", []) or [])]
    if existing_only:
        recent = [item for item in recent if Path(item).is_file()]
    return recent


def reset():
    try:
        _SETTINGS_PATH.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# History — recent exports
# ---------------------------------------------------------------------------

def add_history_entry(entry):
    """Prepend ``entry`` to the history list, cap at ``_HISTORY_MAX``.

    Holds ``_WRITE_LOCK`` across the whole read-modify-write so two
    export threads finishing simultaneously don't race (one stomping
    the other's history entry).
    """
    with _WRITE_LOCK:
        data = _load_for_write()
        if data is None:
            return
        history = list(data.get("history") or [])
        history.insert(0, entry)
        del history[_HISTORY_MAX:]
        data["history"] = history
        data["_version"] = _CURRENT_SCHEMA
        _write(data)


def get_history():
    return list(get("history", []) or [])


def clear_history():
    set("history", [])
