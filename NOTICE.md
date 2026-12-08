# Third-party notices

VideoKidnapper itself is licensed under the **Apache License, Version 2.0** (see [LICENSE](LICENSE)). Releases tagged at or before `v1.0.0` were published under GPL-3.0 and remain available under that license; Apache-2.0 applies to `v1.1.0` and later.

It depends on the following third-party projects. Their licenses are reproduced at their respective upstream repositories.

| Project | License | Used for |
|---|---|---|
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | MIT | Modern Tk widgets |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU / HPND | Image I/O, text overlay rendering |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense | Multi-platform video extraction |
| [mss](https://github.com/BoboTiG/python-mss) | MIT | Cross-platform screen capture |
| [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) | BSD-3-Clause | Drag-and-drop file support (optional) |
| [FFmpeg](https://ffmpeg.org/) | LGPL 2.1+ / GPL 2+ (build-dependent) | Video + GIF encoding, filter graphs |

## FFmpeg build notes

The **⚙ Setup** dialog's auto-install pulls the `essentials` build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), which is distributed under **GPL v3** (linked with GPL components such as x264, libx265, libvpx, etc.).

If you redistribute VideoKidnapper bundled with that FFmpeg build, your distribution must also comply with GPL — notably, offering source for the GPL components on request. For an LGPL-only redistribution, use an LGPL FFmpeg build and adjust the Setup dialog's download URL accordingly.

VideoKidnapper does not redistribute FFmpeg in its source tree or Git history; users install it locally (bundled portable, system package manager, or manually).

## Bundled resources

No proprietary assets are bundled in this repository.

The screenshots in `assets/screenshots/` and `assets/store/`, and the demo GIF, show 10 seconds of *Big Buck Bunny*, © 2008 Blender Foundation (www.bigbuckbunny.org), used under the [Creative Commons Attribution 3.0](https://creativecommons.org/licenses/by/3.0/) licence. The clip itself is `scripts/demo/big-buck-bunny-10s.mp4`; see `scripts/demo/README.md`. It is used only to make those images and is not part of any build.
