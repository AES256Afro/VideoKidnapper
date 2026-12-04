# Privacy Policy

*Last updated: 2026-12-04*

The web version of this policy is `site/privacy.html` (https://videokidnapper.com/privacy.html). Keep the two in sync.

VideoKidnapper is a desktop app that runs on your own computer. **It does not collect or send personal data, usage analytics, telemetry or crash reports to the project or to anyone else.** There are no accounts, no sign-in and no server that processes your data.

## What stays on your computer

- Videos you open, trim or export, and the files you download (kept in `Downloads/VideoKidnapper`).
- Captions, stickers, crops and every other edit, and the `.vidkid` projects you save.
- Your settings and export history in `~/.videokidnapper_settings.json`.
- A crash log in `~/.videokidnapper_crash.log`, if the app ever closes unexpectedly. It is shown to you in the Debug log and is not sent anywhere.
- Browser cookies, when you choose **Cookies from** to download a private or age-restricted video. yt-dlp reads them on your computer and sends them only to the site you are downloading from.

## When the app connects to the internet

Only for these, each listed with what it connects to:

- **Downloads you ask for.** When you paste a link and press Download, yt-dlp connects to that site. There is no VideoKidnapper server in between; none exists.
- **Update check.** When it starts, the app asks the public GitHub API whether a newer release exists. Nothing identifying is sent. To turn it off, set `"auto_update_check": false` in `~/.videokidnapper_settings.json`.
- **Installing an update (Windows Setup, winget and portable).** When you press **Restart to update**, the new version is downloaded from the GitHub release and checked against its published SHA-256.
- **Update compatibility.** When you press it, the app asks PyPI for the latest yt-dlp version. pip and source installs then install it from PyPI.
- **FFmpeg and missing components.** Only after you approve it on the Setup page: FFmpeg from gyan.dev (Windows) or GitHub (macOS), checked against a SHA-256 digest, and missing Python packages from PyPI.
- **Captions from speech.** Only in pip and source installs with the optional `faster-whisper` package: the Whisper model is downloaded from Hugging Face the first time you use it. Your audio is transcribed on your computer and never sent anywhere.
- **Share buttons.** After an export, a share button opens that site's upload page in your browser. The file is copied to your clipboard, not uploaded by the app.

The app makes no other connections. The source is public, so this can be checked: the network code is in `videokidnapper/core/downloader.py`, `videokidnapper/utils/github_update.py`, `videokidnapper/utils/self_update.py`, `videokidnapper/utils/ytdlp_update.py` and `videokidnapper/utils/prereq_check.py`.

## Third-party software

The app includes or can use open-source projects such as FFmpeg, yt-dlp, CustomTkinter and Pillow, each under its own licence (see [NOTICE.md](../NOTICE.md)). In the way VideoKidnapper uses them, none of them sends data anywhere except as listed above.

## Changes to this policy

If the app's handling of data changes, this policy and `site/privacy.html` are updated in the same release, and the changelog says so.

## Contact

Questions can be filed as a [GitHub issue](https://github.com/AES256Afro/VideoKidnapper/issues).
