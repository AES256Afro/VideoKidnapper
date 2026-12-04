# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""The Export page's size: measured from a sample encode, not guessed."""

import os
import shutil
import subprocess
import types

import pytest

from videokidnapper.core import size_probe
from videokidnapper.core.ffmpeg import _internals
from videokidnapper.core.ffmpeg_backend import trim_to_gif, trim_to_video

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg / ffprobe not on PATH")

_OPTIONS = {"hw_encoder": "off"}


@pytest.fixture(autouse=True)
def _fresh_binaries(monkeypatch):
    monkeypatch.setattr(_internals, "_ffmpeg", None)
    monkeypatch.setattr(_internals, "_ffprobe", None)
    monkeypatch.setattr(_internals, "_hw_encoders_cache", None)


def test_three_samples_spread_over_the_selection():
    assert size_probe.sample_windows([(0, 30)]) == (
        (4.0, 6.0), (14.0, 16.0), (24.0, 26.0))
    assert size_probe.sample_windows([(10, 30)]) == (
        (12.333, 14.333), (19.0, 21.0), (25.667, 27.667))


def test_samples_follow_the_ranges_in_order_and_stay_inside_them():
    assert size_probe.sample_windows([(0, 3), (10, 30)]) == (
        (10.0, 12.0), (17.5, 19.5), (25.167, 27.167))


def test_a_short_selection_is_sampled_whole():
    assert size_probe.sample_windows([(5.0, 7.5)]) == ((5.0, 7.5),)
    assert size_probe.sample_windows([(0, 2), (5, 7)]) == (
        (0.0, 2.0), (5.0, 7.0))


def test_no_usable_range_gives_no_sample():
    assert size_probe.sample_windows([]) == ()
    assert size_probe.sample_windows([(4, 4)]) == ()


@needs_ffmpeg
@pytest.mark.parametrize("fmt", ["MP4", "GIF"])
def test_a_sample_predicts_the_export_within_15_percent(tmp_path, monkeypatch, fmt):
    monkeypatch.setattr(size_probe, "TEMP_DIR", tmp_path / "temp")
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", "testsrc2=size=640x360:rate=30", "-f", "lavfi",
         "-i", "sine=frequency=440", "-t", "12", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)],
        check=True, capture_output=True, timeout=60)
    windows = size_probe.sample_windows([(1.0, 11.0)])
    rate = size_probe.measure_bytes_per_second(
        str(src), windows, "Medium", fmt, options=_OPTIONS)
    encode = trim_to_gif if fmt == "GIF" else trim_to_video
    out = encode(str(src), 1.0, 11.0, "Medium",
                 str(tmp_path / f"full.{fmt.lower()}"), options=_OPTIONS)
    actual = os.path.getsize(out)
    assert rate is not None
    assert abs(rate * 10.0 - actual) / actual < 0.15
    # The sample is not left behind.
    assert list((tmp_path / "temp").iterdir()) == []


def test_a_failed_sample_is_no_measurement(tmp_path, monkeypatch):
    monkeypatch.setattr(size_probe, "TEMP_DIR", tmp_path)
    rate = size_probe.measure_bytes_per_second(
        str(tmp_path / "missing.mp4"), ((0.0, 2.0),), "Low", "MP4",
        options=_OPTIONS)
    assert rate is None
    assert list(tmp_path.iterdir()) == []


# --- The editor -------------------------------------------------------------

customtkinter = pytest.importorskip("customtkinter", reason="needs customtkinter")
from videokidnapper.ui.trim_tab import TrimTab  # noqa: E402

E = types.SimpleNamespace


def _editor(fmt="MP4", options=None):
    ed = E(video_path="clip.mp4",
           video_info={"width": 1920, "height": 1080, "fps": 30.0},
           timeline=object(),
           format_var=E(get=lambda: fmt),
           quality_var=E(get=lambda: "High"),
           export_options=E(get_options=lambda: dict(options or {})),
           text_layers=E(get_all_layers=lambda: []),
           image_layers=E(get_all_layers=lambda: []),
           _measured_rates={}, scheduled=[], emitted=[])
    ed._gather_ranges = lambda: [(0.0, 20.0)]
    ed._emit_state = lambda: ed.emitted.append(ed.size_estimate_text)
    ed._schedule_measure = ed.scheduled.append
    ed._estimate_key = lambda r, f, o: TrimTab._estimate_key(ed, r, f, o)
    return ed


def test_the_estimate_is_measured_when_nothing_is_known_yet():
    ed = _editor()
    TrimTab._update_size_estimate(ed)
    assert len(ed.scheduled) == 1
    assert ed.size_estimate_bytes > 0      # the formula, until measured


def test_a_measured_rate_replaces_the_formula():
    ed = _editor()
    TrimTab._update_size_estimate(ed)
    key = ed.scheduled[0]
    ed._measured_rates[key] = 250_000.0    # bytes per second
    ed.scheduled.clear()
    TrimTab._update_size_estimate(ed)
    assert ed.size_estimate_bytes == 5_000_000
    assert ed.size_estimate_text == "about 4.8 MB"
    assert ed.scheduled == []


def test_a_change_to_the_picture_measures_again():
    ed = _editor()
    TrimTab._update_size_estimate(ed)
    first = ed.scheduled[0]
    ed._measured_rates[first] = 250_000.0
    ed.text_layers = E(get_all_layers=lambda: [{"text": "hi"}])
    TrimTab._update_size_estimate(ed)
    assert ed.scheduled[-1] != first


def test_audio_only_keeps_the_mp3_formula():
    ed = _editor(options={"audio_only": True})
    TrimTab._update_size_estimate(ed)
    assert ed.scheduled == []
    assert ed.size_estimate_bytes == 192_000 * 20 // 8
