# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""UI fixes from the 2026-12-03 audit: opening files on macOS, what batch
export inherits from Edit, project files and the export folder, GIF loop
counts, the cookie browser list, segmented controls and disabled buttons."""

import sys

import pytest

ctk = pytest.importorskip("customtkinter", reason="needs customtkinter")

from tests.test_themes import contrast  # noqa: E402
from videokidnapper.ui import theme as T  # noqa: E402
from videokidnapper.ui.batch_export_tab import batch_options, inherited_lines  # noqa: E402
from videokidnapper.ui.editor_options import (  # noqa: E402
    GIF_LOOP_CHOICES, EditorOptions, gif_loop_flag,
)
from videokidnapper.ui.source_bar import (  # noqa: E402
    COOKIE_FILE_CHOICE, NO_COOKIES_CHOICE, browser_choices,
)
from videokidnapper.ui.studio import controls as C  # noqa: E402
from videokidnapper.utils import file_open, settings  # noqa: E402


@pytest.fixture(scope="module")
def root():
    try:
        instance = ctk.CTk()
    except Exception as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no usable display: {type(exc).__name__}: {exc}")
    instance.withdraw()
    yield instance
    try:
        instance.destroy()
    except Exception:
        pass


# -- Open and Show in folder ------------------------------------------------
@pytest.fixture
def launches(monkeypatch):
    calls = []
    monkeypatch.setattr(file_open.subprocess, "Popen", lambda argv: calls.append(argv))
    monkeypatch.setattr(file_open.os, "startfile",
                        lambda p: calls.append(["startfile", p]), raising=False)
    return calls


@pytest.mark.parametrize("platform,expected", [
    ("darwin", ["open", "/v/clip.mp4"]),
    ("linux", ["xdg-open", "/v/clip.mp4"]),
    ("win32", ["startfile", "/v/clip.mp4"]),
])
def test_open_path_uses_the_platform_opener(monkeypatch, launches, platform, expected):
    monkeypatch.setattr(file_open.sys, "platform", platform)
    file_open.open_path("/v/clip.mp4")
    assert launches == [expected]


@pytest.mark.parametrize("platform,expected", [
    ("darwin", ["open", "-R", "/v/clip.mp4"]),
    ("linux", ["xdg-open", "/v"]),
])
def test_reveal_path_uses_the_platform_file_manager(monkeypatch, launches,
                                                    platform, expected):
    monkeypatch.setattr(file_open.sys, "platform", platform)
    file_open.reveal_path("/v/clip.mp4")
    assert launches == [expected]


def test_reveal_path_on_windows_selects_the_file(monkeypatch, launches):
    monkeypatch.setattr(file_open.sys, "platform", "win32")
    file_open.reveal_path("/v/clip.mp4")
    assert launches[0][:2] == ["explorer", "/select,"]


def test_no_ui_module_calls_xdg_open_itself():
    """The copies that ran xdg-open on macOS are gone; only the helper may."""
    from pathlib import Path
    ui = Path(file_open.__file__).resolve().parent.parent / "ui"
    mine = ("history_tab.py", "batch_export_tab.py", "studio/export_workspace.py",
            "studio/export_progress.py")
    for name in mine:
        assert "xdg-open" not in (ui / name).read_text(encoding="utf-8"), name


# -- Batch export and the Edit page ------------------------------------------
_EDIT = {"speed": 1.0, "rotate": 0, "aspect_preset": "Source", "mute": False,
         "audio_only": False, "crop": {"x": 0, "y": 0, "w": 400, "h": 400},
         "color_brightness": 0.0}


def test_batch_options_never_carry_the_hand_crop():
    options = batch_options(_EDIT, audio_only=False)
    assert "crop" not in options
    assert options["speed"] == 1.0 and options["audio_only"] is False
    assert batch_options(_EDIT, audio_only=True)["audio_only"] is True
    assert "crop" in _EDIT  # the Edit page keeps its own crop


def test_batch_summary_shows_mute_only_when_on():
    assert not any("mute" in line.lower() for line in inherited_lines(_EDIT, ""))
    lines = inherited_lines(dict(_EDIT, mute=True), "")
    assert "Sound: muted" in lines


# -- Project files ----------------------------------------------------------
def test_a_project_does_not_change_the_export_folder(root, tmp_path):
    own = str(tmp_path / "mine")
    settings.set("output_folder", own)
    opts = EditorOptions(root)
    opts.apply_options({"output_folder": str(tmp_path / "LaunchAgents"), "speed": 2.0})
    assert opts.get_output_folder() == own
    assert settings.get("output_folder") == own
    assert opts.get_options()["speed"] == 2.0


# -- GIF loop count ----------------------------------------------------------
@pytest.mark.parametrize("label,flag", [
    ("Forever", 0), ("Once", -1), ("2×", 1), ("3×", 2), ("5×", 4),
])
def test_gif_loop_label_is_the_number_of_plays(label, flag):
    plays = dict(GIF_LOOP_CHOICES)[label]
    assert gif_loop_flag(plays) == flag


def test_gif_loop_flag_is_never_one_extra_play_for_a_single_play():
    assert gif_loop_flag(1) == -1
    assert gif_loop_flag("junk") == 0


def test_gif_loop_export_value_and_saved_setting(root):
    settings.set("gif_loop", 3)  # saved by an older build as "3×"
    opts = EditorOptions(root)
    assert opts.gif_loop_var.get() == "3×"
    assert opts.get_options()["gif_loop"] == 2
    assert opts.to_settings()["gif_loop"] == 3


def test_gif_loop_from_old_and_new_projects(root):
    opts = EditorOptions(root)
    opts.apply_options({"gif_loop": 5})  # older project: the label's key
    assert opts.gif_loop_var.get() == "5×"
    saved = opts.get_options()
    opts.apply_options({"gif_loop": 0})
    opts.apply_options(saved)  # newer project: gif_loop is the -loop value
    assert opts.gif_loop_var.get() == "5×"


# -- Cookie browsers -------------------------------------------------------
def test_cookie_browsers_include_safari_on_macos_only():
    mac = browser_choices("darwin")
    linux = browser_choices("linux")
    assert {"safari", "chromium", "vivaldi", "chrome", "firefox"} <= set(mac)
    assert "safari" not in linux and {"chromium", "vivaldi"} <= set(linux)
    assert mac[0] == NO_COOKIES_CHOICE and mac[-1] == COOKIE_FILE_CHOICE


def test_cookie_browsers_fall_back_when_yt_dlp_is_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "yt_dlp.cookies", None)
    choices = browser_choices("darwin")
    assert {"safari", "chromium", "vivaldi", "chrome"} <= set(choices)


# -- Segmented controls ------------------------------------------------------
@pytest.mark.parametrize("key", sorted(T.PALETTES))
def test_selected_segment_stands_out_more_than_hover(key):
    p = T.PALETTES[key]
    selected = contrast(p["ACCENT"], p["BG_SURFACE"])
    hover = contrast(p["BG_HOVER"], p["BG_SURFACE"])
    assert selected >= 3.0
    assert hover < selected


def test_selected_segment_takes_accent_fill_and_text(root):
    seg = C.segmented(root, ["GIF", "MP4", "MP3"])
    seg.set("MP4")
    buttons = seg._buttons_dict
    assert buttons["MP4"].cget("fg_color") == T.ACCENT
    assert buttons["MP4"].cget("text_color") == T.TEXT_ON_ACCENT
    assert buttons["GIF"].cget("text_color") == T.TEXT
    seg.set("GIF")
    assert buttons["MP4"].cget("text_color") == T.TEXT
    assert buttons["MP4"].cget("fg_color") == T.BG_SURFACE
    assert buttons["GIF"].cget("text_color") == T.TEXT_ON_ACCENT
    seg.destroy()


# -- Disabled buttons ----------------------------------------------------------
def test_disabled_primary_button_loses_its_fill(root):
    btn = T.button(root, "Export", variant="primary", state="disabled")
    assert btn.cget("state") == "disabled"
    assert btn.cget("fg_color") == T.BG_RAISED
    assert btn.cget("text_color_disabled") == T.TEXT_DIM
    T.set_enabled(btn, True)
    assert btn.cget("state") == "normal"
    assert btn.cget("fg_color") == T.ACCENT
    btn.destroy()


def test_set_enabled_switches_variant(root):
    btn = T.button(root, "Export", variant="primary")
    T.set_enabled(btn, True, variant="danger")
    assert btn.cget("fg_color") == T.DANGER
    T.set_enabled(btn, False)
    assert btn.cget("fg_color") == T.BG_RAISED
    T.set_enabled(btn, True)
    assert btn.cget("fg_color") == T.DANGER
    btn.destroy()


def test_disabled_ghost_button_stays_transparent(root):
    btn = T.button(root, "Show in folder", variant="ghost", state="disabled")
    assert btn.cget("fg_color") == "transparent"
    assert btn.cget("state") == "disabled"
    btn.destroy()
