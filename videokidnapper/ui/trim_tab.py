# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
"""The Studio Edit workspace.

Layout, with no page scrolling:

    ┌ Media ───┬ Preview ──────────────────────┬ Inspector ─────┐
    │ add/open │ canvas tools                  │ Clip Text      │
    │ record   │ video                         │ Image Color    │
    │ this clip│ timecode · transport · in/out │                │
    ├──────────┴───────────────────────────────┴────────────────┤
    │ Timeline: ruler, ranges, text, image, video, audio lanes   │
    └────────────────────────────────────────────────────────────┘

The class keeps its historical name and public API (``app.trim_tab``,
``open_project``, ``receive_url``, keyboard handlers, ...) so dialogs,
plugins and the CLI-adjacent code that call into it keep working.

Captions live in ``TextLayersPanel`` as plain ``TextLayer`` objects and
image overlays in ``ImageLayersPanel`` rows; they are the data model and
are never shown. The Inspector edits one selected row at a time and the
timeline draws them all as clips.
"""

import os
import shutil
import tempfile
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from videokidnapper.config import (
    EXPORT_FORMATS, PRESETS, SUPPORTED_VIDEO_EXTENSIONS,
)
from videokidnapper.core.ffmpeg_backend import (
    concat_clips_with_transition, frames_to_video,
    get_video_info, take_failure_advice, trim_to_gif, trim_to_video,
)
from videokidnapper.core.export_checks import (  # noqa: F401  (re-exported)
    MIN_SELECTION_S, clamp_range, export_output_ok,
)
from videokidnapper.core.preview import clear_cache
from videokidnapper.core.screen_capture import record_screen
from videokidnapper.ui import theme as T
from videokidnapper.ui.editor_options import EditorOptions
from videokidnapper.ui.image_layers import SUPPORTED_IMAGE_EXTS, ImageLayersPanel
from videokidnapper.core import fit_size
from videokidnapper.ui.platform_presets import RENAMED, get_preset
from videokidnapper.ui.studio import controls as C
from videokidnapper.ui.studio.icons import glyph, icon_button, icon_font
from videokidnapper.ui.studio.inspector import Inspector
from videokidnapper.ui.studio.timeline import (
    MAX_ZOOM, TimelineView, transport_play_x, transport_timecode,
)
from videokidnapper.ui.text_layers import TextLayersPanel
from videokidnapper.ui.theme import button, set_enabled
from videokidnapper.ui.video_player import VideoPlayer
from videokidnapper.utils import project_files, settings
from videokidnapper.utils.coerce import coerce_float
from videokidnapper.utils.file_open import open_path
from videokidnapper.utils.threads import wait_for_thread
from videokidnapper.utils.file_naming import generate_export_path
from videokidnapper.core.size_probe import measure_bytes_per_second, sample_windows
from videokidnapper.utils.size_estimator import estimate_bytes, human_bytes
from videokidnapper.utils.srt_parser import parse_srt_file, srt_to_text_layers
from videokidnapper.utils.time_format import seconds_to_hms, hms_to_seconds
from videokidnapper.utils.undo import UndoStack

MEDIA_W = 250
MEDIA_RAIL_W = 44
INSPECTOR_W = 340
_FRAME_COALESCE_MS = 15
_PREVIEW_REFRESH_MS = 40
_PLAY_POLL_MS = 80
# How the save question before closing names what is about to happen.
_ENDING = {"close": "closing", "restart": "restarting", "update": "updating"}


def short_duration(seconds):
    """Compact clip length for labels: ``0:42``, ``12:05``, ``1:02:03``."""
    total = int(round(max(0.0, float(seconds or 0))))
    minutes, secs = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def clip_time(seconds):
    """A time to a tenth of a second: ``0:07.5``, ``1:55.0``, ``1:02:03.4``."""
    tenths = int(round(max(0.0, float(seconds or 0)) * 10))
    whole, tenth = divmod(tenths, 10)
    minutes, secs = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}.{tenth}"
    return f"{minutes}:{secs:02d}.{tenth}"


def selection_summary(start, end, duration):
    """What the timeline bar says about the part that will be exported."""
    if duration <= 0:
        return "  Open a video to trim it  "
    if start <= 0.001 and end >= duration - 0.001:
        return f"  Keeping the whole video  ·  {clip_time(duration)}  "
    return (f"  Keeping {clip_time(start)} to {clip_time(end)}"
            f"  ·  {max(0.0, end - start):.1f} s  ")


class RangeStore:
    """Saved ranges: what the old ``RangeQueue`` held, minus its widget."""

    MIN_LENGTH = MIN_SELECTION_S

    def __init__(self, on_change=None):
        self._ranges = []
        self._on_change = on_change

    def _changed(self):
        if self._on_change:
            self._on_change()

    def contains(self, rng, tolerance=1e-3):
        """True when a saved range starts and ends within ``tolerance`` of ``rng``."""
        return any(abs(rng[0] - s) <= tolerance and abs(rng[1] - e) <= tolerance
                   for s, e in self._ranges)

    def add_range(self, start, end):
        # The same range may be saved twice on purpose: A, B, A joins into
        # a clip that repeats A.
        if end - start < self.MIN_LENGTH:
            return False
        self._ranges.append((float(start), float(end)))
        self._changed()
        return True

    def remove(self, index):
        if 0 <= index < len(self._ranges):
            del self._ranges[index]
            self._changed()

    def move(self, index, delta):
        """Move one range earlier (-1) or later (+1); True if it moved.

        Joined exports follow this order. An out-of-range move is a no-op
        so a stale index from a redrawn list cannot raise.
        """
        target = index + delta
        if not (0 <= index < len(self._ranges) and 0 <= target < len(self._ranges)):
            return False
        self._ranges[index], self._ranges[target] = (
            self._ranges[target], self._ranges[index])
        self._changed()
        return True

    def clear(self):
        if self._ranges:
            self._ranges.clear()
            self._changed()

    def set_ranges(self, ranges):
        self._ranges = [(float(s), float(e)) for s, e in ranges]
        self._changed()

    def get_ranges(self):
        return list(self._ranges)


class TrimTab(ctk.CTkFrame):
    """Studio Edit workspace (historical name kept for compatibility)."""

    def __init__(self, master, app, **kwargs):
        super().__init__(master, fg_color=T.BORDER, corner_radius=0, **kwargs)
        self.app = app
        self.video_path = None
        # The name exports derive from. For a download this is the real
        # title yt-dlp reported; for a local file it is the filename.
        # Kept separately because the downloaded file's stem is
        # truncated to 80 chars by the output template.
        self.source_title = None
        self.source_url = None
        self.video_info = None
        self._toast = None

        # Undo/redo machinery. ``_restoring`` guards the widget callbacks
        # that would otherwise record a new snapshot while we're applying
        # one; ``_snapshot_after_id`` debounces rapid-fire edits (typing,
        # slider scrub) into a single history entry per settled state.
        self._undo_stack = UndoStack(cap=50)
        self._restoring = False
        self._snapshot_after_id = None
        self._snapshot_debounce_ms = 350
        self._autosave_after_id = None
        self._autosave_debounce_ms = 1500
        self.current_project_path = None
        self._project_dirty = False
        # Set while the startup recovery prompt is unanswered, so closing
        # the app then leaves the autosave alone (see request_close).
        self._recovery_pending = False
        self._recovery_path = None
        self._recovery_prompt = None

        self.playhead = 0.0
        self.selected_text_index = None
        self.selected_image_index = None
        self.size_estimate_text = ""
        self.size_estimate_bytes = 0
        # The settings a size limit works out to (core.fit_size.plan_fit),
        # None when exporting at a quality.
        self.fit_plan = None
        # Measured sizes, bytes per source second, by what the export
        # would encode (see _estimate_key).
        self._measured_rates = {}
        self._measure_after_id = None
        self._measure_cancel = None
        self.download_bar = None          # set by the Import workspace
        self.export_progress = None       # set by the Export workspace
        self.record_panel = None          # set by the Import workspace
        self._state_listeners = []
        self._frame_after_id = None
        self._pending_frame_t = None
        self._preview_after_id = None
        self._crop_on = False
        self._media_thumb = None

        self._build_ui()

    # ------------------------------------------------------------------
    # Wiring for other workspaces
    # ------------------------------------------------------------------
    def set_toast(self, toast):
        self._toast = toast

    def _notify(self, message, level="info"):
        if self._toast:
            self._toast.show(message, level)

    def add_state_listener(self, callback):
        """``callback()`` runs whenever export-relevant state changes."""
        self._state_listeners.append(callback)

    def _emit_state(self):
        for callback in list(self._state_listeners):
            try:
                callback()
            except Exception:
                pass

    def _show_workspace(self, key):
        show = getattr(self.app, "show_workspace", None)
        if callable(show):
            show(key)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self):
        self._build_models()

        self.grid_columnconfigure(0, minsize=MEDIA_W, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(2, minsize=INSPECTOR_W, weight=0)
        self.grid_rowconfigure(0, weight=1)

        self.media_panel = self._build_media_panel()
        self.media_rail = self._build_media_rail()
        self._set_media_collapsed(bool(settings.get("media_panel_collapsed", False)),
                                  persist=False)
        self._build_preview().grid(row=0, column=1, sticky="nsew")
        self.inspector = Inspector(self, self, width=INSPECTOR_W)
        self.inspector.pack_propagate(False)
        self.inspector.grid(row=0, column=2, sticky="nsew", padx=(1, 0))
        self._build_timeline().grid(row=1, column=0, columnspan=3, sticky="ew", pady=(1, 0))

        self._update_project_status()
        self._update_timecode()
        self._update_keep_label(0.0, 0.0)

    def _build_models(self):
        self.options = EditorOptions(self)
        # Historical name: export, projects and presets call through it.
        self.export_options = self.options
        self.options.add_listener(self._on_export_options_changed)

        stored = str(settings.get("platform_preset", "Custom"))
        self.platform_var = ctk.StringVar(value=RENAMED.get(stored, stored))
        self.quality_var = ctk.StringVar(value=settings.get("quality", "Medium"))
        self.format_var = ctk.StringVar(value=settings.get("format", "GIF"))

        # Never packed: the caption and overlay rows are the data model.
        self._model_host = ctk.CTkFrame(self)
        self.text_layers = TextLayersPanel(
            self._model_host, on_change=self._on_text_layers_changed)
        # Auto-track lives on each caption but is driven from here.
        self.text_layers.set_autotrack_handler(self._auto_track)
        self.image_layers = ImageLayersPanel(
            self._model_host,
            on_change=self._on_image_layers_changed,
            on_notify=self._notify,
        )
        self.range_queue = RangeStore(on_change=self._on_ranges_changed)

    def _build_media_panel(self):
        panel = ctk.CTkFrame(self, fg_color=T.BG_SURFACE, corner_radius=0, width=MEDIA_W)
        panel.pack_propagate(False)
        header, right = C.panel_header(panel, "Media")
        header.pack(fill="x")
        icon_button(right, "back", size=28, icon_size=11, hint="Hide the Media panel",
                    command=lambda: self._set_media_collapsed(True)).pack()
        C.divider(panel).pack(fill="x")

        add = ctk.CTkFrame(panel, fg_color="transparent")
        add.pack(fill="x", padx=14, pady=(12, 12))
        C.section_label(add, "Add a video").pack(fill="x", pady=(0, 6))
        link_row = ctk.CTkFrame(add, fg_color="transparent")
        link_row.pack(fill="x")
        self.media_link_entry = C.entry(link_row, width=150, placeholder_text="Paste a link")
        self.media_link_entry.pack(side="left", fill="x", expand=True)
        self.media_link_entry.bind("<Return>", lambda _e: self._media_get_link())
        button(link_row, "Get", variant="secondary", width=48, height=30,
               font=T.font(T.SIZE_SM, "bold"),
               command=self._media_get_link).pack(side="left", padx=(6, 0))
        btns = ctk.CTkFrame(add, fg_color="transparent")
        btns.pack(fill="x", pady=(8, 0))
        btns.grid_columnconfigure((0, 1), weight=1)
        button(btns, "Open file", variant="secondary", height=30,
               font=T.font(T.SIZE_SM, "bold"),
               command=self._open_file).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        button(btns, "Record", variant="secondary", height=30,
               font=T.font(T.SIZE_SM, "bold"),
               command=self._record_screen).grid(row=0, column=1, sticky="ew", padx=(3, 0))
        C.hint(add, "Or drop a file on the preview.", wrap=210).pack(anchor="w", pady=(8, 0))

        C.divider(panel).pack(fill="x")
        clip = ctk.CTkFrame(panel, fg_color="transparent")
        clip.pack(fill="x", padx=14, pady=(12, 0))
        C.section_label(clip, "In this project").pack(fill="x", pady=(0, 8))
        card = ctk.CTkFrame(clip, fg_color=T.ACCENT_SOFT, corner_radius=T.RADIUS_MD)
        self.media_card = card
        self.media_thumb = ctk.CTkLabel(card, text="", width=64, height=36,
                                        fg_color=T.MONITOR_BG, corner_radius=4)
        self.media_thumb.pack(side="left", padx=(8, 10), pady=8)
        text_col = ctk.CTkFrame(card, fg_color="transparent")
        text_col.pack(side="left", fill="x", expand=True, pady=8)
        self.file_label = ctk.CTkLabel(text_col, text="", font=T.font(T.SIZE_MD, "bold"),
                                       text_color=T.TEXT, anchor="w")
        self.file_label.pack(fill="x")
        self.file_meta = ctk.CTkLabel(text_col, text="", font=T.font(T.SIZE_SM),
                                      text_color=T.TEXT_MUTED, anchor="w")
        self.file_meta.pack(fill="x")
        self.media_empty = C.hint(clip, "Nothing here yet. Open a file, paste a "
                                        "link, or record your screen.", wrap=210)
        self.media_empty.pack(anchor="w")

        spacer = ctk.CTkFrame(panel, fg_color="transparent")
        spacer.pack(fill="both", expand=True)
        button(panel, "Download several links…", variant="ghost", height=30,
               text_color=T.ACCENT, font=T.font(T.SIZE_SM, "bold"),
               command=lambda: self._show_workspace("import")).pack(
            fill="x", padx=8, pady=(0, 10))
        return panel

    def _build_media_rail(self):
        """Collapsed Media panel: a thin strip that keeps the quick actions."""
        rail = ctk.CTkFrame(self, fg_color=T.BG_SURFACE, corner_radius=0, width=MEDIA_RAIL_W)
        rail.pack_propagate(False)
        icon_button(rail, "forward", size=32, icon_size=11, hint="Show the Media panel",
                    command=lambda: self._set_media_collapsed(False)).pack(pady=(6, 10))
        C.divider(rail).pack(fill="x", padx=8, pady=(0, 8))
        for name, cmd, hint in (
                ("folder", self._open_file, "Open a video file  (Ctrl+O)"),
                ("link", lambda: self._show_workspace("import"), "Download from a link"),
                ("screen", self._record_screen, "Record your screen")):
            icon_button(rail, name, size=32, icon_size=14, command=cmd,
                        hint=hint).pack(pady=2)
        return rail

    def _set_media_collapsed(self, collapsed, persist=True):
        """Swap the Media panel for its rail (or back) and keep the choice."""
        self._media_collapsed = bool(collapsed)
        show, hide = ((self.media_rail, self.media_panel) if collapsed
                      else (self.media_panel, self.media_rail))
        hide.grid_forget()
        show.grid(row=0, column=0, sticky="nsew", padx=(0, 1))
        self.grid_columnconfigure(0, minsize=MEDIA_RAIL_W if collapsed else MEDIA_W)
        if persist:
            settings.set("media_panel_collapsed", self._media_collapsed)

    def _build_preview(self):
        pv = ctk.CTkFrame(self, fg_color=T.BG_SURFACE, corner_radius=0)

        head = ctk.CTkFrame(pv, fg_color=T.BG_SURFACE, corner_radius=0, height=40)
        head.pack(fill="x")
        head.pack_propagate(False)
        ctk.CTkLabel(head, text="Preview", font=T.font(T.SIZE_MD, "bold"),
                     text_color=T.TEXT).pack(side="left", padx=(14, 8))
        self.preview_name = ctk.CTkLabel(head, text="", font=T.font(T.SIZE_SM),
                                         text_color=T.TEXT_MUTED)
        self.preview_name.pack(side="left")
        tools = ctk.CTkFrame(head, fg_color=T.BG_RAISED, corner_radius=T.RADIUS_SM)
        tools.pack(side="right", padx=(0, 10))
        icon_button(tools, "open_new", command=self._play_in_system, size=28,
                    icon_size=12, hint="Play the video in your usual video player"
                    ).pack(side="right", padx=2, pady=2)
        icon_button(tools, "image", command=self.add_image_layer, size=28,
                    icon_size=13, hint="Add an image or sticker"
                    ).pack(side="right", padx=2, pady=2)
        icon_button(tools, "text", command=self.add_text_layer, size=28,
                    icon_size=13, hint="Add text at the playhead"
                    ).pack(side="right", padx=2, pady=2)
        self.crop_btn = icon_button(tools, "crop", command=self._toggle_crop_mode,
                                    size=28, icon_size=13, hint="Crop the picture by hand")
        self.crop_btn.pack(side="right", padx=2, pady=2)
        C.divider(pv).pack(fill="x")

        self.player = VideoPlayer(
            pv,
            on_empty_click=self._open_file,
            on_file_dropped=self._on_file_dropped,
            fg_color=T.MONITOR_BG, border_width=0, corner_radius=0,
            canvas_bg=T.MONITOR_BG, inset=14,
        )
        self.player.pack(fill="both", expand=True)
        self.player.set_text_layers_provider(self._current_text_layers)
        # Image overlays share the same provider pattern as text layers —
        # the player composites them in source-resolution space so the
        # preview matches the exported output.
        self.player.set_image_layers_provider(self._current_image_layers)
        self.player.set_color_provider(self._color_values)
        # The preview renders the export's frame (aspect preset, crop,
        # blur fill, rotation), so it needs the live export options.
        self.player.set_export_options_provider(self.options.get_options)
        # Dragging in the preview moves a caption (or records a motion
        # keyframe) and drags image overlays to an exact spot.
        self.player.set_text_position_callback(self._on_text_dragged)
        self.player.set_image_position_callback(self._on_image_dragged)

        transport = ctk.CTkFrame(pv, fg_color=T.BG_SURFACE, corner_radius=0, height=58)
        # Packed ahead of the player, at the bottom: pack serves widgets in
        # order, and the player's canvas asks for about 265 px, so on a
        # 1366x768 laptop the transport row (Play, Start here, End here)
        # was given 0 px. Now the preview is what shrinks.
        transport.pack(fill="x", side="bottom", before=self.player)
        C.divider(pv).pack(fill="x", side="bottom", before=self.player)
        transport.pack_propagate(False)
        self.timecode_label = ctk.CTkLabel(
            transport, text="", font=T.font(T.SIZE_LG, "bold", mono=True),
            text_color=T.TEXT,
        )
        self.timecode_label.pack(side="left", padx=(14, 0))

        # Trimming: the part between these two is what gets exported. They
        # were plain grey "Mark in / Mark out" buttons that read as jargon
        # and blended in; now they say what they do, in the trim colour.
        marks = ctk.CTkFrame(transport, fg_color="transparent")
        marks.pack(side="right", padx=(0, 12))
        trim_style = dict(
            variant="secondary", height=32, font=T.font(T.SIZE_SM, "bold"),
            fg_color=T.ACCENT_SOFT, hover_color=T.SELECTION,
            text_color=T.ACCENT_SOFT_TEXT, border_color=T.ACCENT,
        )
        self.start_here_btn = button(marks, "[  Start here   I", width=112,
                                     command=self.keyboard_mark_in, **trim_style)
        self.start_here_btn.pack(side="left", padx=(0, 6))
        self.end_here_btn = button(marks, "End here   O  ]", width=108,
                                   command=self.keyboard_mark_out, **trim_style)
        self.end_here_btn.pack(side="left")

        play = ctk.CTkFrame(transport, fg_color="transparent")
        play.place(relx=0.5, rely=0.5, anchor="center")
        # The controls sit at the centre when the panel is wide enough and
        # slide into the free space (with a shorter timecode) when it isn't,
        # so they never cover the timecode on a narrow window.
        self._transport = transport
        self._transport_marks = marks
        self._transport_play = play
        self._compact_timecode = False
        transport.bind("<Configure>", self._fit_transport, add="+")
        icon_button(play, "to_start", command=self._go_to_in, size=32,
                    hint="Go to the start of the part to keep").pack(side="left", padx=2)
        icon_button(play, "back", command=lambda: self.keyboard_nudge(-1.0),
                    hint="Back 1 second  (J)   ·   one frame: ←",
                    size=32).pack(side="left", padx=2)
        self.play_btn = ctk.CTkButton(
            play, text=glyph("play"), width=42, height=42, corner_radius=21,
            font=icon_font(16), fg_color=T.TEXT, hover_color=T.TEXT_MUTED,
            text_color=T.BG_SURFACE, command=self._toggle_play,
        )
        self.play_btn.pack(side="left", padx=6)
        icon_button(play, "forward", command=lambda: self.keyboard_nudge(1.0),
                    hint="Forward 1 second  (L)   ·   one frame: →",
                    size=32).pack(side="left", padx=2)
        icon_button(play, "to_end", command=self._go_to_out, size=32,
                    hint="Go to the end of the part to keep").pack(side="left", padx=2)
        return pv

    def _build_timeline(self):
        tl = ctk.CTkFrame(self, fg_color=T.BG_SURFACE, corner_radius=0)
        bar = ctk.CTkFrame(tl, fg_color=T.BG_SURFACE, corner_radius=0, height=42)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        ctk.CTkLabel(bar, text="Timeline", font=T.font(T.SIZE_MD, "bold"),
                     text_color=T.TEXT).pack(side="left", padx=(14, 12))
        small = dict(variant="secondary", height=28, font=T.font(T.SIZE_SM, "bold"))
        button(bar, "+ Text", width=64, command=self.add_text_layer, **small).pack(
            side="left", padx=(0, 6))
        button(bar, "+ Image", width=70, command=self.add_image_layer, **small).pack(
            side="left", padx=(0, 6))
        self.captions_btn = button(bar, "Captions ▾", width=90,
                                   command=self._open_captions_menu, **small)
        self.captions_btn.pack(side="left", padx=(0, 6))
        C.divider(bar, horizontal=False).pack(side="left", fill="y", pady=10, padx=6)
        # What will be exported, in words, kept up to date as the handles
        # move, with a one-click way back to the whole video.
        self.keep_label = ctk.CTkLabel(
            bar, text="", height=28, corner_radius=T.RADIUS_SM,
            fg_color=T.ACCENT_SOFT, text_color=T.ACCENT_SOFT_TEXT,
            font=T.font(T.SIZE_SM, "bold"),
        )
        self.keep_label.pack(side="left", padx=(0, 6))
        self.whole_video_btn = button(bar, "Whole video", width=92,
                                      command=self.reset_selection, **small)
        self.whole_video_btn.pack(side="left", padx=(0, 6))
        button(bar, "+ Save range  Q", width=118, command=self._queue_range,
               **small).pack(side="left")

        zoom = ctk.CTkFrame(bar, fg_color="transparent")
        zoom.pack(side="right", padx=(0, 14))
        ctk.CTkLabel(zoom, text="Zoom", font=T.font(T.SIZE_SM),
                     text_color=T.TEXT_MUTED).pack(side="left", padx=(0, 8))
        self.zoom_slider = C.slider(zoom, 1.0, MAX_ZOOM, width=120,
                                    command=lambda v: self.timeline.set_zoom(v))
        self.zoom_slider.set(1.0)
        self.zoom_slider.pack(side="left")
        C.divider(tl).pack(fill="x")

        self.timeline = TimelineView(
            tl,
            on_seek=self._seek,
            on_selection_change=self._on_timeline_selection,
            on_clip_select=self.select_layer,
            on_clip_change=self.set_layer_time,
            on_range_click=self._load_range,
            on_zoom_change=lambda z: self.zoom_slider.set(z),
            on_clip_menu=self._open_clip_menu,
        )
        self.timeline.pack(fill="x")

        self._captions_menu = tk.Menu(
            self, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
            activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
            font=(T.FONT_FAMILY, 10), bd=1, relief="solid",
        )
        self._captions_menu.add_command(label="Import SRT or VTT…", command=self._import_srt)
        self._captions_menu.add_command(label="Captions from speech…", command=self._auto_caption)
        return tl

    def _open_clip_menu(self, kind, index, x, y):
        """What can be done to a caption or image from its timeline clip."""
        # One menu, refilled each time: Windows runs out of menus.
        menu = getattr(self, "_clip_menu", None)
        if menu is None:
            menu = self._clip_menu = tk.Menu(
                self, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
                activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
                font=(T.FONT_FAMILY, 10), bd=1, relief="solid",
            )
        menu.delete(0, "end")
        panel = self.text_layers if kind == "text" else self.image_layers
        start, _end = panel.layers[index].time_slider.get_values()
        menu.add_command(label="Go to its start", command=lambda: self._seek(start))
        if kind == "text":
            menu.add_command(label="Duplicate",
                             command=lambda: self.duplicate_text_layer(index))
        menu.add_separator()
        menu.add_command(label="Delete      Del",
                         command=lambda: self.delete_layer(kind, index))
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _open_captions_menu(self):
        btn = self.captions_btn
        try:
            self._captions_menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            self._captions_menu.grab_release()

    # ------------------------------------------------------------------
    # Compatibility shims for callers of the old scrolling layout
    # ------------------------------------------------------------------
    def _jump_to_feature(self, name):
        """Old TOOLS-dock names → where that feature lives now."""
        if name == "Source":
            self._show_workspace("import")
        elif name in ("Ranges", "Export"):
            self._show_workspace("export")
        else:
            self._show_workspace("edit")
            tab = {"Text": "text", "Overlays": "image", "Options": "clip"}.get(name)
            if tab:
                self.inspector.show(tab)

    def _toggle_download_bar(self):
        self._show_workspace("import")

    def _set_download_bar_expanded(self, expanded):
        if expanded:
            self._show_workspace("import")

    # ------------------------------------------------------------------
    # Providers and change handlers
    # ------------------------------------------------------------------
    def _current_image_layers(self):
        # include_empty keeps the list index aligned with panel.layers,
        # as for captions: the player's drag and click callbacks address
        # rows by it. Filtering out missing files here made dragging one
        # sticker move another. The player skips files it cannot load,
        # so the preview still matches the export, which drops them too.
        return self.image_layers.get_all_layers(include_empty=True)

    def _current_text_layers(self):
        # include_empty keeps the list index aligned with panel.layers so
        # the VideoPlayer's hit-test can call back with the right widget index.
        return self.text_layers.get_all_layers(include_empty=True)

    def _color_values(self):
        o = self.options
        return (float(o.brightness_var.get()), float(o.contrast_var.get()),
                float(o.saturation_var.get()), float(o.gamma_var.get()))

    def _schedule_preview_refresh(self):
        """Coalesce bursts of edits (slider drags, typing) into one repaint."""
        if self._preview_after_id is not None:
            return

        def run():
            self._preview_after_id = None
            if self.video_path and not self.player._playing:
                self.player.refresh_overlay()

        self._preview_after_id = self.after(_PREVIEW_REFRESH_MS, run)

    def _refresh_inspector_pages(self, *kinds, details=False):
        """Bring the named Inspector pages up to date, if they exist yet.

        The Text and Image pages are built on first use; one that has not
        been built reads the current state when it is.
        """
        inspector = getattr(self, "inspector", None)
        if inspector is None:
            return
        for kind in kinds:
            page = inspector.pages.get(kind)
            if page is not None:
                (page.refresh_details if details else page.refresh)()

    def _on_text_layers_changed(self):
        self._schedule_preview_refresh()
        self._sync_timeline_clips()
        self._clamp_selection_indices()
        self._refresh_inspector_pages("text", details=True)
        self._request_snapshot(immediate=False)

    def _on_image_layers_changed(self):
        # Keep the stickers still in use; drop the rest, and any failed
        # load, so a newly picked file isn't shadowed by an old failure.
        self.player.forget_images(
            layer.path_var.get() for layer in self.image_layers.layers)
        self._schedule_preview_refresh()
        self._sync_timeline_clips()
        self._clamp_selection_indices()
        self._refresh_inspector_pages("image", details=True)
        # Debounce: typing into a text entry fires on every keystroke —
        # we only want one undo entry per "pause".
        self._request_snapshot(immediate=False)

    def _on_export_options_changed(self):
        self._update_size_estimate()
        self._mark_project_dirty()
        # Color, rotate and the like can change what the preview shows.
        if hasattr(self, "player"):
            self._schedule_preview_refresh()

    def _on_ranges_changed(self):
        if hasattr(self, "timeline"):
            self.timeline.set_ranges(self.range_queue.get_ranges())
        self._update_size_estimate()

    def _sync_timeline_clips(self):
        if not hasattr(self, "timeline"):
            return
        text = []
        for data in self.text_layers.get_all_layers(include_empty=True):
            first_line = (data.get("text") or "").strip().splitlines()
            text.append({"start": data["start"], "end": data["end"],
                         "label": first_line[0] if first_line else "(empty caption)"})
        images = []
        for data in self.image_layers.get_all_layers(include_empty=True):
            path = data.get("path") or ""
            images.append({"start": data["start"], "end": data["end"],
                           "label": os.path.basename(path) if path else "(no file)"})
        self.timeline.set_clips(text=text, images=images)

    def _clamp_selection_indices(self):
        n_text = len(self.text_layers.layers)
        if self.selected_text_index is not None and self.selected_text_index >= n_text:
            self.selected_text_index = n_text - 1 if n_text else None
        n_img = len(self.image_layers.layers)
        if self.selected_image_index is not None and self.selected_image_index >= n_img:
            self.selected_image_index = n_img - 1 if n_img else None

    # ------------------------------------------------------------------
    # Captions and overlays: selection, add, delete, retime
    # ------------------------------------------------------------------
    def select_layer(self, kind, index):
        layers = (self.text_layers if kind == "text" else self.image_layers).layers
        if not (0 <= index < len(layers)):
            return
        if kind == "text":
            self.selected_text_index = index
        else:
            self.selected_image_index = index
        self.timeline.set_selected(kind, index)
        self.inspector.pages[kind].refresh()
        self.inspector.show(kind)
        # Jump into the clip so the preview actually shows it.
        start, end = layers[index].time_slider.get_values()
        if not (start <= self.playhead <= end):
            self._seek(start)

    def add_text_layer(self):
        if not self.video_path:
            self._notify("Open a video first", "warn")
            return None
        duration = self.video_info["duration"]
        start = min(self.playhead, max(0.0, duration - 0.5))
        end = min(duration, start + 3.0)
        layer = self.text_layers._add_layer(preset_data={
            "text": "Your text", "start": start, "end": end,
        })
        layer._on_style_change(layer.style_var.get())
        index = len(self.text_layers.layers) - 1
        self.select_layer("text", index)
        page = self.inspector.pages["text"]
        page.textbox.focus_set()
        page.textbox.tag_add("sel", "1.0", "end-1c")
        return layer

    def duplicate_text_layer(self, index):
        layers = self.text_layers.layers
        if 0 <= index < len(layers):
            self.text_layers._add_layer(preset_data=layers[index].get_layer_data())
            self.select_layer("text", len(layers) - 1)

    def add_image_layer(self):
        if not self.video_path:
            self._notify("Open a video first", "warn")
            return None
        exts = " ".join(f"*{e}" for e in SUPPORTED_IMAGE_EXTS)
        path = filedialog.askopenfilename(
            title="Pick an overlay image",
            filetypes=[("Images", exts), ("All files", "*.*")],
        )
        if not path:
            return None
        layer = self.image_layers.add_layer_from_path(path)
        self.select_layer("image", len(self.image_layers.layers) - 1)
        return layer

    def paste_image_layer(self):
        if not self.video_path:
            self._notify("Open a video first", "warn")
            return
        before = len(self.image_layers.layers)
        self.image_layers._on_paste_clicked()
        if len(self.image_layers.layers) > before:
            self.select_layer("image", len(self.image_layers.layers) - 1)

    def delete_layer(self, kind, index):
        panel = self.text_layers if kind == "text" else self.image_layers
        if not (0 <= index < len(panel.layers)):
            return
        # An edit still waiting for its undo step (typing, a drag) gets it
        # now; otherwise undoing the delete skipped back past that edit.
        self._flush_pending_snapshot()
        panel._remove_layer(panel.layers[index])
        remaining = len(panel.layers)
        new_index = min(index, remaining - 1) if remaining else None
        if kind == "text":
            self.selected_text_index = new_index
        else:
            self.selected_image_index = new_index
        self.timeline.set_selected(kind if new_index is not None else None,
                                   new_index if new_index is not None else 0)
        self._refresh_inspector_pages(kind)
        self._request_snapshot(immediate=True)
        self._notify(f"{'Caption' if kind == 'text' else 'Image'} deleted · "
                     "Ctrl+Z brings it back")

    def set_layer_time(self, kind, index, start, end, final=True):
        """Retime a caption/overlay from the timeline or the inspector."""
        panel = self.text_layers if kind == "text" else self.image_layers
        if not (0 <= index < len(panel.layers)) or not self.video_info:
            return
        duration = self.video_info["duration"]
        start = max(0.0, min(float(start), duration - 0.1))
        end = max(start + 0.1, min(float(end), duration))
        layer = panel.layers[index]
        layer.time_slider.set_values(start, end)
        if final:
            layer._drag_visible = None
            # The panel wraps _on_time_change to notify; that refreshes the
            # preview, timeline and inspector and records an undo step.
            layer._on_time_change(start, end)
            self._request_snapshot(immediate=True)
        else:
            # Mid-drag, the picture only changes if the clip is (or was)
            # on screen at the playhead; repainting it ~25 times a second
            # for a clip elsewhere on the timeline cost up to 75 ms a go.
            t = self.player.current_time
            before = getattr(layer, "_drag_visible", None)
            now = start <= t <= end
            layer._drag_visible = now
            if now or before or before is None:
                self._schedule_preview_refresh()
            self._refresh_inspector_pages(kind, details=True)

    def _on_text_dragged(self, index, source_x, source_y):
        """Preview drag: motion-armed layers record a keyframe at the
        playhead; everything else keeps the classic move-the-layer."""
        t = self.player.current_time
        if self.text_layers.maybe_record_keyframe(index, t, source_x, source_y):
            self._notify(
                f"Keyframe at {t:.2f}s. Scrub and drag again to extend the path",
                "success",
            )
        else:
            self.text_layers.set_layer_position(index, source_x, source_y)
        if self.selected_text_index != index:
            self.select_layer("text", index)

    def _on_image_dragged(self, index, source_x, source_y):
        self.image_layers.set_layer_position(index, source_x, source_y)
        if self.selected_image_index != index:
            self.select_layer("image", index)

    # ------------------------------------------------------------------
    # Playhead, selection and transport
    # ------------------------------------------------------------------
    def _update_timecode(self):
        if self.video_path:
            duration = (self.video_info or {}).get("duration", 0.0)
            text = transport_timecode(self.playhead, duration, self._compact_timecode)
        else:
            text = transport_timecode(None, None, self._compact_timecode)
        self.timecode_label.configure(text=text)

    def _fit_transport(self, _event=None):
        """Lay out the transport row for its current width."""
        width = self._transport.winfo_width()
        if width <= 1:
            return

        def place_x():
            self.timecode_label.update_idletasks()
            return transport_play_x(
                width,
                left=14 + self.timecode_label.winfo_reqwidth(),
                play=self._transport_play.winfo_reqwidth(),
                right=12 + self._transport_marks.winfo_reqwidth(),
            )

        if self._compact_timecode:
            self._compact_timecode = False
            self._update_timecode()
        x = place_x()
        if x is None:
            self._compact_timecode = True
            self._update_timecode()
            x = place_x()
        if x is None:
            x = width / 2  # too narrow for anything better; centre it
        self._transport_play.place(relx=0, x=int(x), rely=0.5, anchor="center")

    def _request_frame(self, t):
        """Show the frame at ``t``, coalescing bursts from scrubbing."""
        self._pending_frame_t = t
        if self._frame_after_id is not None:
            return

        def run():
            self._frame_after_id = None
            if self._pending_frame_t is not None and self.video_path:
                self.player.request_frame(self._pending_frame_t)

        self._frame_after_id = self.after(_FRAME_COALESCE_MS, run)

    def _seek(self, t):
        if not self.video_path:
            return
        if self.player._playing:
            self._stop_playback()
        duration = self.video_info["duration"]
        self.playhead = max(0.0, min(float(t), duration))
        self.timeline.set_playhead(self.playhead)
        self._request_frame(self.playhead)
        self._update_timecode()

    def _apply_selection(self, start, end, from_timeline=False):
        """Single place that pushes a new in/out everywhere it's shown."""
        self.start_entry.set_value(seconds_to_hms(start))
        self.end_entry.set_value(seconds_to_hms(end))
        self._update_duration_label(start, end)
        if not from_timeline:
            self.timeline.set_selection(start, end)
        self._update_keep_label(start, end)
        self._update_size_estimate()

    def _update_keep_label(self, start=None, end=None):
        if start is None:
            start, end = self.timeline.get_values()
        duration = (self.video_info or {}).get("duration", 0.0) if self.video_path else 0.0
        whole = duration > 0 and start <= 0.001 and end >= duration - 0.001
        self.keep_label.configure(text=selection_summary(start, end, duration))
        set_enabled(self.whole_video_btn, not (whole or not duration))

    def reset_selection(self):
        """Select the whole video again (the timeline's Whole video button)."""
        if not self.video_path:
            return
        duration = self.video_info["duration"]
        if self.timeline.get_values() == (0.0, duration):
            return
        self._flush_pending_snapshot()
        self._apply_selection(0.0, duration)
        self._request_snapshot(immediate=True)
        self._notify("Selected the whole video", "info")

    def _on_timeline_selection(self, start, end):
        """An in/out edge was dragged; the timeline moved the playhead to it."""
        self._apply_selection(start, end, from_timeline=True)
        self.playhead = self.timeline.playhead
        self._request_frame(self.playhead)
        self._update_timecode()
        self._request_snapshot(immediate=False)

    def _load_range(self, index):
        ranges = self.range_queue.get_ranges()
        if 0 <= index < len(ranges):
            start, end = ranges[index]
            self._apply_selection(start, end)
            self._seek(start)
            self._notify(f"Range {index + 1} loaded into the selection", "info")

    def _go_to_in(self):
        self._seek(self.timeline.get_values()[0])

    def _go_to_out(self):
        self._seek(self.timeline.get_values()[1])

    # ------------------------------------------------------------------
    # Platform preset wiring: selecting a platform snaps three fields;
    # editing any of those fields afterward reverts the label to Custom
    # so the picker never claims a preset the user has deviated from.
    def _apply_platform_preset(self, name):
        self.platform_var.set(name)
        settings.set("platform_preset", name)
        preset = get_preset(name)
        if preset is None:
            self._emit_state()
            return
        self.quality_var.set(preset["quality"])
        settings.set("quality", preset["quality"])
        self.format_var.set(preset["format"])
        settings.set("format", preset["format"])
        self.export_options.set_aspect(preset["aspect"])
        self.export_options.reset_quality_overrides()
        # A preset with an upload limit fits the export to it; one the
        # user saved brings back the rest of what they had set.
        self.export_options.apply_preset_extras(preset)
        self._update_size_estimate()
        self._mark_project_dirty()
        self._notify(f"Applied preset: {name}", "info")

    def _on_quality_change(self, value):
        self.quality_var.set(value)
        settings.set("quality", value)
        self._mark_platform_custom()
        self._update_size_estimate()
        self._mark_project_dirty()

    def _on_format_change(self, value):
        self.format_var.set(value)
        settings.set("format", value)
        self._mark_platform_custom()
        self._update_size_estimate()
        self._mark_project_dirty()

    def _mark_platform_custom(self):
        if self.platform_var.get() != "Custom":
            self.platform_var.set("Custom")
            settings.set("platform_preset", "Custom")

    # ------------------------------------------------------------------
    # Loading media
    # ------------------------------------------------------------------
    def _open_file(self):
        exts = " ".join(f"*{e}" for e in SUPPORTED_VIDEO_EXTENSIONS)
        path = filedialog.askopenfilename(
            title="Open Video File",
            filetypes=[("Video files", exts), ("All files", "*.*")],
        )
        if path:
            self._load_path(path)

    def _on_file_dropped(self, path):
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in SUPPORTED_VIDEO_EXTENSIONS:
            self._notify(f"Unsupported file type: {ext}", "warn")
            return
        self._load_path(path)

    def _media_get_link(self):
        url = self.media_link_entry.get().strip()
        if not url:
            self._show_workspace("import")
            return
        if self.download_bar is None:
            self._notify("The downloader isn't ready yet", "warn")
            return
        if self.download_bar.busy():
            # Keep the link here; it used to be cleared while the old one
            # was downloaded a second time.
            self._notify("A download is already running. Wait for it, or "
                         "cancel it on the Import page.", "warn")
            return
        self.download_bar.receive_url(url)
        if self.download_bar._download():
            self.media_link_entry.delete(0, "end")

    def _auto_track(self, index):
        """Auto-track: follow the video patch under the caption from the
        playhead to the end of the selection, then install the tracked
        path as this layer's keyframes."""
        from videokidnapper.core import tracker as trk

        if not self.video_path:
            self._notify("Load a video first", "warn")
            return
        ok, hint = trk.tracking_available()
        if not ok:
            self._notify(hint, "warn")
            return
        bbox = self.player.get_text_source_bbox(index)
        if not bbox or not (0 <= index < len(self.text_layers.layers)):
            self._notify(
                "Drag the caption onto the thing you want to track first",
                "warn")
            return
        x1, y1, x2, y2 = bbox
        region = (x1, y1, max(8, x2 - x1), max(8, y2 - y1))
        start_t = self.player.current_time
        _, end_t = self.timeline.get_values()
        if end_t - start_t < 0.2:
            self._notify("Nothing after the playhead to track into", "warn")
            return

        self._notify("Tracking… the caption will follow when it's done", "info")
        state = {"frac": 0.0, "done": False, "result": None, "error": None}
        # The path follows a caption, not a row number, and only in the
        # video it was tracked in: either can change while it runs.
        video_path = self.video_path
        layer = self.text_layers.layers[index]

        def worker():
            try:
                state["result"] = trk.track_region(
                    video_path, region, start_t, end_t,
                    progress_cb=lambda f: state.__setitem__("frac", f),
                )
            except Exception as e:      # noqa: BLE001 - surfaced to the user
                state["error"] = str(e)
            state["done"] = True

        def poll():
            if not self.winfo_exists():
                return
            if not state["done"]:
                self._notify(f"Tracking… {int(state['frac']*100)}%", "info")
                self.after(250, poll)
                return
            if self.video_path != video_path or layer not in self.text_layers.layers:
                self._notify("Tracking finished, but its caption is gone", "warn")
                return
            if state["error"]:
                self._notify(f"Tracking failed: {state['error'][:120]}", "error")
                return
            kfs = state["result"] or []
            if len(kfs) < 2:
                self._notify(
                    "Tracker lost the target immediately. Try a more "
                    "distinct spot", "warn")
                return
            # The tracker works in source pixels; captions live in the
            # export's layout frame. Map each tracked box back (it is
            # the caption's own box, so its top-left is the caption's).
            bw, bh = region[2], region[3]
            mapped = []
            for kf in kfs:
                lx1, ly1, _lx2, _ly2 = self.player.source_rect_to_layout(
                    kf["x"], kf["y"], kf["x"] + bw, kf["y"] + bh)
                mapped.append(dict(kf, x=int(round(lx1)), y=int(round(ly1))))
            kfs = mapped
            self.text_layers.set_layer_keyframes(
                self.text_layers.layers.index(layer), kfs)
            self.player.refresh_overlay()
            self._notify(
                f"Tracked {kfs[-1]['t'] - kfs[0]['t']:.1f}s → "
                f"{len(kfs)} keyframes. Scrub to check; drag to fix any spot.",
                "success")

        threading.Thread(target=worker, daemon=True).start()
        self.after(250, poll)

    def _on_downloaded_video(self, path, platform=None, title=None, url=None):
        """A download (single or batch) lands in the editor."""
        def loaded():
            # After the load, which seeds the title from the filename —
            # the reported title is better, being untruncated.
            if title:
                self.source_title = title
            self.source_url = url
            if platform:
                self._notify(f"Kidnapped from {platform}. Trim away", "success")

        self._load_path(path, then=loaded)

    def receive_url(self, url):
        """App-level Ctrl+V router hands pasted links to the downloader."""
        self._show_workspace("import")
        if self.download_bar is not None:
            self.download_bar.receive_url(url)

    def _set_media_card(self, path):
        if not path:
            self.media_card.pack_forget()
            self.media_empty.pack(anchor="w")
            return
        self.media_empty.pack_forget()
        self.media_card.pack(fill="x")
        info = self.video_info or {}
        fps = info.get("fps")
        parts = [f"{info.get('width', 0)}×{info.get('height', 0)}",
                 short_duration(info.get("duration", 0))]
        if fps:
            parts.append(f"{round(float(fps), 2):g} fps")
        name = os.path.basename(path)
        self.file_label.configure(text=name if len(name) <= 24 else name[:21] + "…")
        self.file_meta.configure(text=" · ".join(parts))
        # The card's thumbnail is fetched small and off the Tk thread: it
        # was a second full-size frame, fetched while the window waited.
        timestamp = min(1.0, info.get("duration", 0) / 2)

        def fetch():
            from videokidnapper.core.preview import get_frame_at
            try:
                frame = get_frame_at(path, timestamp, max_height=72)
                if frame is not None:
                    frame = frame.copy()
                    frame.thumbnail((64, 36))
            except Exception:
                return
            if frame is not None:
                self._post(show, frame)

        def show(frame):
            if path != self.video_path or not self.media_thumb.winfo_exists():
                return
            self._media_thumb = ctk.CTkImage(light_image=frame, dark_image=frame,
                                             size=frame.size)
            self.media_thumb.configure(image=self._media_thumb)

        threading.Thread(target=fetch, daemon=True, name="media-card-thumb").start()

    def _load_path(self, path, preserve_project=False, then=None):
        """Load the video at ``path`` into the editor.

        A new video replaces the project, so unsaved changes are offered
        for saving first (see _prepare_to_replace_project). That question
        is asked in the banner without blocking: this returns True only
        when the video loaded straight away, and ``then()`` runs after a
        successful load, now or once the user has answered.
        ``preserve_project`` is for opening a project file, which keeps
        the project and has already asked.
        """
        loaded = []

        def load():
            if self._load_video(path, preserve_project):
                loaded.append(path)
                if then is not None:
                    then()

        if preserve_project:
            load()
        else:
            self._prepare_to_replace_project(load)
        return bool(loaded)

    def _load_video(self, path, preserve_project=False):
        try:
            new_video_info = get_video_info(path)
        except Exception as e:
            self._notify(f"Could not read video: {e}", "error")
            return False
        if not preserve_project:
            # Before the autosave is deleted below: a new video while the
            # recovery prompt waits must not cost the unrecovered work.
            self._set_aside_recovery()
        # _restoring suppresses undo/redo recording during the flurry of
        # callbacks that fires as we reset every widget below. The stack
        # is re-baselined at the end.
        self._restoring = True
        try:
            self.video_path = path
            self.video_info = new_video_info
            self.source_title = Path(path).stem
            self.source_url = None
            # A crop rectangle from a previous video's source pixels doesn't
            # transfer — clear it so the export doesn't choke on out-of-bounds
            # coordinates.
            settings.set("crop", None)
            self.player.set_crop(None)
            self._set_crop_ui(False)
            dur = self.video_info["duration"]
            name = os.path.basename(path)

            clear_cache()
            self.playhead = 0.0
            self.selected_text_index = None
            self.selected_image_index = None
            self.timeline.load(path, dur)
            self.zoom_slider.set(1.0)
            self.start_entry.set_value(seconds_to_hms(0))
            self.end_entry.set_value(seconds_to_hms(dur))
            self._update_duration_label(0, dur)
            self._update_keep_label(0.0, dur)
            self.text_layers.clear_layers()
            self.text_layers.set_duration(dur)
            self.text_layers.frame_short_side = min(
                int(self.video_info.get("width") or 0),
                int(self.video_info.get("height") or 0))
            self.image_layers.clear_layers()
            self.image_layers.set_duration(dur)
            self.range_queue.clear()
            self._sync_timeline_clips()
            self._refresh_inspector_pages("text", "image")

            self.player.load_video(path, dur)
            self.preview_name.configure(text=name)
            self._set_media_card(path)
            self._update_timecode()
            # An hour-long clip has a wider compact timecode; refit.
            self.after_idle(self._fit_transport)
            self._update_size_estimate()
            if not preserve_project:
                self.current_project_path = None
                self._project_dirty = False
                project_files.delete_autosave()
                self._update_project_status()
            self._notify(f"Loaded {name}", "success")
        finally:
            self._restoring = False
        # Baseline undo history against the freshly-loaded state.
        self._undo_stack.reset(self._snapshot())
        self._show_workspace("edit")
        return True

    def _on_start_entry(self, value):
        try:
            start_sec = hms_to_seconds(value)
        except ValueError:
            return
        _, end_val = self.timeline.get_values()
        start_sec = max(0.0, min(start_sec, end_val - 0.05))
        self._apply_selection(start_sec, end_val)
        self._seek(start_sec)
        self._request_snapshot(immediate=True)

    def _on_end_entry(self, value):
        try:
            end_sec = hms_to_seconds(value)
        except ValueError:
            return
        start_val, _ = self.timeline.get_values()
        duration = (self.video_info or {}).get("duration", end_sec)
        end_sec = min(duration, max(end_sec, start_val + 0.05))
        self._apply_selection(start_val, end_sec)
        self._seek(end_sec)
        self._request_snapshot(immediate=True)

    def _update_duration_label(self, start, end):
        dur = max(0, end - start)
        self.duration_label.configure(text=f"Length  {seconds_to_hms(dur)}")

    # Wait for the settings to stop changing (a trim drag, a run of
    # clicks) before encoding a sample.
    MEASURE_DELAY_MS = 700

    def _update_size_estimate(self):
        if not self.video_path or not self.video_info or not hasattr(self, "timeline"):
            self.size_estimate_text = ""
            self.size_estimate_bytes = 0
            self.fit_plan = None
            self._emit_state()
            return
        ranges = self._gather_ranges()
        duration = sum(max(0.0, e - s) for s, e in ranges)
        fmt = self.format_var.get()
        opts = self.export_options.get_options()
        audio_only = bool(opts.get("audio_only"))
        est = estimate_bytes(
            duration, self.quality_var.get(),
            "MP3" if audio_only else fmt,
            self.video_info.get("width", 0),
            self.video_info.get("height", 0),
            audio_only=audio_only,
            source_fps=self.video_info.get("fps"),
            options=opts,
        )
        self.fit_plan = None
        target = 0 if audio_only else fit_size.target_bytes(opts)
        if target and ranges:
            # Fitted to a size: the limit is the number, and what there
            # is to show is the frame size and rate that fit it.
            joined = bool(opts.get("concat")) and len(ranges) > 1 and fmt != "GIF"
            longest = duration if joined else max(e - s for s, e in ranges)
            speed = coerce_float(opts.get("speed"), 1.0) or 1.0
            self.fit_plan = fit_size.plan_fit(
                fmt, longest / speed, self.video_info.get("width", 0),
                self.video_info.get("height", 0), self.video_info.get("fps"),
                target, opts, has_audio=bool(self.video_info.get("has_audio", True)))
            mb = target / fit_size.MB
            self.size_estimate_text = (
                f"at most {mb:g} MB" + ("" if joined or len(ranges) == 1 else " each"))
            self.size_estimate_bytes = 0
            self._emit_state()
            return
        # The formula only knows the frame size; a sample encoded the way
        # the export will be replaces it once measured.
        key = None if audio_only else self._estimate_key(ranges, fmt, opts)
        rate = self._measured_rates.get(key) if key else None
        if rate:
            est = int(rate * duration)
        elif key:
            self._schedule_measure(key)
        self.size_estimate_text = f"about {human_bytes(est)}"
        self.size_estimate_bytes = est
        self._emit_state()

    def _estimate_key(self, ranges, fmt, opts):
        """What decides the samples' size: source, preset, format, the
        sampled stretches, and everything drawn on or done to the picture."""
        windows = sample_windows(ranges)
        if not windows:
            return None
        return (self.video_path, self.quality_var.get(), fmt, windows,
                repr(sorted(opts.items())),
                repr(self.text_layers.get_all_layers()),
                repr(self.image_layers.get_all_layers()))

    def _schedule_measure(self, key):
        if self._measure_after_id is not None:
            self.after_cancel(self._measure_after_id)
        self._measure_after_id = self.after(self.MEASURE_DELAY_MS,
                                            self._start_measure, key)

    def _start_measure(self, key):
        self._measure_after_id = None
        # A sample would compete with the export for the CPU and the
        # hardware encoder; the formula stands until it is done.
        if self.export_in_progress() or key in self._measured_rates:
            return
        if self._measure_cancel is not None:
            self._measure_cancel.set()
        cancel = threading.Event()
        self._measure_cancel = cancel
        path, preset, fmt, windows = key[:4]
        opts = self.export_options.get_options()
        layers = self.text_layers.get_all_layers()
        image_layers = self.image_layers.get_all_layers()

        def work():
            rate = measure_bytes_per_second(
                path, windows, preset, fmt, text_layers=layers,
                image_layers=image_layers, options=opts, cancel_event=cancel)
            if rate and not cancel.is_set():
                self._post(self._measure_done, key, rate)

        threading.Thread(target=work, daemon=True).start()

    def _measure_done(self, key, rate):
        self._measured_rates[key] = rate
        self._update_size_estimate()

    # ------------------------------------------------------------------
    def _queue_range(self):
        if not self.video_path:
            return
        start, end = self.timeline.get_values()
        if self.range_queue.add_range(start, end):
            count = len(self.range_queue.get_ranges())
            self._notify(
                f"Saved range {count}: {seconds_to_hms(start)} → {seconds_to_hms(end)}",
                "success")
            self._request_snapshot(immediate=True)

    def remove_range(self, index):
        self._flush_pending_snapshot()
        self.range_queue.remove(index)
        self._request_snapshot(immediate=True)

    def move_range(self, index, delta):
        if self.range_queue.move(index, delta):
            self._request_snapshot(immediate=True)

    # ------------------------------------------------------------------
    def _play_in_system(self):
        if (self.video_path and Path(self.video_path).suffix.lower()
                in SUPPORTED_VIDEO_EXTENSIONS):
            open_path(self.video_path)

    def _set_crop_ui(self, on):
        self._crop_on = bool(on)
        self.crop_btn.configure(
            fg_color=T.ACCENT_SOFT if on else "transparent",
            text_color=T.ACCENT if on else T.TEXT_MUTED,
        )
        page = getattr(self, "inspector", None)
        if page is not None:
            page.pages["clip"].crop_btn.configure(
                text="Done cropping" if on else "Crop by hand…",
            )

    def _toggle_crop_mode(self):
        if not self.video_path:
            self._notify("Open a video first", "warn")
            return
        is_on = not self._crop_on
        self.player.enable_crop_mode(is_on, on_change=self._on_crop_changed)
        self._set_crop_ui(is_on)
        if is_on:
            self._notify("Drag a box on the preview to crop. Click Crop again when done.", "info")
        else:
            crop = self.player.get_crop()
            self._notify("Crop kept" if crop else "No crop set", "info")

    def clear_crop(self):
        settings.set("crop", None)
        self.player.set_crop(None)
        if self._crop_on:
            self.player.enable_crop_mode(False, on_change=self._on_crop_changed)
            self._set_crop_ui(False)
        self._update_size_estimate()
        self._request_snapshot(immediate=True)
        self._notify("Crop cleared", "info")

    def _on_crop_changed(self, rect):
        settings.set("crop", rect)
        self._update_size_estimate()
        self._request_snapshot(immediate=True)

    # ------------------------------------------------------------------
    def _auto_caption(self):
        """Open "Captions from speech" in the Inspector's Text tab.

        The model choice used to be a small window; it now sits inline,
        with its own Generate button (see ``generate_captions``).
        """
        self._show_workspace("edit")
        self.inspector.show("text")
        self.inspector.pages["text"].show_speech()

    def _speech_box(self):
        inspector = getattr(self, "inspector", None)
        page = inspector.pages.get("text") if inspector is not None else None
        return getattr(page, "speech", None)

    def captions_in_progress(self):
        thread = getattr(self, "_captions_thread", None)
        return bool(thread and thread.is_alive())

    def generate_captions(self, model_size):
        """Run Whisper over the selection and import the result as captions."""
        if self.captions_in_progress():
            return
        box = self._speech_box()
        if not self.video_path:
            self._notify("Load a video first", "warn")
            if box is not None:
                box.set_result("Open a video first.", "warn")
            return
        # Late-import so the app still runs when faster-whisper isn't installed.
        from videokidnapper.core import whisper_captions

        if not whisper_captions.is_available():
            message = whisper_captions.missing_message()
            self._notify(message, "warn")
            if box is not None:
                box.set_result(message, "warn")
            return
        if model_size not in whisper_captions.MODEL_SIZES:
            model_size = "base"
        settings.set("whisper_model", model_size)
        self._run_whisper_in_background(model_size)

    def stop_captions(self):
        cancel = getattr(self, "_captions_cancel", None)
        if cancel is None or not self.captions_in_progress():
            return
        cancel.set()
        box = self._speech_box()
        if box is not None:
            box.set_stopping()

    def _run_whisper_in_background(self, model_size):
        """Worker thread: transcribe then marshal the result back to Tk."""
        from videokidnapper.core import whisper_captions

        video = self.video_path
        start, end = self.timeline.get_values()
        self._notify(f"Transcribing with Whisper ({model_size})…", "info")
        set_enabled(self.captions_btn, False)
        cancel = threading.Event()
        self._captions_cancel = cancel
        page = self.inspector.pages.get("text")
        if page is not None:
            # Keep it open for the outcome, even once captions arrive.
            page.show_speech()
            page.speech.set_running(model_size)

        def progress(fraction):
            self._post(self._on_captions_progress, fraction)

        def worker():
            try:
                entries = whisper_captions.transcribe(
                    video,
                    model_size=model_size,
                    start=start, end=end,
                    progress_callback=progress,
                    cancel_event=cancel,
                )
            except Exception as exc:
                self._post(self._on_captions_failed, str(exc))
                return
            if cancel.is_set():
                self._post(self._on_captions_stopped)
            else:
                self._post(self._on_captions_done, entries, video)

        self._captions_thread = threading.Thread(target=worker, daemon=True)
        self._captions_thread.start()

    def _on_captions_progress(self, fraction):
        box = self._speech_box()
        if box is not None:
            box.set_progress(fraction)

    def _on_captions_done(self, entries, video=None):
        set_enabled(self.captions_btn, True)
        box = self._speech_box()
        if video is not None and video != self.video_path:
            # Another video was opened mid-run; these lines belong to the
            # old one.
            message = ("A different video was opened while transcribing, "
                       "so the captions were dropped.")
            self._notify(message, "warn")
            if box is not None:
                box.set_result(message, "warn")
            return
        if not entries:
            self._notify("Whisper produced no text (silent clip?)", "warn")
            if box is not None:
                box.set_result("No speech found in the selection.", "warn")
            return
        added = self._add_captions(entries, "caption line(s)")
        if box is not None:
            if added:
                box.set_result(f"Added {added} caption"
                               f"{'s' if added != 1 else ''}.", "success")
            else:
                box.set_result("All of it starts after the end of this video.", "warn")

    def _on_captions_stopped(self):
        set_enabled(self.captions_btn, True)
        self._notify("Captions from speech stopped", "info")
        box = self._speech_box()
        if box is not None:
            box.set_result("Stopped. No captions were added.")

    def _on_captions_failed(self, error):
        set_enabled(self.captions_btn, True)
        self._notify(f"Auto-captions failed: {error}", "error")
        box = self._speech_box()
        if box is not None:
            box.set_result(f"Couldn't transcribe: {error}", "error")

    def _import_srt(self):
        if not self.video_path:
            self._notify("Open a video first", "warn")
            return
        path = filedialog.askopenfilename(
            title="Import SRT subtitles",
            filetypes=[("SRT / VTT", "*.srt *.vtt"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            entries = parse_srt_file(path)
            if not entries:
                self._notify("No subtitle entries found", "warn")
                return
            self._add_captions(entries, "subtitle line(s)")
        except Exception as e:
            self._notify(f"SRT import failed: {e}", "error")

    def _add_captions(self, entries, what):
        """Add timed lines as captions and select the first one added.

        Lines that start after the end of the video are left out: they
        used to be squeezed to zero length at the very end, invisible
        but counted as imported.
        """
        duration = float((self.video_info or {}).get("duration") or 0.0)
        inside = [e for e in entries if duration <= 0 or e["start"] < duration]
        late = len(entries) - len(inside)
        if not inside:
            self._notify(f"All {len(entries)} {what} start after the end of "
                         "this video; nothing was added", "warn")
            return 0
        first = len(self.text_layers.layers)
        self.text_layers.import_srt_layers(srt_to_text_layers(
            inside, frame_short_side=self.text_layers.frame_short_side))
        self.select_layer("text", first)
        message = f"Imported {len(inside)} {what}"
        if late:
            message += f"; {late} after the end of the video left out"
        self._notify(message, "success")
        return len(inside)

    # ------------------------------------------------------------------
    def _record_screen(self):
        """Go to "Record your screen" in the Import workspace.

        Its options and Start / Stop used to be a small window; they now
        live on that page (``RecordPanel``).
        """
        self._show_workspace("import")
        if self.record_panel is not None:
            self.record_panel.focus_seconds()

    def screen_recording_in_progress(self):
        thread = getattr(self, "_record_thread", None)
        return bool(thread and thread.is_alive())

    def start_screen_recording(self, duration_seconds):
        if self.screen_recording_in_progress():
            return
        try:
            seconds = max(1, min(120, int(duration_seconds)))
        except (TypeError, ValueError):
            seconds = 10
        settings.set("record_seconds", seconds)
        cancel = threading.Event()
        self._record_cancel = cancel
        if self.record_panel is not None:
            self.record_panel.set_recording(seconds)
        self._notify(f"Recording {seconds}s. The window will minimize...", "info")
        # The window gets out of the way so the recording shows what's
        # behind it. There is deliberately no floating Stop button: the
        # recording ends by itself after the chosen time, and bringing
        # the window back from the taskbar shows Stop right on this page.
        self.winfo_toplevel().iconify()
        # Tk variables are read here, not on the worker thread.
        output_folder = self.export_options.get_output_folder()
        preset = self.quality_var.get()

        shown = -1

        def elapsed(seconds_in):
            # The recorder reports every frame; the page only shows seconds.
            nonlocal shown
            whole = int(seconds_in)
            if whole != shown:
                shown = whole
                self._post(self._on_record_elapsed, whole)

        def worker():
            # Let the window finish minimizing before capture begins. In
            # the worker, where the old main-thread sleep froze the window.
            time.sleep(0.4)
            try:
                frame_dir, fps, count = record_screen(
                    seconds, fps=15,
                    cancel_event=cancel,
                    progress_callback=elapsed,
                )
            except Exception as e:
                self._post(self._on_record_failed, str(e))
                return
            if count < 2:
                if cancel.is_set():
                    self._post(self._on_record_stopped)
                else:
                    self._post(self._on_record_failed, "No frames captured")
                return
            # Stop ends the recording early; what was captured is kept.
            self._post(self._on_record_encoding)
            try:
                # A screen recording has no source video, so the title
                # styles fall back to "clip" — which is the honest answer.
                # Inside the try: a folder that can't be made left the
                # window minimised and the page stuck on "Encoding…".
                output = generate_export_path(
                    "record", "mp4",
                    base_dir=output_folder,
                    source_name="screen recording",
                )
                result = frames_to_video(str(frame_dir), fps, preset, str(output))
            except Exception as e:
                self._post(self._on_record_failed, str(e))
                return
            finally:
                # The full-screen PNGs are only needed for the encode; they
                # stayed on disk until the app closed. Only ever the
                # recorder's own record_* folder.
                if Path(frame_dir).name.startswith("record_"):
                    shutil.rmtree(frame_dir, ignore_errors=True)
            self._post(self._on_record_done, str(result) if result else None)

        self._record_thread = threading.Thread(target=worker, daemon=True)
        self._record_thread.start()

    def stop_screen_recording(self):
        cancel = getattr(self, "_record_cancel", None)
        if cancel is None or not self.screen_recording_in_progress():
            return
        cancel.set()
        if self.record_panel is not None:
            self.record_panel.set_stopping()

    def _on_record_elapsed(self, seconds):
        if self.record_panel is not None:
            self.record_panel.set_elapsed(seconds)

    def _on_record_encoding(self):
        if self.record_panel is not None:
            self.record_panel.set_encoding()

    def _on_record_done(self, path):
        self.winfo_toplevel().deiconify()
        if not path:
            self._notify("Recording failed during encoding", "error")
            if self.record_panel is not None:
                self.record_panel.set_result("Couldn't save the recording.", "error")
            return
        name = os.path.basename(path)
        self._notify(f"Recorded {name}", "success")
        loaded = self._load_path(path)
        if self.record_panel is not None:
            self.record_panel.set_result(
                f"Recorded {name}." + (" It's open in Edit." if loaded else ""), "success")

    def _on_record_stopped(self):
        self.winfo_toplevel().deiconify()
        self._notify("Recording stopped", "info")
        if self.record_panel is not None:
            self.record_panel.set_result("Stopped before anything was recorded.")

    def _on_record_failed(self, error):
        self.winfo_toplevel().deiconify()
        self._notify(f"Recording failed: {error}", "error")
        if self.record_panel is not None:
            self.record_panel.set_result(f"Recording failed: {error}", "error")

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------
    def _toggle_play(self):
        if not self.video_path:
            return
        if self.player._playing:
            self._stop_playback()
            return
        start, end = self.timeline.get_values()
        # Play from the playhead when it's inside the selection, otherwise
        # from the in point.
        begin = self.playhead if start <= self.playhead < end - 0.05 else start
        self.player.play(start=begin, end=end)
        self.play_btn.configure(text=glyph("pause"))
        self._cancel_play_poll()
        self._play_poll_id = self.after(_PLAY_POLL_MS, self._poll_play_state)

    def _cancel_play_poll(self):
        """Play, pause, play within one poll used to leave two poll loops
        running for the rest of the session, each moving the playhead."""
        poll_id = getattr(self, "_play_poll_id", None)
        self._play_poll_id = None
        if poll_id is not None:
            try:
                self.after_cancel(poll_id)
            except Exception:
                pass

    def _stop_playback(self):
        self._cancel_play_poll()
        self.player.stop()
        self.play_btn.configure(text=glyph("play"))
        self.playhead = float(self.player.current_time)
        self.timeline.set_playhead(self.playhead)
        self._update_timecode()

    def _poll_play_state(self):
        if not self.winfo_exists():
            return
        self.playhead = float(self.player.current_time)
        self.timeline.set_playhead(self.playhead)
        self._update_timecode()
        if not self.player._playing:
            self._play_poll_id = None
            self.play_btn.configure(text=glyph("play"))
            return
        self._play_poll_id = self.after(_PLAY_POLL_MS, self._poll_play_state)

    # ------------------------------------------------------------------
    # Keyboard shortcuts bound by App
    # ------------------------------------------------------------------
    def keyboard_play_pause(self):
        self._toggle_play()

    def keyboard_nudge(self, delta_seconds):
        """J / L: step the playhead (the old build moved the in point)."""
        if not self.video_path:
            return
        self._seek(self.playhead + delta_seconds)

    def keyboard_step_frame(self, frames):
        """← / →: one frame back or forward, for trimming on the exact frame."""
        if not self.video_path:
            return
        try:
            fps = float(self.video_info.get("fps") or 0)
        except (TypeError, ValueError):
            fps = 0.0
        fps = fps if fps > 1 else 30.0
        # Step by frame number: adding 1/fps to the playhead piled up
        # float error at 29.97 fps, and presses skipped or repeated frames.
        frame = round(self.playhead * fps) + frames
        self._seek(max(0, frame) / fps)

    def keyboard_delete(self):
        """Delete / Backspace: remove the caption or image picked on the timeline."""
        selected = self.timeline.selected
        if not self.video_path or not selected:
            return
        kind, index = selected
        self.delete_layer(kind, index)
        what = "Caption" if kind == "text" else "Image"
        self._notify(f"{what} deleted. Ctrl+Z brings it back.", "info")

    def keyboard_mark_in(self):
        if not self.video_path:
            return
        duration = self.video_info["duration"]
        _, end = self.timeline.get_values()
        start = self.playhead
        if end <= start + MIN_SELECTION_S:
            end = duration
        # I at the very end used to make an empty selection, which
        # exported as a file with no picture. Keep at least a sliver.
        start = max(0.0, min(start, end - MIN_SELECTION_S))
        self._apply_selection(start, end)
        self._request_snapshot(immediate=True)

    def keyboard_mark_out(self):
        if not self.video_path:
            return
        duration = self.video_info["duration"]
        start, _ = self.timeline.get_values()
        end = self.playhead
        if end <= start + MIN_SELECTION_S:
            start = 0.0
        # Likewise O at 0:00, before the playhead has moved.
        end = min(duration, max(end, start + MIN_SELECTION_S))
        self._apply_selection(start, end)
        self._request_snapshot(immediate=True)

    def keyboard_save_range(self):
        self._queue_range()

    def keyboard_export(self):
        if self.video_path:
            self._export()

    def keyboard_open(self):
        self._open_file()

    def keyboard_save_project(self):
        self.save_project()

    def keyboard_save_project_as(self):
        self.save_project(save_as=True)

    def keyboard_open_project(self):
        self.choose_and_open_project()

    def keyboard_paste_url(self):
        """Ctrl+V with an image on the clipboard adds an image overlay."""
        self.paste_image_layer()

    def keyboard_undo(self):
        """Restore the last recorded snapshot (Ctrl+Z)."""
        # Flush any pending debounced edit so the user undoes the most
        # recent "settled" state, not whatever was there 350ms ago.
        self._flush_pending_snapshot()
        snap = self._undo_stack.undo()
        if snap is None:
            self._notify("Nothing to undo", "info")
            return
        self._apply_snapshot(snap)
        self._notify("Undo", "info")

    def keyboard_redo(self):
        """Re-apply a snapshot previously popped by undo (Ctrl+Y / Ctrl+Shift+Z)."""
        self._flush_pending_snapshot()
        snap = self._undo_stack.redo()
        if snap is None:
            self._notify("Nothing to redo", "info")
            return
        self._apply_snapshot(snap)
        self._notify("Redo", "info")

    # ------------------------------------------------------------------
    # Undo/redo snapshot plumbing
    # ------------------------------------------------------------------
    def _snapshot(self):
        """Capture the slice of editor state that undo/redo should restore.

        Export preferences (quality, format, output folder, fade, etc.)
        are intentionally excluded — they're settings, not edits, and
        users don't expect Ctrl+Z to toggle them.
        """
        crop = self.player.get_crop() if hasattr(self, "player") else None
        return {
            "range":  tuple(self.timeline.get_values()),
            "queued": list(self.range_queue.get_ranges()),
            "crop":   dict(crop) if crop else None,
            "layers": [
                dict(layer)
                for layer in self.text_layers.get_all_layers(include_empty=True)
            ],
            "images": [
                dict(layer)
                for layer in self.image_layers.get_all_layers(include_empty=True)
            ],
        }

    def _request_snapshot(self, immediate=False):
        """Schedule (or immediately commit) a new undo-history entry."""
        if self._restoring or not self.video_path:
            return
        if self._snapshot_after_id is not None:
            try:
                self.after_cancel(self._snapshot_after_id)
            except Exception:
                pass
            self._snapshot_after_id = None
        if immediate:
            self._commit_snapshot()
        else:
            self._snapshot_after_id = self.after(
                self._snapshot_debounce_ms, self._commit_snapshot,
            )

    def _commit_snapshot(self):
        self._snapshot_after_id = None
        if self._restoring or not self.video_path:
            return
        self._undo_stack.record(self._snapshot())
        self._mark_project_dirty()

    def _flush_pending_snapshot(self):
        if self._snapshot_after_id is None:
            return
        try:
            self.after_cancel(self._snapshot_after_id)
        except Exception:
            pass
        self._snapshot_after_id = None
        self._commit_snapshot()

    def _apply_snapshot(self, snap):
        """Restore editor state from ``snap`` without re-recording."""
        if not snap:
            return
        self._restoring = True
        try:
            duration = float((self.video_info or {}).get("duration", 0.0))
            # Limit everything to this video: a project reopened against
            # a shorter replacement showed an Out point past the end and
            # exported saved ranges that held nothing.
            selection = clamp_range(*snap.get("range", (0.0, duration)), duration)
            self._apply_selection(*(selection or (0.0, duration)))
            self.range_queue.set_ranges([
                kept for kept in (clamp_range(s, e, duration)
                                  for s, e in snap.get("queued", []))
                if kept
            ])

            # Crop rect.
            self.player.set_crop(snap.get("crop"))
            settings.set("crop", snap.get("crop"))

            # Captions and overlays — rebuild the model rows from dicts.
            # One change notification for all the captions, not one per
            # field per caption (each redraws the timeline).
            with self.text_layers.batch_changes():
                self.text_layers.clear_layers()
                for data in snap.get("layers", []):
                    self.text_layers._add_layer(preset_data=data)

            self.image_layers.clear_layers()
            for data in snap.get("images", []):
                self.image_layers._add_layer(preset_data=data)

            self._clamp_selection_indices()
            self._sync_timeline_clips()
            for kind in ("text", "image"):
                page = self.inspector.pages.get(kind)
                if page is not None:
                    page.layer = None
            self._refresh_inspector_pages("text", "image")

            # Show the frame at the playhead and refresh the overlay.
            self.player.show_frame(self.playhead)
            self._update_size_estimate()
        finally:
            self._restoring = False

    # ------------------------------------------------------------------
    # Project files, autosave, and recovery
    # ------------------------------------------------------------------
    def _project_export_state(self):
        # The export folder is a local path: it stays out of a project
        # file someone may share, and loading a project never sets it.
        options = dict(self.export_options.get_options())
        return {
            "platform": self.platform_var.get(),
            "quality": self.quality_var.get(),
            "format": self.format_var.get(),
            "options": options,
        }

    def _project_document(self, project_path=None):
        return project_files.build_document(
            self.video_path,
            self._snapshot(),
            self._project_export_state(),
            project_path=project_path,
            source_title=self.source_title,
            source_url=self.source_url,
        )

    def _mark_project_dirty(self):
        if self._restoring or not self.video_path:
            return
        self._project_dirty = True
        self._update_project_status()
        if self._autosave_after_id is not None:
            try:
                self.after_cancel(self._autosave_after_id)
            except Exception:
                pass
        self._autosave_after_id = self.after(
            self._autosave_debounce_ms, self._write_autosave,
        )

    def _write_autosave(self):
        self._autosave_after_id = None
        if not self.video_path or not self._project_dirty:
            return
        try:
            document = self._project_document(self.current_project_path)
            project_files.save_document(project_files.autosave_path(), document)
        except Exception as exc:
            self._notify(f"Autosave failed: {exc}", "warn")

    def _update_project_status(self):
        setter = getattr(self.app, "set_project_status", None)
        if not callable(setter):
            return
        name = (
            Path(self.current_project_path).stem
            if self.current_project_path else "Untitled"
        )
        setter(name, self._project_dirty)

    def open_project_hub(self):
        """Show Import, which lists recent projects and has Open project.

        There used to be a Projects window. Save and Save as are now in
        the menu under the project's name in the header.
        """
        self._show_workspace("import")

    def save_project(self, save_as=False, target=None):
        if not self.video_path:
            self._notify("Load a video before saving a project", "warn")
            return False
        path = target or (None if save_as else self.current_project_path)
        if path and project_files.is_autosave(path):
            # Saving "into" the autosave and then deleting it, as a saved
            # project's autosave is, threw recovered work away.
            path = None
        if not path:
            path = filedialog.asksaveasfilename(
                title="Save VideoKidnapper Project",
                defaultextension=project_files.PROJECT_EXTENSION,
                filetypes=[
                    ("VideoKidnapper projects", "*.vidkid"),
                    ("All files", "*.*"),
                ],
            )
        if not path:
            return False
        try:
            document = self._project_document(path)
            saved = project_files.save_document(path, document)
        except Exception as exc:
            self._notify(f"Could not save project: {exc}", "error")
            return False
        self.current_project_path = str(saved)
        self._project_dirty = False
        settings.add_recent_project(saved)
        project_files.delete_autosave()
        self._update_project_status()
        self._notify(f"Saved project: {saved.name}", "success")
        return True

    def choose_and_open_project(self):
        path = filedialog.askopenfilename(
            title="Open VideoKidnapper Project",
            filetypes=[
                ("VideoKidnapper projects", "*.vidkid"),
                ("All files", "*.*"),
            ],
        )
        return self.open_project(path) if path else False

    def open_project(self, path, recovery=False):
        """Open the project file at ``path``; ``recovery=True`` restores an autosave.

        Opening over unsaved changes asks about saving them first, in the
        banner and without blocking (see _prepare_to_replace_project), so
        this returns True only when the project opened straight away.
        Recovery never asks: it is offered before anything else is open.
        """
        try:
            document = project_files.load_document(path)
        except project_files.ProjectFileError as exc:
            self._notify(str(exc), "error")
            return False

        source = Path(document["resolved_source"])
        if not source.is_file():
            replacement = filedialog.askopenfilename(
                title="Locate the project's source video",
                filetypes=[("Video files", "*.*")],
            )
            if not replacement:
                self._notify("Project source video was not found", "warn")
                return False
            source = Path(replacement)
        if source.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
            # The same rule as a dropped file: a project must not load
            # something that the system player would run as a program.
            self._notify(f"The project's source is not a video file: {source.name}",
                         "error")
            return False

        if recovery:
            return self._apply_project(path, document, source, recovery=True)
        opened = []

        def apply():
            # Before the autosave is deleted: another project while the
            # recovery prompt waits must not cost the unrecovered work.
            self._set_aside_recovery()
            opened.append(self._apply_project(path, document, source))

        self._prepare_to_replace_project(apply)
        return bool(opened and opened[0])

    def _apply_project(self, path, document, source, recovery=False):
        """Load a project's video and state; open_project has checked both."""
        if not self._load_path(str(source), preserve_project=True):
            return False
        # From here the editor already shows the new video. Until the
        # project is fully applied it must not keep the previous project's
        # path: a save would write this project's content into that file.
        self.current_project_path = None
        # The download's title names the exports; without it a reopened
        # project fell back to the file name ("Cat_Video [dQw4w9WgXcQ]").
        title = (document.get("source") or {}).get("title")
        if title:
            self.source_title = title
        self.source_url = (document.get("source") or {}).get("url")
        damaged = None
        try:
            self._apply_snapshot(document.get("editor") or {})
            self._restoring = True
            try:
                export = document.get("export") or {}
                platform = str(export.get("platform", "Custom"))
                platform = RENAMED.get(platform, platform)
                self.platform_var.set(
                    platform if platform == "Custom" or get_preset(platform) else "Custom",
                )
                quality = str(export.get("quality", "Medium"))
                self.quality_var.set(quality if quality in PRESETS else "Medium")
                fmt = str(export.get("format", "GIF"))
                self.format_var.set(fmt if fmt in EXPORT_FORMATS else "GIF")
                self.export_options.apply_options(export.get("options") or {})
            finally:
                self._restoring = False
        except Exception as exc:
            damaged = exc

        linked = document.get("linked_project_path") or ""
        if damaged is not None:
            # Keep what did load, as an untitled project, so nothing is
            # overwritten and the user can still save what they see.
            self.current_project_path = None
        elif recovery:
            # An untitled autosave has no project to return to; Save then
            # asks where to save instead of writing into the autosave.
            self.current_project_path = (
                str(Path(linked).expanduser().resolve()) if linked else None
            )
        else:
            self.current_project_path = str(Path(path).expanduser().resolve())
        self._project_dirty = bool(recovery or damaged is not None)
        if recovery:
            self._recovery_pending = False
            # Write this session's autosave straight away, then drop the
            # file it came from if that was a postponed one.
            self._write_autosave()
            recovered = Path(path).expanduser().resolve()
            if (project_files.autosave_path().is_file()
                    and recovered != project_files.autosave_path().resolve()):
                project_files.delete_autosave(recovered)
        elif damaged is None:
            settings.add_recent_project(self.current_project_path)
            project_files.delete_autosave()
        self._undo_stack.reset(self._snapshot())
        self._update_project_status()
        self.player.refresh_overlay()
        self._emit_state()
        if damaged is not None:
            self._notify(
                f"Opened {Path(path).name} with problems, as an untitled "
                f"project: {damaged}", "warn",
            )
            return True
        self._notify(
            "Recovered autosaved project" if recovery else
            f"Opened project: {Path(path).name}",
            "success",
        )
        return True

    def offer_recovery(self, path):
        """Ask in the banner whether to recover the autosave at ``path``.

        Recover reopens it, Discard deletes it, and the ✕ means "later":
        it is kept and offered again at the next launch. Until one of
        those happens the autosave is safe whatever else the user does:
        closing the app keeps it (see request_close), and opening
        something else first counts as "later" (_set_aside_recovery).
        Returns the banner prompt.
        """
        self._recovery_pending = True
        self._recovery_path = path

        def recover():
            # The prompt stays up if this fails (a damaged file, a source
            # video that could not be found), so Discard and ✕ still work.
            if self.open_project(path, recovery=True):
                prompt.close()

        prompt = self.app.banner.ask(
            "Recover unsaved work from your last session?",
            detail="Recover reopens it, Discard deletes it, ✕ asks again next time.",
            buttons=[("Recover", "primary", recover, False),
                     ("Discard", "secondary", lambda: self.discard_recovery(path))],
            dismiss=lambda: self.postpone_recovery(path),
            tone="warn", key="recovery",
        )
        self._recovery_prompt = prompt
        return prompt

    def discard_recovery(self, path=None):
        self._recovery_pending = False
        project_files.delete_autosave(path)

    def postpone_recovery(self, path=None):
        """The recovery prompt was closed without a choice: ask next time.

        ``path`` is the file that was offered. The current autosave moves
        aside, so this session's autosaves cannot replace it; one that was
        postponed before simply stays where it is.
        """
        self._recovery_pending = False
        current = project_files.autosave_path()
        if path is None or Path(path).expanduser().resolve() == current.resolve():
            project_files.postpone_autosave()

    def _set_aside_recovery(self):
        """Something else is opening while the recovery prompt waits.

        The prompt used to be modal, so this could not happen. Now the
        user can ignore the bar and open a video, which counts as "later":
        the autosave moves aside, out of reach of this session's
        autosaves and of the delete that loading a video does, and is
        offered again at the next launch.
        """
        if not self._recovery_pending:
            return
        self.postpone_recovery(self._recovery_path)
        if self._recovery_prompt is not None:
            self._recovery_prompt.close()

    def _prepare_to_replace_project(self, proceed):
        """Offer to save unsaved work before something else replaces it.

        Calls ``proceed`` straight away when nothing is unsaved. Otherwise
        the banner asks and this returns at once: Save goes on after a
        successful save (a cancelled or failed one stops there), Don't
        save goes straight on, and Cancel or ✕ leave everything as it is.
        """
        if not self._project_dirty:
            proceed()
            return

        def save():
            if self.save_project():
                proceed()

        # Keyed, so a second open while this waits replaces the question
        # and only the newest open goes ahead.
        self.app.banner.ask(
            "Save the current project before opening something else?",
            buttons=[("Save", "primary", save),
                     ("Don't save", "secondary", proceed),
                     ("Cancel", "ghost", None)],
            dismiss=True, tone="warn", key="replace-project", urgent=True,
        )

    def request_close(self, proceed, cancel=None, verb="close"):
        """Settle the project before the app ends, then call ``proceed``.

        The project half of ``App.close_then``, which is the entry point
        and also deals with running exports. It never blocks: with unsaved
        changes the banner asks Save / Don't save / Cancel and this
        returns at once. ``proceed`` runs once the work is saved or
        deliberately left; Cancel, the ✕, or a save that fails or is
        cancelled call ``cancel`` instead and the app stays open.
        ``verb`` ("close", "restart", "update") words the question.
        """
        def stay_open():
            if cancel is not None:
                cancel()

        if self._recovery_pending:
            # Closing while the recovery prompt is still up: nothing was
            # chosen, so keep the autosave for the next launch.
            proceed()
            return
        self._flush_pending_snapshot()
        if self._autosave_after_id is not None:
            try:
                self.after_cancel(self._autosave_after_id)
            except Exception:
                pass
            self._autosave_after_id = None
        if self._project_dirty:
            # Written before asking, so the work survives even if the
            # question is never answered (the process killed, a crash).
            self._write_autosave()
        if not self._project_dirty:
            project_files.delete_autosave()
            proceed()
            return

        def save():
            if not self.save_project():
                stay_open()
                return
            project_files.delete_autosave()
            proceed()

        def dont_save():
            project_files.delete_autosave()
            proceed()

        self.app.banner.ask(
            f"Save your project before {_ENDING.get(verb, 'closing')}?",
            buttons=[("Save", "primary", save),
                     ("Don't save", "secondary", dont_save),
                     ("Cancel", "ghost", stay_open)],
            dismiss=stay_open, tone="warn", key="close", urgent=True,
        )

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def _gather_ranges(self):
        """Saved ranges + current selection = ranges to export.

        Q saves the selection and leaves it selected, so the selection is
        added only when it is not already a saved range: Q then Export
        used to write the last part twice (or play it twice when joined).
        """
        ranges = list(self.range_queue.get_ranges())
        if not self.selection_is_saved():
            ranges.append(tuple(self.timeline.get_values()))
        return ranges

    def _same_range_tolerance(self):
        """Half a frame: two ranges this close cut the same frames."""
        fps = coerce_float((self.video_info or {}).get("fps"), 30.0) or 30.0
        return 0.5 / fps

    def selection_is_saved(self):
        return self.range_queue.contains(tuple(self.timeline.get_values()),
                                         self._same_range_tolerance())

    def _show_export_progress(self):
        """Bring the Export workspace's "This project" page into view."""
        self._show_workspace("export")
        workspace = getattr(self.app, "export_workspace", None)
        if workspace is not None:
            workspace.show("project")

    def _export(self):
        if not self.video_path:
            return
        # Progress shows under the Export button, so go there: an export
        # started from Edit (Ctrl+E, Quick export) is then in view too.
        # Showing it also builds the Export workspace, and its progress
        # panel with it, the first time.
        self._show_export_progress()
        panel = self.export_progress
        if panel is None:
            self._notify("Export isn't ready yet", "warn")
            return
        if panel.running or self.export_in_progress():
            self._notify("An export is already running. Stop it first.", "warn")
            return

        preset = self.quality_var.get()
        fmt = self.format_var.get()
        options = self.export_options.get_options()
        ext = "mp3" if options.get("audio_only") else ("gif" if fmt == "GIF" else "mp4")

        output_dir = Path(self.export_options.get_output_folder())
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            # A mistyped or unplugged folder showed a raw WinError in the
            # status bar. Say what to do instead.
            reason = exc.strerror or str(exc)
            self._notify(
                f"Can't save to {output_dir}: {reason}. "
                "Pick another folder with Change, next to Save to.", "error")
            return

        layers = self.text_layers.get_all_layers()
        image_layers = self.image_layers.get_all_layers()
        ranges = self._gather_ranges()
        concat = options.get("concat") and len(ranges) > 1 and fmt != "GIF" \
                 and not options.get("audio_only")
        audio_only = bool(options.get("audio_only"))
        # Read once, here on the Tk thread. The worker used to re-read
        # them for every clip, so a file opened mid-export supplied (and
        # named) the clips still to come.
        video_path = self.video_path
        source_title = self.source_title
        # "At most N MB" is per file. Joined parts share one file, so
        # each gets the share of the limit its length is of the whole.
        target = 0 if audio_only else fit_size.target_bytes(options)
        clip_options = [options] * len(ranges)
        join_options = options
        if target and concat:
            total = sum(max(0.0, e - s) for s, e in ranges) or 1.0
            mb = target / fit_size.MB
            clip_options = [
                {**options, "export_target_mb": mb * 0.97 * max(0.0, e - s) / total}
                for s, e in ranges]
            speed = coerce_float(options.get("speed"), 1.0) or 1.0
            plan = fit_size.plan_fit(
                "MP4", total / speed, (self.video_info or {}).get("width", 0),
                (self.video_info or {}).get("height", 0),
                (self.video_info or {}).get("fps"), target, options)
            join_options = {**options, "export_video_kbps": plan["export_video_kbps"]}

        title_suffix = " (joined)" if concat else ""
        # The job answers what the old progress window did, so the worker
        # below still calls it ``dialog``.
        dialog = panel.begin(
            f"Exporting {len(ranges)} clip{'s' if len(ranges) != 1 else ''}{title_suffix}…",
        )
        self._notify(f"Exporting {len(ranges)} clip(s) [{preset}]{title_suffix}...", "info")

        # Runs on the Tk thread (through _post), like everything below
        # that touches a widget.
        def failed(message, toast=None):
            if dialog.winfo_exists():
                dialog.export_failed(message)
                if toast:
                    self._notify(toast, "error")

        def run_export():
            # Anything that escapes (a drive that vanished between clips,
            # say) used to end the thread silently, leaving the panel on
            # "Stop export" and refusing new exports until a restart.
            try:
                export_clips()
            except BaseException as exc:
                self._post(failed, f"Error: {exc}", f"Export error: {exc}")

        def export_clips():
            # Parts of a joined export go to a scratch folder, so the
            # joined file gets the plain name: written next to it, the
            # parts took "Title.mp4", "Title_1.mp4"... and the join was
            # left as "Title_3.mp4" once they were deleted. The folder is
            # inside the export folder, on the same drive, so a big export
            # does not fill the home drive and keeping a part is a rename.
            if not concat:
                export_parts(output_dir)
                return
            Path(output_dir).mkdir(parents=True, exist_ok=True)
            # A crash or forced quit mid-join skips the cleanup below and
            # strands finished parts in a hidden folder: bring them out now.
            for stranded in Path(output_dir).glob(".joining-*"):
                if stranded.is_dir():
                    keep_parts(stranded)
            parts_dir = Path(tempfile.mkdtemp(prefix=".joining-", dir=output_dir))
            try:
                export_parts(parts_dir)
            finally:
                keep_parts(parts_dir)

        def keep_parts(parts_dir):
            """Move what is left in a join's scratch folder (finished but not
            joined: Stop, a failed clip or join, a failed move) to the export
            folder, then remove the folder. Never delete a finished clip."""
            for leftover in sorted(parts_dir.iterdir()):
                try:
                    shutil.move(str(leftover), str(generate_export_path(
                        "trim", leftover.suffix.lstrip("."), base_dir=output_dir,
                        source_name=leftover.stem)))
                except OSError:
                    pass
            try:
                parts_dir.rmdir()
            except OSError:
                pass

        def export_parts(parts_dir):
            produced = []
            for i, (start, end) in enumerate(ranges, 1):
                if dialog.cancel_event.is_set():
                    break
                output_path = str(generate_export_path(
                    "trim", ext, base_dir=parts_dir,
                    source_name=source_title,
                ))

                def progress_cb(p, i=i):
                    prog = ((i - 1) + p) / len(ranges)
                    self._post(dialog.update_progress, prog,
                               f"Clip {i}/{len(ranges)}: encoding {fmt}...")
                take_failure_advice()   # nothing left over from before
                try:
                    if audio_only:
                        result = trim_to_video(
                            video_path, start, end, preset, output_path,
                            text_layers=layers, options=options,
                            progress_callback=progress_cb, cancel_event=dialog.cancel_event,
                        )
                    elif fmt == "GIF":
                        # GIF + image overlays encodes an intermediate MP4
                        # first (see ffmpeg_backend.trim_to_gif) — slower
                        # but keeps the filter-graph plumbing simple.
                        result = trim_to_gif(
                            video_path, start, end, preset, output_path,
                            text_layers=layers, image_layers=image_layers,
                            options=clip_options[i - 1],
                            progress_callback=progress_cb, cancel_event=dialog.cancel_event,
                        )
                    else:
                        result = trim_to_video(
                            video_path, start, end, preset, output_path,
                            text_layers=layers, image_layers=image_layers,
                            options=clip_options[i - 1],
                            progress_callback=progress_cb, cancel_event=dialog.cancel_event,
                        )
                    if result and not export_output_ok(result, audio_only):
                        try:
                            Path(result).unlink()
                        except OSError:
                            pass
                        self._post(failed, f"Clip {i} came out empty. Check "
                                           "that it lies inside the video")
                        return
                    if result:
                        produced.append(str(result))
                    else:
                        if dialog.cancel_event.is_set():
                            break  # Stopped; reported below.
                        # Why, in words a person can act on; the raw
                        # ffmpeg output is in the Debug log.
                        reason = take_failure_advice()
                        self._post(failed,
                                   f"Clip {i} failed. {reason}" if reason
                                   else f"Clip {i} failed. Stopping",
                                   f"Export failed on clip {i}")
                        return
                except Exception as e:
                    self._post(failed, f"Error: {e}", f"Export error: {e}")
                    return

            if dialog.cancel_event.is_set():
                # Clips that finished before Stop stay on disk (moved out
                # of a join's scratch folder), but they aren't the export
                # that was asked for: not recorded.
                self._post(stopped)
                return

            final_path = None
            join_failed = False
            if concat and len(produced) > 1:
                combined = str(generate_export_path(
                    "trim_concat", ext, base_dir=output_dir,
                    source_name=source_title,
                ))
                # Pick transition from the export options. "cut" stays on
                # the fast lossless concat demuxer path; anything else
                # re-encodes via filter_complex xfade + acrossfade.
                transition = options.get("concat_transition", "cut")
                trans_dur = options.get("concat_transition_duration", 0.5)
                self._post(dialog.update_progress, 0.99,
                           f"Joining {len(produced)} clips…")
                merged = concat_clips_with_transition(
                    produced, combined,
                    transition=transition, duration=trans_dur,
                    cancel_event=dialog.cancel_event,
                    preset_name=preset, options=join_options,
                )
                if dialog.cancel_event.is_set():
                    self._post(stopped)
                    return
                if merged:
                    final_path = str(merged)
                    for p in produced:
                        try:
                            Path(p).unlink()
                        except OSError:
                            pass
                else:
                    # Reported as a plain success before, with the clips
                    # quietly left as separate files.
                    join_failed = True
            if concat:
                if not final_path:
                    # Not joined (failed, or only one clip finished):
                    # the parts are the export, so move them to the folder.
                    moved = []
                    for p in produced:
                        target = generate_export_path(
                            "trim", ext, base_dir=output_dir, source_name=source_title)
                        try:
                            shutil.move(p, target)
                        except OSError:
                            continue  # Left for the scratch folder's cleanup.
                        moved.append(str(target))
                    produced = moved
            # Every file left on disk goes into History: the joined file,
            # or each clip when they were not joined (or the join failed).
            saved = [final_path] if final_path else list(produced)
            if not final_path:
                final_path = produced[-1] if produced else None
            self._post(finished, final_path, saved, join_failed)

        def stopped():
            if dialog.winfo_exists():
                dialog.export_failed("Canceled")
            self._notify("Export stopped", "warn")

        def finished(final_path, saved=(), join_failed=False):
            if not dialog.winfo_exists():
                return
            if final_path:
                settings.set("last_export", final_path)
                # Only the last clip used to be recorded, so the others
                # from a multi-range export were missing from History.
                for path in saved or [final_path]:
                    self._record_history(path, fmt, preset, options)
                dialog.export_complete(final_path, files=list(saved or [final_path]),
                                       limit_bytes=target)
                if join_failed:
                    self._notify(f"Couldn't join the clips into one file, so "
                                 f"the {len(saved)} clips were saved separately.",
                                 "warn")
                else:
                    self._notify(f"Exported {len(ranges)} clip(s)", "success")
            else:
                dialog.export_failed("Canceled")
                self._notify("Export canceled", "warn")

        self._export_cancel = dialog.cancel_event
        measuring = getattr(self, "_measure_cancel", None)
        if measuring is not None:
            measuring.set()
        self._export_thread = threading.Thread(target=run_export, daemon=True)
        self._export_thread.start()

    def export_in_progress(self):
        thread = getattr(self, "_export_thread", None)
        return bool(thread and thread.is_alive())

    def stop_export(self, timeout=3.0):
        """Cancel a running export and give ffmpeg a moment to be killed."""
        cancel = getattr(self, "_export_cancel", None)
        if cancel is not None:
            cancel.set()
        wait_for_thread(self, getattr(self, "_export_thread", None), timeout)

    def _post(self, fn, *args):
        """Run ``fn(*args)`` on the Tk thread. Safe from a worker thread.

        Workers must not touch widgets themselves; ``after`` is the one Tk
        call they make. It fails once the window is closing, which a late
        worker has no reason to report.
        """
        try:
            self.after(0, fn, *args)
        except (RuntimeError, tk.TclError):
            pass

    def _record_history(self, path, fmt, preset, options):
        try:
            size = Path(path).stat().st_size
        except OSError:
            size = 0
        settings.add_history_entry({
            "path":      path,
            "format":    "MP3" if options.get("audio_only") else fmt,
            "preset":    preset,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "size_bytes": size,
            "mode":      "trim",
        })
        # Deliberately the non-forcing accessor: History is built on
        # first view, and it loads its data at construction. Reaching
        # through `self.app.history_tab` here would build it after every
        # export just to refresh something nobody is looking at.
        from videokidnapper.app import TAB_HISTORY

        history = getattr(self.app, "_tab_if_built", lambda _n: None)(TAB_HISTORY)
        if history is not None and history.winfo_exists():
            history.after(0, history.refresh)
