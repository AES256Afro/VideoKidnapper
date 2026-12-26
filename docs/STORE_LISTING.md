# Store listing copy

Canonical marketing copy for the Microsoft Store, GitHub, and the
website. Keep these in sync when features change. Plain English, feature
first, no em dashes. Every line is something the app actually does.

---

## Microsoft Store

### Short description (Store field: "Description" summary / ~200 chars)

Grab a video from the web, trim it to the exact moment, add captions, and export a clean GIF or MP4. Everything runs on your PC. No watermark, no account, no upload.

### Description (Store field: "Description" body)

Paste in the body of the Store listing's Description field:

```
VideoKidnapper pulls videos off the web, cuts them down, and exports clean GIFs or MP4s. Everything happens on your own machine. Nothing uploads, nothing is watermarked, and there is no account to create.

Three clear steps
Import brings a clip in, Edit is where you trim, caption, crop and color it, and Export makes the file. Edit fits on one screen with no scrolling: your media, the preview, an Inspector for whatever you selected, and a track timeline underneath.

Get the video
Paste a link from YouTube, Instagram, X, Reddit, Bluesky, or Facebook, plus 1,000+ other sites yt-dlp supports. Press Ctrl+V from anywhere in the app to start. Queue a list of links and grab them in one batch. VideoKidnapper can read your browser cookies when a private or age-gated video needs a login.

Trim to the exact moment
Work on a frame-accurate track timeline with a filmstrip and a waveform. Save several cuts from one video and export them separately or stitch them together with transitions. Drag a caption or overlay on the timeline to move it in time, or drag its edge to retime it.

Add captions that look right
Style text with an outline, a shadow, bold or italic, and multiple lines. The preview matches the exported frame exactly, so there is no guesswork. Auto-caption speech with Whisper, or import an .srt or .vtt file for time-synced captions.

Make captions follow the action
Pin a caption to a moving subject and it tracks them across the frame, the way the popular click for more memes do. Drag to set the path yourself, or click Auto-track and let VideoKidnapper follow the subject for you. The preview matches the export the whole way through.

Add overlays
Drop logos, watermarks, and sticker or GIF overlays anywhere on the frame, each with its own size, opacity, and timing. Paste an image straight from the clipboard.

Export for the platform
Every export setting is on one page: platform presets, format, quality, the save folder, file names, and joining cuts, with a summary of exactly what you will get, including a file size measured from a sample of your clip. Quality is the size you expect, 480p, 720p, 1080p, or the source size. Set the frame rate and the compression on their own, so a clip can drop to 10 fps without the picture getting rougher. Tune GIFs with color count, dither, palette, and loop controls, or export MP4s with hardware encoding when your GPU supports it. Reframe 16:9 into 9:16 for Shorts, Reels, and TikTok with a blurred-background fill instead of black bars. Speed, rotate, mute, audio-only, and color adjustments are all built in, and the preview shows the color you will export.

More
Record your screen straight into the editor. Choose from five looks, from a clean light Studio theme to Graphite dark. Free and open source. FFmpeg is included.
```

### What's new in this version (Store field: "What's new in this version")

User-facing changes only, no repo/doc housekeeping. Update this each
release (the Store allows 1,500 characters). For 1.10.1, a small fix that
follows 1.10.0 by a few days, so it keeps the 1.10.0 points:

```
- Fixed in 1.10.1: Restart now, after you pick a new look, opens a complete copy of the app. Before, the reopened app could lose some of its files while it ran.
- New: fit to a size. Pick "at most 10 MB" and every file comes out at or under it, with the frame size, frame rate and compression chosen to fit. The Discord presets use it, at Discord's current 10 MB and 50 MB limits.
- New: set the resolution, frame rate and compression apart from Quality. Drop a clip to 10 fps without the picture getting rougher. Save the whole page as your own preset.
- The finished export shows its real size and has Copy file, to paste straight into Discord or Slack.
- Exports match the preview. Quality is the frame's short side (480p, 720p, 1080p, or the source size), so a 1080p clip at High comes out 1920x1080, and MP4s keep the source frame rate.
- The size shown before you export is measured from a sample of your clip.
- Captions start at a size that suits the video, and their outlines and shadows scale with it.
- Everything happens in one window. Saving, exporting, setup and the shortcuts list no longer open popups.
- Easier trimming: bold handles you can grab, the parts being cut are faded, and the arrow keys step exactly one frame.
- Pressing Play no longer opens a black console window, and typing in a caption no longer triggers shortcuts.
- About 85 more fixes to exports, joins, batch export, projects and screen recordings.
```

### Product features (Store field: "Product features", one per line)

Paste these one per line into the Store's "Product features" list. The
Store caps this at 20 lines, so adding one means merging or dropping
one.

```
Download from YouTube, Instagram, X, Reddit, Bluesky, Facebook, and 1,000+ more sites
Paste a link or press Ctrl+V from anywhere to start, or batch a whole list of links
Reads browser cookies for private and age-gated videos
Three clear steps, Import, Edit, Export, with all of editing on one screen
Frame-accurate track timeline with a filmstrip and waveform
Save multiple cuts, reorder them, and export separately or stitched together
Captions with outline, shadow, bold, italic, and multiple lines
Preview matches the exported frame exactly, color included
Motion-tracked captions that follow a moving subject across the frame
One-click Auto-track, or set the caption's motion path by hand
Whisper auto-captions and .srt / .vtt import
Logo, watermark, and sticker overlays placed anywhere, or pasted from the clipboard
Animated GIF, APNG, and WebP stickers that loop on the video
Fit an export to a size limit, with resolution, frame rate and compression set apart from quality
Hardware-encoded MP4 export with time remaining shown while it runs
Reframe 16:9 to 9:16 for Shorts, Reels, and TikTok with a blurred-background fill
Speed, rotate, mute, audio-only, and color adjustment
Exports named after the video, with a choice of naming styles
Five looks: Studio, Graphite, Cream retro tech, Fallout, and Retro
Runs fully offline, free and open source, no account, no watermark, FFmpeg included
```

---

## Website / GitHub

### Tagline (one line)

Grab a video from the web, cut the part you want, caption it, and export a GIF or MP4. No watermark, no account, no upload.

### Feature bullets

```
Three steps, Import, Edit, Export, with all of editing on one screen and no scrolling.
Download from YouTube, Instagram, X, Reddit, Bluesky, Facebook, and 1,000+ sites. Paste a link or Ctrl+V from anywhere.
Frame-accurate track timeline. Save multiple cuts and export them separately or stitched.
Captions with outline, shadow, bold, and multiple lines. The preview matches the export exactly.
Motion-tracked captions that follow a moving subject. Drag the path or one-click Auto-track.
Whisper auto-captions and .srt / .vtt import.
Logo, watermark, and sticker or GIF overlays. Drag anywhere, or paste from the clipboard.
Fit an export to a size limit, such as 10 MB for Discord, or set resolution, frame rate and compression yourself.
GIF tuning (dither, palette, loop) and hardware-encoded MP4s.
Reframe 16:9 to 9:16 for Shorts, Reels, and TikTok with a blurred-background fill.
Built-in screen recording.
Runs fully offline. No upload, no account, no watermark. Open source, FFmpeg included.
```
