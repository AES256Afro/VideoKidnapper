# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Editor fixes from the 2026-12-03 audit: ranges, frame steps, caption size."""

import types

import pytest

pytest.importorskip("customtkinter", reason="needs customtkinter")

from videokidnapper.config import caption_size  # noqa: E402
from videokidnapper.ui.trim_tab import RangeStore, TrimTab  # noqa: E402

E = types.SimpleNamespace


def _editor(saved, selection, fps=30.0):
    store = RangeStore()
    for start, end in saved:
        store.add_range(start, end)
    return E(range_queue=store, timeline=E(get_values=lambda: selection),
             video_info={"fps": fps})


def test_q_then_export_does_not_repeat_the_last_range():
    ed = _editor([(2.0, 5.0), (8.0, 9.5)], (8.0, 9.5))
    assert TrimTab._gather_ranges(ed) == [(2.0, 5.0), (8.0, 9.5)]


def test_a_new_selection_is_still_exported():
    ed = _editor([(2.0, 5.0)], (6.0, 7.0))
    assert TrimTab._gather_ranges(ed) == [(2.0, 5.0), (6.0, 7.0)]


def test_a_selection_within_half_a_frame_counts_as_saved():
    ed = _editor([(2.0, 5.0)], (2.01, 5.0))
    assert TrimTab._gather_ranges(ed) == [(2.0, 5.0)]


def test_no_saved_ranges_exports_the_selection():
    assert TrimTab._gather_ranges(_editor([], (1.0, 2.0))) == [(1.0, 2.0)]


@pytest.mark.parametrize("fps", [29.97002997, 30.0, 23.976, 120.0])
def test_frame_steps_land_on_each_frame_in_turn(fps):
    seeks = []
    ed = E(video_path="x.mp4", video_info={"fps": fps}, playhead=0.0)
    ed._seek = lambda t: (seeks.append(t), setattr(ed, "playhead", t))
    for _ in range(40):
        TrimTab.keyboard_step_frame(ed, 1)
    frames = [round(t * fps, 6) for t in seeks]
    assert frames == [float(n) for n in range(1, 41)]
    TrimTab.keyboard_step_frame(ed, -1)
    assert round(ed.playhead * fps) == 39


@pytest.mark.parametrize("short,expected", [
    (0, 24), (360, 24), (540, 24), (720, 32), (1080, 48), (2160, 96),
])
def test_caption_size_follows_the_frame(short, expected):
    assert caption_size(24, short) == expected


def test_a_downloaded_videos_link_is_saved_in_the_project(tmp_path):

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    ed = E(video_path=str(video), source_title=None, source_url=None)
    ed._load_path = lambda path, then: then()
    ed._notify = lambda *_a: None
    TrimTab._on_downloaded_video(ed, str(video), "YouTube", "Cat video",
                                 url="https://www.youtube.com/watch?v=abc")
    ed._snapshot = lambda: {"range": [0.0, 1.0]}
    ed._project_export_state = lambda: {}
    source = TrimTab._project_document(ed)["source"]
    assert source["title"] == "Cat video"
    assert source["url"] == "https://www.youtube.com/watch?v=abc"
