# SPDX-FileCopyrightText: 2026 AES256Afro <https://github.com/AES256Afro>
# SPDX-License-Identifier: Apache-2.0
import os
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path

import customtkinter as ctk

from videokidnapper.config import APP_NAME, APP_VERSION, WINDOW_SIZE, MIN_WINDOW_SIZE
from videokidnapper.ui import theme as T
from videokidnapper.ui.studio.banner import InlineBanner
from videokidnapper.ui.studio.chrome import WorkspaceHost, WorkspaceSwitcher
from videokidnapper.ui.studio.icons import icon_button, set_hint_handler
from videokidnapper.ui.theme import button
from videokidnapper.ui.widgets import Toast
from videokidnapper.utils import crash_log, project_files, settings
from videokidnapper.utils.dnd import enable_dnd_for
from videokidnapper.utils.ffmpeg_check import check_ffmpeg
from videokidnapper.utils.github_update import check_async, is_newer
from videokidnapper.utils.urltools import looks_like_media_url

# The three main workspaces, in the order the header shows them. Each
# one is a step in the app's flow: bring a clip in, edit it, export it.
WORKSPACES = (("import", "1  Import"), ("edit", "2  Edit"), ("export", "3  Export"))
# Keys of the editor, the deferred Export sub-pages and the debug log.
# Batch files and History are built on first view (see _ensure_tab).
TAB_STUDIO = "edit"
TAB_BATCH = "batch"
TAB_HISTORY = "history"
TAB_DEBUG = "log"
# Pages opened from the settings menu. They take over the window, with
# Back to return, instead of opening windows of their own, and are
# built the first time they are shown.
TAB_SETUP = "setup"
TAB_SHORTCUTS = "shortcuts"
PAGES = (TAB_SETUP, TAB_SHORTCUTS)
# Shortcuts that only make sense while looking at the editor.
_EDIT_ONLY = {
    "keyboard_play_pause", "keyboard_nudge", "keyboard_mark_in",
    "keyboard_mark_out", "keyboard_save_range", "keyboard_paste_url",
    "keyboard_step_frame", "keyboard_delete",
}
# Widget classes the user types into. Plain-key shortcuts stand aside in
# them, a click anywhere else takes the keyboard back, and so does Esc.
_TEXT_CLASSES = ("Entry", "Text", "TEntry", "TCombobox", "Spinbox", "TSpinbox")
# Tk's old Emacs-style keys in text boxes. Ctrl+O inserted a line break
# instead of opening a file, Ctrl+K deleted to the end of the line and
# Ctrl+D and Ctrl+T deleted and swapped characters, which nobody on
# Windows expects. Ctrl+H (Backspace) and Ctrl+A (select all) stay.
_TK_TEXT_KEYS_TO_DROP = ("<Control-Key-o>", "<Control-Key-k>",
                         "<Control-Key-d>", "<Control-Key-t>",
                         "<Control-Key-e>")
# How many recent projects the header's project menu lists.
_MENU_RECENT = 8


def _is_text_widget(widget):
    try:
        return widget.winfo_class() in _TEXT_CLASSES
    except Exception:
        return False


def _accel(keys):
    """A shortcut as menus show it: "Ctrl+S" here, "⌘S" on a Mac."""
    if sys.platform != "darwin":
        return keys
    return keys.replace("Ctrl+Shift+", "⌘⇧").replace("Ctrl+", "⌘")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        T.configure_global()

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry(self._initial_geometry())
        self.minsize(*MIN_WINDOW_SIZE)
        self.configure(fg_color=T.BG_BASE)
        self._set_window_icon()
        self.protocol("WM_DELETE_WINDOW", self._request_close)

        # Turn DnD on BEFORE any widget is created so their
        # drop_target_register() calls succeed during __init__.
        self.dnd_enabled = enable_dnd_for(self)

        self.ffmpeg_path, self.ffprobe_path = check_ffmpeg()

        if not self.ffmpeg_path:
            # Missing prereqs → auto-install and continue, no dead-end.
            self._show_setup_landing()
            return

        self._start_main_ui()

    def _start_main_ui(self):
        """Build the real app UI. Called on boot when prereqs are present,
        or from the landing after a successful auto-install."""
        self.plugins = []   # [DiscoveredPlugin] — populated by _load_plugins

        self._build_ui()
        self._bind_keyboard_shortcuts()
        self._drop_tk_text_keys()
        self._bind_text_menu()
        self._install_exception_handler()
        self._load_plugins()
        self._note_version_change()
        self._note_previous_crash()
        self._maybe_check_for_update()
        self._maybe_offer_recovery()
        # Read the installed fonts' names in the background, so the
        # caption font menu has them all by the time it's opened.
        from videokidnapper.ui.text_layers import start_font_index
        self.after(1500, start_font_index)

    def _maybe_offer_recovery(self):
        """Offer last session's unsaved work in the banner, if there is any."""
        recovery_file = project_files.recoverable_autosave()
        if recovery_file is None:
            return False
        self.trim_tab.offer_recovery(recovery_file)
        return True

    def _initial_geometry(self):
        """Studio wants room: up to 1440x900, centered, within the screen."""
        try:
            want_w, want_h = (int(v) for v in WINDOW_SIZE.split("x"))
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w = max(MIN_WINDOW_SIZE[0], min(want_w, sw - 60))
            h = max(MIN_WINDOW_SIZE[1], min(want_h, sh - 90))
            x = max(0, (sw - w) // 2)
            y = max(0, (sh - h) // 2 - 20)
            return f"{w}x{h}+{x}+{y}"
        except Exception:
            return WINDOW_SIZE

    # ------------------------------------------------------------------
    def _set_window_icon(self):
        """Apply the packaged badge icon to the window / taskbar.

        Never fatal: headless test environments, exotic Tk builds, or a
        stripped install simply keep the default icon. On Windows the
        .ico path wins (crisp multi-size taskbar rendering); iconphoto
        covers Linux/macOS. CustomTkinter re-asserts its own default
        icon shortly after startup on Windows, so we re-apply ours a
        beat later.
        """
        assets = Path(__file__).resolve().parent / "assets"
        ico, png = assets / "icon.ico", assets / "icon.png"
        try:
            if sys.platform == "win32" and ico.exists():
                self.iconbitmap(str(ico))
                self.after(300, lambda: self.iconbitmap(str(ico)))
            if png.exists():
                import tkinter as tk

                # Keep a reference — Tk drops the icon if the PhotoImage
                # is garbage-collected.
                self._icon_image = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._icon_image)
        except Exception:
            pass

    @staticmethod
    def _load_brand_mark(size):
        """The small logo mark as a CTkImage, or None if it can't load.

        A stripped install without the PNG keeps the old ▶ tile rather
        than failing to start.
        """
        path = Path(__file__).resolve().parent / "assets" / "mark.png"
        try:
            from PIL import Image
            image = Image.open(path)
            image.load()
            return ctk.CTkImage(light_image=image, dark_image=image, size=(size, size))
        except Exception:
            return None

    # ------------------------------------------------------------------
    def _build_ui(self):
        self._build_header()
        self._build_statusbar()
        self._build_workspaces()
        # Questions are asked here, never in a popup. Made after the
        # workspaces so it stacks above them: it floats over their top
        # edge instead of pushing them down.
        self.banner = InlineBanner(self, anchor=self.workspaces)

        # Only the eagerly-built tabs. Deferred tabs receive the toast
        # in their own constructor — reaching for them here would build
        # them and undo the deferral.
        if hasattr(self.trim_tab, "set_toast"):
            self.trim_tab.set_toast(self.status_bar)

    # ------------------------------------------------------------------
    def _build_header(self):
        header = ctk.CTkFrame(self, height=54, corner_radius=0, fg_color=T.BG_SURFACE)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        self.header = header

        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.pack(side="left", padx=(16, 18))
        self._brand_mark = self._load_brand_mark(30)
        if self._brand_mark is not None:
            ctk.CTkLabel(brand, text="", image=self._brand_mark,
                         width=30, height=30).pack(side="left", padx=(0, 10))
        else:
            ctk.CTkLabel(
                brand, text="▶", width=26, height=26, corner_radius=6,
                fg_color=T.TEXT, text_color=T.BG_SURFACE, font=T.font(T.SIZE_SM, "bold"),
            ).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(brand, text=APP_NAME, font=T.font(T.SIZE_LG, "bold"),
                     text_color=T.TEXT).pack(side="left")

        self.switcher = WorkspaceSwitcher(header, WORKSPACES, command=self.show_workspace)
        self.switcher.pack(side="left", pady=11)

        right = ctk.CTkFrame(header, fg_color="transparent")
        right.pack(side="right", padx=(0, 12))
        self.quick_export_btn = button(
            right, "Quick export", variant="primary", height=36, width=150,
            font=T.font(T.SIZE_MD, "bold"),
            command=lambda: self.trim_tab.keyboard_export(),
        )
        self.quick_export_btn.pack(side="right", padx=(8, 0))
        self.settings_btn = icon_button(right, "settings", command=self._open_settings_menu,
                                        hint="Settings, theme, updates and the Debug log")
        self.settings_btn.pack(side="right", padx=1)
        icon_button(right, "help", command=self._toggle_shortcuts_page,
                    hint="Keyboard shortcuts  (?)").pack(side="right", padx=1)
        icon_button(right, "redo", hint=f"Redo  ({_accel('Ctrl+Y')})",
                    command=lambda: self.trim_tab.keyboard_redo()).pack(side="right", padx=1)
        icon_button(right, "undo", hint=f"Undo  ({_accel('Ctrl+Z')})",
                    command=lambda: self.trim_tab.keyboard_undo()).pack(side="right", padx=1)
        self.project_btn = button(
            right, "Untitled project  ▾", variant="ghost", height=32,
            font=T.font(T.SIZE_MD, "bold"), text_color=T.TEXT,
            command=self._open_project_menu,
        )
        self.project_btn.pack(side="right", padx=(0, 8))

        # Update-available chip (hidden until check_async fires)
        self.update_chip = ctk.CTkButton(
            right, text="", fg_color=T.ACCENT_SOFT, hover_color=T.BG_HOVER,
            text_color=T.ACCENT_SOFT_TEXT, font=T.font(T.SIZE_SM, "bold"),
            corner_radius=14, height=28, width=0,
            command=self._open_update_link,
        )
        # not packed until there is something to show

        self._settings_menu = tk.Menu(
            self, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
            activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
            font=(T.FONT_FAMILY, 10), bd=1, relief="solid",
        )
        self._project_menu = tk.Menu(
            self, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
            activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
            disabledforeground=T.TEXT_DIM,
            font=(T.FONT_FAMILY, 10), bd=1, relief="solid",
        )

        ctk.CTkFrame(self, height=1, fg_color=T.BORDER, corner_radius=0).pack(
            fill="x", side="top")

    def _build_workspaces(self):
        from videokidnapper.ui.debug_tab import DebugTab
        from videokidnapper.ui.studio.import_workspace import ImportWorkspace
        from videokidnapper.ui.trim_tab import TrimTab

        self.workspaces = WorkspaceHost(self, on_switch=self._on_workspace_switched)
        self.workspaces.pack(fill="both", expand=True)
        # Plugins and scripts reach the host through the old attribute.
        self.tabview = self.workspaces

        # The debug log starts first so it captures everything after it.
        log = self.workspaces.add("log")
        log_bar = ctk.CTkFrame(log, fg_color=T.BG_SURFACE, corner_radius=0, height=44)
        log_bar.pack(fill="x")
        log_bar.pack_propagate(False)
        button(log_bar, "‹  Back to editing", variant="ghost", height=30,
               font=T.font(T.SIZE_SM, "bold"),
               command=lambda: self.show_workspace("edit")).pack(side="left", padx=10)
        self.debug_tab = DebugTab(log, self)
        self.debug_tab.pack(fill="both", expand=True, padx=12, pady=12)

        self.trim_tab = TrimTab(self.workspaces.add("edit"), self)
        self.trim_tab.pack(fill="both", expand=True)

        self.import_workspace = ImportWorkspace(self.workspaces.add("import"), self, self.trim_tab)
        self.import_workspace.pack(fill="both", expand=True)

        # Batch files and History are built the first time they are shown.
        # Constructing them up front cost about half the window build
        # (Batch 365 ms, History 93 ms, measured in situ), for two pages
        # most sessions never open. The Export workspace asks for them
        # through _ensure_tab when one of its sub-tabs is picked. Setup
        # and the shortcuts page are deferred the same way: Setup's
        # checks import yt-dlp, which is slow.
        self._lazy_tabs = {
            TAB_BATCH: self._construct_batch_tab,
            TAB_HISTORY: self._construct_history_tab,
            TAB_SETUP: self._construct_setup_page,
            TAB_SHORTCUTS: self._construct_shortcuts_page,
        }
        self._built_tabs = {}
        # The Export workspace is built the first time it is needed, like
        # the pages above: it was about a quarter of the startup time,
        # for a page nobody sees until they have a clip to export.
        self._export_frame = self.workspaces.add("export")
        self._export_workspace = None

        self.trim_tab.add_state_listener(self._refresh_quick_export)
        self.trim_tab.options.add_listener(self._refresh_quick_export)
        self._refresh_quick_export()
        self.show_workspace("edit" if self.trim_tab.video_path else "import")

    @property
    def export_workspace(self):
        """The Export workspace, built on first use."""
        if self._export_workspace is None:
            from videokidnapper.ui.studio.export_workspace import ExportWorkspace

            workspace = ExportWorkspace(self._export_frame, self, self.trim_tab)
            workspace.pack(fill="both", expand=True)
            self._export_workspace = workspace
        return self._export_workspace

    def show_workspace(self, key):
        # Pages are built on first view. One that fails to build is
        # logged, and the window stays where it was.
        if key in PAGES and self._on_tab_changed(key) is None:
            return
        self.workspaces.set(key)

    def _on_workspace_switched(self, key):
        self.switcher.select(key)
        self.after_idle(self._drop_hidden_focus)
        editor = getattr(self, "trim_tab", None)
        if key != "edit" and editor is not None and editor.video_path:
            # The transport and Space only work in Edit, so playback left
            # running there kept its sound going with no way to stop it.
            editor._stop_playback()
        if key == "import":
            self.import_workspace.refresh()
        elif key == "export":
            if editor is not None and editor.video_path:
                # Text and stickers changed in Edit do not refresh the
                # estimate; arriving here does, and measures if needed.
                editor._update_size_estimate()
            self.export_workspace.refresh()

    def _refresh_quick_export(self):
        editor = self.trim_tab
        fmt = "MP3" if editor.options.audio_only_var.get() else editor.format_var.get()
        # With a size limit the quality is not what decides the export.
        limit = 0 if fmt == "MP3" else editor.options.target_mb()
        how = f"{limit:g} MB" if limit else editor.quality_var.get()
        look = (f"Quick export  ·  {fmt} {how}", bool(editor.video_path))
        # Called on every step of a trim drag or colour slider; a rebuild
        # of this button costs about 75 ms, so skip it when nothing changed.
        if look == getattr(self, "_quick_export_look", None):
            return
        self._quick_export_look = look
        self.quick_export_btn.configure(text=look[0], width=0)
        T.set_enabled(self.quick_export_btn, look[1])

    # -- lazy page construction ---------------------------------------
    def _on_tab_changed(self, name=None):
        """Build a deferred page the first time it is selected.

        ``name`` defaults to the Export workspace's current sub-page.
        Returns the page, or None when there is none or it failed to
        build: a page that fails must not wedge switching, so the error
        goes to the debug log instead of propagating.
        """
        try:
            return self._ensure_tab(name or self.export_workspace.current)
        except Exception:
            try:
                self.debug_tab.add_log(
                    f"Could not open {name!r}:\n{traceback.format_exc()}", "ERROR")
            except Exception:
                pass
            return None

    def _ensure_tab(self, name):
        """Return a lazily-built page, constructing it on first use."""
        if name in self._built_tabs:
            return self._built_tabs[name]
        factory = self._lazy_tabs.get(name)
        if factory is None:
            return None
        widget = factory()
        self._built_tabs[name] = widget
        return widget

    def _tab_if_built(self, name):
        """The page, or None when it has not been constructed yet.

        For callers that want to poke an already-open page but have no
        reason to pay for building it — refreshing History after an
        export, for instance. History reads its data when it is built,
        so a refresh it never receives is not a refresh it needed.
        """
        return self._built_tabs.get(name)

    def _construct_batch_tab(self):
        from videokidnapper.ui.batch_export_tab import BatchExportTab

        tab = BatchExportTab(self.export_workspace.page_host, self)
        if hasattr(tab, "set_toast") and hasattr(self, "status_bar"):
            tab.set_toast(self.status_bar)
        return tab

    def _construct_history_tab(self):
        from videokidnapper.ui.history_tab import HistoryTab

        tab = HistoryTab(self.export_workspace.page_host, self)
        if hasattr(tab, "set_toast") and hasattr(self, "status_bar"):
            tab.set_toast(self.status_bar)
        return tab

    def _construct_setup_page(self):
        from videokidnapper.ui.setup_page import SetupPage

        page = SetupPage(self.workspaces.add(TAB_SETUP), on_back=self._close_page,
                         on_relaunch=self._restart_app)
        page.pack(fill="both", expand=True)
        return page

    def _construct_shortcuts_page(self):
        from videokidnapper.ui.shortcuts_page import ShortcutsPage

        page = ShortcutsPage(self.workspaces.add(TAB_SHORTCUTS), on_back=self._close_page)
        page.pack(fill="both", expand=True)
        return page

    @property
    def batch_export_tab(self):
        return self._ensure_tab(TAB_BATCH)

    @property
    def history_tab(self):
        return self._ensure_tab(TAB_HISTORY)

    # ------------------------------------------------------------------
    def _build_statusbar(self):
        self.status_bar = Toast(self)
        set_hint_handler(self.status_bar.show_hint)
        self.status_bar.pack(fill="x", side="bottom")
        ctk.CTkFrame(self, height=1, fg_color=T.BORDER, corner_radius=0).pack(
            fill="x", side="bottom")
        self.status_bar.show(
            "Ready · Space play · J/L step · I/O mark in/out · Q save range · "
            "Ctrl+E export · ? shortcuts",
            "success",
        )

    def set_project_status(self, name, dirty):
        if not hasattr(self, "project_btn"):
            return
        untitled = not name or name == "Untitled"
        label = "Untitled project" if untitled else name
        if len(label) > 26:
            label = f"{label[:23]}…"
        editor = getattr(self, "trim_tab", None)
        has_video = bool(editor is not None and editor.video_path)
        # "Saved" only means something once the project has a file.
        state = "Edited" if dirty else ("" if untitled else "Saved")
        text = f"{label}  ·  {state}" if has_video and state else label
        # The ▾ says the name opens the project menu.
        self.project_btn.configure(text=f"{text}  ▾")

    # ------------------------------------------------------------------
    # Project menu (the project name in the header)
    # ------------------------------------------------------------------
    def _open_project_menu(self):
        """Open, Save, Save as and the recent projects, under the name."""
        menu = self._build_project_menu()
        btn = self.project_btn
        try:
            menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            menu.grab_release()

    def _build_project_menu(self):
        """Refill the project menu for the editor's current state."""
        menu = self._project_menu
        menu.delete(0, "end")
        editor = self.trim_tab
        # Save needs something to save; it would only say so in the
        # status bar, so the entries are greyed out instead.
        can_save = "normal" if editor.video_path else "disabled"
        menu.add_command(label="Open project…", accelerator=_accel("Ctrl+Shift+O"),
                         command=editor.choose_and_open_project)
        menu.add_command(label="Save", accelerator=_accel("Ctrl+S"), state=can_save,
                         command=editor.save_project)
        menu.add_command(label="Save as…", accelerator=_accel("Ctrl+Shift+S"),
                         state=can_save,
                         command=lambda: editor.save_project(save_as=True))
        menu.add_separator()
        recent = [Path(p) for p in settings.get_recent_projects()[:_MENU_RECENT]]
        if not recent:
            menu.add_command(label="No recent projects", state="disabled")
            return menu
        menu.add_command(label="Recent projects", state="disabled")
        stems = [p.stem for p in recent]
        for path in recent:
            # Two projects with one name are told apart by their folder.
            label = (f"{path.stem}  ({path.parent.name})"
                     if stems.count(path.stem) > 1 else path.stem)
            menu.add_command(label=f"   {label}",
                             command=lambda p=str(path): editor.open_project(p))
        return menu

    # ------------------------------------------------------------------
    # Settings menu (gear)
    # ------------------------------------------------------------------
    def _open_settings_menu(self):
        menu = self._settings_menu
        menu.delete(0, "end")
        menu.add_command(label="Setup and components…", command=self._open_setup_page)
        menu.add_command(label="Check for updates", command=self._check_updates_now)
        menu.add_separator()
        menu.add_cascade(label="Theme", menu=self._build_theme_menu(menu))
        menu.add_separator()
        menu.add_command(label="Keyboard shortcuts",
                         command=lambda: self._open_page(TAB_SHORTCUTS))
        menu.add_command(label="Export history", command=self._show_history)
        menu.add_command(label="Debug log", command=lambda: self.show_workspace("log"))
        btn = self.settings_btn
        try:
            menu.tk_popup(btn.winfo_rootx() - 160, btn.winfo_rooty() + btn.winfo_height())
        finally:
            menu.grab_release()

    def _show_history(self):
        self.show_workspace("export")
        self.export_workspace.show("history")

    def _check_updates_now(self):
        self.status_bar.show("Checking GitHub for a newer version…", "info")

        def said(outcome):
            if outcome == "current":
                self.status_bar.show(f"You're up to date (v{APP_VERSION})", "success")
            elif outcome in ("failed", None):
                self.status_bar.show(
                    "Couldn't reach GitHub to check for updates. Try again later.",
                    "warn")

        self._run_update_check(said)

    def _run_update_check(self, on_outcome=None):
        """Ask GitHub on a worker thread; act on the answer on this one.

        The worker only drops what it learns into ``result``. It used to
        call winfo_exists() and after() itself, which fails off the main
        thread before the main loop runs (a quick reply at startup) or as
        the window closes, and then the update offer was silently lost.
        """
        result = {}

        def on_update(tag, link):
            result["update"] = (tag, link)

        def poll(waited=0):
            if "update" in result:
                self._show_update_chip(*result.pop("update"))
            outcome = result.get("outcome")
            if outcome is None and waited < 30000:
                self.after(250, poll, waited + 250)
                return
            if on_outcome is not None:
                on_outcome(outcome)

        check_async(APP_VERSION, on_update,
                    on_done=lambda outcome: result.setdefault("outcome", outcome))
        self.after(250, poll)

    # ------------------------------------------------------------------
    # Keyboard shortcuts
    # ------------------------------------------------------------------
    def _bind_accel(self, body, handler, both_cases=True):
        """Bind one app accelerator under every platform's modifier key.

        Tk exposes Ctrl and Cmd as separate modifiers, and until 1.8.2
        only ``<Control-...>`` was bound — so on macOS every accelerator
        in the app was dead. ⌘O, ⌘S and ⌘E did nothing, on the one
        platform that ships a signed DMG, while the shortcuts overlay
        cheerfully advertised "Ctrl+O".

        Command is bound on macOS only. Tk's "Command" is the Mod1
        modifier, and Tk on Windows sets Mod1 whenever Num Lock is on, so
        binding it there turned plain typing into accelerators: with Num
        Lock on, "S" in a caption opened Save As, "s" saved, "o" opened a
        file instead of marking the out point, and "e" started an export.
        On X11 Mod1 is usually Alt. Control stays live on macOS too; it
        costs nothing and helps anyone arriving with Windows muscle memory.

        Tk also treats ``<Control-s>`` and ``<Control-S>`` as different
        events, because Shift changes the keysym — so each letter is
        bound in both cases by default. A ``Shift-`` prefix in ``body``
        is passed through untouched and only the letter is case-folded.

        ``both_cases=False`` is for the undo/redo pair. Some Tk builds
        deliver Ctrl+Shift+Z as ``<Control-Z>`` rather than
        ``<Control-Shift-Z>``, so the upper-case form has to mean redo;
        folding it in with undo would make redo undo instead.
        """
        prefix, _, key = body.rpartition("-")
        prefix = f"{prefix}-" if prefix else ""
        cases = {key.lower(), key.upper()} if both_cases else {key}
        modifiers = ("Control", "Command") if sys.platform == "darwin" else ("Control",)
        for modifier in modifiers:
            for case in cases:
                self.bind_all(f"<{modifier}-{prefix}{case}>", handler)

    def _bind_keyboard_shortcuts(self):
        # Using bind_all so entries don't swallow them; the _editing_in_entry
        # guard keeps typing in text fields from triggering scrubs.
        self.bind_all("<space>",   lambda e: self._shortcut(e, "keyboard_play_pause"))
        self.bind_all("<Key-j>",   lambda e: self._shortcut(e, "keyboard_nudge", -1.0))
        self.bind_all("<Key-J>",   lambda e: self._shortcut(e, "keyboard_nudge", -1.0))
        self.bind_all("<Key-l>",   lambda e: self._shortcut(e, "keyboard_nudge",  1.0))
        self.bind_all("<Key-L>",   lambda e: self._shortcut(e, "keyboard_nudge",  1.0))
        self.bind_all("<Key-k>",   lambda e: self._shortcut(e, "keyboard_play_pause"))
        self.bind_all("<Key-K>",   lambda e: self._shortcut(e, "keyboard_play_pause"))
        self.bind_all("<Key-i>",   lambda e: self._shortcut(e, "keyboard_mark_in"))
        self.bind_all("<Key-I>",   lambda e: self._shortcut(e, "keyboard_mark_in"))
        self.bind_all("<Key-o>",   lambda e: self._shortcut(e, "keyboard_mark_out"))
        self.bind_all("<Key-O>",   lambda e: self._shortcut(e, "keyboard_mark_out"))
        self.bind_all("<Key-q>",   lambda e: self._shortcut(e, "keyboard_save_range"))
        self.bind_all("<Key-Q>",   lambda e: self._shortcut(e, "keyboard_save_range"))
        # Frame by frame for trimming on the exact frame; Shift for a second.
        self.bind_all("<Left>",    lambda e: self._shortcut(e, "keyboard_step_frame", -1))
        self.bind_all("<Right>",   lambda e: self._shortcut(e, "keyboard_step_frame", 1))
        self.bind_all("<Shift-Left>",  lambda e: self._shortcut(e, "keyboard_nudge", -1.0))
        self.bind_all("<Shift-Right>", lambda e: self._shortcut(e, "keyboard_nudge", 1.0))
        # Remove the caption or image picked on the timeline.
        self.bind_all("<Delete>",    lambda e: self._shortcut(e, "keyboard_delete"))
        self.bind_all("<BackSpace>", lambda e: self._shortcut(e, "keyboard_delete"))
        # Ctrl+E and Ctrl+O work while typing too, as in any other app;
        # nothing types on them once _drop_tk_text_keys has run.
        self._bind_accel("e", lambda e: self._shortcut(e, "keyboard_export", typing_ok=True))
        self._bind_accel("o", lambda e: self._shortcut(e, "keyboard_open", typing_ok=True))
        self._bind_accel("s", self._save_project_shortcut)
        self._bind_accel("Shift-s", self._save_project_as_shortcut)
        self._bind_accel("Shift-o", self._open_project_shortcut)
        # Ctrl+V routes by what's on the clipboard: a web link opens the
        # downloader from any workspace; an image becomes an overlay in
        # Edit. Entries keep native paste because _editing_in_entry
        # short-circuits.
        self._bind_accel("v", self._paste_shortcut)
        # Undo / redo. `<Control-Z>` fires on Ctrl+Shift+Z; pair with
        # `<Control-y>` so users coming from any editor convention work.
        # Case matters here — see _bind_accel's both_cases note. The
        # upper-case bare form is Ctrl+Shift+Z on some Tk builds, so it
        # must map to redo, not undo.
        self._bind_accel("z", lambda e: self._shortcut(e, "keyboard_undo"),
                         both_cases=False)
        self._bind_accel("Z", lambda e: self._shortcut(e, "keyboard_redo"),
                         both_cases=False)
        self._bind_accel("Shift-z", lambda e: self._shortcut(e, "keyboard_redo"))
        self._bind_accel("y", lambda e: self._shortcut(e, "keyboard_redo"))
        # `?` shows or hides the shortcuts page. Not routed through
        # _shortcut() because the target is the app itself, not the editor.
        self.bind_all("<Key-question>", self._shortcut_shortcuts_overlay)
        # Esc leaves a text box, Setup or the shortcuts page. Added
        # alongside any other Esc binding rather than replacing it.
        self.bind_all("<Escape>", self._escape_shortcut, add="+")
        # A text box kept the keyboard until another text box was
        # clicked: after typing a caption and clicking the preview,
        # Space typed a space instead of playing, and I, O, J, K, L and Q
        # quietly went into the caption. Clicking anything that isn't a
        # text box now takes the keyboard back for the shortcuts (and
        # commits a typed time, which applies when its box loses focus).
        self.bind_all("<ButtonPress-1>", self._release_text_focus, add="+")

    def _bind_text_menu(self):
        """Right-click Cut, Copy, Paste and Select all in every text box."""
        menu = tk.Menu(
            self, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
            activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
            font=(T.FONT_FAMILY, 10), bd=1, relief="solid",
        )
        target = {}
        for label, virtual in (("Cut", "<<Cut>>"), ("Copy", "<<Copy>>"),
                               ("Paste", "<<Paste>>"), (None, None),
                               ("Select all", "<<SelectAll>>")):
            if label is None:
                menu.add_separator()
                continue
            menu.add_command(
                label=label,
                command=lambda v=virtual: target["widget"].event_generate(v))
        self._text_menu = menu

        def show(event):
            target["widget"] = event.widget
            try:
                event.widget.focus_set()
                menu.tk_popup(event.x_root, event.y_root)
            finally:
                menu.grab_release()
            return "break"

        buttons = ("<Button-2>", "<Button-3>") if sys.platform == "darwin" else ("<Button-3>",)
        for cls in ("Entry", "Text"):
            for button_seq in buttons:
                self.bind_class(cls, button_seq, show, add="+")

    def _drop_tk_text_keys(self):
        """Remove Tk's Emacs-style keys from every text box (see the list)."""
        for cls in ("Text", "Entry"):
            for sequence in _TK_TEXT_KEYS_TO_DROP:
                self.bind_class(cls, sequence, "")

    def _editing_in_entry(self, event):
        widget = event.widget
        if not widget:
            return False
        return _is_text_widget(widget)

    def _release_text_focus(self, event):
        """A click outside the text box being typed in takes the keyboard back."""
        if _is_text_widget(event.widget):
            return
        try:
            focused = self.focus_get()
        except Exception:      # focus is in a menu or another app
            return
        if focused is not None and _is_text_widget(focused):
            self.focus_set()

    def _drop_hidden_focus(self):
        """Take the keyboard back from a text box that's no longer on screen.

        Tk only moves focus when a widget is destroyed, not when it is
        hidden. After a download handed the clip to Edit, Space and J/K/L
        typed into the hidden Import link box instead of playing.
        """
        try:
            focused = self.focus_get()
            if focused is not None and not focused.winfo_viewable():
                self.focus_set()
        except Exception:
            pass

    def _modal_open(self):
        """True while a dialog holds the input grab (the export window,
        say). Its grab blocks clicks but not ``bind_all`` shortcuts, so
        Ctrl+O could open another video under a running export."""
        try:
            grab = self.grab_current()
        except Exception:
            return False
        return grab is not None and grab.winfo_toplevel() is not self

    def _shortcut(self, event, method, *args, typing_ok=False):
        if (self._editing_in_entry(event) and not typing_ok) or self._modal_open():
            return None
        editor = getattr(self, "trim_tab", None)
        if editor is None:
            return None
        if method in _EDIT_ONLY and self.workspaces.get() != "edit":
            return None
        fn = getattr(editor, method, None)
        if callable(fn):
            fn(*args)
            # Space would otherwise also "click" whatever button has focus.
            return "break"
        return None

    def _paste_shortcut(self, event):
        """Ctrl+V, clipboard-aware: a pasted link kidnaps from anywhere.

        A single http(s)/www link opens Import with the URL filled in,
        regardless of the current workspace. Everything else (images,
        plain text) defers to the editor's own paste handler.
        """
        if self._editing_in_entry(event) or self._modal_open():
            return
        try:
            data = self.clipboard_get()
        except Exception:
            data = ""
        if looks_like_media_url(data or ""):
            self.trim_tab.receive_url(data.strip())
            return
        self._shortcut(event, "keyboard_paste_url")

    def _shortcut_shortcuts_overlay(self, event):
        # `?` inside a text entry should still type a literal `?`.
        if self._editing_in_entry(event):
            return None
        # One handler, one toggle per key press. The old shortcuts window
        # closed itself on `?` and then this binding opened it again.
        self._toggle_shortcuts_page()
        return "break"

    def _escape_shortcut(self, event):
        if self._editing_in_entry(event):
            self.focus_set()
            return "break"
        if self.workspaces.get() in PAGES:
            self._close_page()
            return "break"
        return None

    def _save_project_shortcut(self, _event):
        if not self._modal_open():
            self.trim_tab.save_project()
        return "break"

    def _save_project_as_shortcut(self, _event):
        if not self._modal_open():
            self.trim_tab.save_project(save_as=True)
        return "break"

    def _open_project_shortcut(self, _event):
        if not self._modal_open():
            self.trim_tab.choose_and_open_project()
        return "break"

    # ------------------------------------------------------------------
    # Closing and restarting
    # ------------------------------------------------------------------
    def _request_close(self):
        """The window's close button."""
        self.close_then(self.destroy)

    def close_then(self, callback, verb="close", on_cancel=None):
        """Make it safe to end the app, then call ``callback``.

        The one way out for everything that ends the app: the window's
        close button, the theme's "Restart now", Setup's relaunch and the
        updater. ``callback`` does the ending: ``self.destroy``, a
        relaunch, starting an installer. The restarts used to skip these
        checks, so they dropped unsaved work and left ffmpeg running.

        It never blocks. With no export running and nothing unsaved,
        ``callback`` runs straight away. Otherwise the banner asks (stop
        the export? save the project?) and this returns at once;
        ``callback`` runs after the last answer, and only if the user let
        the close go ahead. Saying no anywhere, or a save that fails,
        leaves everything as it was and calls ``on_cancel`` if given.

        A running export is stopped only once the user has agreed and
        answered the save question, so backing out of either leaves it
        running. ``verb`` words the questions: "close", "restart" or
        "update" ("Stop and update", "Save your project before updating?").

        The updater, for example, installs only once the app may end::

            app.close_then(start_installer, verb="update",
                           on_cancel=lambda: say("Update when you're ready"))
        """
        def settle(agreed):
            editor = getattr(self, "trim_tab", None)
            if editor is None:
                finish(agreed)
            else:
                editor.request_close(lambda: finish(agreed), cancel=on_cancel, verb=verb)

        def finish(agreed):
            running = self._running_exports()
            unasked = [tab for tab in running if tab not in agreed]
            if unasked:
                # Nothing is modal any more: an export started while the
                # save question was up, and nobody agreed to stop that one.
                self._ask_to_stop_exports(
                    verb, lambda: finish(list(agreed) + unasked), on_cancel)
                return
            for tab in running:
                tab.stop_export()
            callback()

        running = self._running_exports()
        if running:
            self._ask_to_stop_exports(verb, lambda: settle(running), on_cancel)
        else:
            settle([])

    def _ask_to_stop_exports(self, verb, go_on, on_cancel):
        """Ask whether to stop the running export; ``go_on`` if yes."""
        def keep_running():
            if on_cancel is not None:
                on_cancel()

        # Keyed "close" like the save question: a second close request
        # replaces the first one's prompt instead of stacking another.
        self.banner.ask(
            f"An export is still running. Stop it and {verb} VideoKidnapper?",
            buttons=[(f"Stop and {verb}", "primary", go_on),
                     ("Keep exporting", "secondary", keep_running)],
            dismiss=keep_running, tone="warn", key="close", urgent=True,
        )

    def _running_exports(self):
        """The pages with an export in progress."""
        # Either page may not exist yet: the setup landing has neither.
        tabs = (getattr(self, "trim_tab", None),
                getattr(self, "_built_tabs", {}).get(TAB_BATCH))
        return [
            tab for tab in tabs
            if tab is not None and getattr(tab, "export_in_progress", lambda: False)()
        ]

    # ------------------------------------------------------------------
    # Update check
    # ------------------------------------------------------------------
    def _maybe_check_for_update(self):
        if not settings.get("auto_update_check", True):
            return

        self._run_update_check()

    def _note_version_change(self):
        """First start after an update: say so, and tidy up after it."""
        last = settings.get("last_run_version", "")
        if last == APP_VERSION:
            return
        settings.set("last_run_version", APP_VERSION)
        if last and is_newer(APP_VERSION, last) and self.status_bar:
            self.status_bar.show(f"Updated to v{APP_VERSION}.", "success")
        from videokidnapper.utils import self_update
        # The portable build's *.old file and the downloaded installer.
        threading.Thread(target=self_update.cleanup_after_update, daemon=True).start()

    def _note_previous_crash(self):
        """The last run ended unexpectedly: say so, and keep what it logged.

        Its log goes into the Debug log so it can be read or copied from
        there; the unsaved work itself is offered by the recovery banner.
        """
        previous = crash_log.previous_crash()
        if not previous:
            return
        self.debug_tab.add_log(
            f"The last session closed unexpectedly. Its log "
            f"({crash_log.LOG_PATH}):\n{previous.strip()}", "WARN")
        if self.status_bar:
            self.status_bar.show(
                "VideoKidnapper closed unexpectedly last time. "
                "What it logged is in Settings › Debug log.", "warn")

    def install_downloaded_update(self, path, channel, on_cancel=None, on_error=None):
        """Close the app safely, then install a verified download.

        Called by the update prompt. Never blocks: it goes through
        :meth:`close_then`, so a running export and unsaved work are asked
        about in the banner first. If the user keeps the app open,
        ``on_cancel`` runs; if the installer can't start, ``on_error(message)``
        runs and the app stays open. On success the app exits and the
        installer (Setup / winget) or the new portable build takes over
        and reopens it.
        """
        from videokidnapper.utils import self_update
        from videokidnapper.utils.github_update import installer_scope

        def install():
            editor = getattr(self, "trim_tab", None)
            options = getattr(editor, "options", None)
            if options is not None:
                try:
                    options.save()  # flush the debounced settings write
                except Exception:
                    pass
            try:
                if channel == "portable":
                    self_update.swap_portable(path, sys.executable)
                    self_update.start_portable(sys.executable)
                else:
                    self_update.start_setup_install(path, installer_scope())
            except (self_update.UpdateError, OSError) as exc:
                message = (str(exc) if isinstance(exc, self_update.UpdateError)
                           else f"Couldn't start the update: {exc}")
                if on_error is not None:
                    on_error(message)
                return
            self.destroy()
            crash_log.finish()
            # Exit now, not when stray worker threads finish: the installer
            # replaces this executable and waits for it to close.
            os._exit(0)

        self.close_then(install, verb="update", on_cancel=on_cancel)

    def _show_update_chip(self, tag, link):
        self._update_tag = tag
        self._update_link = link
        self.update_chip.configure(text=f"  Update to {tag}  ")
        self.update_chip.pack(side="right", padx=(0, 10), before=self.project_btn)
        if self.status_bar:
            self.status_bar.show(f"Update available: {tag}", "success")
        # Offer it once, in the banner, the way other apps ask "Restart to
        # update?"; Later leaves the chip for whenever the user is ready.
        if not getattr(self, "_update_offered", False):
            self._update_offered = True
            self._open_update_link()

    def _open_update_link(self):
        """Offer the update in the banner (the header's update chip)."""
        link = getattr(self, "_update_link", None)
        if not link:
            return
        from videokidnapper.ui.update_prompt import UpdatePrompt

        tag = getattr(self, "_update_tag", "new")
        prompt = getattr(self, "_update_prompt", None)
        # The same release keeps its prompt, so a finished download is
        # not fetched again after "Later".
        if prompt is None or prompt.tag != tag:
            prompt = self._update_prompt = UpdatePrompt(self, APP_VERSION, tag, link)
        prompt.show()

    # ------------------------------------------------------------------
    # Plugin API
    # ------------------------------------------------------------------
    def register_tab(self, display_name, factory, glyph="◆"):
        """Add a workspace contributed by a plugin.

        Parameters
        ----------
        display_name : str
            Shown on the header's workspace switcher after Import, Edit
            and Export. Keep it short so the header doesn't crowd.
        factory : callable
            ``factory(parent_frame) -> widget``. The widget is packed
            fill="both", expand=True inside the tab's frame.
        glyph : str
            Single-character icon prefix. Defaults to a diamond so
            plugin tabs are visually distinct from built-in tabs.

        Returns the widget produced by ``factory``, or ``None`` if the
        factory raised (the failure is logged to the Debug tab).
        """
        key = f"plugin:{display_name}"
        try:
            parent = self.workspaces.add(key)
            self.switcher.add_item(key, f"{glyph}  {display_name}")
            widget = factory(parent)
            if widget is not None:
                widget.pack(fill="both", expand=True)
            return widget
        except Exception as exc:
            if hasattr(self, "debug_tab"):
                try:
                    self.debug_tab.add_log(
                        f"Failed to register plugin tab {display_name!r}: {exc}",
                        "ERROR",
                    )
                except Exception:
                    pass
            return None

    def _load_plugins(self):
        """Discover entry-point plugins and fire their ``on_app_ready`` hook.

        Runs after ``_build_ui`` + exception handler install so a
        misbehaving plugin hits the global handler instead of the bare
        Tk loop. Each plugin is called in its own try/except so one
        bad actor doesn't prevent the rest from loading.
        """
        from videokidnapper.plugins import discover_plugins

        try:
            discovered = discover_plugins(app_version=APP_VERSION)
        except Exception as exc:
            # Plugins are optional; a broken entry-point table is not a
            # reason to stop the app from starting.
            discovered = []
            if hasattr(self, "debug_tab"):
                try:
                    self.debug_tab.add_log(f"Plugin discovery failed: {exc}", "ERROR")
                except Exception:
                    pass
        self.plugins = discovered

        loaded = 0
        for entry in discovered:
            if entry.error or entry.plugin is None:
                if hasattr(self, "debug_tab"):
                    try:
                        self.debug_tab.add_log(
                            f"Skipped plugin {entry.name!r}: {entry.error}",
                            "WARN",
                        )
                    except Exception:
                        pass
                continue
            try:
                entry.plugin.on_app_ready(self)
                loaded += 1
                if hasattr(self, "debug_tab"):
                    try:
                        self.debug_tab.add_log(
                            f"Loaded plugin {entry.name!r} "
                            f"({entry.plugin.name} v{entry.plugin.version})",
                            "INFO",
                        )
                    except Exception:
                        pass
            except KeyboardInterrupt:
                raise
            except BaseException as exc:
                # BaseException: a plugin calling sys.exit() must not
                # close the app.
                if hasattr(self, "debug_tab"):
                    try:
                        self.debug_tab.add_log(
                            f"Plugin {entry.name!r} on_app_ready failed: {exc}",
                            "ERROR",
                        )
                    except Exception:
                        pass
        if loaded and self.status_bar:
            self.status_bar.show(
                f"Loaded {loaded} plugin{'s' if loaded != 1 else ''}",
                "success",
            )

    # ------------------------------------------------------------------
    # Pages shown in place of the workspaces
    # ------------------------------------------------------------------
    def _open_page(self, key):
        """Show one of the PAGES in place of the workspace.

        Remembers where the user was, so Back returns there rather than
        to a fixed place. Going from one page to another keeps the
        original place, so pages never send Back to each other.
        """
        current = self.workspaces.get()
        if current not in PAGES:
            self._page_return = current
        fresh = key not in self._built_tabs
        self.show_workspace(key)
        page = self._tab_if_built(key)
        if page is None:
            return
        page.set_back_label(self._workspace_title(self._return_target()))
        if not fresh and hasattr(page, "refresh"):
            page.refresh()  # Setup looks again at what is installed

    def _close_page(self):
        self.show_workspace(self._return_target())

    def _return_target(self):
        target = getattr(self, "_page_return", None)
        return target if target in self.workspaces.keys() else "edit"

    @staticmethod
    def _workspace_title(key):
        """The name Back shows: "Import", or a plugin workspace's own name."""
        if key.startswith("plugin:"):
            return key.split(":", 1)[1]
        if key == TAB_DEBUG:
            return "Debug log"
        return dict(WORKSPACES).get(key, key).split()[-1]

    def _open_setup_page(self):
        # The first-run landing has no workspaces yet, so there Setup
        # takes the landing's place instead.
        if getattr(self, "workspaces", None) is None:
            self._show_setup_over_landing()
        else:
            self._open_page(TAB_SETUP)

    def _toggle_shortcuts_page(self):
        if self.workspaces.get() == TAB_SHORTCUTS:
            self._close_page()
        else:
            self._open_page(TAB_SHORTCUTS)

    # Older names, kept for anything still calling them.
    _open_setup_dialog = _open_setup_page
    _open_shortcuts_dialog = _toggle_shortcuts_page

    # ------------------------------------------------------------------
    # Theme picker
    # ------------------------------------------------------------------
    #
    # A live theme swap would need us to walk every widget in the app
    # and .configure() its colors — CustomTkinter bakes color tokens at
    # widget-construction time. Hundreds of widgets, brittle, and the
    # status-bar "restart to apply" toast was easy to miss and made the
    # button feel broken (issue from user feedback: "This button does
    # nothing"). Trade: offer the restart in the banner, which makes the
    # click visibly do *something* every time.
    def _build_theme_menu(self, parent):
        """Submenu of every theme, the current one checked."""
        if getattr(self, "_theme_menu", None) is None:
            self._theme_menu = tk.Menu(
                parent, tearoff=0, bg=T.BG_SURFACE, fg=T.TEXT,
                activebackground=T.ACCENT_SOFT, activeforeground=T.TEXT,
                selectcolor=T.ACCENT, font=(T.FONT_FAMILY, 10),
            )
            # Kept on self: a StringVar that gets collected while the menu
            # is open loses the check mark on the current entry.
            self._theme_menu_var = tk.StringVar(master=self)
            for key, label in T.THEME_LABELS.items():
                self._theme_menu.add_radiobutton(
                    label=label, value=key, variable=self._theme_menu_var,
                    command=lambda k=key: self._pick_theme(k),
                )
        self._theme_menu_var.set(T.current_theme())
        return self._theme_menu

    def _pick_theme(self, key):
        if key == T.current_theme():
            return
        T.set_theme(key)
        label = T.THEME_LABELS.get(key, key)

        def later():
            if self.status_bar:
                self.status_bar.show(
                    f"Theme set to {label}. Restart VideoKidnapper to apply.",
                    "info",
                )

        # Keyed, so picking another theme rewords this prompt rather
        # than queueing a second one behind it.
        self.banner.ask(
            f"Theme set to {label}. Restart to apply it.",
            buttons=[("Restart now", "primary", self._restart_app),
                     ("Later", "ghost", later)],
            dismiss=later, key="theme",
        )

    def _restart_app(self):
        """Relaunch the app, once a running export and unsaved work are dealt with.

        Goes through close_then, so it asks exactly what closing asks.
        Returns at once; the relaunch happens when the user lets it.
        """
        self.close_then(self._relaunch, verb="restart")

    def _relaunch(self):
        """Start a fresh copy of this process and close this one.

        Works for three launch shapes: ``python main.py`` (dev),
        ``python -m videokidnapper`` (module), and the PyInstaller
        one-file ``.exe`` (frozen). The frozen case needs sys.argv[1:]
        instead of sys.argv because argv[0] is the exe path itself and
        prepending sys.executable would pass it twice.
        """
        import subprocess
        if getattr(sys, "frozen", False):
            args = [sys.executable, *sys.argv[1:]]
        else:
            args = [sys.executable, *sys.argv]
        # close_fds keeps the spawned process clean of our Tk handles.
        subprocess.Popen(args, close_fds=True)
        # destroy() ends the Tk mainloop; any pending after() callbacks
        # get dropped, which is what we want — we're replacing the
        # process with a fresh one anyway.
        self.destroy()

    # ------------------------------------------------------------------
    # Uncaught-exception routing — keep the app alive and surface errors.
    # ------------------------------------------------------------------
    def _install_exception_handler(self):
        def report(exc_type, exc_value, tb):
            text = "".join(traceback.format_exception(exc_type, exc_value, tb))
            crash_log.write(f"Uncaught exception:\n{text}")
            try:
                self.debug_tab.add_log(f"Uncaught exception:\n{text}", "ERROR")
            except Exception:
                pass
            if self.status_bar:
                self.status_bar.show(
                    f"Error: {exc_type.__name__}: {exc_value} (details: Settings › Debug log)",
                    "error",
                )

        def tk_report(exc_type, exc_value, tb):
            report(exc_type, exc_value, tb)

        # `report_callback_exception` catches errors raised from Tk callbacks
        # (button clicks, after() handlers, etc.) without killing the event loop.
        self.report_callback_exception = tk_report  # type: ignore[assignment]

        _previous_hook = sys.excepthook

        def excepthook(exc_type, exc_value, tb):
            report(exc_type, exc_value, tb)
            _previous_hook(exc_type, exc_value, tb)

        sys.excepthook = excepthook

    # ------------------------------------------------------------------
    def _show_setup_landing(self):
        """Explain missing prerequisites and wait for install consent."""
        from videokidnapper.utils import prereq_check
        self._setup_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._setup_frame.place(relx=0.5, rely=0.5, anchor="center")

        self._setup_icon = ctk.CTkLabel(
            self._setup_frame, text="⚙",
            font=T.font(48, "bold"), text_color=T.ACCENT,
        )
        self._setup_icon.pack(pady=(0, 8))

        self._setup_title = ctk.CTkLabel(
            self._setup_frame, text="Setting up VideoKidnapper",
            font=T.font(T.SIZE_HERO, "bold"), text_color=T.TEXT,
        )
        self._setup_title.pack(pady=(0, 6))

        missing = prereq_check.missing_required()
        plan = prereq_check.describe_install_plan(missing)
        self._setup_msg = ctk.CTkLabel(
            self._setup_frame,
            text=f"Needed to continue: {plan}" if plan
                 else "Checking prerequisites…",
            font=T.font(T.SIZE_MD), text_color=T.TEXT_MUTED,
            justify="center", wraplength=460,
        )
        self._setup_msg.pack(pady=(0, 14))

        self._setup_progress = ctk.CTkProgressBar(
            self._setup_frame, width=380, height=8,
            progress_color=T.ACCENT, fg_color=T.BG_RAISED, corner_radius=4,
        )
        self._setup_progress.set(0)
        self._setup_progress.pack(pady=(0, 16))

        self._setup_btnrow = ctk.CTkFrame(self._setup_frame, fg_color="transparent")
        self._setup_btnrow.pack()

        # Offer the automatic install only where it can actually work.
        # It used to be offered on every platform and then fail on macOS
        # and Linux with the reason hidden behind "Open Setup".
        needs_manual_ffmpeg = (
            "ffmpeg" in missing and not prereq_check.can_auto_install_ffmpeg()
        )
        if needs_manual_ffmpeg:
            command = prereq_check.build_install_commands(
                missing_ffmpeg=True, missing_pip=[])[0]
            detail = (
                "Automatic FFmpeg install is not available on this system. "
                f"Install it with:\n{command}\nthen check again."
            )
        elif "ffmpeg" in missing:
            detail = (
                "Nothing downloads until you approve. FFmpeg comes from "
                f"{prereq_check.ffmpeg_download_source()}, is checked "
                "against its SHA-256 digest, and installs without admin access."
            )
        else:
            detail = (
                "Nothing installs until you approve. Python packages use this "
                "Python installation and do not require admin access."
            )
        self._setup_detail = ctk.CTkLabel(
            self._setup_frame, text=detail,
            font=T.font(T.SIZE_SM), text_color=T.TEXT_DIM,
            justify="center", wraplength=520,
        )
        self._setup_detail.pack(pady=(10, 0), before=self._setup_btnrow)

        from videokidnapper.ui.theme import button
        if needs_manual_ffmpeg:
            button(
                self._setup_btnrow, "Check again", variant="primary",
                width=150, command=self._recheck_setup,
            ).pack(side="left", padx=4)
        else:
            button(
                self._setup_btnrow, "Install and continue", variant="primary",
                width=180, command=lambda: self._confirm_setup_install(missing),
            ).pack(side="left", padx=4)
        button(
            self._setup_btnrow, "Review details", variant="secondary",
            width=140, command=self._open_setup_page,
        ).pack(side="left", padx=4)
        button(
            self._setup_btnrow, "Exit", variant="ghost",
            width=80, command=self.destroy,
        ).pack(side="left", padx=4)

    def _recheck_setup(self):
        """The user installed something by hand: look again."""
        from videokidnapper.utils import prereq_check
        if not prereq_check.missing_required():
            self._finish_setup_and_launch()
            return
        self._setup_frame.destroy()
        self._setup_frame = None
        self._show_setup_landing()

    def _show_setup_over_landing(self):
        """The landing's "Review details": the Setup page, in its place."""
        from videokidnapper.ui.setup_page import SetupPage
        if getattr(self, "_landing_setup_page", None) is not None:
            return
        self._setup_frame.place_forget()
        page = SetupPage(self, on_back=self._close_setup_over_landing,
                         on_relaunch=self._restart_app)
        page.pack(fill="both", expand=True)
        self._landing_setup_page = page

    def _close_setup_over_landing(self):
        page = self._landing_setup_page
        if page.installing:
            # The landing is rebuilt from what is installed, so it has to
            # wait for the answer.
            page.set_status("Still installing. Back works once it finishes.", T.WARN)
            return
        page.destroy()
        self._landing_setup_page = None
        # Something may have been installed on the page: look again
        # rather than asking for it a second time.
        self._recheck_setup()

    def _confirm_setup_install(self, missing):
        for widget in self._setup_btnrow.winfo_children():
            widget.destroy()
        self._setup_detail.configure(
            text="Downloading and verifying. You can close the app to cancel.",
        )
        self._auto_install_prereqs(missing)

    def _auto_install_prereqs(self, missing):
        from videokidnapper.ui.setup_page import install_in_background
        if not missing:
            # Nothing actually missing (e.g. a probe false-negative that
            # the detection fix already resolved) — just go.
            self._finish_setup_and_launch()
            return

        def progress(frac, note):
            self._setup_progress.set(max(0.0, min(1.0, frac)))
            if note:
                self._setup_msg.configure(text=note)

        # The same runner as the Setup page: the worker never touches Tk,
        # and progress and the result arrive here on the main thread.
        install_in_background(self, missing, on_progress=progress,
                              on_done=self._on_auto_install_done, poll_ms=120)

    def _on_auto_install_done(self, installed, failures):
        from videokidnapper.utils import prereq_check
        if failures:
            self._setup_install_failed(failures)
            return
        # Re-detect FFmpeg for the encode path, then either restart (source
        # build that installed pip packages) or continue in-process.
        self.ffmpeg_path, self.ffprobe_path = check_ffmpeg()
        if prereq_check.install_needs_restart(installed):
            self._setup_msg.configure(text="Installed. Restarting…")
            self.after(600, self._restart_app)
        else:
            self._finish_setup_and_launch()

    def _finish_setup_and_launch(self):
        """Tear down the landing and build the real UI in the same process."""
        if getattr(self, "_setup_frame", None) is not None:
            self._setup_frame.destroy()
            self._setup_frame = None
        if not self.ffmpeg_path:
            self.ffmpeg_path, self.ffprobe_path = check_ffmpeg()
        self._start_main_ui()

    def _retry_setup(self):
        from videokidnapper.utils import prereq_check
        self._setup_icon.configure(text="⚙", text_color=T.ACCENT)
        self._setup_title.configure(text="Setting up VideoKidnapper")
        for w in self._setup_btnrow.winfo_children():
            w.destroy()
        missing = prereq_check.missing_required()
        self._setup_msg.configure(
            text=f"Needed to continue: {prereq_check.describe_install_plan(missing)}",
            text_color=T.TEXT_MUTED,
        )
        self._setup_detail.configure(
            text="Ready to retry. Nothing downloads until you approve.",
        )
        from videokidnapper.ui.theme import button
        button(
            self._setup_btnrow, "Retry install", variant="primary",
            width=150, command=lambda: self._confirm_setup_install(missing),
        ).pack(side="left", padx=4)
        button(
            self._setup_btnrow, "Exit", variant="ghost",
            width=80, command=self.destroy,
        ).pack(side="left", padx=4)

    def _setup_install_failed(self, failures):
        from videokidnapper.ui.theme import button
        names = ", ".join(k for k, _ in failures)
        # Say why. The reason used to be visible only inside the Setup
        # dialog's console, which most people never opened.
        reason = str(failures[0][1] or "").strip()
        if len(reason) > 220:
            reason = reason[:217] + "..."
        self._setup_icon.configure(text="⚠", text_color=T.WARN)
        self._setup_title.configure(text="Couldn't finish setup")
        self._setup_msg.configure(
            text=f"Automatic install failed for: {names}.\n"
                 + (f"{reason}\n" if reason else "")
                 + "Open Setup for the full log and other options, or retry.",
            text_color=T.TEXT_MUTED,
        )
        for w in self._setup_btnrow.winfo_children():
            w.destroy()
        button(
            self._setup_btnrow, "  Open Setup", variant="primary",
            width=150, command=self._open_setup_page,
        ).pack(side="left", padx=4)
        button(
            self._setup_btnrow, "Retry", variant="secondary",
            width=90, command=self._retry_setup,
        ).pack(side="left", padx=4)
        button(
            self._setup_btnrow, "Exit", variant="ghost",
            width=90, command=self.destroy,
        ).pack(side="left", padx=4)
