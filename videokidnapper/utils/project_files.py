# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Versioned VideoKidnapper project files and crash-recovery autosaves."""

from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from videokidnapper import __version__
from videokidnapper.utils import settings


PROJECT_EXTENSION = ".vidkid"
SCHEMA_VERSION = 1
AUTOSAVE_NAME = ".videokidnapper_autosave.vidkid"
# Where an autosave goes when the user closes the recovery prompt without
# choosing: out of the way of this session's autosaves, offered again at
# the next launch.
POSTPONED_AUTOSAVE_NAME = ".videokidnapper_autosave.later.vidkid"


class ProjectFileError(ValueError):
    pass


def autosave_path():
    """Keep recovery data beside settings, including isolated test settings."""
    return settings._SETTINGS_PATH.with_name(AUTOSAVE_NAME)


def postponed_autosave_path():
    return settings._SETTINGS_PATH.with_name(POSTPONED_AUTOSAVE_NAME)


def recoverable_autosave():
    """The autosave to offer at startup, or None.

    The current autosave (from a session that just crashed) comes before
    one the user postponed earlier; that one waits for the next launch.
    """
    for path in (autosave_path(), postponed_autosave_path()):
        if path.is_file():
            return path
    return None


def is_autosave(path):
    """True for either autosave file, which is never a project to save into."""
    try:
        resolved = Path(path).expanduser().resolve()
    except (OSError, TypeError, ValueError):
        return False
    return resolved in (autosave_path().resolve(), postponed_autosave_path().resolve())


def postpone_autosave():
    """Move the autosave aside so this session's autosaves cannot replace it."""
    try:
        os.replace(autosave_path(), postponed_autosave_path())
    except OSError:
        pass


def build_document(source_path, editor_state, export_state, project_path=None,
                   source_title=None, source_url=None):
    """The project document. ``source_title`` and ``source_url`` are the
    downloaded video's title and link, saved when known so a reopened
    project names its exports by the title, not the file name."""
    source = Path(source_path).expanduser().resolve()
    project_file = Path(project_path).expanduser().resolve() if project_path else None
    source_entry = _portable_path(source, project_file)
    if source_title:
        source_entry["title"] = str(source_title)
    if source_url:
        source_entry["url"] = _shareable_url(source_url)
    return {
        "schema_version": SCHEMA_VERSION,
        "app_version": __version__,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "project_path": str(project_file) if project_file else "",
        "linked_project_path": str(project_file) if project_file else "",
        "source": source_entry,
        "editor": _prepare_editor_paths(editor_state, project_file),
        "export": dict(export_state or {}),
    }


def save_document(path, document):
    """Write JSON beside its destination, then atomically replace it."""
    target = Path(path).expanduser()
    if target.suffix.lower() != PROJECT_EXTENSION:
        target = target.with_suffix(PROJECT_EXTENSION)
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    data = dict(document)
    data["schema_version"] = SCHEMA_VERSION
    data["project_path"] = str(target)
    data["saved_at"] = datetime.now(timezone.utc).isoformat()

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.stem}.", suffix=".tmp", dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        # Retried while antivirus, OneDrive or a backup tool has the
        # project open; a plain replace failed the save (or autosave).
        settings._replace_with_retry(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return target


def load_document(path):
    project_file = Path(path).expanduser().resolve()
    try:
        with open(project_file, encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, ValueError) as exc:
        # ValueError covers bad JSON and a file that is not UTF-8 text.
        raise ProjectFileError(f"Could not read project: {exc}") from exc
    try:
        return _validated(data, project_file)
    except (TypeError, ValueError, AttributeError) as exc:
        if isinstance(exc, ProjectFileError):
            raise
        # A shared .vidkid is untrusted input; anything the checks below
        # did not anticipate is still "this project is damaged", not a
        # crash halfway through opening it.
        raise ProjectFileError(f"Project file is damaged: {exc}") from exc


def _validated(data, project_file):
    if not isinstance(data, dict):
        raise ProjectFileError("Project root must be a JSON object")
    version = data.get("schema_version")
    if not isinstance(version, int) or version < 1:
        raise ProjectFileError("Project schema version is missing or invalid")
    if version > SCHEMA_VERSION:
        raise ProjectFileError(
            f"This project needs a newer VideoKidnapper (schema {version})",
        )
    if not isinstance(data.get("editor"), dict):
        raise ProjectFileError("Project editor state is missing")
    if not isinstance(data.get("source"), dict):
        raise ProjectFileError("Project source is missing")
    if not (
        data["source"].get("path") or data["source"].get("relative_path")
    ):
        raise ProjectFileError("Project source path is missing")
    if not _valid_portable_path(data["source"]):
        raise ProjectFileError("Project source path is invalid")
    _drop_bad_source_details(data["source"])
    if not isinstance(data.get("export", {}), dict):
        raise ProjectFileError("Project export state must be an object")
    editor = data["editor"]
    range_value = editor.get("range")
    if not _valid_range(range_value):
        raise ProjectFileError("Project trim range is missing or invalid")
    for key in ("queued", "layers", "images"):
        value = editor.get(key, [])
        if not isinstance(value, list):
            raise ProjectFileError(f"Project {key} must be a list")
    if any(not _valid_range(item) for item in editor.get("queued", [])):
        raise ProjectFileError("Project queued ranges are invalid")
    for key in ("layers", "images"):
        if any(not isinstance(item, dict) for item in editor.get(key, [])):
            raise ProjectFileError(f"Project {key} entries must be objects")
    for image in editor.get("images", []):
        if not isinstance(image.get("path") or "", str) or not _valid_portable_path(
                image.get("source") if isinstance(image.get("source"), dict) else {}):
            raise ProjectFileError("Project image path is invalid")
    linked = data.get("linked_project_path") or ""
    if not isinstance(linked, str):
        raise ProjectFileError("Project link is invalid")
    _reject_network_paths(data, linked, project_file)
    # Relative paths are tried against the file's real location first, so
    # a project folder that was moved or shared still finds its media.
    # linked_project_path is where the project was when it was saved. It
    # comes first only for the autosave, which lives beside the settings
    # rather than beside the project it backs up.
    bases = [project_file]
    if linked:
        linked_file = Path(linked).expanduser().resolve()
        if is_autosave(project_file):
            bases = [linked_file]
        elif linked_file != project_file:
            bases.append(linked_file)
    data["editor"] = _resolve_editor_paths(data["editor"], bases)
    data["resolved_source"] = str(_resolve_portable_path(data["source"], bases))
    return data


def delete_autosave(path=None):
    try:
        Path(path or autosave_path()).unlink(missing_ok=True)
    except OSError:
        pass


def _portable_path(path, project_file):
    result = {"path": str(path), "relative_path": ""}
    if project_file:
        try:
            result["relative_path"] = os.path.relpath(path, project_file.parent)
        except (OSError, ValueError):
            pass
    return result


def _valid_range(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return False
    if any(isinstance(item, bool) or not isinstance(item, (int, float)) for item in value):
        return False
    return all(math.isfinite(float(item)) for item in value)


def _valid_portable_path(value):
    return all(isinstance(value.get(key) or "", str) for key in ("path", "relative_path"))


def _shareable_url(url):
    """The link without query or fragment, which can hold private tokens
    (share keys, signed CDN links). YouTube keeps its ``v=``, which names
    the video rather than granting access."""
    from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
    parts = urlsplit(str(url))
    host = (parts.hostname or "").lower()
    query = ""
    if host == "youtube.com" or host.endswith(".youtube.com"):
        video = parse_qs(parts.query).get("v")
        query = urlencode({"v": video[0]}) if video else ""
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def _drop_bad_source_details(source):
    """Forget a title or link that is not plain text or not a web link.

    Both are optional (older projects have neither), so a bad one is
    dropped rather than refusing the whole project.
    """
    if not isinstance(source.get("title"), str):
        source.pop("title", None)
    url = source.get("url")
    if not (isinstance(url, str)
            and url.lower().startswith(("https://", "http://"))):
        source.pop("url", None)


def is_network_path(value):
    """True for a UNC path (``\\\\server\\share``) or a ``\\\\?\\`` / ``\\\\.\\`` path.

    Windows signs in to a remote share as soon as such a path is opened
    or even checked for existence, so paths from a project file must not
    be of this kind. Either slash counts, as Windows accepts both.
    """
    text = str(value or "").replace("/", "\\")
    # Two leading separators (UNC, \\?\, \\.\), or the NT prefix \??\,
    # which Win32 hands to the kernel as is: \??\UNC\host is a share too.
    return text.startswith("\\\\") or text.startswith("\\??\\")


def _network_host(value):
    """The server a network path names (lower case), ``""`` for a device
    path such as ``\\\\?\\C:\\``, or ``None`` for a local path."""
    if not is_network_path(value):
        return None
    parts = [p for p in str(value).replace("/", "\\").split("\\") if p]
    if parts and parts[0] in ("?", ".", "??"):
        parts = parts[2:] if len(parts) > 1 and parts[1].upper() == "UNC" else []
    return parts[0].lower() if parts else ""


def _reject_network_paths(data, linked, project_file):
    """Refuse a project that would make Windows contact another server.

    Paths on the server the project file itself was opened from are
    allowed: that share is already in use, and a project kept on a NAS
    beside its videos must still open. The app's own autosave is trusted.
    """
    options = (data.get("export") or {}).get("options")
    if isinstance(options, dict):
        # Nothing reads it since loading stopped setting the export folder;
        # projects from 1.9.2 and earlier still carry it.
        options.pop("output_folder", None)
    if is_autosave(project_file):
        return
    home = _network_host(project_file) or None

    def foreign(value):
        host = _network_host(value)
        return host is not None and host != home

    entries = [("source", data["source"])]
    for image in data["editor"].get("images", []):
        entries.append(("image", {"path": image.get("path")}))
        if isinstance(image.get("source"), dict):
            entries.append(("image", image["source"]))
    for what, entry in entries:
        if any(foreign(entry.get(key)) for key in ("path", "relative_path")):
            raise ProjectFileError(f"Project {what} path points to a network share")
    if foreign(linked):
        raise ProjectFileError("Project link points to a network share")


def _resolve_portable_path(value, project_files):
    relative = value.get("relative_path") or ""
    if relative:
        for project_file in project_files:
            candidate = (project_file.parent / relative).resolve()
            if candidate.exists():
                return candidate
    return Path(value.get("path") or "").expanduser().resolve()


def _prepare_editor_paths(editor_state, project_file):
    editor = dict(editor_state or {})
    images = []
    for raw in editor.get("images", []):
        layer = dict(raw)
        path = layer.get("path")
        if path:
            layer["source"] = _portable_path(Path(path).expanduser().resolve(), project_file)
        images.append(layer)
    editor["images"] = images
    return editor


def _resolve_editor_paths(editor_state, project_files):
    editor = dict(editor_state or {})
    images = []
    for raw in editor.get("images", []):
        layer = dict(raw)
        if isinstance(layer.get("source"), dict):
            layer["path"] = str(_resolve_portable_path(layer["source"], project_files))
        images.append(layer)
    editor["images"] = images
    return editor
