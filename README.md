<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/logo-lockup.png">
    <img src="assets/branding/logo-lockup-onlight.png" width="460" alt="VideoKidnapper">
  </picture>

  <p><strong><a href="https://videokidnapper.com">videokidnapper.com</a></strong> · <a href="#download">Download</a> · <a href="https://apps.microsoft.com/detail/9N4BMTK8Q7KG">Microsoft Store</a> · <a href="CHANGELOG.md">Changelog</a></p>
</div>

VideoKidnapper is a desktop app for turning part of a video into a GIF, MP4 or MP3. You bring in a clip from a link, a file or a screen recording, cut out the part you want, add captions or stickers, and export it sized for where it is going (Discord, X, Bluesky, TikTok, Reels, Shorts, Slack). Everything runs on your computer. There is no account, no upload and no watermark.

Free and open source (Apache-2.0). Windows, macOS and Linux.

![The app: a link goes in, a range is marked on the timeline, a caption is typed, the frame is reframed to 9:16, and the Export page opens](assets/screenshots/demo.gif)

## What you can do with it

**Bring in a video**
- Paste a link from YouTube, Instagram, X, Reddit, Bluesky, Facebook or any of the other sites [yt-dlp](https://github.com/yt-dlp/yt-dlp) supports. `Ctrl+V` anywhere in the app starts a download.
- Download a list of links in one go.
- Use your browser's login for private or age-restricted videos (Chrome, Firefox, Edge, Brave, Safari and others, or a `cookies.txt` file).
- Open a file from disk, drop one on the preview, or record your screen.

**Cut it**
- Mark the start and end on a timeline with a filmstrip and the audio waveform. Arrow keys step one frame at a time.
- Save several parts of the same video and export them as separate files, or join them with a cut, a crossfade or a fade.
- Change speed (0.25x to 4x), rotate, crop by hand, or mute.

**Add text and images**
- Captions with any installed font, outline, shadow, background box, bold, italic and several lines. Long captions wrap to fit the frame.
- Make a caption follow a moving subject: drag it along a path, or pick the subject and let the built-in tracker follow it.
- Import captions from an `.srt` or `.vtt` file. In pip and source installs, add the `faster-whisper` package to make captions from speech with Whisper.
- Logos, watermarks and stickers, including animated GIF, APNG and WebP, each with its own size, opacity and timing. An image on the clipboard pastes straight in.
- The preview shows the frame the export will produce, so what you place is where it ends up.

**Export it**
- Presets for YouTube (1080p and Shorts), Instagram (Reel, Post, Story), TikTok, X, Bluesky, Discord (10 MB, and 50 MB for Nitro), Slack GIF and web embeds. A preset sets the format, quality and frame shape in one click. **Save as a preset** keeps the whole page under your own name, up to 8.
- **Fit to a size**: pick 8, 10, 25 or 50 MB, or type a number, and each file comes out at or under it. The app picks the frame size, frame rate and bitrate, checks the file it made, and encodes again smaller if it is over. A Resolution or Frame rate you set by hand is kept. The Discord presets use it. A very long or busy GIF can still miss a small limit at the smallest settings; the result says so.
- Set the resolution, frame rate, compression and GIF colors apart from Quality, for example a clip at 10 fps without a rougher picture.
- Reframe 16:9 video to 9:16, 1:1, 4:5 or 3:4 by cropping the center or by fitting it over a blurred copy of itself.
- Before you export, the app encodes three short samples of your clip with your settings and shows the measured file size.
- GIF options: dither method, palette, and how many times it loops.
- MP4s use the graphics card's encoder (NVENC, Quick Sync, AMF or VideoToolbox) when there is one, and the software encoder otherwise.
- Adjust brightness, contrast, saturation and gamma. HDR phone footage is converted to standard color so it doesn't come out dark and gray.
- Exports are named after the video's title. After an export the page shows each file's real size and whether it is inside the limit. You can open the file, show it in its folder, **Copy file** to paste it into Discord or Slack, or open the upload page of the site you are posting to.

**Keep your work**
- Save a project (`.vidkid`) with the video, the parts you saved, captions, stickers and export settings. Unsaved work is recovered after a crash.
- Undo and redo, a history of your exports, and five color themes.
- A command-line mode for scripted exports, and a [plugin API](docs/PLUGINS.md).

## Download

| System | What to get | FFmpeg | Updates |
|---|---|---|---|
| Windows 10 and 11 | **[Microsoft Store](https://apps.microsoft.com/detail/9N4BMTK8Q7KG)** | Included | Through the Store |
| Windows 10 and 11 | `VideoKidnapper-Setup-<version>.exe` (installer) or `VideoKidnapper.exe` (portable) from the [latest release](https://github.com/AES256Afro/VideoKidnapper/releases/latest), or `winget install AES256Afro.VideoKidnapper` | Downloaded on first start, after you approve it, and checked against its published SHA-256 | In the app: **Restart to update** |
| macOS 11 or later | `VideoKidnapper-<version>-macos-arm64.dmg` (Apple Silicon) or `-macos-x86_64.dmg` (Intel) from the [latest release](https://github.com/AES256Afro/VideoKidnapper/releases/latest), or Homebrew (below). Signed and notarized by Apple. | Included | Homebrew: `brew upgrade --cask videokidnapper`. DMG: the app links to the new release |
| Linux (glibc 2.35 or later: Ubuntu 22.04, Debian 12, Fedora 36, Bazzite, SteamOS 3 and newer) | `VideoKidnapper-x86_64.AppImage` from the [latest release](https://github.com/AES256Afro/VideoKidnapper/releases/latest) | Included | The app links to the new release |
| Ubuntu and Debian | The APT repository below, or the `.deb` from the latest release | Your distribution's `ffmpeg` package | `sudo apt upgrade` |
| Anything with Python 3.11 or later | `pip install videokidnapper` | Install it yourself, or use the app's Setup page (Windows and macOS) | `pip install -U videokidnapper` |

**Homebrew** (macOS). The [cask](https://github.com/AES256Afro/homebrew-tap) picks the build for your Mac and follows new releases:

```bash
brew tap aes256afro/tap
brew trust --cask aes256afro/tap/videokidnapper
brew install --cask videokidnapper
```

Homebrew loads casks from other taps only once you trust them, hence the middle line.

**AppImage:**

```bash
chmod +x VideoKidnapper-x86_64.AppImage
./VideoKidnapper-x86_64.AppImage
```

[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) adds it to the app menu.

**APT repository** (Ubuntu, Debian, Mint). Set it up once and new versions arrive with your other updates:

```bash
sudo install -d /etc/apt/keyrings
curl -fsSL https://aes256afro.github.io/apt/videokidnapper.asc | sudo tee /etc/apt/keyrings/videokidnapper.asc > /dev/null
echo "deb [signed-by=/etc/apt/keyrings/videokidnapper.asc] https://aes256afro.github.io/apt stable main" | sudo tee /etc/apt/sources.list.d/videokidnapper.list
sudo apt update && sudo apt install videokidnapper
```

**pip:**

```bash
pip install videokidnapper          # the app
pip install "videokidnapper[all]"   # plus drag and drop, and object tracking for captions
videokidnapper                      # start it
```

On Linux, pip installs also need `sudo apt install python3-tk ffmpeg xclip` (or your distribution's equivalents).

## How it looks

The app has three steps across the top: **Import** brings a clip in, **Edit** is where you cut it and add captions, and **Export** makes the file. Footage in these screenshots: *Big Buck Bunny*, © Blender Foundation, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).

### Edit

![The Edit page with a clip loaded, a caption on the preview, two saved parts on the timeline, and the Clip settings on the right](assets/screenshots/studio_loaded.png)

The preview is in the middle, the settings for whatever you selected are on the right (**Clip**, **Text**, **Image**, **Color**), and the timeline is underneath. On the timeline you drag the blue handles to set the part to keep, press `Q` to save it, drag a caption or sticker to move it in time, and drag its edge to change how long it shows.

### Captions

![A two-line caption selected, with its font, size, color, outline and position settings open](assets/screenshots/studio_text.png)

Each caption is a clip on the **Text** row of the timeline. Pick a style (Subtitle, Caption, Title, Watermark) or set font, size, color, outline, shadow and box yourself. The preview draws captions the same way the export does, including line breaks and wrapping.

### Captions that follow a subject

![Three frames from an exported clip: a caption reading "this guy" stays above the bunny's head as it walks toward the camera](assets/screenshots/motion_track.png)

Turn on **Motion path** and drag the caption at a few points in the clip, or put it on the subject and choose **Follow an object**. These three frames are from an exported file. The tracker uses OpenCV, which the Store, Windows, macOS and AppImage builds include.

### Export

![The Export page with the Discord (10 MB) preset fitting two files to a size limit](assets/screenshots/studio_export.png)

Every export setting is on this page: what to export, the platform preset, format, a quality or a size limit to fit, the folder and the file names. **You'll get** shows the format, quality, number of files and measured size before you start. `Ctrl+E` exports with these settings from anywhere in the app. **Batch files** applies one set of settings to many local files, and **History** lists your recent exports.

### Import

![The Import page with a pasted link and a list of links to download](assets/screenshots/studio_link.png)

Paste a link, open a file, record the screen, or reopen a recent project.

## Quality settings

Quality sets the size of the frame's shorter side. A video is never scaled up.

| Quality | Frame | MP4 frame rate | GIF frame rate | GIF colors |
|---|---|---|---|---|
| Low | 480p | Source, up to 24 fps | 10 fps | 64 |
| Medium | 720p | Source, up to 30 fps | 15 fps | 128 |
| High | 1080p | Source, up to 60 fps | 24 fps | 256 |
| Ultra | Source size | Source, up to 60 fps | 30 fps | 256 |

A 1920x1080 clip at Medium exports at 1280x720; a 1080x1920 phone video at Medium exports at 720x1280. MP4s use compression (CRF) 28, 23, 18 and 15 from Low to Ultra.

Resolution, Frame rate, Compression and GIF colors on the Export page each override one of these numbers and leave the rest of the preset alone (CLI: `--height`, `--fps`, `--crf`). Fit to a size (`--max-mb`) chooses them for you and always encodes MP4 in software (libx264), so the bitrate cap holds.

## Keyboard shortcuts

On a Mac, use `⌘` where this says `Ctrl`. Press `?` in the app to see the full list.

| Key | Action |
|---|---|
| `Space` or `K` | Play or pause |
| `J` / `L` | Back or forward 1 second |
| `←` / `→` | Back or forward one frame (`Shift` for 1 second) |
| `I` / `O` | Start or end the part to keep at the playhead |
| `Q` | Save the selection as a part to export |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo |
| `Delete` | Remove the caption or image selected on the timeline |
| `Ctrl+O` / `Ctrl+Shift+O` | Open a video / open a project |
| `Ctrl+S` / `Ctrl+Shift+S` | Save the project / save as |
| `Ctrl+E` | Export |
| `Ctrl+V` | Paste a link to download it, or a copied image to add it as a sticker |
| `Esc` | Leave a text box so these keys work again |

## Command line

Any argument runs the app without its window:

```bash
videokidnapper --url "https://youtu.be/..." --start 10 --end 25 --format GIF --quality High --aspect 9:16
videokidnapper --file clip.mp4 --start 3 --end 8 --audio-only
```

Options: `--url`, `--file`, `--start`, `--end`, `--out`, `--format {MP4,GIF}`, `--quality {Low,Medium,High,Ultra}`, `--fps`, `--crf`, `--height`, `--max-mb`, `--speed`, `--rotate {0,90,180,270}`, `--mute`, `--audio-only`, `--aspect {Source,1:1,9:16,16:9,4:5,3:4}`, `--hw {auto,off}`. From a clone, use `python main.py` in place of `videokidnapper`.

## What goes over the network

The app connects to the internet only for these:

- Downloading a video from a link you paste, through yt-dlp.
- Checking GitHub for a newer release when it starts. To stop this, set `"auto_update_check": false` in `~/.videokidnapper_settings.json`.
- Checking PyPI for a newer yt-dlp when you choose **Update yt-dlp** (pip and source installs then install it with pip).
- Downloading FFmpeg (from gyan.dev on Windows, from GitHub on macOS), only after you approve it on the Setup page.
- Downloading a Whisper model from Hugging Face the first time you make captions from speech.

There is no telemetry or account. Settings and export history are stored in your home folder.

## Run from source

Python 3.11 to 3.14.

```bash
git clone https://github.com/AES256Afro/VideoKidnapper.git
cd VideoKidnapper
pip install -e ".[all,dev]"
python main.py
```

FFmpeg must be on `PATH`, or in `assets/ffmpeg/bin/`, or installed from the Setup page (gear menu > **Setup and components**).

Tests: `pytest tests` (about 1,700 tests). Lint and types: `ruff check videokidnapper/ main.py scripts/ tests/` and `mypy --config-file mypy.ini videokidnapper`. See [CONTRIBUTING.md](CONTRIBUTING.md).

Built with [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter), [Pillow](https://github.com/python-pillow/Pillow), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/), [mss](https://github.com/BoboTiG/python-mss) for screen capture, and optionally [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) and [OpenCV](https://opencv.org/).

## Terms of use

VideoKidnapper is for trimming and re-encoding video you have the right to use. Downloading from YouTube, Instagram, X, Reddit, Bluesky, Facebook and other sites may break their terms of service, and re-posting content you don't own may break copyright law. Checking that is your responsibility. A cookie file or browser login gives access to your accounts: don't share it. The software comes with no warranty; see [LICENSE](LICENSE).

## License

[Apache License 2.0](LICENSE). Releases up to and including `v1.0.0` were published under GPL-3.0 and remain available under it.

The Microsoft Store, macOS and AppImage builds include a GPL build of FFmpeg, whose source is available from its publisher. Third-party licenses are listed in [NOTICE.md](NOTICE.md).
