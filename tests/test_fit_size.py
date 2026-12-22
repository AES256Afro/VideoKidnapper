# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Exporting to a size limit, the Resolution override and saved presets.

A quality preset fixes the picture and lets the size fall where it may,
so a "Discord" export of a long clip still came out too big to upload.
"""

import json
import os
import shutil
import subprocess

import pytest

from videokidnapper.config import PRESETS, effective_preset, preset_summary
from videokidnapper.core import fit_size
from videokidnapper.core.fit_size import MB, plan_fit, target_bytes
from videokidnapper.core.ffmpeg.encode import trim_to_gif, trim_to_video
from videokidnapper.core.ffmpeg.filters import _build_final_scale, _build_scale_filter
from videokidnapper.utils.size_estimator import estimate_bytes

HD = {"width": 1920, "height": 1080, "fps": 30.0}


# -- Resolution override -----------------------------------------------------
def test_resolution_replaces_the_presets_size_only():
    p = effective_preset("High", {"export_short_side": 480})
    assert p["short_side"] == 480
    assert p["video_crf"] == PRESETS["High"]["video_crf"]
    assert effective_preset("Ultra", {"export_short_side": 720})["short_side"] == 720
    assert preset_summary("High", {"export_short_side": 480}).startswith("480p")


def test_resolution_is_clamped_and_never_scales_up():
    assert effective_preset("Low", {"export_short_side": 5})["short_side"] == 120
    assert effective_preset("Low", {"export_short_side": "junk"}) == PRESETS["Low"]
    assert _build_scale_filter("Low", 1920, 1080, {"export_short_side": 720}) == "scale=-2:720"
    assert _build_scale_filter("Low", 640, 360, {"export_short_side": 720}) is None


def test_resolution_reaches_the_aspect_box_and_the_estimate():
    opts = {"aspect_preset": "9:16", "export_short_side": 480}
    assert _build_final_scale("High", HD, opts) == "scale=480:854"
    small = estimate_bytes(10, "High", "MP4", 1920, 1080, options={"export_short_side": 480})
    assert small < estimate_bytes(10, "High", "MP4", 1920, 1080)


# -- The size limit ----------------------------------------------------------
@pytest.mark.parametrize("value", [None, "", "junk", [], {}, True, 0, -3, float("nan")])
def test_no_usable_limit_means_no_fitting(value):
    assert target_bytes({"export_target_mb": value}) == 0
    assert target_bytes(None) == 0


def test_limit_is_megabytes_and_clamped():
    assert target_bytes({"export_target_mb": 10}) == 10 * MB
    assert target_bytes({"export_target_mb": "2.5"}) == int(2.5 * MB)
    assert target_bytes({"export_target_mb": 0.001}) == int(0.5 * MB)


# -- The plan ----------------------------------------------------------------
def test_a_short_clip_keeps_its_frame():
    plan = plan_fit("MP4", 10, 1920, 1080, 30, 25 * MB)
    assert (plan["export_short_side"], plan["export_fps"], plan["fits"]) == (1080, 30, True)


def test_a_longer_clip_gives_up_frame_size_to_fit():
    sides = [plan_fit("MP4", seconds, 1920, 1080, 30, 10 * MB)["export_short_side"]
             for seconds in (10, 60, 180, 600)]
    assert sides == sorted(sides, reverse=True) and sides[0] > sides[-1]


def test_the_planned_bitrate_stays_inside_the_limit():
    for seconds in (5, 40, 240):
        plan = plan_fit("MP4", seconds, 1920, 1080, 30, 10 * MB)
        total_kbps = plan["export_video_kbps"] + fit_size.AUDIO_KBPS
        assert total_kbps * 1000 / 8 * seconds <= 10 * MB


def test_a_clip_that_fits_easily_is_not_padded_to_the_limit():
    plan = plan_fit("MP4", 3, 640, 360, 30, 50 * MB)
    assert plan["export_video_kbps"] * 1000 / 8 * 3 < 5 * MB


def test_pinned_numbers_are_kept():
    plan = plan_fit("MP4", 120, 1920, 1080, 60, 10 * MB, {"export_fps": 24})
    assert plan["export_fps"] == 24
    plan = plan_fit("MP4", 120, 1920, 1080, 60, 10 * MB, {"export_short_side": 1080})
    assert plan["export_short_side"] == 1080 and plan["export_fps"] < 60
    plan = plan_fit("GIF", 20, 1920, 1080, 30, 5 * MB, {"export_fps": 10})
    assert plan["export_fps"] == 10


def test_an_impossible_limit_says_so_and_still_plans_the_smallest():
    plan = plan_fit("MP4", 3600, 1920, 1080, 30, 1 * MB)
    assert plan["fits"] is False
    assert plan["export_short_side"] <= 240
    gif = plan_fit("GIF", 600, 1920, 1080, 30, 1 * MB)
    assert gif["fits"] is False and gif["export_short_side"] == 120


def test_a_gif_plan_never_goes_above_the_source():
    plan = plan_fit("GIF", 2, 320, 180, 12, 50 * MB)
    assert plan["export_short_side"] == 180 and plan["export_fps"] == 12


def test_muted_and_silent_clips_spend_the_audio_share_on_the_picture():
    loud = plan_fit("MP4", 120, 1920, 1080, 30, 5 * MB)
    for quiet in (plan_fit("MP4", 120, 1920, 1080, 30, 5 * MB, {"mute": True}),
                  plan_fit("MP4", 120, 1920, 1080, 30, 5 * MB, has_audio=False)):
        assert quiet["export_video_kbps"] > loud["export_video_kbps"]


def test_fit_options_drop_the_limit_and_the_graphics_card():
    out = fit_size.fit_options({"export_target_mb": 10, "hw_encoder": "auto", "speed": 2},
                               {"export_short_side": 720, "export_fps": 24,
                                "export_video_kbps": 900, "fits": True})
    assert "export_target_mb" not in out and "fits" not in out
    assert out["hw_encoder"] == "off" and out["speed"] == 2
    assert out["export_video_kbps"] == 900


# -- Real encodes ------------------------------------------------------------
needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def busy_clip(tmp_path_factory):
    """Noise over a test card: hard to compress, so a limit has to work."""
    path = tmp_path_factory.mktemp("fit") / "busy.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=8",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
         "-vf", "noise=alls=20:allf=t", "-c:v", "libx264", "-preset", "ultrafast",
         "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
        check=True)
    return path


def _video(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


@needs_ffmpeg
def test_an_mp4_comes_out_inside_the_limit(busy_clip, tmp_path):
    plain = trim_to_video(str(busy_clip), 0, 8, "High", str(tmp_path / "plain.mp4"),
                          options={"hw_encoder": "off"})
    assert os.path.getsize(plain) > 2 * MB      # the limit below is a real squeeze
    fitted = trim_to_video(str(busy_clip), 0, 8, "High", str(tmp_path / "fit.mp4"),
                           options={"export_target_mb": 1})
    assert 0 < os.path.getsize(fitted) <= 1 * MB
    assert _video(fitted)["height"] < 720


@needs_ffmpeg
def test_a_gif_is_shrunk_until_it_fits(busy_clip, tmp_path):
    seen = []
    fitted = trim_to_gif(str(busy_clip), 0, 2, "High", str(tmp_path / "fit.gif"),
                         options={"export_target_mb": 1},
                         progress_callback=seen.append)
    assert 0 < os.path.getsize(fitted) <= 1 * MB
    assert seen[-1] == 1.0 and seen == sorted(seen)


@needs_ffmpeg
def test_a_pinned_resolution_survives_the_fit(busy_clip, tmp_path):
    fitted = trim_to_video(str(busy_clip), 0, 8, "Low", str(tmp_path / "pin.mp4"),
                           options={"export_target_mb": 2, "export_short_side": 720})
    assert _video(fitted)["height"] == 720
    assert os.path.getsize(fitted) <= 2 * MB


@needs_ffmpeg
def test_audio_only_ignores_the_limit(busy_clip, tmp_path):
    out = trim_to_video(str(busy_clip), 0, 8, "High", str(tmp_path / "a.mp3"),
                        options={"export_target_mb": 0.5, "audio_only": True})
    assert out and os.path.getsize(out) > 0


@needs_ffmpeg
def test_cli_fits_to_a_size(busy_clip, tmp_path):
    from videokidnapper import cli

    out = tmp_path / "cli.mp4"
    code = cli._cli_main(cli._parse_args(
        ["--file", str(busy_clip), "--start", "0", "--end", "8", "--format", "MP4",
         "--max-mb", "1", "--out", str(out)]))
    assert code == 0 and 0 < out.stat().st_size <= 1 * MB


# -- The finished-export card ------------------------------------------------
def test_result_lines_report_real_sizes_and_the_limit(tmp_path):
    from videokidnapper.ui.studio.export_progress import result_lines

    small, big = tmp_path / "small.mp4", tmp_path / "big.mp4"
    small.write_bytes(b"x" * (MB // 2))
    big.write_bytes(b"x" * (MB + MB // 2))
    head, detail, ok = result_lines([str(small)])
    assert (head, ok) == ("Saved small.mp4", True) and "KB" in detail
    head, detail, ok = result_lines([str(small)], MB)
    assert ok and detail.endswith("fits 1 MB")
    head, detail, ok = result_lines([str(small), str(big)], MB)
    assert head == "Saved 2 files" and not ok
    assert "big.mp4" in detail and "over 1 MB" in detail and "Shorten" in detail
    assert result_lines([str(tmp_path / "gone.mp4")])[0] == "Saved gone.mp4"


# -- Saved presets -----------------------------------------------------------
def test_saved_presets_round_trip_and_are_cleaned():
    from videokidnapper.ui import platform_presets as pp
    from videokidnapper.utils import settings

    settings.set("user_presets", [])
    assert pp.save_user_preset({"name": "  Meme   GIF ", "quality": "Low", "format": "GIF",
                                "aspect": "Source", "export_fps": 12,
                                "target_mb": 8}) is None
    saved = pp.get_preset("Meme GIF")
    assert saved["format"] == "GIF" and saved["export_fps"] == 12 and saved["target_mb"] == 8
    assert pp.size_limit_mb("Meme GIF") == 8
    # Saving the same name again replaces it.
    pp.save_user_preset({"name": "Meme GIF", "quality": "High", "format": "MP4"})
    assert [p["quality"] for p in pp.user_presets()] == ["High"]
    assert "built-in" in pp.save_user_preset({"name": "TikTok"})
    assert "name" in pp.save_user_preset({"name": "   "})
    pp.remove_user_preset("Meme GIF")
    assert pp.user_presets() == []

    # Hand-edited settings: junk is dropped, bad numbers become "none".
    settings.set("user_presets", ["junk", {"name": "Odd", "quality": "Nope",
                                           "export_crf": "x", "target_mb": -4}, 7])
    (odd,) = pp.user_presets()
    assert (odd["quality"], odd["export_crf"], odd["target_mb"]) == ("Medium", 0, 0.0)
    settings.set("user_presets", "not a list")
    assert pp.user_presets() == []
    settings.set("user_presets", [])


# -- The Export page ---------------------------------------------------------
@needs_ffmpeg
def test_export_page_fits_to_a_size_and_saves_a_preset(busy_clip):
    import time
    import tkinter

    try:
        tkinter.Tk().destroy()
    except tkinter.TclError as exc:
        pytest.skip(f"no usable display: {exc}")
    pytest.importorskip("customtkinter", reason="needs customtkinter")

    from videokidnapper.ui.studio.export_workspace import FIT_SEGMENT
    from videokidnapper.utils import settings
    settings.set("auto_update_check", False)
    settings.set("user_presets", [])
    for key in ("export_fps", "export_crf", "export_short_side", "export_target_mb"):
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
        assert ed._load_path(str(busy_clip))
        pump(0.5)
        app.show_workspace("export")
        pump(0.2)
        page = app.export_workspace

        ed._apply_platform_preset("YouTube 1080p")
        pump(0.2)
        assert ed.options.target_mb() == 0 and ed.fit_plan is None
        assert page.quality_seg.get() == "High"

        # A platform with an upload limit turns fitting on.
        ed._apply_platform_preset("Discord (10 MB)")
        pump(0.2)
        assert ed.options.get_options()["export_target_mb"] == 10
        assert page.quality_seg.get() == FIT_SEGMENT
        assert ed.fit_plan and ed.fit_plan["fits"]
        assert "at most 10 MB" in page.summary_label.cget("text")
        assert "chosen to fit" in page.summary_label.cget("text")
        assert page.fine_menus["Compression"].cget("state") == "disabled"
        assert app.quick_export_btn.cget("text").endswith("MP4 10 MB")

        # A typed limit, and a resolution set by hand is kept.
        page.target_entry.insert(0, "2.5 mb")
        page._target_typed()
        ed.options.res_var.set("720p")
        page._quality_override_picked()
        pump(0.2)
        assert ed.options.target_mb() == 2.5 and ed.platform_var.get() == "Custom"
        assert ed.fit_plan["export_short_side"] == 720

        # Back to a quality: no limit; the limit is remembered for next time.
        page._quality_picked("Medium")
        pump(0.2)
        assert ed.options.target_mb() == 0 and ed.quality_var.get() == "Medium"
        assert page.fine_menus["Compression"].cget("state") == "normal"
        page._quality_picked(FIT_SEGMENT)
        pump(0.2)
        assert ed.options.target_mb() == 2.5

        # Save all of that under a name, switch away, come back.
        page._name_preset(True)
        pump(0.1)
        page.preset_name_entry.insert(0, "Small 720")
        page._save_preset()
        pump(0.2)
        assert ed.platform_var.get() == "Small 720" and "Small 720" in page.platform_buttons
        assert page.preset_action.cget("text") == "Remove this preset"
        ed._apply_platform_preset("TikTok")
        pump(0.2)
        assert ed.options.target_mb() == 0 and ed.options.res_var.get() != "720p"
        ed._apply_platform_preset("Small 720")
        pump(0.2)
        assert ed.options.target_mb() == 2.5 and ed.options.res_var.get() == "720p"
        page._remove_preset()
        pump(0.2)
        assert "Small 720" not in page.platform_buttons
        assert ed.platform_var.get() == "Custom"
    finally:
        app.destroy()
