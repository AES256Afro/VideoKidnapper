# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the 2026-12-03 audit fixes in core, utils and the CLI."""

import json
import subprocess
import sys
import types
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# S1: Share on Windows keeps the file path out of the PowerShell command
# ---------------------------------------------------------------------------

def test_share_clipboard_passes_the_path_outside_the_command(monkeypatch):
    from videokidnapper.utils import share

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(share.os, "name", "nt")
    monkeypatch.setattr(share.subprocess, "run", fake_run)
    monkeypatch.setattr(share.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    path = r"C:\Users\O'Brien\Downloads\it's [a]; b.mp4"

    assert share.copy_file_to_clipboard(path) is True

    cmd, kwargs = calls[0]
    assert all(path not in part and "O'Brien" not in part for part in cmd)
    assert "-LiteralPath $env:VK_SHARE_PATH" in cmd[-1]
    assert kwargs["env"]["VK_SHARE_PATH"] == path


# ---------------------------------------------------------------------------
# B10: an unreadable settings file is not overwritten
# ---------------------------------------------------------------------------

@pytest.fixture
def fresh_settings(tmp_path, monkeypatch):
    from videokidnapper.utils import settings
    monkeypatch.setattr(settings, "_SETTINGS_PATH", tmp_path / "s.json")
    monkeypatch.setattr(settings, "_RETRY_DELAYS", ())
    monkeypatch.setattr(settings, "_skipped_write_reported", False)
    return settings


def test_settings_writes_skip_a_file_that_cannot_be_read(fresh_settings, monkeypatch, capsys):
    settings = fresh_settings
    settings.update({"output_folder": "/videos", "cookies_browser": "firefox",
                     "history": [{"path": "a.gif"}]})
    before = settings._SETTINGS_PATH.read_text(encoding="utf-8")

    def locked(*_a, **_k):
        raise PermissionError("locked by another process")

    monkeypatch.setattr(settings, "open", locked, raising=False)
    settings.set("last_export", "b.gif")
    settings.update({"quality": "High"})
    settings.add_history_entry({"path": "b.gif"})
    settings.add_recent_project(settings._SETTINGS_PATH.with_name("p.vidkid"))
    settings.clear_history()

    assert settings._SETTINGS_PATH.read_text(encoding="utf-8") == before
    assert capsys.readouterr().out.count("could not be read") == 1
    stored = json.loads(before)
    assert stored["output_folder"] == "/videos"
    assert stored["history"] == [{"path": "a.gif"}]


def test_settings_still_written_when_missing_or_damaged(fresh_settings):
    settings = fresh_settings
    settings.set("quality", "High")
    assert settings.get("quality") == "High"

    settings._SETTINGS_PATH.write_text("{not json", encoding="utf-8")
    settings.set("quality", "Ultra")
    assert settings.get("quality") == "Ultra"


def test_settings_reads_fall_back_to_defaults_when_unreadable(fresh_settings, monkeypatch):
    settings = fresh_settings
    settings.set("quality", "High")

    def locked(*_a, **_k):
        raise PermissionError("locked")

    monkeypatch.setattr(settings, "open", locked, raising=False)
    assert settings.get("quality") == "Medium"


# ---------------------------------------------------------------------------
# S3 and F9: project files
# ---------------------------------------------------------------------------

@pytest.fixture
def project(tmp_path):
    from videokidnapper.utils import project_files
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    document = project_files.build_document(
        video, {"range": [0.0, 1.0]}, {"options": {"output_folder": str(tmp_path)}},
        project_path=tmp_path / "p.vidkid")
    return project_files, document, tmp_path


def _save_and_load(project_files, document, tmp_path):
    path = tmp_path / "p.vidkid"
    path.write_text(json.dumps(document), encoding="utf-8")
    return project_files.load_document(path)


@pytest.mark.parametrize("network", [
    r"\\server\share\clip.mp4",
    "//server/share/clip.mp4",
    r"\\?\UNC\server\share\clip.mp4",
    r"\\?\C:\clip.mp4",
    r"\\.\pipe\x",
    r"\??\UNC\server\share\clip.mp4",
    "/??/UNC/server/share/clip.mp4",
])
@pytest.mark.parametrize("where", [
    "source.path", "source.relative_path", "image.path", "image.source", "linked",
])
def test_project_refuses_network_paths(project, network, where):
    project_files, document, tmp_path = project
    if where == "source.path":
        document["source"] = {"path": network, "relative_path": ""}
    elif where == "source.relative_path":
        document["source"]["relative_path"] = network
    elif where == "image.path":
        document["editor"]["images"] = [{"path": network}]
    elif where == "image.source":
        document["editor"]["images"] = [{"source": {"path": network}}]
    else:
        document["linked_project_path"] = network

    with pytest.raises(project_files.ProjectFileError, match="network share"):
        _save_and_load(project_files, document, tmp_path)


def test_old_project_with_a_network_export_folder_still_opens(project):
    """1.9.2 saved the export folder; loading ignores it and drops it."""
    project_files, document, tmp_path = project
    document["export"]["options"]["output_folder"] = r"\\nas\exports"
    loaded = _save_and_load(project_files, document, tmp_path)
    assert "output_folder" not in loaded["export"]["options"]


@pytest.mark.parametrize("project_at,media,ok", [
    (r"\\nas\video\p.vidkid", r"\\NAS\video\clip.mp4", True),
    ("//nas/video/p.vidkid", r"\\nas\other\clip.mp4", True),
    (r"\\nas\video\p.vidkid", r"\\evil\x\clip.mp4", False),
    (r"\\?\UNC\nas\video\p.vidkid", r"\\nas\video\clip.mp4", True),
    ("/home/me/p.vidkid", r"\\nas\video\clip.mp4", False),
])
def test_network_media_beside_a_network_project(project_at, media, ok):
    from videokidnapper.utils import project_files
    data = {"source": {"path": media, "relative_path": ""},
            "editor": {"images": []}, "export": {}}
    if ok:
        project_files._reject_network_paths(data, "", project_at)
    else:
        with pytest.raises(project_files.ProjectFileError, match="network share"):
            project_files._reject_network_paths(data, "", project_at)


def test_project_with_local_paths_still_loads(project):
    project_files, document, tmp_path = project
    loaded = _save_and_load(project_files, document, tmp_path)
    assert Path(loaded["resolved_source"]) == (tmp_path / "clip.mp4").resolve()


def test_project_keeps_source_title_and_link(project):
    project_files, _document, tmp_path = project
    document = project_files.build_document(
        tmp_path / "clip.mp4", {"range": [0.0, 1.0]}, {},
        source_title="Cat Video: Take 2", source_url="https://example.com/v/1")
    saved = project_files.save_document(tmp_path / "titled.vidkid", document)

    loaded = project_files.load_document(saved)

    assert loaded["source"]["title"] == "Cat Video: Take 2"
    assert loaded["source"]["url"] == "https://example.com/v/1"


def test_project_without_title_or_link_loads_as_before(project):
    project_files, document, tmp_path = project
    assert "title" not in document["source"] and "url" not in document["source"]
    loaded = _save_and_load(project_files, document, tmp_path)
    assert "title" not in loaded["source"] and "url" not in loaded["source"]


@pytest.mark.parametrize("title, url", [
    (["list"], "file:///etc/hosts"),
    (5, "javascript:alert(1)"),
    (None, 7),
])
def test_project_drops_a_bad_title_or_link(project, title, url):
    project_files, document, tmp_path = project
    document["source"]["title"] = title
    document["source"]["url"] = url
    loaded = _save_and_load(project_files, document, tmp_path)
    assert "title" not in loaded["source"] and "url" not in loaded["source"]


# ---------------------------------------------------------------------------
# S5: the Reddit fallback fetches only https links on Reddit's media hosts
# ---------------------------------------------------------------------------

def _reddit_error(target):
    return ("ERROR: Unsupported URL: https://www.reddit.com/media?url="
            + quote(target, safe=""))


@pytest.mark.parametrize("target", [
    "https://i.redd.it/abc.gif",
    "https://v.redd.it/abc/DASH_720.mp4",
    "https://redd.it/abc.gif",
])
def test_reddit_fallback_accepts_reddit_media_hosts(target):
    from videokidnapper.core import downloader
    assert downloader._reddit_media_url(_reddit_error(target)) == target


@pytest.mark.parametrize("target", [
    "file:///tmp/video.mp4",
    "http://i.redd.it/abc.gif",
    "https://example.com/abc.gif",
    "https://i.redd.it.example.com/abc.gif",
    "https://notredd.it/abc.gif",
    "http://10.0.0.1/abc.gif",
    "ftp://i.redd.it/abc.gif",
])
def test_reddit_fallback_ignores_other_links(target):
    from videokidnapper.core import downloader
    assert downloader._reddit_media_url(_reddit_error(target)) is None


def test_direct_media_fetch_refuses_other_links(monkeypatch):
    import urllib.request

    from videokidnapper.core import downloader

    def never(*_a, **_k):
        raise AssertionError("should not be fetched")

    monkeypatch.setattr(urllib.request, "urlopen", never)
    with pytest.raises(RuntimeError, match="not a Reddit media link"):
        downloader._download_direct_media("file:///tmp/video.mp4")


# ---------------------------------------------------------------------------
# S4 and F7: dependency floors and the playback packages
# ---------------------------------------------------------------------------

def _pyproject_dependencies():
    tomllib = pytest.importorskip("tomllib")
    with open(ROOT / "pyproject.toml", "rb") as fh:
        return tomllib.load(fh)["project"]["dependencies"]


def test_yt_dlp_floor_is_raised_everywhere():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "yt-dlp>=2024.07.01" in requirements.splitlines()
    assert "yt-dlp>=2024.07.01" in _pyproject_dependencies()


def test_pip_install_includes_the_playback_packages():
    """core.playback.is_available needs all three; without them a pip
    install plays the preview silently at a low frame rate."""
    deps = _pyproject_dependencies()
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    for pin in ("imageio-ffmpeg>=0.6.0", "sounddevice>=0.5.5"):
        assert pin in deps and pin in requirements
    assert "numpy>=2.2.6" in requirements
    assert "numpy>=2.2.6; python_version >= '3.10'" in deps
    assert any(d.startswith("numpy") and "python_version < '3.10'" in d for d in deps)


# ---------------------------------------------------------------------------
# C4, B14, F17: the CLI checks the range and the output, and names exports
# ---------------------------------------------------------------------------

def test_export_checks_match_the_editor():
    from videokidnapper.core import export_checks
    assert export_checks.MIN_SELECTION_S == 0.05
    assert export_checks.clamp_range(-1, 3, 4.0) == (0.0, 3.0)
    assert export_checks.clamp_range(3, 9, 4.0) == (3.0, 4.0)
    assert export_checks.clamp_range(10, 12, 4.0) is None
    assert export_checks.clamp_range(3, 1, 4.0) is None


@pytest.fixture
def cli_env(monkeypatch, tmp_path):
    import videokidnapper.core.ffmpeg_backend as backend
    from videokidnapper import cli
    from videokidnapper.core import export_checks

    env = types.SimpleNamespace(calls=[], names=[], probe={"has_video": True},
                                stub=b"x" * 2000, tmp=tmp_path)
    src = tmp_path / "My holiday.mp4"
    src.write_bytes(b"x")
    env.src = src

    monkeypatch.setattr(backend, "get_video_info", lambda p: {"duration": 4.0})
    monkeypatch.setattr(export_checks, "get_video_info", lambda p: env.probe)

    def encode(src, start, end, quality, out, **kw):
        env.calls.append((start, end, out))
        Path(out).write_bytes(env.stub)
        return out

    monkeypatch.setattr(backend, "trim_to_video", encode)
    monkeypatch.setattr(backend, "trim_to_gif", encode)

    def export_path(prefix, ext, **kw):
        env.names.append(kw.get("source_name"))
        return tmp_path / f"out.{ext}"

    monkeypatch.setattr("videokidnapper.utils.file_naming.generate_export_path",
                        export_path)
    env.run = lambda argv: cli._cli_main(cli._parse_args(argv))
    return env


@pytest.mark.parametrize("times", [["--start", "10", "--end", "12"],
                                   ["--start", "3", "--end", "1"],
                                   ["--start", "10"]])
def test_cli_refuses_a_range_outside_the_video(cli_env, capsys, times):
    assert cli_env.run(["--file", str(cli_env.src), *times]) == 2
    assert cli_env.calls == []
    assert "nothing to export" in capsys.readouterr().err


def test_cli_clamps_the_end_to_the_video(cli_env):
    assert cli_env.run(["--file", str(cli_env.src), "--start", "1", "--end", "60"]) == 0
    assert cli_env.calls[0][:2] == (1.0, 4.0)


def test_cli_runs_an_explicit_range_when_the_length_is_unknown(cli_env, monkeypatch):
    import videokidnapper.core.ffmpeg_backend as backend
    monkeypatch.setattr(backend, "get_video_info", lambda p: {"duration": 0.0})
    assert cli_env.run(["--file", str(cli_env.src), "--start", "0", "--end", "5"]) == 0
    assert cli_env.calls[0][:2] == (0.0, 5.0)


def test_cli_asks_for_an_end_when_the_length_is_unknown(cli_env, monkeypatch, capsys):
    import videokidnapper.core.ffmpeg_backend as backend
    monkeypatch.setattr(backend, "get_video_info", lambda p: {"duration": 0.0})
    assert cli_env.run(["--file", str(cli_env.src)]) == 2
    assert cli_env.calls == []
    assert "--end" in capsys.readouterr().err


def test_cli_deletes_an_empty_export_and_fails(cli_env, capsys):
    cli_env.probe = {"has_video": False}
    assert cli_env.run(["--file", str(cli_env.src)]) == 1
    assert not (cli_env.tmp / "out.mp4").exists()
    assert "empty" in capsys.readouterr().err


def test_cli_names_the_export_after_the_input_file(cli_env):
    assert cli_env.run(["--file", str(cli_env.src)]) == 0
    assert cli_env.names == ["My holiday"]


def test_cli_names_a_download_after_its_title(cli_env, monkeypatch):
    import videokidnapper.core.downloader as downloader
    monkeypatch.setattr(downloader, "download_video", lambda url: {
        "path": str(cli_env.src), "title": "Cat Video Take 2", "error": None})
    assert cli_env.run(["--url", "https://example.com/v"]) == 0
    assert cli_env.names == ["Cat Video Take 2"]


# ---------------------------------------------------------------------------
# Q10: a single file argument opens the GUI with that file
# ---------------------------------------------------------------------------

def test_gui_open_path_only_for_one_existing_file(tmp_path):
    from videokidnapper import cli
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")

    assert cli.gui_open_path([str(video)]) == str(video.resolve())
    assert cli.gui_open_path([]) is None
    assert cli.gui_open_path([str(tmp_path / "missing.mp4")]) is None
    assert cli.gui_open_path([str(tmp_path)]) is None
    assert cli.gui_open_path(["--file", str(video)]) is None
    assert cli.gui_open_path([str(video), "--cli"]) is None


def test_open_in_gui_routes_projects_and_videos():
    from videokidnapper import cli

    opened = []
    editor = types.SimpleNamespace(
        open_project=lambda p: opened.append(("project", p)) or True,
        _on_file_dropped=lambda p: opened.append(("video", p)),
    )
    app = types.SimpleNamespace(trim_tab=editor)

    assert cli.open_in_gui(app, "/x/a.VIDKID")
    assert cli.open_in_gui(app, "/x/b.mp4")
    assert opened == [("project", "/x/a.VIDKID"), ("video", "/x/b.mp4")]
    assert cli.open_in_gui(types.SimpleNamespace(), "/x/b.mp4") is False


def test_main_with_a_file_starts_the_gui_and_opens_it(monkeypatch, tmp_path):
    from videokidnapper import cli
    from videokidnapper.utils import certs, crash_log

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    events = []

    class FakeApp:
        def after_idle(self, fn, *args):
            events.append(("after_idle", fn, args))

        def mainloop(self):
            events.append(("mainloop",))

    monkeypatch.setitem(sys.modules, "videokidnapper.app",
                        types.SimpleNamespace(App=FakeApp))
    monkeypatch.setattr(certs, "ensure_ca_bundle", lambda: None)
    for name in ("start", "install_thread_hook", "finish"):
        monkeypatch.setattr(crash_log, name, lambda *a, **k: None)
    monkeypatch.setattr(cli, "_cli_main", lambda args: pytest.fail("CLI mode"))
    monkeypatch.setattr(sys, "argv", ["videokidnapper", str(video)])

    cli.main()

    (_, fn, args), last = events
    assert fn is cli.open_in_gui and args[1] == str(video.resolve())
    assert last == ("mainloop",)


# ---------------------------------------------------------------------------
# B12: time boxes round to the millisecond
# ---------------------------------------------------------------------------

def test_time_box_text_round_trips_every_millisecond():
    from videokidnapper.utils.time_format import hms_to_seconds, seconds_to_hms

    for ms in [*range(0, 120_000), *range(3_599_000, 3_601_000)]:
        text = seconds_to_hms(ms / 1000)
        assert int(text[-3:]) == ms % 1000
        assert seconds_to_hms(hms_to_seconds(text)) == text


def test_time_box_text_carries_a_rounded_second():
    from videokidnapper.utils.time_format import seconds_to_hms
    assert seconds_to_hms(2.3) == "00:00:02.300"
    assert seconds_to_hms(59.9996) == "00:01:00.000"
    assert seconds_to_hms(3599.9999) == "01:00:00.000"
    assert seconds_to_hms(-1) == "00:00:00.000"


# ---------------------------------------------------------------------------
# B11: ruler labels never read m:60
# ---------------------------------------------------------------------------

def test_ruler_labels_round_the_whole_time():
    from videokidnapper.ui.studio.timeline import format_tick
    assert format_tick(59.999999999999886, 2) == "1:00"
    assert format_tick(119.96, 0.5) == "2:00.0"
    assert format_tick(65, 5) == "1:05"


def test_ruler_ticks_are_exact_multiples():
    from videokidnapper.ui.studio.timeline import (
        TICK_STEPS, format_tick, ruler_ticks,
    )

    for step in TICK_STEPS:
        minor = step / 5
        for start in (0.0, 13.37, 59.9, 3599.5):
            ticks = list(ruler_ticks(start, start + step * 20, step))
            assert all(":60" not in format_tick(t, step) for t, _ in ticks)
            for t, major in ticks:
                k = round(t / minor)
                assert t == k * minor
                assert major == (k % 5 == 0)


# ---------------------------------------------------------------------------
# F3 / D8: imported captions are sized to the frame
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("short, size, box", [
    (None, 24, 8), (0, 24, 8), (360, 24, 8), (720, 32, 11), (1080, 48, 16), (2160, 96, 32),
])
def test_imported_captions_scale_with_the_frame(short, size, box):
    """Same rule as a typed Subtitle caption, so restyling keeps the size."""
    from videokidnapper.config import caption_size
    from videokidnapper.utils.srt_parser import srt_to_text_layers
    entries = [{"text": "hi", "start": 0.0, "end": 1.0}]
    kwargs = {} if short is None else {"frame_short_side": short}
    layer = srt_to_text_layers(entries, **kwargs)[0]
    assert (layer["fontsize"], layer["boxborderw"]) == (size, box)
    assert layer["fontsize"] == caption_size(24, short or 0)


def test_a_shared_project_keeps_the_link_but_not_its_tokens(tmp_path):
    from videokidnapper.utils import project_files
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    for url, kept in [
        ("https://www.youtube.com/watch?v=abc&si=tok#t=5", "https://www.youtube.com/watch?v=abc"),
        ("https://www.dropbox.com/s/x/a.mp4?rlkey=secret&dl=0", "https://www.dropbox.com/s/x/a.mp4"),
    ]:
        doc = project_files.build_document(video, {}, {}, source_url=url)
        assert doc["source"]["url"] == kept


@pytest.mark.parametrize("name", [r"\\evil\share\f", "/etc/passwd", "C:\\x", r"\??\UNC\e\f"])
def test_a_caption_font_name_is_never_a_path(tmp_path, name):
    pytest.importorskip("customtkinter")
    from videokidnapper.ui.text_layers import _find_font_path
    (tmp_path / "arial.ttf").write_bytes(b"x")
    found = _find_font_path(name, fonts_dir=str(tmp_path))
    assert Path(found).parent == tmp_path


def test_pip_leaves_out_user_inside_a_virtualenv(monkeypatch):
    from videokidnapper.utils import prereq_check
    monkeypatch.setattr(prereq_check, "in_virtualenv", lambda: True)
    assert "--user" not in prereq_check.pip_command("yt-dlp", upgrade=True)
    monkeypatch.setattr(prereq_check, "in_virtualenv", lambda: False)
    assert "--user" in prereq_check.pip_command("yt-dlp")


def test_a_probe_failure_keeps_the_export(tmp_path, monkeypatch):
    from videokidnapper.core import export_checks
    from videokidnapper.core.ffmpeg.probe import ProbeError, ProbeUnavailable
    out = tmp_path / "out.mp4"
    out.write_bytes(b"x" * 100)

    def timeout(_path):
        raise ProbeUnavailable("ffprobe timed out")

    monkeypatch.setattr(export_checks, "get_video_info", timeout)
    assert export_checks.export_output_ok(out) is True
    monkeypatch.setattr(export_checks, "get_video_info", lambda p: {"has_video": False})
    assert export_checks.export_output_ok(out) is False

    def garbage(_path):
        raise ProbeError("ffprobe exited 1")

    monkeypatch.setattr(export_checks, "get_video_info", garbage)
    assert export_checks.export_output_ok(out) is False
