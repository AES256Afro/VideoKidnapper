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
    ed = E(range_queue=store, timeline=E(get_values=lambda: selection),
           video_info={"fps": fps})
    ed._same_range_tolerance = lambda: TrimTab._same_range_tolerance(ed)
    ed.selection_is_saved = lambda: TrimTab.selection_is_saved(ed)
    return ed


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


class _Var:
    def __init__(self, value=None):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


@pytest.mark.parametrize("short,outline,box,shadow", [
    (540, 2, 8, 2), (1080, 4, 16, 4), (2160, 8, 32, 8),
])
def test_caption_outline_box_and_shadow_follow_the_frame(short, outline, box, shadow):
    from videokidnapper.ui.text_layers import TextLayer

    layer = E(master=E(frame_short_side=short), **{
        name: _Var() for name in ("position_var", "size_var", "box_var",
                                  "outline_var", "shadow_var", "color_var")})
    TextLayer._on_style_change(layer, "Caption")
    assert layer._borderw == outline
    assert layer._shadow_offset == (shadow, shadow)
    TextLayer._on_style_change(layer, "Subtitle")
    assert layer._boxborderw == box


def test_quick_export_button_is_rebuilt_only_when_it_changes(monkeypatch):
    from videokidnapper import app as app_module

    calls = []
    btn = E(configure=lambda **kw: calls.append(kw))
    monkeypatch.setattr(app_module.T, "set_enabled", lambda b, on: calls.append(on))
    editor = E(options=E(audio_only_var=_Var(False), target_mb=lambda: 0), format_var=_Var("MP4"),
               quality_var=_Var("Medium"), video_path="clip.mp4")
    fake = E(trim_tab=editor, quick_export_btn=btn)
    for _ in range(5):
        app_module.App._refresh_quick_export(fake)
    assert len(calls) == 2
    editor.quality_var.set("High")
    app_module.App._refresh_quick_export(fake)
    assert len(calls) == 4


def test_seek_times_never_use_exponent_notation():
    import inspect

    from videokidnapper.core import playback, whisper_captions
    for module in (playback, whisper_captions):
        assert "str(max(" not in inspect.getsource(module)


def test_a_project_source_that_is_not_a_video_is_refused(tmp_path, monkeypatch):
    from videokidnapper.utils import project_files

    lure = tmp_path / "lure.hta"
    lure.write_bytes(b"x")
    monkeypatch.setattr(project_files, "load_document",
                        lambda path: {"resolved_source": str(lure)})
    notes = []
    ed = E(_notify=lambda message, level="info": notes.append(level))
    assert TrimTab.open_project(ed, tmp_path / "p.vidkid") is False
    assert notes == ["error"]


def test_the_system_player_never_gets_a_non_video(monkeypatch):
    from videokidnapper.ui import trim_tab
    opened = []
    monkeypatch.setattr(trim_tab, "open_path", opened.append)
    TrimTab._play_in_system(E(video_path="/x/lure.hta"))
    TrimTab._play_in_system(E(video_path="/x/clip.mp4"))
    assert opened == ["/x/clip.mp4"]


def test_a_range_saved_twice_is_exported_twice():
    """A, B, A on purpose: a joined clip that repeats A keeps the repeat."""
    ed = _editor([(1.0, 2.0), (5.0, 6.0), (1.0, 2.0)], (1.0, 2.0))
    assert TrimTab._gather_ranges(ed) == [(1.0, 2.0), (5.0, 6.0), (1.0, 2.0)]


def test_frames_of_a_120_fps_clip_never_share_a_cache_key(monkeypatch):
    from videokidnapper.core import preview
    preview.clear_cache()
    calls = []
    monkeypatch.setattr(preview, "extract_frame",
                        lambda path, t, **_k: calls.append(t) or E(load=lambda: None))
    for n in range(40):
        preview.get_frame_at("clip.mp4", n / 120)
    assert len(calls) == 40
    preview.clear_cache()


def test_export_page_asks_the_editor_whether_the_selection_is_saved():
    ed = _editor([(1.0, 2.0)], (1.0, 2.0))
    assert TrimTab.selection_is_saved(ed) is True
    ed = _editor([(1.0, 2.0)], (3.0, 4.0))
    assert TrimTab.selection_is_saved(ed) is False


def test_a_time_box_fires_only_when_its_text_changes():
    from videokidnapper.ui.studio.controls import TimeField
    fired = []
    box = E(var=_Var("00:00:02.000"), command=fired.append, _check=lambda: None)
    box._shown = "00:00:02.000"
    TimeField._fire(box)
    assert fired == []
    box.var.set("00:00:03.000")
    TimeField._fire(box)
    TimeField._fire(box)
    assert fired == ["00:00:03.000"]
