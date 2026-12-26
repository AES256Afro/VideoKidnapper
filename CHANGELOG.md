# Changelog

All notable changes to this project are documented here. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.10.1] - 2026-12-26

> A fix for Windows: after an update installs, the app opens again instead of showing "Failed to load Python DLL".

### Fixed
- **The Windows app opens again after an update.** "Restart to update" installed the new version, then showed "Failed to load Python DLL" instead of reopening. Updating from any version since 1.9.2 with the Setup or winget version is covered by the new installer. The portable .exe carries the fix from this version on, so its update to this version can still open badly once: close it and open it again.
- **"Restart now" after a theme change starts a complete copy.** The one-file Windows build reopened on the old copy's temporary files, which were deleted while it ran.

## [1.10.0] - 2026-12-21

> An export that fits where it is going: pick "at most 10 MB" and the app works out the rest, and the frame rate, compression and resolution can each be set on their own.

### Added
- **Fit to a size.** The last Quality choice on the Export page is "Fit to a size": pick 8, 10, 25 or 50 MB, or type a number, and each exported file comes out at or under it. The app chooses the frame size, frame rate and bitrate that fit; a Resolution or Frame rate you set by hand is kept and the rest gives way. The file is checked after encoding and encoded again smaller if it is over, which is what makes a GIF hold the limit. A joined export shares one limit. On the command line: `--max-mb`. Fitted exports use the software encoder.
- **Resolution on its own.** A Resolution menu (240p to 2160p) beside Frame rate and Compression replaces the Quality preset's frame size and nothing else. It never scales up. On the command line: `--height`.
- **Your own presets.** "Save as a preset" in the Made for grid keeps the page as it stands under a name: format, quality or size limit, frame shape, resolution, frame rate, compression and GIF colors. Up to 8, named in place, removed with one click.
- **The finished export says what it made.** Real file sizes read back from the files, whether each one is inside the size limit, and Copy file, which puts the file itself on the clipboard to paste into Discord or Slack (macOS copies the file now too, not its path).
- **Homebrew cask.** `brew tap aes256afro/tap`, `brew trust --cask aes256afro/tap/videokidnapper`, `brew install --cask videokidnapper` installs the notarized DMG for your Mac. The cask follows new releases on its own.
- **Frame rate and compression apart from Quality.** The Export page has a Frame rate menu (5 to 60 fps) and a Compression menu (CRF 15 to 34) under Quality, and GIF colors under More options. Each one replaces that number of the Quality preset and leaves the rest, so a clip can drop to 10 fps without the picture being compressed harder. The size estimate, project files and Batch files follow them; picking a platform preset resets them. On the command line: `--fps` and `--crf`.

### Changed

- **The privacy policy lists every connection the app makes.** It left out the FFmpeg download, the yt-dlp check and update, and the Windows in-app update download. The app's behavior has not changed; the policy now describes it fully (`docs/PRIVACY.md`, and the website's privacy page).
- **README, website and Store screenshots redone** on version 1.9.3 with real footage (Big Buck Bunny, CC BY 3.0) instead of a generated test pattern. The motion-tracking image is now frames from a real export, made by `scripts/motion_track_demo.py`.

### Fixed
- The macOS app reports its real version in Finder's Get Info; it said 0.0.0.

### Changed
- **Discord presets follow Discord's current limits.** "Discord (8 MB)" and "Discord (25 MB)" are now "Discord (10 MB)" and "Discord Nitro (50 MB)", and they fit the export to the limit; before, they only picked a quality, so a long clip still came out too big to upload. Saved settings, projects and batch rows with the old names open as the 10 MB preset. A Batch row's platform sets its size limit too.
- The override menus say "Auto" where they said "From quality", since with a size limit Auto means "what fits".
- The Export page lays the platform presets four across and spaces its sections closer, so it still fits the default window without scrolling now that it has two more menus.
- Messages and labels use US spelling ("canceled", "Unrecognized") and no em or en dashes. Saved batch and export states keep the value `cancelled`.

### Security
- Pillow 13.0.0 or later is required, which fixes 25 advisories (2 critical: CVE-2026-112393, CVE-2026-112900). Pillow 13 needs Python 3.11, so VideoKidnapper now needs Python 3.11 or later; 3.9 and 3.10 are no longer supported.

### Removed
- The unused Homebrew formula in `packaging/homebrew/`, replaced by the cask.

## [1.9.3] - 2026-12-03

> **Exports now match the preview.** Quality means the frame's short side (720p, 1080p), MP4s keep the source frame rate, and the size shown before you export is measured from a sample of your clip. Plus about 85 fixes from a full audit of the app.

### Fixed

- **Exports come out the size and smoothness of the preview.** The Quality setting capped the frame's width, so a 1080p clip exported at Medium (the default) came out 720x406, and High (and the YouTube 1080p preset) 1080x608: a shrunken, softer copy of what the preview showed. The number is now the frame's short side, as in "720p": Low 480p, Medium 720p (1280x720), High 1080p (1920x1080), Ultra the source size. Nothing is ever scaled up, and portrait video gets the same treatment (720x1280 at Medium). The Quality hint says so, and the size estimate next to Export uses the same sizes.
- **MP4s keep the source frame rate.** They were written at the GIF frame rate, so a 30 fps clip became 15 fps at Medium and looked choppy. An MP4 now keeps its source's rate up to 24 fps at Low, 30 at Medium and 60 at High and Ultra. GIF frame rates are unchanged.
- **GIFs from untagged HD video no longer come out lighter** when no downscale runs (Ultra, or a source already at the preset size).
- **Saving a range with Q, then exporting, no longer exports that range twice.** A selection that matches a saved range counts once.
- **Batch export no longer crops every file with the Edit video's hand crop.** The batch summary also says when sound is muted.
- **Captions start at a size that suits the video.** Style sizes were pixels, so 24 was tiny on 1080p and 4K. New, imported (SRT) and speech captions now scale with the frame's short side.
- **The play, timecode and Start here / End here row stays visible** on shorter windows.
- **← and → step exactly one frame** at 29.97 and 23.976 fps; they skipped and repeated frames before.
- **A joined export gets the plain name** ("Title.mp4", not "Title_3.mp4"), and its parts are no longer left beside it. If the join fails, the parts are kept in the export folder.
- **Joins with a transition keep the sound in step** with the picture, and use the chosen quality and hardware encoder.
- **Slow-motion GIFs keep all their motion.**
- **Stickers:** a still (single-frame) GIF no longer fails the export, and an unreadable image stops the export with a message instead of running forever.
- **Screen recordings play at the right speed** on machines that capture fewer frames than asked.
- **Playback stops when you leave Edit.**
- **Open and Show in folder work on macOS** in History, Batch and Export; on macOS, Show in folder selects the file.
- **GIF loop labels match what plays:** "3×" plays three times.
- **Projects remember the video's title and link**, so export names stay the same after reopening. Loading a project no longer changes your export folder, and projects no longer store it.
- **The cookie list offers every browser yt-dlp supports here**, including Safari on macOS, Chromium and Vivaldi.
- **Easier to read:** the selected option in segmented controls is filled with the accent colour, disabled buttons look disabled, and the Cream, Graphite and Fallout themes meet 4.5:1 text contrast. Graphite's buttons are a lighter blue with dark text.
- **Smaller fixes:** the timeline ruler reads 1:00 instead of 0:60; time boxes keep milliseconds; the waveform lines up when the audio is shorter than the video; the preview shows the last frame at the very end; a caption font whose path has an apostrophe is the font the export uses; settings are not wiped when the settings file cannot be read.
- **CLI:** a range outside the video exits with an error instead of writing an empty file, a failed export exits 1, exports are named after the input, and opening a file with the app opens it in the window.
- **A pip install plays the preview with sound** at full speed: the playback dependencies are now installed with it.
- **The Export page counts what will be exported**, and the Selection row says when the selection is already saved below.
- **Caption outlines, boxes and shadows scale with the frame**, so they no longer look thin on 1080p and 4K.
- **Batch: Run queue and Stop stay visible** on short windows.
- **A range saved twice on purpose (A, B, A) is exported twice** in a join.
- **← and → step one frame at 120 fps and above**; the preview no longer shows the wrong frame there.
- **Screen recordings with an odd width or height export** instead of failing at the scale step.
- **Typing in a time box and leaving it unchanged no longer seeks.**
- **Parts left by a join that was interrupted are moved into the export folder** the next time you join, instead of staying in a hidden folder.
- **The size shown next to Export is measured, not guessed.** Three 2-second samples spread over the selection are encoded in the background with the export's own settings, encoder, captions and stickers, and scaled to the full length: within 5% for MP4s on real footage and usually for GIFs too (16% high on one clip), where the old figure was often 2 to 8 times too high and set off the Discord warning for files well under the limit. The rough figure is also about three times closer than before. It shows until the measurement lands; audio-only exports keep the MP3 figure.
- **An export is kept when ffprobe cannot be run to check it**; only an export that is checked and found empty is removed.
- **Installing a missing package from inside a virtual environment works** (no `--user`).
- **A settings file that cannot be saved is reported once** in the log instead of failing silently.
- Hardened several file and network paths, and raised the minimum yt-dlp version. Pillow 13 is now required on Python 3.11 and newer (all the built apps), which picks up its security fixes.
- The built apps no longer include imageio-ffmpeg's own copy of FFmpeg (50 to 70 MB), which the app never used: the player runs the same FFmpeg as the export.

## [1.9.2] — 2026-10-26

> **Everything in one window, easier trimming, and a steadier player.** Typing in a caption no longer fires shortcuts, Play no longer opens a console window or crashes, the preview keeps up with 4K, and on Windows updates now install themselves.

### Added

- **Updates install themselves on Windows.** When a new version is out, the bar at the top of the window asks whether to **Restart to update** (Setup, winget and portable installs). The new version downloads from the GitHub release with a progress bar in that same bar, is checked against the SHA-256 checksum GitHub publishes, and after you're asked to save your project the app closes, installs it and opens again. Setup and winget installs upgrade silently in the same per-user or all-users scope they were installed with (an all-users install still shows the Windows admin prompt); the portable build swaps its own .exe. You can cancel the download at any time, and the first start after an update says which version you're on. This works from 1.9.2 onward: updating to 1.9.2 itself still goes through the release page once.
- **Trimming is easier to see and to do.**
  - The two trim handles are now solid blue tabs on the video and audio lanes. They sit just inside the part being kept, so you can grab them even at the very start and end of the clip, and they light up under the mouse. The video and audio that will be cut are washed out.
  - While you drag a handle, the ruler shows exactly where it is and how long the part is.
  - Drag across the empty **Ranges** lane, or Shift-drag anywhere on the timeline, to draw the part to keep in one go.
  - The timeline bar says what will be exported, for example "Keeping 1:55.0 – 2:07.2 · 12.2 s", and **Whole video** puts the full clip back.
  - Under the preview, **Mark in** and **Mark out** are now **Start here** and **End here**, in the trim colour.
  - **←** and **→** step one frame for a cut on the exact frame; **Shift+←/→** move a second.
- **Delete** (or Backspace) removes the caption or image picked on the timeline, and Ctrl+Z brings it back.
- **Icon buttons say what they do.** Hover over any icon (undo, crop, previous and next caption, the arrows under the preview…) and the status bar says what it does and its key. The caption's delete button now sits a little apart from the others.
- **Discord presets warn about size.** With Discord (8 MB) or Discord (25 MB) picked, "You'll get" turns orange when the export will probably be too big to upload, instead of the upload failing afterwards.
- **Right-click a text box** for Cut, Copy, Paste and Select all.
- **Right-click a caption or image on the timeline** to go to its start, duplicate it (captions) or delete it.
- **Export says when the frame shape cuts the picture.** A platform preset sets the frame shape too, so picking "YouTube 1080p" for a vertical clip cut most of it away, and only the Edit preview showed it. "You'll get" now says, for example, "Frame 16:9: cuts off the top and bottom, keeping 32% of the picture", with a **Keep its shape** button.
- **A crash leaves a note behind.** If the app ever closes unexpectedly, the next start says so in the status bar and puts what it logged (including where every thread was when it died) in **Settings › Debug log**. The log is kept in `.videokidnapper_crash.log` in your home folder and trimmed to the last few runs.

### Changed

- **One window.** Recovering unsaved work, saving before you close or open another project, stopping an export that is still running, and restarting after a theme change are now asked in a bar at the top of the window instead of separate popups. The bar floats over the top edge, so nothing else moves, and you can keep working while it waits. Closing the recovery bar with ✕, or opening another video first, keeps the unsaved work for next time.
- **Projects are in the main window.** Click the project's name in the header for Open project, Save, Save as and your recent projects. Import lists recent projects too, each with an Open button. The separate Projects window is gone.
- **No welcome window on first start.** The app opens on Import, which already shows the ways to bring a clip in.
- **Exporting no longer opens a separate window.** Progress, Stop and the finished file now appear right under the Export button: open the file, show it in its folder, or share it from there. While an export runs the button turns into Stop, so pressing it again can't start a second export. Quick export and `Ctrl+E` take you to Export so you can watch it.
- **Captions from speech is now in the Text tab.** Pick the Whisper model and press **Generate captions**; progress, Stop and the result show in the same place, and the model you chose is remembered. **Captions ▾ ▸ Captions from speech** opens it.
- **Screen recording is set up on the Import page.** Type how many seconds and press **Start recording**. The window still hides while it records; open it again to stop early, and what was recorded so far is kept. The Record buttons in Edit take you there.
- **Text colour no longer opens the system colour picker.** The Text tab shows the eight preset swatches and a box for any hex code, such as `#FF8800`, next to the current colour.
- **Setup and components opens inside the window.** It used to open a second window. It is now a page in the main window, like the debug log: the prerequisites on the left, the install output on the right, all without scrolling. **Back** or **Esc** returns to the step you were on. An install keeps going if you leave the page, and the page shows how it went when you come back. On first run, **Review details** opens the same page in place of the setup screen.
- **Keyboard shortcuts open inside the window.** Press **?**, or the **?** button in the header, to see every shortcut on one page. Press **?** again, **Esc** or **Back** to return to where you were. A **?** typed into a caption or any other text box is still just a question mark.
- **The update offer is in the main window too.** Store, pip and release-page installs see their update route in the bar at the top instead of a separate window.
- **Smooth scrubbing.** Dragging the playhead no longer freezes the window while each frame is fetched: frames load in the background and show as they arrive. In a test drag across a 1080p clip the window was unresponsive for 3.7 seconds in total before, and 0.2 seconds now. Loading a clip also shows the window sooner.
- **Faster start.** The window is ready about a third sooner (2.6 s to 1.7 s on the test machine): the Export page and the Inspector's Text and Image tabs are built the first time they are used instead of at startup.
- **The Text tab fits without scrolling.** At a 1440×900 window, half of it (position, timing, fade and motion) used to sit below a scrollbar. Position and its hint share a row, the From/to times and Fade each take one row, and Motion is a single row until you switch it on. The Clip tab's trim times are labelled **Start** and **End** and share a row.
- **Smoother preview.** Shrinking each frame to fit the preview takes about half as long (a 1080p frame went from 12 ms to 6 ms, 4K from 33 ms to 15 ms), which matters most while playing, typing a caption and dragging. Stickers are resized once instead of on every redraw, a sticker drag no longer reloads the file twice per step, and an animated sticker's frames are freed when it's removed. Resizing the window redraws the preview and timeline once it settles instead of for every pixel, and dragging a caption that isn't on screen no longer redraws the preview. History thumbnails are fetched small, and the app starts a little sooner.
- **Faster timeline and much less memory.** The filmstrip under the timeline loads about twice as fast and uses a few hundred kilobytes instead of up to 800 MB for 4K video, because it now fetches small frames several at a time instead of full-size frames one by one. The preview's frame cache is now capped by memory as well as by count. The waveform for an hour-long video is drawn in a fraction of a second instead of several seconds. Loading a clip no longer asks ffprobe about the same file eight times.
- **4K plays in step with the sound.** Playback now has ffmpeg decode frames at about the size they're shown, and skips a frame that arrives late instead of falling further behind. In a 6-second 4K test the picture used to run about 50 ms behind the sound and showed 105 of its 180 frames; it now shows all 180, in step.
- **Typing a caption no longer redraws the whole frame.** The frame is shrunk to the preview once, and each keystroke, sticker drag or caption edit only redraws the captions and stickers on top, as small patches laid out exactly as before. A keystroke on a 4K frame went from 40 ms to 7 ms (84 ms to 7 ms with a colour grade), and a blur-filled 9:16 frame from 72 ms to 24 ms. Animated stickers load in the background instead of pausing the window, a sticker drag counts as one change instead of two, and the timeline only redraws when something on it changed.
- **Every installed font is in the caption font menu, and each one draws as itself.** The menu stopped at 30 fonts, and 19 of those came out as Arial in the preview and the export, because the font file was guessed from its name. The app now reads each font file's own name in the background at start, so all of them can be picked (about 200 on a stock Windows 11), Bold and Italic find the right file, and fonts installed just for you are found too.
- **Time boxes take the short forms.** "1:30", "90" or "90.5" in a Start, End, From or Until box now work; they used to be thrown away. Anything that isn't a time gets a red border, and so does a font size that isn't a number, instead of quietly becoming 24.

### Fixed

- **A failed export only said "Clip 1 failed".** It now says why and what to try, for the common cases: a full drive, a folder Windows won't let it write to, a missing file, a damaged video, running out of memory, or the graphics card's encoder failing. ffmpeg's own output is still in the Debug log.
- **Captions from speech in the installed app told you to run a pip command,** which the installed app has no way to do. It now says plainly that this version can't make captions from speech, and to import an SRT or VTT file instead.
- **Deleting a caption or image** now says that Ctrl+Z brings it back.
- **A sticker larger than the frame could stop the preview** from drawing. It is now clipped to the frame, as in the export.
- **A terminal window popped up when you pressed Play** (Windows). The sound for playback comes from ffmpeg, a console program, and it was started without hiding its window, so a black console window opened over the editor and took the focus. It now runs hidden, like every other ffmpeg the app starts, and a test checks every place the app starts a program. The first export on a new PC and Captions from speech could flash a console the same way.
- **Pausing and playing again quickly could still crash the app.** Every Play starts a new player, and the sound of the one just paused could still be closing while the next one opened, inside a sound library that can't take both at once. That is the crash Windows logged for 1.9.1 (an access violation in PortAudio). Opening and closing sound now take turns, and closing the window waits for every player's sound to close, not just the last one.
- **Playback was silent when ffmpeg wasn't on PATH,** for example a copy installed by Setup next to the app. Playback now uses the same ffmpeg as everything else, for the picture too, so the preview's colours match the export.
- **Scrubbing could show a garbled frame** that stayed until it dropped out of the cache. A frame was cached before it was decoded, and two threads then decoded it at once.
- **One frame that failed to draw stopped playback's picture** while the sound carried on, and the button stayed on Pause. The picture now keeps going, and the problem goes to the Debug log.
- **An export could get stuck on "Stop export"** until the app restarted, if something went wrong between clips (a drive unplugged, say). It now reports the error and is ready for the next export.
- **Stop didn't stop joining clips into one file,** and a join that failed or was stopped left a half-written file. Stop now stops it, the partial file is removed, and a failed join says the clips were saved separately instead of reporting success.
- **A "Save to" folder that can't be used** showed a raw Windows error. It now says which folder and to pick another with Change.
- **A screen recording that failed while saving** left the window minimised and the page stuck on "Encoding…". Its frames are now also deleted once the video is made, instead of staying on disk until the app closed.
- **An update offered at startup was sometimes lost,** when GitHub answered before the window was ready.
- **Saving a project failed when another program had it open** for a moment (antivirus, OneDrive, a backup tool). Saves and autosaves now retry, as settings already did.
- **The app could hang or close to the desktop when something printed in the background.** Everything printed goes to the Debug log, and the log updated the window straight from whichever thread printed. Background work (playback, downloads, exports) now only queues its lines, and the window picks them up.
- **A caption box kept the keyboard after you clicked away.** After typing a caption and clicking the preview, Space typed a space instead of playing, and I, O, J, K, L and Q went into the caption. Clicking anything that isn't a text box, or pressing **Esc**, now hands the keys back, and a time typed into a "Shows from" or "Until" box is applied when you click away. Switching between Import, Edit and Export does the same for a box that's no longer on screen.
- **Ctrl+O in a caption inserted a line break** instead of opening a file, and Ctrl+K, Ctrl+D and Ctrl+T deleted or swapped letters. These leftover Unix editing keys are gone from every text box; Ctrl+O and Ctrl+E now open and export from inside one too.
- **Ctrl+Z inside the caption box did nothing.** It now undoes your typing there. Text pasted with the mouse now reaches the caption, too.
- **Undoing a delete skipped back past your last edit** if you deleted within a moment of making it.
- **Short clips on the timeline could only be resized, never moved.** A clip narrower than about 12 pixels was all edge; its middle now always moves it.
- **Typing with Num Lock on triggered shortcuts on Windows.** A capital S typed into a caption opened Save As, a lowercase s saved the project, O opened a file instead of marking the out point, and outside text fields E could start an export. The ⌘ shortcuts meant for macOS were bound on every platform, and Windows reports Num Lock as the same modifier. They are now bound only on macOS; Ctrl shortcuts work as before.
- **Captions and stickers appeared at the wrong moment.** The editor times them on the full video, but the export counted from the start of the clip, so any clip that did not start at 0:00 showed them late or not at all. They now appear exactly where the preview shows them, at any speed, and a motion-tracked caption follows the same path.
- **A speed change made the clip the wrong length.** At 2x the export ran on past the end of the selection, and at 0.5x it stopped halfway through. MP4, GIF and MP3 exports now cover exactly the selection.
- **A caption with % in it came out wrong.** "100% done" lost its percent sign, "%{pts}" turned into a timestamp, and backslashes were mangled. Caption text is now printed exactly as typed.
- **A manual crop with a frame shape was stretched.** With a manual crop and a preset such as 9:16, the export squeezed the crop into the preset's box. The manual crop now keeps its own shape, as it does in the preview.
- **Some manual crops could not be exported.** A crop with an odd width or height failed with an encoder error unless the export also downscaled. It is now trimmed by a pixel to an even size.
- **A failed or stopped export left a broken file behind.** It is now removed.
- **Stop did nothing during the first part of a GIF export,** and a long GIF could fail after three minutes. The first pass now shows progress, stops when asked and has no time limit.
- **Non-English file names could stop an export.** On Windows, ffmpeg messages containing such names were read with the wrong text encoding.
- **An export kept running in the background** if its progress window failed partway. ffmpeg is now stopped.
- **A file with sound but no picture** now gets a clear message pointing to Audio only instead of an empty video. A file ffprobe describes strangely now gives a clear "cannot read" error instead of a crash.
- **Saving a recovered project deleted it.** After recovering unsaved work from a crash, Save wrote into the autosave and then removed it. Save now asks where to save. Closing the recovery prompt, or the app while the prompt is up, no longer throws the autosave away; it is offered again next time.
- **A damaged project could overwrite the one you had open.** If a project failed partway through opening, the next Save wrote its content into the previous project's file. A damaged project now opens as an untitled project with a warning, and odd values in project files are read sensibly instead of failing.
- **A moved or shared project lost its media.** Projects now find the video and images next to them after the folder is moved, copied to another drive or sent to someone else.
- **Odd values in the settings file stopped the app from starting.** A hand-edited or damaged settings file now falls back to defaults for the values it cannot use.
- **Settings changes were sometimes lost on Windows** when something else was reading the settings file at the same moment, for example the newest History entry. Writes now retry.
- **One broken plugin stopped the app from starting.** A plugin with a numeric version range, or one that quits while loading, is now skipped and reported in the Debug log.
- **Closing or restarting during an export left ffmpeg running in the background.** You are now asked first, and the export is stopped cleanly. "Restart now" after a theme change and Setup's Relaunch now ask about unsaved work like closing does.
- **Check for updates said "You're up to date" when it could not reach GitHub.** It now says the check failed. A pip install inside another git folder is no longer mistaken for a source checkout.
- **Dropping a file with braces in its name**, such as "Take {2}.mp4", now works.
- **Pressing ? to close the shortcuts list opened it again.** It now closes.
- **Command line:** `--audio-only` now writes an `.mp3`, `--audio-only` with `--format GIF` and a speed outside 0.25–4 are refused, and an unreadable file prints an error instead of a traceback.
- **Pausing could close the app.** Pausing playback, or anything that stops it (clicking the timeline, stepping with J or L, opening another file), could crash the app without a word. Closing the window while a clip played left the sound running and crashed on the way out. Playback now stops cleanly.
- **Videos without sound would not play.** Screen recordings, GIFs and other silent videos stopped a fraction of a second after pressing Play. They now play to the end, as does a clip whose sound ends before its picture.
- **Playback ignored rotation, frame shape and stickers.** While a clip played, the preview showed the original video without the rotation, frame shape, crop, blur fill or image overlays, and stayed that way after pausing, so a caption dragged just after pausing landed in the wrong place. Playback now shows what the export will.
- **Dragging the in or out point on a zoomed-in timeline went the wrong way.** The timeline scrolled under the mouse while you dragged, so the edge ran off, often towards the start of the video. The edge now follows the mouse.
- **The preview ignored a finished crop.** After cropping by hand, the preview laid captions out on the whole picture while the export placed them inside the crop. The preview now shows the cropped frame, so captions land where they will be exported.
- **Dragging a sticker could move a different one.** If an earlier image overlay's file had gone missing, dragging the visible sticker moved the missing one instead. The sticker you drag is now the one that moves.
- **"Follow an object" reset the caption's look.** After tracking, the caption went back to the default size, color, box, outline and shadow. It now keeps its style.
- **Dragging the in or out point lagged** once ranges were saved, up to a second per mouse movement with ten ranges, because the hidden Export page rebuilt its range list on every move. It now updates when you open it.
- **Empty clips were exported as broken files.** Pressing O at the very start or I at the very end made an empty selection, and a project reopened with a shorter video kept an Out point and saved ranges past its end. Both exported tiny files with no picture and called it a success. The mark keys now keep a selection at least a twentieth of a second long, a reopened project's ranges are fitted to the video, and an export that comes out empty is reported as failed.
- **Work that finished after you opened another video landed in it.** Captions from speech and "Follow an object" applied their results to whatever was open when they finished, and a multi-part export cut its remaining parts from a video opened with Ctrl+O in the meantime. Each now sticks to the video it started with, and Ctrl+O, Ctrl+E and the other shortcuts wait while the export window is open.
- **Closing the app deleted downloaded videos and pasted stickers.** Downloads and images pasted from the clipboard were kept in a temporary folder that was emptied on exit, so a saved project could not find its video or stickers the next time. They are now kept in Downloads\VideoKidnapper (pasted images in its "Pasted images" folder), and closing the app only clears unfinished downloads.
- **Importing a subtitle file froze the app.** Each caption built a hidden set of controls, so a 50-line SRT took most of a minute and a 300-line one stopped after about 90 lines with "No more menus can be allocated". Captions are now plain data edited in the Inspector: a 300-line file imports in a fraction of a second, and undo with many captions is fast too.
- **One odd value made a whole project count as damaged.** A caption, sticker or motion-path value of the wrong kind in a project file (a word where a number belongs, a missing point) made the project open as an untitled copy. Such values now fall back to their defaults and the project opens normally under its own name. A motion path with no usable points no longer stops the preview; the caption stays where its position says.
- **A download could open a different video with the same title.** Instagram names every reel "Video by" its account, so the second reel from an account came back as the first one, with no error. Downloaded files now carry the video's id in their name.
- **Batch "Stop after this file" stopped the file it was on.** It cut the current export short, marked it Stopped and left a broken half-file behind. It now lets that file finish and stops before the next one; click it again ("Stop now") to stop the current file too, which removes the unfinished file.
- **Batch export could overwrite its own files, or ignore "Save to".** Two files whose names differed only in capitals, such as Clip.mp4 and clip.mp4 from different folders, were saved to the same file, so one replaced the other while both rows said Done. Changing "Save to" after adding files still saved them to the old folder, and switching between MP4 and MP3 could overwrite an earlier export. Each file now gets its own name, and the queue follows the current folder and format, never writing over an existing file.
- **A link pasted during a download was lost.** While a video downloaded, the link box ignored pasted links (while saying "Link pasted"), and the Edit page's Get button downloaded the previous link a second time and threw the new one away. One download now runs at a time, a new link waits in its box until you press Download, and a new Cancel button stops the running download. A download that fails unexpectedly no longer leaves the Download button stuck.
- **Subtitle files lost lines or showed their markup.** WebVTT files that leave out the hours (as most do for clips under an hour) imported nothing; a caption that was just a number, such as a "3, 2, 1" countdown, was dropped; italics and colour tags such as <i> and {\an8} were burned into the video as text; accented letters in older subtitle files turned into "�"; and a time like 00:00:01,5 was read as 1.005 seconds. All of these now import correctly. Lines that start after the end of the video are left out (and counted in the message) instead of being added invisibly, and the first imported caption is selected.
- **History listed only one file from a multi-part export.** Exporting several ranges without joining them wrote a file for each, but History showed only the last. Every file is now listed.
- **Some links were taken for X (Twitter).** Any link containing "x.com/", such as Dropbox, Netflix or Xbox links, lit up the X chip, used X's download settings and blamed X for errors ("This X/Twitter post is private"). Platforms are now recognised by the link's site name only.

## [1.9.1] — 2026-10-07

> **A new logo**, and the play controls no longer cover the time readout on smaller windows.

### Changed

- **New logo.** A retro stamp: the balaclava on a navy disc inside a cream badge, with "VIDEO KIDNAPPER" across the top and the app's steps, download, trim, caption and export, along the bottom. It replaces the blue balaclava everywhere: the window and taskbar icon, the app header, the Store tiles, the macOS and Linux icons, the website and the README. Small sizes such as the taskbar use a ring-free version of the mark, so it stays crisp at 16 pixels. Every logo file is now generated by `scripts/make_brand_assets.py`.

### Fixed

- **The play controls covered the timecode on smaller windows.** Below about 1400 pixels wide, the transport under the preview drew the play buttons on top of the time readout, cutting the duration off. The controls now move into the free space and the readout drops its hours when the panel is narrow, so both stay visible down to the minimum window size. Times also round to the nearest millisecond instead of showing 1.2 s as 01.199.

## [1.9.0] — 2026-10-06

> **A new layout: Import, Edit, Export.** The editor fits on one screen with no scrolling, every export setting lives on one page, and a light Studio look replaces the old default.

### Added

- **Studio layout.** The app is organized as three steps across the top: Import, Edit and Export. Edit fits on one screen with no scrolling: media on the left, the preview with transport controls in the middle, an Inspector on the right (Clip, Text, Image and Color tabs that edit one selected thing at a time), and a track timeline underneath.
- **Track timeline.** Ruler, saved ranges, caption clips, image-overlay clips, a filmstrip and the waveform share one playhead. Click to seek, drag the in/out edges, drag a caption or overlay to move it, drag its edge to retime it, Ctrl+wheel to zoom.
- **Color in the preview.** The preview applies brightness, contrast, saturation and gamma the same way the export does, so a forgotten slider can no longer fade an export with nothing on screen to show it.
- **Q saves the selection as a range.**
- **Batch files, redesigned.** A queue table with per-row platform, plain-English status and a progress bar, plus a side panel for quality, MP4 or MP3, and the save folder. Speed, rotate, frame shape and color come from Edit instead of a second copy of the options, and finished files are added to History.
- **History with thumbnails.** Exports are grouped under Today, Yesterday and Earlier, each with a thumbnail, and missing files are greyed out.
- **Collapsible media panel.** Fold it to a thin rail (open, link and record stay one click away) for a bigger preview; the choice is remembered.

### Changed

- **Studio is the new default theme.** A neutral light look where the video is the most colorful thing on screen. Installs still on an earlier default (Dark, or Cream since 1.8.2) move to it once; Fallout, Retro and Light choices are kept. Dark is now Graphite, a neutral grey instead of navy. Every theme is under **Settings → Theme**, and all five carry the new timeline track colors.
- **Export settings live in the Export workspace.** Format, quality, platform presets, the save folder, file names, joining ranges and GIF options are on one page instead of a collapsed panel. Saved ranges can be reordered and removed there, and the file-name picker shows an example built from the loaded video's title. Batch files and History moved there too, and the debug log moved to the settings menu.
- **J and L move the playhead.** They used to move the in point. I and O now mark the in and out points at the playhead.
- **Setup and winget installs update from the GitHub release.** The update prompt opens the release, whose installer updates the app in place and keeps your settings, instead of running winget. Microsoft Store installs keep updating through the Store.

## [1.8.4] — 2026-09-22

> **Exports now look like the video you started with, and like the preview.** Phone footage no longer comes out darker and faded, and captions and stickers land where you placed them.

### Added

- **Captions always stay on screen.** A caption wider than the exported frame now wraps onto more lines instead of running off both edges. One still too tall for the frame, from many lines or a big font on a small frame, steps its font size down until it fits. No position can push a caption off either: one dragged past an edge, or a motion path that leaves the frame, stops at the edge with its outline intact. All of this follows the export's real frame, so switching to a 9:16 preset re-fits automatically, and the preview lands on the same pixels as the export. The text you typed is never changed, and wrapping can be switched off per caption.

### Fixed

- **Phone video exported darker and faded.** iPhones and many Android phones record HDR, and nothing converted it to normal video, so exports came out about 26 levels darker with a third of the colour. MP4s also stayed 10-bit HDR, which many phones, browsers and chat apps can't play. HDR is now tone-mapped to standard colour on the way in, and every MP4 is written as 8-bit BT.709 with its colour tagged, so every player shows it the same way. The tags are set on the frames as well as the file, because ffmpeg 7 and later ignore file-level tags that the frames contradict. If an ffmpeg build rejects the HDR conversion, the export still completes with a plain conversion rather than failing. Measured on HDR test footage, exports now match the SDR original within compression noise. The preview uses the same conversion, so it shows the colours you will get.
- **Captions were cut off in vertical and cropped exports.** The preview placed captions on the full frame, but the export drew them after the aspect preset, crop, blur fill or rotation had reshaped it. A centred caption that fit the 16:9 preview was sliced off at both edges of a 9:16 export, and dragged captions landed offset by the crop. The preview now shows the exported frame, dims whatever an aspect preset cuts away, and places, sizes and wraps captions exactly as the export does.
- **Stickers came out much larger than in the preview.** Stickers were added after the export was scaled down, so a sticker that covered a fifth of the preview covered four fifths of a Low-quality export. They are now added before the downscale.
- **Multi-line captions sat lower in the preview than in the export.** The preview spaced lines differently from ffmpeg, by up to 30 pixels on a four-line caption. ffmpeg itself changed its line spacing in version 6.1, so the preview now detects which spacing the installed ffmpeg uses and copies it. Checked against ffmpeg 6.0, 6.1 and the current development build.
- **Animated PNG stickers could hang the export forever.** On current ffmpeg, which the Windows installer and the Linux AppImage ship, looping an animated PNG made ffmpeg spin without finishing. Animated PNGs now loop through ffmpeg's own PNG reader, which works on every version tested. An animated PNG saved to play a set number of times now plays that many times instead of forever.
- **An aspect preset plus a 90° rotation stretched the picture.** The preset was applied before rotating, so a 9:16 preset on rotated landscape video produced a sideways strip stretched about three times too tall. The preset now applies to the rotated picture.
- **Smaller colour shifts.** GIFs from untagged HD video and sticker images were converted with the colour matrix meant for standard-definition video, shifting every hue slightly. Full-range video is now converted to the standard range that all players expect.
- **Ultra quality now means maximum quality.** With the encoder on Auto, Ultra exports used the Mac's hardware encoder, which scored noticeably worse on grainy footage. Auto now uses the software encoder for Ultra. Other presets keep hardware speed, and an encoder you pick by name is always used.
- **Crops are no longer upscaled.** A crop narrower than the quality preset's width was stretched up to that width. It now keeps its own resolution.
- **Cover art could be mistaken for the video.** Files with an embedded thumbnail listed first were measured by the thumbnail's size and colour. Cover art is now skipped.
- **Running from source on a Mac could not download anything.** Python from python.org ships without root certificates, so on such a Python every HTTPS connection failed: the FFmpeg download, yt-dlp, the update check. The app now uses certifi's root certificates when the interpreter has none. Only macOS is touched, only when there is no store, and a certificate path you set yourself is always respected.
- **FFmpeg now installs itself on a Mac.** The setup screen offered "Install and continue" on every system and then failed on macOS, because the automatic install only existed for Windows, and the reason was hidden behind "Open Setup". macOS now downloads the same static build the Mac app bundles and checks it against digests pinned in the source before installing. Where automatic install still isn't possible (Linux), the screen shows the install command instead of a button that can't work, and any failure now says why.


## [1.8.3] — 2026-09-08

> **Fixes exports that came out cut off or at an odd aspect ratio.** Portrait phone video was being handled as landscape, and aspect presets did not produce their exact ratio.

### Fixed

- **Phone videos were treated as landscape.** Footage from a phone is stored sideways with a rotation flag that players honour; the app read the stored size and ignored the flag, so a portrait clip was handled as 1920×1080. The picture itself exported the right way up, but every decision based on the size was wrong: choosing the 9:16 preset on a clip that was already 9:16 computed a crop wider than the frame and produced a mangled 720×1284 file — "cut off", with an odd aspect ratio. Dimensions now follow the rotation flag, matching what the preview and the export actually show.
- **Aspect presets now produce exact sizes.** Cropping a 16:9 source to 9:16 gives a 607-pixel-wide frame, and scaling that landed on 720×1284 (720×1282 with blur fill) instead of 720×1280, because the crop and the scale each rounded on their own. Exports with an aspect preset now scale to the canonical box for the quality setting: 720×1280, 720×720, 1080×1920. Exports whose source already matches the preset are unchanged.

## [1.8.2] — 2026-09-03

> **First release that opens on a Mac with no security prompt.** The `.dmg` is now Developer-ID signed and notarized by Apple. v1.8.1 needed a trip through *Open Anyway*; v1.8.0 would not open at all.

### Added

- **Themes.** Five to choose from under the ◐ button in the header: **Cream retro tech** (warm beige and burnt orange, the look of late-70s computing hardware), **Fallout** (Pip-Boy phosphor green), **Retro** (80s synthwave violet and hot pink), plus the existing Dark and Light. Every palette is checked for readable contrast before it can ship. Switching still takes a restart.

- **Exports are named after the video.** A folder of clips used to be a wall of `VidKid_trim_20260902_143022.mp4` where only the timestamp told them apart. Exports now take the source video's title — the real title for a download, the filename for a local file. **Export Options → File names** switches between *Video title*, *Video title + date*, *Video title + date & time*, and the old *VidKid + timestamp*, with a live example of what the next file will be called.

  Titles are cleaned up on the way: path separators, control characters and Windows-illegal characters are removed, over-long titles are cut at a word boundary, and names that would collide with a Windows device (`CON`, `NUL`, `COM1`) are defused. Accents, CJK and emoji are kept. A second export of the same clip gets `_1`, `_2` rather than overwriting.

- **Animated stickers.** Overlay an animated GIF, APNG, or WebP onto a video *or* onto a GIF export — reaction stickers, animated logos, looping accents. The sticker loops for as long as it is on screen, with the same position, scale, opacity, and timing controls still images already had. The overlay row labels animated files with their frame count, since a file path alone doesn't say whether something moves.

### Changed

- **macOS builds are signed and notarized.** Every release DMG is now signed with a Developer ID certificate, submitted to Apple's notary service, and has the notarization ticket stapled in — so it launches with a normal double-click, offline, with no *"Apple could not verify"* prompt. The release build fails if Gatekeeper reports anything other than `accepted`, so an unnotarized DMG can no longer ship by accident. Setting this up on a fresh machine is one command: `scripts/setup-macos-signing.sh`.
- **Cream retro tech is the default theme** for new installs. An existing install keeps whatever it already has stored, so nobody's choice is overridden — pick Cream from the ◐ menu to switch.

### Fixed

- **Adding a GIF overlay used to kill the export.** The file picker has always offered `.gif` and `.webp`, but every overlay was handed to FFmpeg as a still image (`-loop 1`, an option that only exists for the image2 demuxer). Picking an animated sticker made FFmpeg exit with `Option loop not found.` before writing a single frame, so the export just failed. Animated sources now get the right loop handling, and animated WebP — which FFmpeg cannot decode — is converted first instead of rendering frozen.
- **GIF export with an overlay could hang forever.** Overlay inputs loop indefinitely, and the palette pass every GIF export runs has to read the whole stream before it can start, so it waited on an input that never ended and left a zero-byte file behind. The overlay is now bounded by the length of the video.

## [1.8.1] — 2026-08-05

> **If you are on 1.8.0, upgrade.** That release had no working macOS install path: the `.dmg` refused to launch, and `pip install videokidnapper` produced a broken environment. Both are fixed here.

### Fixed

- **macOS app would not launch at all (1.8.0).** Both DMGs failed with *"VideoKidnapper is damaged and can't be opened. You should move it to the Trash."* The build copied FFmpeg into the `.app` *after* PyInstaller had signed it, which invalidated the bundle's sealed-resource manifest; macOS then refused to run it, and the documented right-click → Open workaround could not clear it (that gesture only bypasses the unidentified-developer prompt, and Apple removed it in macOS 15 anyway). The bundle is now re-signed after FFmpeg lands, and a `codesign --verify` gate fails the release build if an unsealed resource ever slips in again. First launch still needs one trip through **System Settings → Privacy & Security → Open Anyway**, because the app is not notarized.
- **`pip install videokidnapper` produced a broken install (1.8.0).** `pyproject.toml` carried a hand-maintained package list that was never updated when `core.ffmpeg` and `plugins` were split into subpackages, so the wheel shipped without them and anything touching the FFmpeg backend raised `ModuleNotFoundError`. Packaging now uses automatic discovery, with a test that fails if any package on disk would not be shipped.
- **Apple Silicon DMG shipped an Intel FFmpeg.** The bundled `ffmpeg`/`ffprobe` were x86_64 in the arm64 build (the upstream source is Intel-only despite its "macOS" label), so exports needed Rosetta and failed outright without it. Each architecture now takes a matching build, and the workflow verifies the binary's architecture before packaging.
- **Cancelling an export could hang.** The encoder only checked the cancel flag when FFmpeg happened to write another progress line, so a stalled encode — an unresponsive network source, a filter chain grinding on one frame — ignored Stop until FFmpeg moved on by itself. A watchdog now terminates the process as soon as cancel is requested, matching the behaviour the concat path already had.
- **Cancelling an export logged a false error.** A user-initiated Stop kills FFmpeg with a non-zero exit code, which was reported in the Debug tab as a full encode failure. Cancellation is now told apart from a real failure.

### Security

- **Filter injection via project files.** The `fontcolor`, `bordercolor`, `shadowcolor`, and `boxcolor` fields were interpolated unquoted into the FFmpeg filter graph and never validated, while `.vidkid` project files are loaded without inspecting layer contents. A crafted or shared project could therefore terminate the colour option and append arbitrary filters — including `movie=`, an FFmpeg source filter that reads local files, turning it into file disclosure. Colour values are now validated against an allowlist and fall back to their default, so a malformed project still opens.

## [1.8.0] - 2026-07-21

### Added

- **Editable project files and recovery.** `.vidkid` files preserve the source reference, trim and queued ranges, crop, text and image overlays, and export choices. Recent projects, Save As, atomic autosave, interrupted-session recovery, and save-before-replace prompts complete the workflow.
- **Install-aware app updates.** The update prompt detects Store, winget or Windows Setup, pip, APT, AppImage, macOS, portable, and source installs. Native package routes handle verified upgrades, while portable installs open the matching release package.
- **First-run welcome.** New installs get a concise workflow introduction with direct actions for local media and web links.

### Changed

- **Denser editor layout.** A fixed tool dock jumps to Source, Preview, Timeline, Ranges, Text, Overlays, Options, or Export. Feature panels keep their own bounded space, so long caption projects no longer bury later controls.
- **Clearer prerequisite setup.** FFmpeg installation explains its publisher source and destination, verifies the publisher-provided SHA-256 digest in staging, validates the binaries, and replaces the live files only after every check succeeds.

### Fixed

- **Thumbnail and waveform completion.** Background extraction results now return through main-thread polling, preventing stuck loading states and late callbacks after the window closes.
- **Unsaved-work replacement.** Opening another video or project now offers to save current edits first, and cancelling app close leaves a current recovery file intact.

## [1.7.4] — 2026-07-10

### Fixed

- **Clear message when you're offline.** Trying to download with no internet used to spin through a retry loop for ~15 seconds and then show a raw yt-dlp DNS error, which read as a broken feature (and was flagged in Microsoft Store certification under policy 10.1.2.10). The downloader now recognises a no-connection failure immediately and shows a plain, calm message — "No internet connection. Connect to the internet to download videos. You can still open a local file to trim, caption, and export." — with no retry delay and no scary red error. A DNS failure while you *are* online (a mistyped or dead link) is told apart from being offline and gets its own "check the URL and your connection" message. Opening, trimming, captioning, and exporting a local file already worked offline and still do.

## [1.7.3] — 2026-07-10

### Fixed

- **Reddit GIF posts download again.** Reddit serves image and GIF posts through a `reddit.com/media?url=…` redirect that yt-dlp can't extract, so pasting a link to a GIF post (the meme staple this app is built for) failed with "URL not recognized by yt-dlp" even though the Reddit chip lit up. The downloader now recognises that specific failure, decodes the real `i.redd.it` media URL embedded in the error, and fetches the GIF directly over HTTP with a browser User-Agent — then hands it straight to the editor to trim and caption. A Reddit post that turns out to be a still image reports a clear "not a video or GIF" message instead of the generic error.

## [1.7.2] — 2026-07-09

### Fixed

- **The APT repository publish no longer breaks on the OpenCV-bundled build.** Bundling OpenCV pushed the `.deb` to ~116 MB, over GitHub's 100 MB per-file git limit, so the signed apt repo (a git-backed Pages site) couldn't accept it. The `.deb` now strips OpenCV to stay small, so `apt-get install videokidnapper` works again. Linux ⚡ auto-track is delivered by the AppImage instead (same release, no size limit, OpenCV bundled), and the app points `.deb` users there. A CI size check fails the build if the `.deb` ever creeps back over the limit.

## [1.7.1] — 2026-07-09

### Changed

- **⚡ Auto-track now works in the packaged apps.** OpenCV (the headless contrib build, which carries the CSRT tracker without the GUI libraries) is bundled into the Windows exe/installer, the Microsoft Store package, the Linux AppImage/deb, and the macOS app, so auto-track works out of the box with no extra install. Adds roughly 60 MB to each download. `pip install videokidnapper` stays lean — OpenCV remains the optional `[track]` extra there. A new `--selftest` flag reports bundled-capability status (ffmpeg, auto-track) and the release CI asserts a packaged build ships auto-track, so a future packaging regression can't silently ship it broken.

## [1.7.0] — 2026-07-09

### Added

- **Auto-track (⚡).** Instead of keyframing by hand, drop the caption on the thing you want to label and click **⚡ Auto-track from here** — OpenCV follows that patch of video from the playhead to the end of the trim range and fills in the motion path for you. Optional feature (`pip install "videokidnapper[track]"`, or the button tells you how); the manual path works without it. Tracks best on a textured, distinct subject (a face or hand), and if it loses the target the path simply ends at the last confident point — scrub to check and drag any keyframe to fix it. The dense samples are simplified (Ramer-Douglas-Peucker) so straight runs collapse to a couple of points and the compiled drawtext expression stays small.
- **Motion-tracked captions (meme-style).** Text layers can now follow a motion path, like the classic "label follows the pointing hand" meme. Tick **🎯 Motion track** on a layer, scrub the timeline, and drag the caption where it should be at that moment; each drag records a keyframe and the text glides between them (linear interpolation, clamped before the first and after the last point). The path renders identically in the live preview and the export: both are driven by the same interpolation in `utils/keyframes.py`, which the export compiles into ffmpeg drawtext `x=`/`y=` time expressions — a parity test evaluates the compiled expression against the preview math so they cannot drift. Works for MP4 and GIF exports; paths survive undo/redo and layer duplication. Layers without a path produce byte-identical filter strings to before.

## [1.6.0] — 2026-07-09

### Changed

- **One tab does everything.** The separate "Trim Video" and downloader tabs are merged into a single **Kidnap & Trim** studio: load a file, record the screen, or paste a link — then trim, caption, and export in the same place. The two tabs had been carrying identical copies of the editor, which is exactly the duplication that made the app feel confusing. The download bar (link entry, platform chips, cookies, batch queue) is now a strip above the player; a finished download flows straight into the editor. `Ctrl+V` a link from anywhere still routes here.
- **Plain-English description everywhere.** README, the website, the Microsoft Store listing, and the in-app tagline are rewritten around what the app does (download, trim, caption, export) instead of "dark-themed", with no em dashes. Canonical copy, including a ready-to-paste Store description body and one-per-line feature list, lives in `docs/STORE_LISTING.md`; `docs/STORE_UPDATE_GUIDE.md` walks through updating the listing.
- **Fresh screenshots** of the merged UI for the README and website, plus a set of exact 1920×1080 Store screenshots in `assets/store/`.
- **One logo, every size.** All square icons (app window, `.exe`/`.ico`, `.icns`, favicon, AppImage/deb, MSIX tiles) are regenerated from a single master matching the Microsoft Store artwork: the balaclava on the dark brand tile.

### Added

- **macOS build.** `.dmg` installers for Apple Silicon and Intel, built on tag push by `.github/workflows/macos.yml` (PyInstaller `.app` + bundled FFmpeg + `create-dmg`). Unsigned for now — first launch is right-click → Open. See `packaging/macos/README.md`.

## [1.5.1] — 2026-07-07

### Fixed

- **The "Prerequisites Missing" screen no longer traps you in a loop.** Boot detection and the Setup dialog used two different FFmpeg checks — boot ran `ffmpeg -version` as a subprocess (which fails intermittently in a windowed packaged build), while Setup only checked the files exist. So boot showed "missing" while Setup insisted everything was installed, and Install/Relaunch had nothing to do. Both now use the same existence check; the `-version` call is a best-effort probe that can no longer hide a working install. If FFmpeg is present, the app launches straight into the UI.
- **Missing prerequisites now auto-install and continue into the app** — no dead-end landing. A "Setting up VideoKidnapper" screen installs what's missing (FFmpeg download, no admin), streams progress, and drops you into the app when done. FFmpeg needs no restart; a source checkout that had to install Python packages restarts automatically. If the install fails, clear **Open Setup / Retry / Exit** options appear.
- **The Setup dialog's Relaunch button now works.** It was created without a relaunch callback and fell back to `os.execv`, which misbehaves for a packaged `.exe`; it now uses the app's reliable restart path.

## [1.5.0] — 2026-07-03

### Changed

- **The downloader is now the front door.** The URL tab is renamed **Kidnap Social Media Downloader**, moved to the first position, and is the default view on launch — paste a link, download, edit.
- **Ctrl+V is clipboard-aware from any tab.** Pasting a video/GIF link anywhere in the app switches to the Kidnap downloader with the URL filled in and the matching platform chip lit. Non-link clipboards keep their old behavior (an image pastes as an overlay on Trim; plain text lands in the URL entry on the downloader). Single-token http(s)/www links only — sentences, file paths, and multi-line clipboards are never hijacked.
- **Platform chips no longer masquerade as buttons.** The YouTube/Instagram/X/Reddit/Bluesky/Facebook pills never did anything on click but had borders and hover states that said otherwise. They're now honest passive indicators — muted until the pasted URL matches, then lit in the platform's brand color — and the reclaimed space above the URL entry now shows the actual flow: *paste → download → trim, caption & export*.
- **The Setup dialog now shows its work.** Everything missing is pre-selected (installing what's absent is the default; unticking is the opt-out), a plan line spells out exactly what clicking Install will do ("FFmpeg (portable download, no admin), tkinterdnd2 (pip)"), and a new in-app console streams the real script output live — every pip line and FFmpeg download step. When it finishes, the console summarizes what was installed or failed, and the **↻ Relaunch to apply** button lights up and takes focus. The elevated-terminal route remains as an explicit "Advanced" fallback, and it now prints the exact commands it will run into the console first.

### Fixed

- **Setup-installed FFmpeg now survives a restart of the packaged app.** The portable-FFmpeg install destination resolved inside PyInstaller's per-run temp extraction dir for frozen builds, so the binaries vanished on relaunch. Frozen builds now install next to the executable, where the resolver already looks.
- **pip installs from the packaged app fail fast with an explanation** instead of re-invoking the app exe as if it were Python (Python packages are bundled in frozen builds; only FFmpeg can need installing).

## [1.4.1] — 2026-07-02

### Added

- **Microsoft Store / MSIX packaging.** `packaging/msix/` builds `VideoKidnapper.msix` from the same PyInstaller exe (manifest, balaclava Store tiles, `build-msix.ps1`). Store distribution gets Microsoft-signed packages — no SmartScreen warning — for a $19 one-time developer registration. FFmpeg is bundled into the package because the MSIX app container does not inherit PATH. A `videokidnapper` execution alias gives CLI parity with the pip/deb installs. See `packaging/msix/README.md`.
- **`apt-get install videokidnapper`.** Every release now ships `videokidnapper_X.Y.Z_amd64.deb` (same PyInstaller bundle as the AppImage, but `Depends: ffmpeg` instead of bundling it) and publishes it to a signed APT repository served from GitHub Pages ([`AES256Afro/apt`](https://github.com/AES256Afro/apt)). One-time source setup, then updates flow through `apt upgrade`. The deb also installs a launcher-menu entry and icon.

### Fixed

- **FFmpeg now resolves next to the app executable, not just on PATH.** `find_ffmpeg` / `find_ffprobe` check `<exe dir>/assets/ffmpeg/bin` when the app is frozen, so packaged builds that bundle their own FFmpeg work even where PATH isn't propagated (notably inside the MSIX app container, where the activation broker doesn't rebuild PATH from the registry). Regression tests cover the frozen-app lookup.
- **CLI no longer crashes on legacy Windows consoles.** Progress lines containing characters like `→` raised `UnicodeEncodeError` under a cp1252 console (e.g. plain `cmd.exe`, or an attached pipe), aborting the run before export. stdout/stderr are now reconfigured to replace un-encodable characters instead of crashing.

## [1.4.0] — 2026-07-02

### Security

- **Pillow version cap raised (`<12.0` → `<13.0`).** The old upper bound forced installs onto Pillow 11.x, which is affected by two moderate advisories fixed in 12.2.0. Python 3.10+ now resolves a patched Pillow (3.9 stays on 11.x — Pillow 12 dropped 3.9 support); the shipped `.exe` and AppImage bundle the patched version.

### Added

- **Brand identity: the balaclava logo.** A solid ski-mask robber head as a flat single-color pictogram (eye holes and mouth are true cutouts, so the mark works on any background). Master SVGs live in `assets/branding/`; a multi-size `icon.ico` + `icon.png` ship inside the package. The icon now shows on the app window and taskbar, the `VideoKidnapper.exe` file and its Start Menu shortcut, the Inno Setup wizard, the Programs & Features entry, and the README header.
- **Linux AppImage.** `VideoKidnapper-x86_64.AppImage` — download, `chmod +x`, run. PyInstaller one-dir bundle + FFmpeg (BtbN GPL build, source linked in the release notes) squashed by appimagetool; `AppRun` prepends the bundled FFmpeg to `PATH` so the existing lookup finds it unchanged. Built on ubuntu-22.04 for a glibc 2.35 floor: Ubuntu 22.04+, Debian 12+, Fedora 36+, Bazzite, SteamOS 3+. New workflow `appimage.yml` attaches it to every release; manual dispatch builds test artifacts from any branch.

## [1.3.0] — 2026-07-02

### Added

- **Text outline and shadow.** Two new per-layer toggles on every text layer:
  - **Outline** — drawtext `borderw=2:bordercolor=black`, the classic white-text-black-outline social caption look. Imported layer dicts with other widths (SRT round-trips, plugins) keep their width.
  - **Shadow** — drawtext `shadowx=2:shadowy=2:shadowcolor=black@0.7`.
  Both render identically in the live preview (PIL `stroke_width` for outline, offset translucent draw for shadow) and in the export. Off by default — pre-existing layers produce byte-identical filter strings.
- **Bold / italic text.** B / I checkboxes per layer. The font resolver now finds style-variant files next to the regular face (`arialbd.ttf`, `ariali.ttf`, `georgiab.ttf`, `trebucit.ttf`, `calibriz.ttf`, …) with graceful fallback: missing Bold Italic tries Bold, then Italic, then regular — a missing variant can never fail an export.
- **Multiline captions.** The text input is now a wrapping 2-line textbox; embedded newlines render as real line breaks in both the preview and the export (drawtext renders `\n` natively). `\r\n` / `\r` are normalised so SRT files and Windows clipboard text can't smuggle tofu glyphs.
- **"Caption" style preset** — white text, 2px black outline, no box, bottom center. The social-standard look in one click, alongside Subtitle / Title / Watermark / Custom.
- **Blurred-background aspect fill.** A new **Fill** dropdown next to Aspect in Export Options: **Crop** (the historical center-crop) or **Blur fill**, which fits the whole frame over a scaled, blurred copy of itself — the standard Shorts / Reels / TikTok look for 16:9 → 9:16 conversion, with no pixels lost and no black bars. Compiles to a `split / scale / boxblur / overlay` filtergraph slotted into the same chain position as the aspect crop; blur radius scales with the canvas so 480p and 4K look alike. Persisted via settings schema v6 (additive migration from v5); the default reproduces the historical crop exactly.
- **`_build_aspect_fill_blur`** in `core/ffmpeg/filters.py` — pure builder with the same defer-to-explicit-crop and invalid-input no-op semantics as `_build_aspect_crop`. Canvas dimensions are forced even for yuv420p.
- **GIF palette options: dither, palette stats mode, loop count.** New "GIF" row in Export Options with three dropdowns, all persisted across launches (settings schema v5, additive migration from v4):
  - **Dither** — Bayer (the previous hardcoded default: patterned retro look, smaller files), Floyd-Steinberg (smoother gradients, the GIPHY look), Sierra (middle ground), or None (flat-color sources like screen recordings compress dramatically better without dithering).
  - **Palette** — Full frame (previous behavior) or Motion (`palettegen=stats_mode=diff`), which weights the palette toward pixels that change between frames — a visible quality win for clips with static backgrounds.
  - **Loop** — Forever (previous behavior), Once, or 2× / 3× / 5×.
  Defaults reproduce the old hardcoded pipeline exactly, so existing users' GIFs are byte-identical until they touch the new controls.
- **`_build_palettegen_filter` / `_build_paletteuse_filter` / `_gif_loop_flag`** in `core/ffmpeg/filters.py` — pure builders with clamping and unknown-value fallbacks, so a hand-edited settings file can't produce a command ffmpeg rejects. `frames_to_gif` grew an optional `options=` param so the screen-record path can use the same knobs.
- **⟳ Update yt-dlp button** on the URL tab's cookies row. A stale extractor is the most common cause of "this video won't download" — the fix is now one click: upgrades via pip on a worker thread and reports the old/new version (with a restart hint when the old module is already loaded). Bundled `.exe` builds get a clear pointer to the releases page instead, since pip can't install into a PyInstaller bundle.
- **Outdated-extractor hint on failures.** When a download error matches known stale-extractor signatures ("Unable to extract...", "Unsupported URL", HTTP 403, nsig failures), the error line appends "yt-dlp may be outdated; try ⟳ Update yt-dlp" so users aren't left guessing.
- **`videokidnapper/utils/ytdlp_update.py`** — version probe (installed vs. PyPI), date-version comparison, frozen-build detection, and the extractor-failure heuristic. All network paths take short timeouts and never raise.
- **Cookies file support in the UI.** The "Cookies from" dropdown grew a **Cookies file…** entry that opens a file picker for a `cookies.txt` export (from extensions like "Get cookies.txt LOCALLY"). The backend always supported cookie files; the UI just never exposed them. The chosen file shows as `file: <name>` in the dropdown, picking a browser or "(no cookies)" clears it, and cancelling the picker reverts cleanly. This is the reliable path on Windows now that Chrome's App-Bound Encryption blocks `--cookies-from-browser`.
- **Drag image overlays anywhere on the frame.** Click and drag any image, logo, sticker, or **animated GIF** overlay on the Trim preview — it moves in lockstep under the cursor and the exported video / GIF renders at the dragged position, not the anchor. Picking a new entry from the Position dropdown (Top Left, Center, …) snaps the overlay back to the anchor so the dropdown label is always truthful. Works the same way text-layer drag already does.
- **Explicit `x` / `y` in the image-layer data.** When either axis is unset (sentinel `-1`), the preview and ffmpeg backend fall back to the anchor; when both are set, they win as source-video pixel coords. `_overlay_position_expr` grew optional `x=` / `y=` params that clamp negatives to 0 so a drag near the edge can't produce an off-canvas overlay.
- **`ImageLayersPanel.set_layer_position(index, x, y)`** and **`VideoPlayer.set_image_position_callback(cb)`** — twin public hooks that mirror the text-drag pair, so any future drag source (pen, gesture, plugin) can drive image positioning without patching widget internals.
- **Paste an image into the video.** `Ctrl+V` on the Trim tab now grabs whatever image is on the clipboard — a screenshot, a "Copy image" from a browser, or a PNG / JPG / WebP / GIF / BMP file copied in Explorer / Finder — and drops it in as a new image overlay. Bitmap data is saved as PNG into the app temp dir; file-path clipboards use the file as-is (so animated GIFs keep their animation). The Image Overlays panel also grows a **📋 Paste from clipboard** button for discoverability, wired to the same path. The URL tab's existing `Ctrl+V` (paste URL text) is unaffected — the shortcut dispatcher routes by active tab.
- **`videokidnapper/utils/clipboard_image.py`** — pure helper `grab_clipboard_image(temp_dir=None)` that never raises: PIL missing, clipboard unreachable (headless Linux without xclip / wl-paste), write-permission denied, non-image file paths — all resolve to `None` so the UI can uniformly toast "no image in clipboard."
- **`ImageLayersPanel.add_layer_from_path(path)`** — public hook so both the clipboard path and any future drag-drop route can pre-populate a new layer's image path without touching widget internals.

### Fixed

- **Export-pipeline bughunt (nine verified bugs, all with regression tests where unit-testable).** An infinite loop in the audio-speed filter builder on non-positive speeds (hung the encode thread — speed is now clamped to 0.1–100×); a drawtext position without a colon aborting the whole encode instead of falling back to bottom-center; both concat loops busy-waiting at 100% CPU without draining ffmpeg's stderr (a chatty encode could fill the pipe buffer and deadlock — replaced with a stderr-draining thread and `wait(timeout=)`, plus the missing `-loglevel error` on `concat_clips`); GIF exports with image overlays double-applying the `eq=` color grade (baked into the intermediate MP4, then re-applied on the GIF pass); a filtergraph ending in a dangling `;` (all overlay layers with invalid timing) being rejected by ffmpeg instead of falling back to `-vf`; `get_video_info()` crashing with a naked `ValueError` on "N/A" durations (image/HLS inputs) instead of routing through the `ProbeError` funnel; and a console-window flash on probe calls under Windows.
- **Playback:** starting playback no longer fires a spurious `on_finished("stopped")` callback to the UI the instant it begins, and the sounddevice output stream is torn down at natural end-of-clip instead of leaking.
- **Stale thumbnail strip:** the cache key now includes duration and thumb count, so regenerating the strip for a different trim range can't return thumbnails from the previous range.
- **Downloads now retry transient network failures and resume partial files.** `download_video` wraps yt-dlp in a bounded retry loop (3 attempts, 2s/4s backoff) that triggers only on transient signatures — timeouts, connection resets, HTTP 429/5xx, DNS hiccups — never on permanent failures like private videos or unsupported URLs. `continuedl` is enabled so each retry resumes the partial download instead of starting over; a mid-backoff cancel takes effect immediately.
- **Raw "Could not copy Chrome cookie database" errors replaced with an actionable message.** Cookie-read failures (database locked by a running browser, DPAPI / App-Bound decryption failures) now explain the three escape routes up front: close the browser fully and retry, switch the dropdown to firefox, or use a cookies file. The URL tab's error line also shows up to 160 characters (was 80) so hints like this survive truncation.
- **Preview rendered translucent text elements as opaque.** PIL's `ImageDraw` overwrites pixels rather than alpha-blending, so the subtitle background box (`black@0.6`) and the Watermark preset's `white@0.5` text previewed fully opaque while exporting translucent — a real preview/export divergence. Text layers now render per-layer on a transparent scratch image that is alpha-composited onto the frame, so preview translucency finally matches the export.
- **Race-prone GIF palette temp files.** `trim_to_gif` / `frames_to_gif` reserved palette paths with the deprecated `tempfile.mktemp`, which only reserves a *name* — two concurrent GIF exports (reachable since the Batch Export tab) could collide on the same palette file. Now uses `mkstemp` (atomic creation) and `try/finally` cleanup, so a failed or cancelled encode can no longer leave orphan palette PNGs or intermediate MP4s behind.
- **Theme toggle felt broken.** Clicking the ☀ / ☾ chip in the header used to silently save the new theme and emit a status-bar toast with "restart to apply" — easy to miss, and the app didn't visibly re-theme, so the button felt dead. Now clicking pops a small "Theme set to X. Restart now?" dialog with **Restart now** / **Later**. Picking Restart cleanly relaunches the process (dev `python main.py`, `python -m videokidnapper`, and PyInstaller `.exe` all handled). The button icon also flips immediately on click — visual confirmation the preference saved, even if you pick Later.

### Tests

- 416 tests, including new regression coverage for the export-pipeline and playback fixes above.

## [1.2.0] — 2026-04-18

### Added

- **Batch Export polish: right-click, per-row platform override, persistence.** Three deferred follow-ups from the Batch Export tab in one pass.
  - **Right-click context menu** on every batch row — Reveal output in Explorer (disabled until the job finishes), Open source folder, Reset status to queued, Remove from queue. The existing `✕` button stays as a one-click remove; the menu adds discoverability for everything else.
  - **Per-row platform override.** Each row now has its own Platform dropdown alongside the status. Default **Inherit** uses the batch-wide Quality + aspect; any other choice (YouTube Shorts, Instagram Post, Discord 8 MB, …) flips quality + aspect just for that file. Format stays batch-wide so the pre-displayed output path never becomes a lie.
  - **Persisted queue.** The queue, per-row overrides, and terminal statuses (done / failed / cancelled) now survive app restarts. A partial run that gets force-quit mid-encode comes back with the still-running row normalised to queued (so it re-runs cleanly) and everything downstream still queued — nothing is silently lost.
- **Settings schema v4** (additive migration from v3) — new `batch_jobs` key holds the serialised queue. Empty by default, so existing users see no behaviour change until they use the Batch Export tab.
- **`BatchJob.to_dict` / `BatchJob.from_dict`** — round-trip serialisation with two guards baked in: required-path validation (a malformed row raises `ValueError` so restore can drop it instead of crashing the tab), and in-flight status normalisation (a persisted `processing` status loads back as `queued`, since "processing at shutdown" is always a lie).
- **`extend_batch_jobs()`** in `utils/batch.py` — re-entrant planner that preserves per-row state (status, error, `platform_override`) on rows already in the queue, while still deduplicating and collision-checking new inputs. `plan_batch_jobs` is now a thin wrapper over it.
- **⎆ Batch Export tab.** New tab that targets the "I already have 10 local files and want to recompress / reformat / resize them all with the same settings" workflow — podcasts, stream exports, lecture recordings. Add files via the button or drag-drop, pick shared Quality + Export Options (aspect, speed, color grade, HW encoder all propagate from the Trim tab's settings), hit Start. Jobs run sequentially in a background thread with per-row live status (queued / running + %  / done / failed / cancelled), a Stop button that interrupts cleanly, and an empty-state prompt when the queue is cleared. Output filenames preserve the source stem (`podcast_ep5.mov` → `podcast_ep5_batch.mp4`) with numeric suffixes on collision.
- **`videokidnapper/utils/batch.py`** — pure helpers (`plan_batch_jobs`, `plan_output_path`, `summarise`, `BatchJob` dataclass, status constants). Fully unit-tested without a Tk root so planner regressions can't hide behind widget code.
- **Keyboard shortcuts overlay (`?` key).** Press `?` anywhere in the app — or click the new `⌨` header chip — to open a categorized cheat sheet listing every advertised binding (playback, trim, edit, file & export, help). The binding registry (`videokidnapper/ui/shortcuts_dialog.py`) is a single source of truth; a drift-check test cross-references it against the actual `bind_all` calls in `app.py` so the overlay never lies about what the app supports. Esc or a second `?` closes the dialog. `?` inside a text entry still types a literal `?`, so captions aren't affected.
- **`⌨` header chip** — discoverable second entry-point alongside the existing Setup and Theme chips.
- **Platform export presets.** New **Platform** dropdown in the Trim tab's export row with 13 entries — YouTube 1080p / Shorts, Instagram Reel / Post / Story, TikTok, Twitter / X, Bluesky, Discord 8 MB / 25 MB, Slack GIF, Web Embed, plus **Custom** (no-op). Picking a preset snaps Quality + Format + aspect ratio in one click; editing any of those three fields afterwards reverts the label to Custom so the dropdown never claims a preset the user has deviated from. Preset choice persists across launches via the new `platform_preset` settings key.
- **`videokidnapper/ui/platform_presets.py`** — single source of truth for the preset registry, consumed by the trim tab dropdown and validated by tests that every entry resolves to valid Quality / Format / aspect values.
- **`ExportOptionsPanel.set_aspect(value)`** — public hook so the Platform dropdown can drive the aspect ratio without forcing users to open the collapsed Export Options panel.
- **Undo / redo (Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z)** across the whole editor — text-layer add / remove / reorder / edit, crop rectangle, trim range, queued ranges. 50-step history; debounced 350ms so a typed sentence collapses to one undo step instead of one-per-keystroke. Ctrl+Z inside a text entry still performs field-level undo (Tk handles that natively).
- **Thumbnail strip** above the waveform — 32 downscaled frames extracted in a background thread, rendered as a scrubbable strip. Click any thumb to move the trim start; the current range is outlined with an accent border and dimmed outside. Thumbs share the same LRU cache as the main preview so a second load of the same video is instant.
- **Snap-to-guides when dragging text layers** — the dragged layer now snaps to frame center-X / center-Y, the padded frame edges (same 20-px margin the Top-Left / Bottom-Right presets use), and to every edge + center of every other text layer. Snap threshold is 8 source-pixels; dashed accent guide lines render while a snap is active and clear on release. Axes snap independently, so a drag can align horizontally without locking vertically.
- **Color grade controls** in Export Options — four sliders (**Brightness**, **Contrast**, **Saturation**, **Gamma**) compile to an ffmpeg `eq=` filter that runs after the geometric ops (crop/rotate) and before speed/drawtext. Out-of-range values are clamped before the filter string is built so a hand-edited settings file can't produce a command ffmpeg rejects. A **Reset** button snaps all four back to neutral. Neutral values (all at default within 0.001) compile to no filter at all — no per-pixel pass on the "no color tweak" path.
- **Transitions between queued ranges.** Multi-range + Concat now supports four options instead of just cut: **Cut** (existing fast lossless path), **Crossfade** (xfade `dissolve`), **Fade to black** (xfade `fadeblack`), **Fade to white** (xfade `fadewhite`). Transition duration picker: 0.25s / 0.5s / 1s / 1.5s. Elevates multi-range trimming from "export N files + stitch" to "make a compilation".
- **`concat_clips_with_transition()`** in `ffmpeg_backend.py` — drop-in super-set of the existing `concat_clips`. `transition="cut"` preserves the lossless concat-demuxer path; anything else builds a `filter_complex` with `xfade` for video + chained `acrossfade` for audio.
- **Settings schema v3** (additive migration from v2) — persists color-grade slider state (`color_brightness`, `color_contrast`, `color_saturation`, `color_gamma`) and concat-transition settings (`concat_transition`, `concat_transition_duration`).
- **Plugin system.** Third-party plugins can now extend VideoKidnapper via Python's standard `entry_points` mechanism. A plugin is a regular pip-installable package that declares itself under the `videokidnapper.plugins` entry-point group; VideoKidnapper discovers it at startup, instantiates the class, and calls `on_app_ready(app)`. From that hook a plugin can call `app.register_tab(display_name, factory, glyph="◆")` to add new tabs, log to `app.debug_tab`, post to `app.status_bar`, or read any documented app state. One broken plugin never kills the app — load-time and `on_app_ready` exceptions are captured and reported in the Debug tab. Plugins may also declare `min_app_version` / `max_app_version` and incompatible plugins are skipped with a clear reason.
- **`videokidnapper.plugins` subpackage** — `Plugin` base class, entry-point-based `discover_plugins()` loader exposed via the package root.
- **`app.register_tab(display_name, factory, glyph=...)`** — stable plugin API for adding a tab.
- **`app.plugins`** — list of `DiscoveredPlugin` namedtuples for introspection.
- **Example plugin** at `examples/plugins/videokidnapper_hello/` + developer docs at `docs/PLUGINS.md`. Plugins are free to adopt any license (MIT, GPL, proprietary) — the entry-point mechanism is packaging-level, not source-level, so Apache-2.0 doesn't infect.
- **Real-time in-app video + audio playback.** The Play button now decodes the video through a persistent `imageio-ffmpeg` subprocess and streams the audio track as PCM through `sounddevice`, synced to an audio-mastered clock. Replaces the previous 8-fps frame-scrub loop that had no sound (which is why the "Play in System Player" workaround existed). Optional deps — the core install is untouched, and users who skip the extras automatically get the old scrub behavior as a graceful fallback.
- **`videokidnapper/core/playback.py`** — new module with `AudioVideoPlayer` (threaded audio + video decode with audio-as-master sync), `AudioClock` (unit-testable sync math isolated from I/O), and `is_available()` (checks the three optional deps: `imageio-ffmpeg`, `sounddevice`, `numpy`). Silent clips fall back to a `time.monotonic()` clock so video never stalls waiting for audio that doesn't exist.
- **PyPI package.** `pip install videokidnapper` (core) or `pip install "videokidnapper[dnd]"` (+ drag-and-drop) now works. Installs a `videokidnapper` console script that launches the GUI (or the CLI with any flag). FFmpeg is still an external prereq — the in-app **⚙ Setup** dialog handles portable install on Windows.
- **Standalone Windows `.exe`** — tag-push builds a one-file PyInstaller executable via a new `.github/workflows/installer.yml`. Users download `VideoKidnapper.exe` from the release page, double-click, done — no Python install required. FFmpeg is still an external prereq; the in-app Setup dialog handles it on first run.
- **`packaging/videokidnapper.spec`** — PyInstaller spec file with `collect_all` calls for `customtkinter` and `tkinterdnd2` (so their package data — theme JSON, native TCL resources — is bundled correctly), `yt_dlp.extractor` as an explicit hidden import, and `matplotlib` / `pandas` / `IPython` excludes to keep the binary under ~40 MB.
- **Manual `workflow_dispatch` trigger** on the installer workflow — maintainers can rebuild the installer for an existing tag without re-tagging (useful after a PyInstaller version bump).
- **Proper Windows installer via Inno Setup.** Tag pushes now build **both** `VideoKidnapper.exe` (the portable PyInstaller binary) **and** `VideoKidnapper-Setup-X.Y.Z.exe` (an Inno Setup 6.x wizard that adds a Start Menu shortcut, registers in Programs & Features, and handles uninstall cleanly). The installer defaults to per-user install (no admin prompt) with an opt-in machine-wide option; desktop shortcut is off by default; user settings (`~/.videokidnapper_settings.json`) survive uninstall so a reinstall picks up where the user left off. Both files attach to the GitHub Release; the portable is still offered for users who want a no-install download.
- **`packaging/inno-setup/videokidnapper.iss`** — the Inno Setup script. Uses a permanent `AppId` GUID so upgrades detect previous installs correctly. `x64compatible` architecture restriction (Inno Setup 6.x+).
- **🗣 Auto-captions via Whisper.** New button in the Trim tab runs [faster-whisper](https://github.com/guillaumekln/faster-whisper) over the current trim range and imports the result through the existing SRT → text-layers pipeline. Captioned clips are ready to export instantly. Model size is pickable (tiny / base / small / medium / large) in a small dialog.
- **`videokidnapper/core/whisper_captions.py`** — pure module: audio extraction via ffmpeg at the correct 16 kHz mono s16 format, segment → SRT-dict conversion (tested independently of the model), and a threaded transcribe entry point with progress + cancellation. Auto-captions feed the same layer importer as `parse_srt_file`, so the downstream UI code is unchanged.
- **Optional dep: `faster-whisper`.** Added to `requirements.txt` under a commented "Optional" block. The button checks `is_available()` at click time and shows a `pip install faster-whisper` hint when missing — nothing else in the app changes.
- **Image / logo overlay track.** New collapsible **Image Overlays** panel on the Trim tab. Each layer carries a file path (PNG / JPG / WebP / GIF / BMP), a position anchor (7 presets matching the text anchors), a scale slider (5–100% of image width), an opacity slider (0–100%), and a start/end timing slider. Great for watermarks, reaction stickers, brand bugs. Mirrors `TextLayersPanel`'s pattern so add/remove/timing feel consistent.
- **`_build_image_overlay_chain()`** in `ffmpeg_backend.py` — produces the per-layer `format → scale → colorchannelmixer → overlay` chain as a filter_complex string. Clamps out-of-range inputs (scale/opacity/timing) so corrupt settings can't break the encode. Zero-duration layers are silently dropped.
- **`trim_to_video` now accepts `image_layers=`.** When any are present, the command switches from `-vf <chain>` to `-filter_complex [0:v]<chain>[vbase];…[ov]overlay=…` with one `-loop 1 -i <image>` per layer. Existing encodes with no image overlays are unchanged.
- **Integration test that actually runs ffmpeg** (`tests/test_integration_ffmpeg.py`). Builds a tiny 1-second synthetic source via lavfi (`color` + `sine`), probes it with `get_video_info`, then runs the full `trim_to_video` path with a text overlay and encoder pinned to libx264. Catches wiring regressions — argument ordering, stream mapping, filter-graph composition — that the pure-function unit tests can't see. Skips automatically when ffmpeg isn't on PATH; CI installs it (Ubuntu: apt, Windows: choco) so it always runs there.
- **Type hints** on the pure-function utility modules — `utils/time_format.py`, `utils/ffmpeg_escape.py`, `utils/file_naming.py`, `utils/size_estimator.py`. Every function that's imported by more than one caller now has a typed signature. Makes the API intent legible without an mypy pass.
- **mypy in CI (opt-in allowlist).** New `mypy.ini` at repo root uses `strict = true` as the default but opts every module out via `ignore_errors = true`, then overrides specific typed modules back into strict mode. Currently typed: `config.PRESETS` (TypedDict), `utils/time_format`, `utils/ffmpeg_escape`, `utils/file_naming`, `utils/size_estimator`, `utils/undo`, `utils/snap`. New modules inherit the strict default. `mypy` is a separate CI job from `ruff` and `test` so a type-check regression doesn't block other signals.
- **`config.Preset` TypedDict** — replaces the bare `Dict[str, Dict[str, object]]` that made `preset["width"]` un-indexable. Now narrows to `Optional[int]` at every call site.
- **Full type signatures** on `utils/undo.py` (every method, including the generic `Snapshot = Any` alias) and `utils/snap.py` (including the `BBox` tuple type alias). Both pass `mypy --strict`.
- **`.github/workflows/release.yml`** — tag push matching `v*.*.*` builds an sdist + wheel, publishes to PyPI via Trusted Publishing (OIDC — no API token in repo secrets), and attaches the same artifacts to the GitHub Release. Tag→version mismatch fails the build before publish, so a mis-tagged release can't ship.
- **`--version` CLI flag** — `videokidnapper --version` prints the installed version.
- **`ProbeError` exception** in `ffmpeg_backend.py` — narrow, catchable type for ffprobe failures that still deserve user-facing surfacing.
- **`keyboard_paste_url()` on `UrlTab`** — dispatched by the new Ctrl+V binding.
- **`_WRITE_LOCK` in `utils/settings.py`** — module-level lock guarding every read-modify-write path.

### Changed

- **Status-bar hint** now mentions Ctrl+Z / Ctrl+Y alongside the existing shortcuts.
- **`VideoPlayer.play()`** branches at call time: if `playback.is_available()` the threaded A/V player runs; otherwise the original scrub loop does. `stop()` handles both modes uniformly so keyboard nudges, slider moves, and the Stop button work identically regardless of which path started playback.
- **`requirements.txt`** documents the three optional playback deps under a commented "Optional" block; core dependency list unchanged.
- **README** Highlights reflect the real-time A/V playback; "Play in System Player" stays listed as a fallback rather than the only audio-sync option.
- **`videokidnapper/__init__.py` is now the single source of truth for version.** `config.APP_VERSION` re-exports `__version__`, and `pyproject.toml` uses `tool.setuptools.dynamic` to read the same attribute — one bump, everything agrees.
- **`main()` moved from repo-root `main.py` into `videokidnapper/cli.py`** so it's importable as a package attribute (required by the console-script entry point). Root `main.py` stays as a thin shim — `python main.py …` from a clone still works unchanged.
- **README install section** documents the PyPI path as option A and keeps the clone-based path as option B.
- **CI installs ffmpeg** on both Ubuntu and Windows runners so the new integration test has a real binary to invoke. Previously CI relied on unit tests that mocked `subprocess.run` — this fills the coverage gap.

### Fixed

- **ffprobe crash on bad / truncated files.** `get_video_info` used to call `json.loads(result.stdout)` with no try/except and no return-code check — a corrupt file, a killed ffprobe, or a missing binary raised an uncaught `JSONDecodeError` / `FileNotFoundError` into the Tk event loop. Now wrapped in a new `ProbeError` with a human-readable reason for every failure mode (bad output, non-zero exit, timeout, binary not on PATH); callers already catch the old generic-Exception path so this is wire-compatible.
- **UI freeze on stalled URLs.** `get_video_info_from_url` invoked `yt_dlp.YoutubeDL.extract_info` with no timeout — a stalled CDN could hang the caller indefinitely. Now runs on a worker thread with a soft 20-second timeout (caller-overridable), returning `{"error": "timed out after Ns"}` instead of hanging. Also sets yt-dlp's own `socket_timeout` to half the outer timeout so individual network reads don't stretch past our bound.
- **Settings file corruption under concurrent writes.** `~/.videokidnapper_settings.json` was written with a plain `open(..., "w") + json.dump` — two exports finishing simultaneously could interleave read-modify-write cycles and one would clobber the other's update (regularly observed as "lost history entry after batch download"). The write path now holds an in-process lock across the full read-modify-write and writes via tempfile + `os.replace` for atomicity at the filesystem level. `add_history_entry` is locked too so batch-download history survives concurrent exports.
- **Ctrl+V paste-URL shortcut was documented but not wired.** README + URL-tab placeholder told users Ctrl+V pastes into the URL field, but no binding existed. Now actually works: Ctrl+V outside of an entry pastes the clipboard into the URL entry and triggers the platform-detect chip; Ctrl+V inside an entry keeps native text-field paste (via the existing entry-focus guard).
- **Version drift:** `videokidnapper/__init__.py` had `__version__ = "1.0.0"` while `config.APP_VERSION` was `"1.1.0"`. Both now resolve to `"1.1.0"`.

### Notes

- **Standalone Windows `.exe` is not yet a full installer.** Tag-push produces a one-file PyInstaller binary via `.github/workflows/installer.yml` — 80% solution. A true installer (Inno Setup / WiX with Start Menu entries and uninstall) is a follow-up PR.
- **Code signing** is intentionally left out. Unsigned `.exe`s trigger SmartScreen warnings; addressing that needs an EV cert, which costs money and maintainer setup. Follow-up once the release cadence is established.
- **faster-whisper over openai-whisper:** ~4× faster CPU inference (CTranslate2 backend), no torch / CUDA requirement, same model quality. MIT licensed. Models download on first use into `~/.cache/huggingface`.
- **Auto-captions scope:** transcription only. Translation, speaker diarization, and word-level timestamps are post-MVP.
- **Image overlays: MP4 export only in this PR.** GIF pipeline goes through `palettegen`/`paletteuse` and plumbing filter_complex through that path is more involved than it's worth for the MVP. A follow-up can add GIF support.
- **Image overlays: no live preview yet.** The overlay appears in the exported file; rendering it on the frame-scrub preview is a separate PR.
- **Image overlays MVP: 7 preset anchors, no custom drag.** Drag-to-position is a natural follow-up that would reuse the text-layer drag machinery.

### Changed

- **Image overlays now live-preview** on the scrub canvas. ``VideoPlayer`` grew a ``set_image_layers_provider`` hook (mirrors ``set_text_layers_provider``) and a ``_apply_image_overlay`` pass that composites PNGs onto the source-sized frame using PIL's ``alpha_composite``. Loaded files are memoized by path so scrubbing through frames doesn't re-read from disk. Ordering matches export: image overlays render on top of text overlays.
- **Image overlays now work for GIF export.** ``trim_to_gif`` accepts ``image_layers=``; when any are present, it encodes an intermediate MP4 (via ``trim_to_video``, which already threads filter_complex) and then palette-passes that. Costs one extra libx264 encode but keeps the palettegen/paletteuse plumbing untouched. Quality loss is dominated by the palette reduction anyway.

## [1.1.0] — 2026-04-18

### Changed

- **License: relicensed from GPL-3.0 to Apache License 2.0.** Releases tagged at or before `v1.0.0` remain available under GPL-3.0; Apache-2.0 applies to `v1.1.0` and every later commit on `main`. Motivation: permissive licensing is better aligned with the project's goals of broad adoption, corporate-friendly use, and the option of layering proprietary services or premium features on top in the future without copyleft friction.

### Fixed

- **Drag-to-position drift under preset scaling.** The video filter chain was reordered from `crop → rotate → scale → speed → drawtext` to `aspect-crop → crop → rotate → speed → drawtext → scale`, so custom text positions (and fontsize) are now interpreted in source-frame pixels and render at exactly the location the preview shows. Previously, a drag to `(960, 540)` on a 1080p source with the Medium preset landed at pixel `960` of a 720-wide export — well past the right edge.

### Added

- **Click-and-drag text positioning** on the preview canvas. Hover a text layer to see a move cursor, drag to reposition. A new **Custom (drag)** entry in the position dropdown activates automatically when you drag; picking any preset snaps the layer back to that anchor.

## [1.0.0] — 2026-04-18

First public release. The overhaul that turned the project from a YouTube-only GIF maker into a multi-platform clip studio.

### Added

- **Multi-platform URL downloads** — YouTube, Instagram, Bluesky, Twitter/X, Reddit, Facebook via yt-dlp with platform-aware format selectors and cookies-from-browser for private content.
- **Share-to-platform panel** in the Export dialog — copies the exported file to the clipboard and opens the platform's compose page, prefilling the caption on X, Reddit, and Facebook.
- **Setup dialog** — feature-driven prerequisites checklist with auto-install for FFmpeg portable + pip packages, plus an elevated-terminal fallback that opens PowerShell / Terminal / gnome-terminal with the right install commands.
- **Screen recording** — `mss`-based capture that drops the recording straight into the trim workflow.
- **Batch URL queue** — paste many URLs, download sequentially, pick one to edit.
- **Multi-range trimming** — queue N clips, export individually or concatenate via ffmpeg's concat demuxer.
- **SRT / VTT import** — auto-populates time-synced text layers from a subtitle file.
- **Crop overlay** — click-drag on the preview canvas, clamped to video bounds, cleared on new video load.
- **Aspect presets** — 1:1, 9:16, 16:9, 4:5, 3:4 via center-crop.
- **Hardware encoder auto-probe** — NVENC, QSV, VideoToolbox, AMF detected and tested with a micro-encode; falls back to libx264 when the probe fails (covers "NVENC listed but no NVIDIA GPU" case).
- **Live waveform** above the timeline with selection highlight.
- **Live text-layer preview** on the canvas — matches ffmpeg's export proportionally (text rendered at source resolution, then the whole composite resized).
- **History tab** — most recent 25 exports with Open / Reveal / size.
- **Play in System Player** — audio-synced playback in the default OS player.
- **Drag-and-drop** video files onto the preview (requires `tkinterdnd2`).
- **Keyboard shortcuts** — Space / K play, J / L ±1s, I / O mark in-out, Ctrl+E export, Ctrl+O open.
- **CLI mode** — `python main.py --url … --start 10 --end 25 --format GIF`.
- **Light + dark themes**, GitHub update check, auto-update chip in header, global exception handler that routes uncaught errors into the Debug tab.
- **Text layer reorder / duplicate / fade / custom color picker**.
- **Rough output size estimate** next to the Export button.
- **Settings persistence** with JSON schema migration.
- **Debug tab** with color-coded INFO / WARN / ERROR levels and ffmpeg stderr capture.
- Project docs: README with screenshots of every tab, CONTRIBUTING.md, SECURITY.md, NOTICE.md.
- Repo infra: GitHub Actions CI (Ubuntu + Windows × Python 3.11 / 3.12 + Ruff), Dependabot, issue and PR templates, maintainer setup checklist.

### Changed

- Tabs (Trim + URL Download) are now `CTkScrollableFrame`-based so the Export button never clips on small windows.
- Minimum window size lowered from 800×600 to 680×480.
- Collapsible panels (Text Layers, Queued Ranges, Export Options, Batch Download) auto-collapse when empty, auto-expand on first content, and remember manual collapses.
- Preview frame cache is now an LRU capped at 240 entries — no more unbounded growth during long sessions.
- Full design-token rewrite — every widget reads from `ui/theme.py` so dark/light switching is a config change, not a repaint.

### Security

- **drawtext / filter-graph escaping** — user text, filenames, and font paths all flow through `utils/ffmpeg_escape.py`. Closes a filter-graph injection path where special characters (`:`, `\`, `;`, `[`, `]`, `'`, etc.) could break out of the filter spec.
- **Crop rect clamping** — out-of-bounds rects now return no filter instead of crashing ffmpeg.
- **Global exception handler** keeps the app alive on uncaught errors and surfaces the traceback in the Debug tab rather than killing the event loop silently.
- **Settings schema migration** tracks a `_version` key so future key renames don't corrupt existing user preferences.

### Fixed

- Export failures no longer disappear silently — ffmpeg's stderr tail is logged to the Debug tab with the real error message.
- Stale crop rect from a previous video no longer applies to the next load.
- `tkinterdnd2` integration no longer causes infinite recursion during Tk root init.
- `python main.py --help` no longer crashes (any argv now routes to argparse, bare launch opens the GUI).
- GIF files can now be dragged in as input; supported extensions extended to `.m4v / .mpeg / .mpg / .ts / .mts / .3gp`.
- Preview text size matches export output regardless of source resolution or preset scaling.

### Tests

- 124 tests covering URL platform detection, share-intent URL construction, ffmpeg filter math (crop clamping, aspect-crop, fade-alpha expression, hardware encoder picking and probing), settings persistence + schema migration, SRT parser, size estimator, LRU cache, and the DnD payload parser.

[1.8.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.8.0
[1.7.4]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.7.4
[1.7.3]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.7.3
[1.7.2]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.7.2
[1.7.1]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.7.1
[1.7.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.7.0
[1.6.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.6.0
[1.5.1]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.5.1
[1.5.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.5.0
[1.4.1]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.4.1
[1.4.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.4.0
[1.3.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.3.0
[1.2.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.2.0
[1.1.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.1.0
[1.0.0]: https://github.com/AES256Afro/VideoKidnapper/releases/tag/v1.0.0
