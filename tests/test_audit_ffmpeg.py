# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the 2026-12-03 audit fixes in the ffmpeg layer.

Each test names the finding it covers. Those that run ffmpeg are skipped
when it is not on PATH, like ``test_export_timing_ffmpeg``.
"""

import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import pytest

from videokidnapper.core.ffmpeg import _internals, concat, encode, probe


ffmpeg_missing = shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None
needs_ffmpeg = pytest.mark.skipif(ffmpeg_missing, reason="ffmpeg / ffprobe not on PATH")

_OPTIONS = {"hw_encoder": "off"}


@pytest.fixture(autouse=True)
def _fresh_binaries(monkeypatch):
    monkeypatch.setattr(_internals, "_ffmpeg", None)
    monkeypatch.setattr(_internals, "_ffprobe", None)
    monkeypatch.setattr(_internals, "_hw_encoders_cache", None)


@pytest.fixture
def own_tempdir(tmp_path, monkeypatch):
    """Point ``tempfile`` at an empty folder, to see what is left in it."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args],
                   check=True, capture_output=True, timeout=60)


def _stream_duration(path, stream):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", stream,
         "-show_entries", "stream=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True, timeout=30)
    return float(out.stdout.strip())


def _frame_count(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True, timeout=30)
    return int(out.stdout.strip())


@pytest.fixture(scope="module")
def clip30(tmp_path_factory):
    """4 s of test pattern at 30 fps with a tone, 160x90."""
    path = tmp_path_factory.mktemp("src") / "clip30.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x90:r=30:d=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(path))
    return path


# --------------------------------------------------------------------------
# B7 / F4: the GIF frame rate is taken after the speed change
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_slow_motion_gif_keeps_the_preset_frame_rate(clip30, tmp_path):
    out = tmp_path / "slow.gif"
    result = encode.trim_to_gif(str(clip30), 0, 1.0, "Medium", str(out),
                                options={**_OPTIONS, "speed": 0.5})
    assert result
    # 1 s at 0.5x is 2 s of GIF at Medium's 15 fps. Taking fps= before
    # the slow-down gave 15 frames, played at 7.5 a second.
    assert _frame_count(out) >= 28


# --------------------------------------------------------------------------
# C8: a failed palette pass stops before pass 2 and keeps its own advice
# --------------------------------------------------------------------------

def test_palette_pass_reports_its_return_code(tmp_path):
    if ffmpeg_missing:
        pytest.skip("ffmpeg not on PATH")
    cmd = [_internals._get_ffmpeg(), "-y", "-i", str(tmp_path / "missing.mp4"),
           str(tmp_path / "p.png")]
    rc, tail = encode._palette_pass(cmd, 1.0, None, None)
    assert rc != 0
    assert "No such file" in tail


@pytest.mark.parametrize("rc, tail, advice_word", [
    (1, "No space left on device", "full"),
    (0, "", None),       # exit 0 but an empty palette file
])
def test_failed_palette_pass_skips_pass_two(monkeypatch, tmp_path, rc, tail, advice_word):
    monkeypatch.setattr(encode, "get_video_info", lambda _p: {
        "has_video": True, "has_audio": False, "width": 160, "height": 90,
        "fps": 30.0, "duration": 4.0})
    monkeypatch.setattr(encode, "_palette_pass", lambda *a, **k: (rc, tail))

    def no_second_pass(*_a, **_k):
        raise AssertionError("pass 2 ran on a failed palette")
    monkeypatch.setattr(encode.subprocess, "Popen", no_second_pass)
    _internals.take_failure_advice()

    assert encode.trim_to_gif("in.mp4", 0, 1, "Medium", str(tmp_path / "o.gif"),
                              options=_OPTIONS) is None
    advice = _internals.take_failure_advice()
    assert advice
    if advice_word:
        assert advice_word in advice
    assert "damaged" not in advice


# --------------------------------------------------------------------------
# C9: temp files on error paths
# --------------------------------------------------------------------------

def test_audio_only_gif_leaves_no_palette(monkeypatch, own_tempdir, tmp_path):
    monkeypatch.setattr(encode, "get_video_info", lambda _p: {
        "has_video": False, "has_audio": True, "duration": 4.0})
    for _ in range(3):
        with pytest.raises(encode.NoVideoTrackError):
            encode.trim_to_gif("a.m4a", 0, 1, "Medium", str(tmp_path / "o.gif"))
    assert list(own_tempdir.iterdir()) == []


def test_failed_webp_transcode_removes_its_file(monkeypatch, own_tempdir, tmp_path):
    from PIL import Image

    from videokidnapper.utils import animated_media

    webp = tmp_path / "anim.webp"
    frames = [Image.new("RGBA", (20, 20), (i * 40, 0, 0, 255)) for i in range(4)]
    frames[0].save(webp, save_all=True, append_images=frames[1:], duration=100, loop=0)
    media = animated_media.probe_overlay(webp)
    assert media.needs_transcode

    def full_disk(self, *_a, **_k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Image.Image, "save", full_disk)
    assert animated_media.transcode_to_gif(media) is None
    assert list(own_tempdir.iterdir()) == []


def test_failed_audio_extract_removes_its_file(monkeypatch, own_tempdir, tmp_path):
    from videokidnapper.core import whisper_captions

    class Failed:
        returncode = 1
        stderr = b"boom"
    monkeypatch.setattr(whisper_captions.subprocess, "run", lambda *a, **k: Failed())
    with pytest.raises(RuntimeError):
        whisper_captions.extract_audio_segment("v.mp4", ffmpeg="ffmpeg")
    assert list(own_tempdir.iterdir()) == []

    def timed_out(cmd, **_k):
        raise subprocess.TimeoutExpired(cmd, 300)
    monkeypatch.setattr(whisper_captions.subprocess, "run", timed_out)
    with pytest.raises(subprocess.TimeoutExpired):
        whisper_captions.extract_audio_segment("v.mp4", ffmpeg="ffmpeg")
    assert list(own_tempdir.iterdir()) == []


# --------------------------------------------------------------------------
# B2: a one-frame GIF sticker; U5: a sticker that is not an image
# --------------------------------------------------------------------------

def _sticker_layer(path):
    return {"path": str(path), "position": "top_left", "scale": 1.0,
            "opacity": 1.0, "start": 0, "end": 5, "x": 10, "y": 10}


def test_still_gif_is_not_given_the_image2_loop_flag(tmp_path):
    from PIL import Image

    from videokidnapper.utils.animated_media import probe_overlay

    still = tmp_path / "still.gif"
    Image.new("RGBA", (20, 20), (255, 0, 0, 255)).save(still)
    media = probe_overlay(still)
    assert media.is_animated is False
    assert media.input_args() == ["-stream_loop", "-1"]


@needs_ffmpeg
@pytest.mark.parametrize("kind", ["mp4", "gif"])
def test_still_gif_sticker_exports(clip30, tmp_path, kind):
    from PIL import Image

    still = tmp_path / "still.gif"
    Image.new("RGB", (40, 40), (255, 0, 0)).save(still)
    out = tmp_path / f"out.{kind}"
    export = encode.trim_to_video if kind == "mp4" else encode.trim_to_gif
    result = export(str(clip30), 0, 1.5, "Medium", str(out),
                    image_layers=[_sticker_layer(still)], options=_OPTIONS)
    assert result, "a one-frame GIF sticker failed the export"
    frame = tmp_path / f"last_{kind}.png"
    _ffmpeg("-sseof", "-0.2", "-i", str(out), "-update", "1", str(frame))
    r, g, b = Image.open(frame).convert("RGB").getpixel((25, 25))
    assert r > 180 and g < 80 and b < 80, "sticker missing late in the clip"


def test_unreadable_sticker_is_refused_by_name(tmp_path, own_tempdir):
    from PIL import Image

    from videokidnapper.utils.animated_media import (
        UnreadableImageError, resolve_overlay_inputs,
    )

    fake = tmp_path / "fake.png"
    fake.write_text("not a picture")
    webp = tmp_path / "anim.webp"
    frames = [Image.new("RGBA", (20, 20), (i * 40, 0, 0, 255)) for i in range(4)]
    frames[0].save(webp, save_all=True, append_images=frames[1:], duration=100, loop=0)

    with pytest.raises(UnreadableImageError, match=r"Image 2 can't be read: fake\.png"):
        resolve_overlay_inputs([{"path": str(webp)}, {"path": str(fake)}])
    # The WebP converted for layer 1 is not left behind.
    assert list(own_tempdir.iterdir()) == []


@needs_ffmpeg
def test_unreadable_sticker_stops_the_export_before_ffmpeg(clip30, tmp_path):
    from videokidnapper.utils.animated_media import UnreadableImageError

    fake = tmp_path / "fake.png"
    fake.write_text("not a picture")
    out = tmp_path / "o.mp4"
    result = {}

    def run():
        try:
            encode.trim_to_video(str(clip30), 0, 1, "Medium", str(out),
                                 image_layers=[_sticker_layer(fake)], options=_OPTIONS)
        except UnreadableImageError as exc:
            result["error"] = str(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout=20)
    assert not worker.is_alive(), "the export hung on an unreadable sticker"
    assert result.get("error") == "Image 1 can't be read: fake.png"
    assert not out.exists()


# --------------------------------------------------------------------------
# C2: the transition join uses the clips' encoder choice and quality
# --------------------------------------------------------------------------

@pytest.mark.parametrize("preset, options, want_pref, want_crf", [
    (None, None, "auto", "20"),
    ("Medium", {"hw_encoder": "off"}, "off", "23"),
    ("Ultra", {"hw_encoder": "auto"}, "off", "15"),
    ("Low", {}, "auto", "28"),
])
def test_transition_join_follows_the_export_settings(
        monkeypatch, tmp_path, preset, options, want_pref, want_crf):
    seen = {}
    monkeypatch.setattr(concat, "_probe_clip_duration", lambda _p: 2.0)
    monkeypatch.setattr(concat, "get_video_info", lambda _p: {"has_audio": False})

    def pick(preference="auto"):
        seen["pref"] = preference
        return "libx264"
    monkeypatch.setattr(concat, "pick_video_encoder", pick)

    def popen(cmd, **_k):
        seen["cmd"] = cmd
        return object()
    monkeypatch.setattr(concat.subprocess, "Popen", popen)
    monkeypatch.setattr(concat, "_finish_concat", lambda _p, out, *_a: out)

    kwargs = {} if preset is None else {"preset_name": preset, "options": options}
    concat.concat_clips_with_transition(
        ["a.mp4", "b.mp4"], str(tmp_path / "j.mp4"), transition="crossfade", **kwargs)
    assert seen["pref"] == want_pref
    cmd = seen["cmd"]
    assert cmd[cmd.index("-crf") + 1] == want_crf


# --------------------------------------------------------------------------
# B8: joined sound stays with the picture
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_five_clip_crossfade_keeps_sound_in_step(tmp_path):
    src = tmp_path / "src15.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x90:r=15:d=12",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(src))
    ranges = [(0.0, 0.73), (1.0, 1.62), (2.0, 2.71), (3.0, 3.64), (5.0, 5.69)]
    clips = []
    for i, (a, b) in enumerate(ranges):
        out = tmp_path / f"c{i}.mp4"
        assert encode.trim_to_video(str(src), a, b, "Low", str(out), options=_OPTIONS)
        clips.append(str(out))

    joined = tmp_path / "joined.mp4"
    assert concat.concat_clips_with_transition(
        clips, str(joined), transition="crossfade", duration=0.2,
        preset_name="Low", options=_OPTIONS)
    video = _stream_duration(joined, "v:0")
    audio = _stream_duration(joined, "a:0")
    # Before the fix the sound ended about 0.2 s before the picture.
    assert abs(video - audio) < 0.05, (video, audio)


# --------------------------------------------------------------------------
# S6: a path that looks like an option
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_probe_reads_a_file_named_like_an_option(clip30, tmp_path, monkeypatch):
    shutil.copy(clip30, tmp_path / "-report")
    monkeypatch.chdir(tmp_path)
    info = probe._probe("-report")
    assert info["width"] == 160 and info["has_video"]
    assert not list(tmp_path.glob("ffprobe-*.log"))


# --------------------------------------------------------------------------
# B6 / B15: frame-exact seeks, and a frame at the very end
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_stepping_at_2997_shows_each_frame_once(tmp_path):
    src = tmp_path / "n2997.mp4"
    # Each frame one grey level brighter than the last.
    _ffmpeg("-f", "lavfi", "-i", "nullsrc=s=32x32:r=30000/1001:d=1,"
            "geq=lum='16+N*12':cb=128:cr=128",
            "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", str(src))
    fps = 30000 / 1001
    levels = [probe.extract_frame(str(src), n / fps).convert("L").getpixel((16, 16))
              for n in range(10)]
    steps = [b - a for a, b in zip(levels, levels[1:])]
    # A repeated frame is a 0 step, a skipped one a double step.
    assert all(8 <= s <= 20 for s in steps), levels


@needs_ffmpeg
def test_seek_to_the_end_still_returns_a_frame(tmp_path):
    a = tmp_path / "a30.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x48:r=30:d=4", "-pix_fmt", "yuv420p", str(a))
    b = tmp_path / "n2997.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x48:r=30000/1001:d=1.001",
            "-pix_fmt", "yuv420p", str(b))
    # The sound runs 2 s past the picture.
    c = tmp_path / "long_audio.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x48:r=30:d=4",
            "-f", "lavfi", "-i", "sine=d=6", "-pix_fmt", "yuv420p", "-c:a", "aac", str(c))
    for path, times in ((a, (3.98, 4.0)), (b, (0.981, 1.001)), (c, (4.0, 6.0))):
        for t in times:
            assert probe.extract_frame(str(path), t) is not None, (path.name, t)


# --------------------------------------------------------------------------
# F13: the waveform follows the video's timeline
# --------------------------------------------------------------------------

@needs_ffmpeg
def test_short_audio_is_not_stretched_over_the_timeline(tmp_path):
    src = tmp_path / "short_audio.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=64x48:r=15:d=8",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-pix_fmt", "yuv420p", "-c:a", "aac", str(src))
    peaks = probe.extract_waveform(str(src), buckets=8, duration=8.0)
    assert len(peaks) == 8
    assert min(peaks[:2]) > 0.05
    assert max(peaks[3:]) < 0.01, peaks


def test_peaks_pad_with_silence_to_the_total():
    import struct

    raw = struct.pack("<4h", 16000, -16000, 16000, -16000)
    assert probe._peaks(raw, 4, total_samples=8) == [
        16000 / 32767.0, 16000 / 32767.0, 0.0, 0.0]


# --------------------------------------------------------------------------
# B13 / F22: a font path with an apostrophe
# --------------------------------------------------------------------------

_FONT = Path(__file__).resolve().parents[1] / "assets" / "branding" / "fonts" / "AlfaSlabOne-Regular.ttf"


def _render_caption(fontfile):
    from videokidnapper.utils.ffmpeg_escape import escape_path

    vf = (f"drawtext=fontfile='{escape_path(fontfile)}':text='Hg'"
          ":fontsize=40:x=5:y=5:fontcolor=white")
    out = subprocess.run(
        [_internals._get_ffmpeg(), "-v", "error", "-f", "lavfi",
         "-i", "color=black:s=120x60:d=0.1", "-frames:v", "1", "-vf", vf,
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, timeout=30)
    return out.stdout


@needs_ffmpeg
@pytest.mark.skipif(not _FONT.exists(), reason="branding font not in this checkout")
def test_font_path_with_an_apostrophe_draws_that_font(tmp_path):
    plain = tmp_path / "plain.ttf"
    shutil.copy(_FONT, plain)
    quoted_dir = tmp_path / "O'Brien Fonts"
    quoted_dir.mkdir()
    quoted = quoted_dir / "font.ttf"
    shutil.copy(_FONT, quoted)

    reference = _render_caption(plain)
    assert reference
    assert _render_caption(quoted) == reference
    # Control: a font that is not there draws something else (the fallback).
    assert _render_caption(tmp_path / "nope.ttf") != reference


# --------------------------------------------------------------------------
# B4: screen recordings are encoded at the rate they were captured
# --------------------------------------------------------------------------

class _SlowMss:
    """mss stand-in whose PNG save takes 150 ms, like a 4K screen."""

    class tools:
        @staticmethod
        def to_png(_rgb, size, output):
            import time

            from PIL import Image
            time.sleep(0.15)
            Image.new("RGB", size, (0, 0, 80)).save(output)

    class _Shot:
        rgb = b""
        size = (64, 48)

    class mss:
        monitors = [None, {"left": 0, "top": 0, "width": 64, "height": 48}]

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def grab(self, _target):
            return _SlowMss._Shot()


def test_measured_rate():
    from videokidnapper.core.screen_capture import measured_rate

    assert measured_rate(25, 4.1, 15) == round(25 / 4.1, 3)
    assert measured_rate(100, 4.0, 15) == 15
    assert measured_rate(0, 0.0, 15) == 15


def test_slow_capture_reports_the_real_rate(monkeypatch, tmp_path):
    import time

    from videokidnapper.core import screen_capture

    monkeypatch.setattr(screen_capture, "_get_mss", lambda: _SlowMss)
    began = time.monotonic()
    folder, fps, count = screen_capture.record_screen(1.5, fps=15, temp_base=tmp_path)
    wall = time.monotonic() - began
    assert count >= 2
    assert fps < 10, "150 ms per frame cannot be 15 fps"
    assert abs(count / fps - wall) < 0.25

    if ffmpeg_missing:
        return
    out = tmp_path / "rec.mp4"
    assert encode.frames_to_video(str(folder), fps, "Medium", str(out))
    # Encoded at the asked-for 15 fps it came out about a third as long.
    assert abs(_stream_duration(out, "v:0") - wall) < 0.3


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("size", ["1280x701", "701x1280"])
def test_an_odd_screen_size_scales_to_an_even_one(tmp_path, size):
    """Without a frame size the scale expression keeps the short side
    under the cap; an odd one made libx264 refuse a screen recording."""
    from videokidnapper.core.ffmpeg.filters import _build_scale_filter
    out = tmp_path / "o.mp4"
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=red:s={size}:d=0.2",
         "-vf", _build_scale_filter("High"), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
        capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
