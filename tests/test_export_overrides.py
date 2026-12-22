# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Frame rate, compression and GIF colors can each be set apart from Quality.

A Quality preset moved all three together, so the only way to a lower
frame rate was a preset that also compressed the picture harder.
"""

import json
import shutil
import subprocess

import pytest

from videokidnapper.config import PRESETS, effective_preset, preset_summary
from videokidnapper.core.ffmpeg.encode import _video_rate, trim_to_gif, trim_to_video
from videokidnapper.utils.size_estimator import estimate_bytes


def test_no_overrides_is_the_preset_itself():
    for options in (None, {}, {"export_fps": 0, "export_crf": 0, "export_gif_colors": 0}):
        assert effective_preset("Medium", options) == PRESETS["Medium"]


def test_overrides_change_one_number_each():
    p = effective_preset("High", {"export_fps": 12})
    assert (p["video_fps"], p["gif_fps"]) == (12, 12)
    assert p["video_crf"] == PRESETS["High"]["video_crf"]
    assert p["gif_colors"] == PRESETS["High"]["gif_colors"]
    assert p["short_side"] == PRESETS["High"]["short_side"]

    p = effective_preset("Low", {"export_crf": 18})
    assert p["video_crf"] == 18
    assert p["video_fps"] == PRESETS["Low"]["video_fps"]

    assert effective_preset("High", {"export_gif_colors": 32})["gif_colors"] == 32


def test_overrides_leave_the_shared_presets_alone():
    effective_preset("Medium", {"export_fps": 5, "export_crf": 34})
    assert PRESETS["Medium"]["video_fps"] == 30
    assert PRESETS["Medium"]["video_crf"] == 23


@pytest.mark.parametrize("value", [None, "", "junk", [], {}, True, -5, float("nan"), "0"])
def test_unusable_overrides_fall_back_to_the_preset(value):
    options = {"export_fps": value, "export_crf": value, "export_gif_colors": value}
    assert effective_preset("Medium", options) == PRESETS["Medium"]


def test_overrides_are_clamped():
    p = effective_preset("Medium", {"export_fps": 1000, "export_crf": 99,
                                    "export_gif_colors": 9999})
    assert (p["video_fps"], p["video_crf"], p["gif_colors"]) == (60, 40, 256)
    assert effective_preset("Medium", {"export_crf": 1})["video_crf"] == 10


def test_a_gif_never_goes_above_50_fps():
    p = effective_preset("High", {"export_fps": 60})
    assert (p["video_fps"], p["gif_fps"]) == (60, 50)


def test_an_mp4_still_never_goes_above_its_source():
    assert _video_rate(effective_preset("High", {"export_fps": 12}), 30) == "12"
    assert _video_rate(effective_preset("Low", {"export_fps": 60}), 30) == "30"


def test_quality_hint_shows_the_rates_in_use():
    assert preset_summary("Medium", {"export_fps": 10}) == \
        "720p · MP4 up to 10 fps · GIF 10 fps"
    assert preset_summary("Medium", {}) == preset_summary("Medium")


def test_size_estimate_follows_the_overrides():
    base = estimate_bytes(10, "High", "MP4", 1920, 1080, source_fps=30)
    slower = estimate_bytes(10, "High", "MP4", 1920, 1080, source_fps=30,
                            options={"export_fps": 15})
    rougher = estimate_bytes(10, "High", "MP4", 1920, 1080, source_fps=30,
                             options={"export_crf": 30})
    assert slower < base and rougher < base
    gif = estimate_bytes(10, "High", "GIF", 1920, 1080)
    assert estimate_bytes(10, "High", "GIF", 1920, 1080,
                          options={"export_fps": 12}) == gif // 2


# -- Real encodes ------------------------------------------------------------
needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("overrides") / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", "testsrc2=size=640x360:rate=30:duration=2",
         "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _stream(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
         "-show_entries", "stream=avg_frame_rate,nb_read_frames", "-of", "json",
         str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


@needs_ffmpeg
def test_mp4_frame_rate_drops_without_the_compression_changing(clip, tmp_path):
    options = {"hw_encoder": "off"}
    full = trim_to_video(str(clip), 0, 2, "High", str(tmp_path / "full.mp4"),
                         options=options)
    slow = trim_to_video(str(clip), 0, 2, "High", str(tmp_path / "slow.mp4"),
                         options={**options, "export_fps": 10})
    assert _stream(full)["avg_frame_rate"] == "30/1"
    assert _stream(slow)["avg_frame_rate"] == "10/1"
    assert int(_stream(slow)["nb_read_frames"]) == 20


@needs_ffmpeg
def test_mp4_compression_changes_without_the_frame_rate_changing(clip, tmp_path):
    options = {"hw_encoder": "off"}
    light = tmp_path / "light.mp4"
    heavy = tmp_path / "heavy.mp4"
    trim_to_video(str(clip), 0, 2, "Medium", str(light),
                  options={**options, "export_crf": 15})
    trim_to_video(str(clip), 0, 2, "Medium", str(heavy),
                  options={**options, "export_crf": 34})
    assert _stream(light)["avg_frame_rate"] == _stream(heavy)["avg_frame_rate"] == "30/1"
    assert heavy.stat().st_size < light.stat().st_size


@needs_ffmpeg
def test_gif_frame_rate_follows_the_override(clip, tmp_path):
    out = trim_to_gif(str(clip), 0, 2, "High", str(tmp_path / "out.gif"),
                      options={"export_fps": 5, "export_gif_colors": 16})
    assert int(_stream(out)["nb_read_frames"]) == 10


# -- The Export page ---------------------------------------------------------
# Above the options-model tests: their module-wide root must not exist
# while the real App does.
@needs_ffmpeg
def test_export_page_sets_the_overrides(clip):
    import time
    import tkinter

    try:
        tkinter.Tk().destroy()
    except tkinter.TclError as exc:
        pytest.skip(f"no usable display: {exc}")
    pytest.importorskip("customtkinter", reason="needs customtkinter")

    from videokidnapper.utils import settings
    settings.set("auto_update_check", False)
    for key in ("export_fps", "export_crf", "export_gif_colors"):
        settings.set(key, 0)

    from videokidnapper.app import App
    app = App()

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.update()
            time.sleep(0.01)

    try:
        pump(0.3)
        ed = app.trim_tab
        assert ed._load_path(str(clip))
        pump(0.5)
        ed._apply_platform_preset("YouTube 1080p")
        app.show_workspace("export")
        pump(0.2)
        page = app.export_workspace
        quality = ed.quality_var.get()
        assert page.quality_hint.cget("text") == preset_summary(quality)

        ed.options.fps_var.set("10 fps")
        page._quality_override_picked("10 fps")
        pump(0.2)
        assert "up to 10 fps" in page.quality_hint.cget("text")
        assert ed.platform_var.get() == "Custom"
        assert ed.quality_var.get() == quality
        assert ed.options.get_options()["export_crf"] == 0

        # A platform preset means its own quality again.
        ed._apply_platform_preset("YouTube 1080p")
        pump(0.2)
        assert ed.options.quality_overrides()["export_fps"] == 0
        assert page.quality_hint.cget("text") == preset_summary(ed.quality_var.get())

        # The page is built to be read without scrolling at the default size.
        from videokidnapper.config import WINDOW_SIZE
        app.geometry(WINDOW_SIZE)
        pump(0.4)
        project = page.pages["project"]
        # A small screen (CI runners) clamps the window, so work out the room
        # the page would have at the default height from what surrounds it.
        around = app.winfo_height() - project._parent_canvas.winfo_height()
        default_height = int(WINDOW_SIZE.split("x")[1])
        assert project.winfo_reqheight() <= default_height - around
    finally:
        app.destroy()


# -- The options model -------------------------------------------------------
@pytest.fixture(scope="module")
def root():
    ctk = pytest.importorskip("customtkinter", reason="needs customtkinter")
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


def test_options_start_from_quality_and_carry_the_overrides(root):
    from videokidnapper.ui.editor_options import FROM_QUALITY, EditorOptions
    from videokidnapper.utils import settings

    for key in ("export_fps", "export_crf", "export_gif_colors"):
        settings.set(key, 0)
    opts = EditorOptions(root)
    assert opts.fps_var.get() == opts.crf_var.get() == FROM_QUALITY
    assert effective_preset("Medium", opts.get_options()) == PRESETS["Medium"]

    opts.fps_var.set("12 fps")
    opts.crf_var.set("Light (CRF 18)")
    opts.gif_colors_var.set("32 colors")
    wanted = {"export_fps": 12, "export_crf": 18, "export_gif_colors": 32}
    assert {k: opts.get_options()[k] for k in wanted} == wanted
    assert {k: opts.to_settings()[k] for k in wanted} == wanted


def test_a_project_restores_the_overrides(root):
    from videokidnapper.ui.editor_options import FROM_QUALITY, EditorOptions

    opts = EditorOptions(root)
    opts.apply_options({"export_fps": 10, "export_crf": 28})
    assert opts.fps_var.get() == "10 fps"
    assert opts.crf_var.get() == "Heavy (CRF 28)"
    opts.apply_options({"export_fps": 11, "export_crf": ["junk"]})  # hand-edited
    assert opts.fps_var.get() in ("10 fps", "12 fps")
    assert opts.crf_var.get() == FROM_QUALITY
    opts.apply_options({})  # a project from before the overrides
    assert opts.quality_overrides() == {
        "export_fps": 0, "export_crf": 0, "export_gif_colors": 0,
        "export_short_side": 0, "export_target_mb": 0.0}


def test_reset_goes_back_to_the_preset(root):
    from videokidnapper.ui.editor_options import EditorOptions

    opts = EditorOptions(root)
    opts.fps_var.set("5 fps")
    opts.reset_quality_overrides()
    assert opts.quality_overrides()["export_fps"] == 0
