# Store listing copy

The text for the Microsoft Store listing, and the short copy for GitHub
and the website. Keep it in step with the app: every line has to be
something the Store build does. Plain English, feature first, no em
dashes. `docs/STORE_UPDATE_GUIDE.md` says where each block goes.

Limits Partner Center enforces: description 10,000 characters, What's new
1,500, product features 20 lines of up to 200 characters each.

---

## Microsoft Store

### Short description (Store field: "Short description")

```
Cut part of a video into a GIF, MP4 or MP3, add captions and stickers, and size it for Discord, TikTok, Reels, Shorts or X. Download clips from a link or open your own. Runs on your PC: no account, no upload, no watermark.
```

### Description (Store field: "Description")

```
VideoKidnapper turns part of a video into a GIF, MP4 or MP3. Bring in a clip from a link, a file or a screen recording, cut out the part you want, add captions or stickers, and export it sized for where it is going. Everything runs on your PC. There is no account, no upload and no watermark.

Bring in a video
Paste a link from YouTube, Instagram, X, Reddit, Bluesky, Facebook or one of the many other sites yt-dlp supports, or press Ctrl+V anywhere in the app. Download a list of links in one go. For private or age-restricted videos, VideoKidnapper can use your browser's login. You can also open a file, drop one on the preview, or record your screen.

Cut it
Mark the start and end on a timeline with a filmstrip and the audio waveform; the arrow keys step one frame at a time. Save several parts of the same video and export them as separate files, or join them with a cut, a crossfade or a fade. Change the speed, rotate, crop by hand or mute.

Add text and images
Captions with any installed font, outline, shadow, a background box, bold, italic and several lines. Long captions wrap to fit the frame. Import .srt and .vtt subtitle files. Make a caption follow a moving subject by dragging it along a path, or pick the subject and let the built-in tracker follow it. Add logos, watermarks and stickers, including animated GIF, APNG and WebP, each with its own size, opacity and timing, or paste a copied image. The preview shows the frame the export will produce, so what you place is where it ends up.

Export it
Presets for YouTube, Shorts, Instagram Reels, Posts and Stories, TikTok, X, Bluesky, Discord (8 MB and 25 MB), Slack and web embeds set the format, quality and frame shape in one click. Reframe 16:9 video to 9:16, 1:1, 4:5 or 3:4 by cropping the centre or by fitting it over a blurred copy of itself. Before you export, the app encodes three short samples of your clip and shows the measured file size, and the Discord presets warn when a file will be too big. Set the GIF dither, palette and loop count. MP4s use your graphics card's encoder when there is one. Adjust brightness, contrast, saturation and gamma; HDR phone video is converted to standard colour. Exports are named after the video.

Keep your work
Save a project with the video, the saved parts, captions, stickers and export settings. Unsaved work is recovered after a crash. Undo and redo, a history of your exports, and five colour themes.

FFmpeg is included. VideoKidnapper is free and open source under the Apache 2.0 licence.
```

### What's new in this version (Store field: "What's new in this version")

User-facing changes since the version live in the Store. The Store is on
1.9.1, so this covers 1.9.2 and 1.9.3. Rewrite it for each submission.

```
- Exports now match the preview. Quality sets the frame's short side (480p, 720p, 1080p or the source size), so a 1080p clip at Medium comes out 1280x720 instead of 720x406, and MP4s keep the source frame rate.
- The file size shown before you export is measured from three short samples of your clip, so it is close to the real size.
- Everything happens in one window: saving, recovering work, exporting, Setup and the shortcuts list no longer open separate windows.
- Easier trimming: handles you can grab, the parts being cut are faded, the arrow keys step one frame, and the timeline says what will be kept.
- Discord presets warn when a file will be too big, and Export says when a frame shape cuts off part of the picture.
- Captions start at a size that suits the video, outlines scale with it, and every installed font works.
- Smoother preview and playback, 4K included. Typing in a caption no longer triggers shortcuts, and Play no longer opens a console window.
- Many fixes to exports, joined clips, batch export, subtitle import, projects and downloads.
```

### Product features (Store field: "Product features", one per line)

Up to 20 lines. Adding one means merging or dropping one.

```
Download from YouTube, Instagram, X, Reddit, Bluesky, Facebook and many more sites
Paste a link or press Ctrl+V anywhere, or download a list of links
Uses your browser's login for private and age-restricted videos
Open a file, drop one on the preview, or record your screen
Timeline with a filmstrip and waveform; arrow keys step one frame
Save several parts and export them separately or joined with a transition
Captions with any font, outline, shadow, box, bold, italic and several lines
Long captions wrap to fit the frame
Captions that follow a moving subject, tracked for you or set by hand
Import .srt and .vtt subtitles
Logos, watermarks and animated stickers, or paste a copied image
The preview shows exactly the frame the export produces
Presets for YouTube, Shorts, Reels, TikTok, X, Bluesky, Discord and Slack
Reframe 16:9 to 9:16, 1:1, 4:5 or 3:4 with a centre crop or blurred fill
File size measured before you export, with a warning for Discord limits
GIF dither, palette and loop controls
Hardware-encoded MP4 when your graphics card supports it
Speed, rotate, crop, mute, audio-only and colour adjustment
Projects with undo, redo and crash recovery
Runs on your PC: no account, no upload, no watermark; FFmpeg included
```

---

## Website and GitHub

### One line

Cut part of a video into a GIF, MP4 or MP3, with captions, sized for where you post it. Runs on your computer: no account, no upload, no watermark.

### GitHub "About" description (350 characters at most)

```
Desktop app that turns part of a video into a GIF, MP4 or MP3. Download from YouTube, X, Instagram, Reddit and more, or open a file; trim on a timeline, add captions and stickers, reframe to 9:16, and export sized for Discord, TikTok, Shorts or Reels. Runs on your computer: no account, no upload, no watermark. Windows, macOS, Linux.
```
