# Updating the Microsoft Store listing

Step-by-step for refreshing the VideoKidnapper listing on Partner Center:
the description, the feature list, the screenshots, the logo, and the app
package. All the text to paste lives in `docs/STORE_LISTING.md`; all the
images live in the repo (paths below).

Start at **[partner.microsoft.com/dashboard](https://partner.microsoft.com/dashboard)
> Apps and games > VideoKidnapper**, then click **Start update** on the
Product release row. That clones the live submission into an editable
draft. Everything below happens inside that draft; nothing goes live
until you click **Submit for certification** at the end.

---

## 1. Description and features

Open **Store listings > English (United States)**.

There are two English listings: **English (United States)**, from the
package, and an additional **English**, which customers in other
English-speaking markets see. Do every step in this section and the next
on **both**, or the second one quietly keeps old copy and screenshots.

- **Description** field: paste the block under *"Description (Store field)"* in `docs/STORE_LISTING.md`.
- **Product features** field: paste the lines under *"Product features"* in `docs/STORE_LISTING.md`, one feature per line (Partner Center shows them as a bulleted list). Up to 20 lines.
- **Short description** (if present): the one-liner under *"Short description"* in the same doc.

These are already written feature-first with no em dashes. Copy verbatim.

## 2. Screenshots

Still in each English listing, under **Screenshots**.

1. Remove the existing screenshots.
2. Upload the files from `assets/store/` (each is exactly 1920x1080, the size the Store requires):
   - `01-edit-1920x1080.png`: Edit, with the preview, the Clip settings and the timeline with two saved parts and a caption
   - `02-export-1920x1080.png`: Export, with a platform preset, format, quality and the measured size
   - `03-captions-1920x1080.png`: the Text tab styling a caption
   - `04-motion-1920x1080.png`: three frames of an exported clip where a caption follows a moving subject
   - `05-import-1920x1080.png`: Import, with a pasted link and a list of links
   - `06-history-1920x1080.png`: export history with thumbnails
3. Order them 01 to 06 (drag to reorder). The first is the hero shot.

The footage in them is *Big Buck Bunny* (Blender Foundation, CC BY 3.0); the
images that show it carry the credit line the licence asks for. There is no
setup-screen image: the Store build includes FFmpeg, so Store users never
see that screen.

To regenerate these after a UI change, run the **Screenshots** workflow
(Actions > Screenshots > Run workflow, theme `light`). It captures on a
Windows runner, which renders the real Segoe UI and has a desktop to grab
from, and uploads `assets/screenshots/` (PNGs and `demo.gif`) and the
1920x1080 `assets/store/*.png` as an artifact. Copy them into the repo
from there. Locally: `python scripts/capture_screenshots.py`,
`python scripts/motion_track_demo.py`, `python scripts/record_demo.py`,
then `python scripts/store_screenshots.py` (macOS needs Screen Recording
permission for the terminal first, and renders other fonts).

## 3. Logo / Store images

Under **Store listings > Store logos** (and the package tiles). The mark
is the retro-stamp badge on navy, one consistent look everywhere:

- **1:1 box art** (1080×1080 / 2160×2160): `assets/branding/store-boxart-1080x1080.png` / `-2160x2160.png`
- **9:16 poster art** (720×1080 / 1440×2160): `assets/branding/store-poster-720x1080.png` / `-1440x2160.png`
- **Tile overrides** (300 / 150 / 71): `assets/branding/store-tile-300x300.png`, etc.: optional; the package already carries matching tiles in `packaging/msix/Assets/`.
- **16:9 super hero art** (1920×1080 / 3840×2160), under *Trailers and additional assets*: `assets/branding/store-hero-1920x1080.png` / `-3840x2160.png`. It shows at the top of the Store page and must not contain the product name, which is why it uses the ring-free mark.

You usually don't need to touch these unless the mark changed. `python scripts/make_brand_assets.py` regenerates all of them, plus the package tiles and app icons (see `assets/branding/README.md`).

## 4. App package (new version)

Under **Packages**:

1. CI builds the package on every version tag, but only as a workflow artifact: it is not attached to the GitHub release, and it expires after 7 days. Download `VideoKidnapper.msix` from the **MSIX (Microsoft Store)** run for the tag (Actions > that run > Artifacts > `VideoKidnapper-msix-store`), or with `gh run download <run-id> -n VideoKidnapper-msix-store`. If it has expired, re-run that workflow on the tag.
2. Remove the old package, drag the new `.msix` in, wait for **"Validated."**
3. The package version must be higher than the live one (for example `1.9.3.0` after `1.9.1.0`). CI stamps it from the git tag. The old package is struck through with "will be removed after you save": leave it, that is what you want.

If only the listing text/screenshots changed and the app itself didn't, you can keep the existing package and skip this step.

## 5. Submit

1. Fill **What's new in this version** from `docs/STORE_LISTING.md`, *"What's new in this version"*.
2. Open **Additional Testing Information** (left menu, under *Supplemental info*) and make sure it holds the block in *"Certification notes"* below. **Always keep this in place**: it heads off the offline/functionality rejection described there. It was last changed for 1.9.3 (the screen-recording button is now *Start recording*), so replace the old text.
3. Check **Properties > Privacy policy URL** is `https://videokidnapper.com/privacy.html`.
4. Click **Submit for certification**. Certification for updates usually takes a few hours. It publishes on pass, and existing users update automatically.

---

## Certification notes

This is the text that lives on the product's **Additional Testing Information** page (Partner Center moved the notes there; the Submission Options page only links to it). It persists across submissions, so it only needs re-pasting if it has been cleared. It exists
because a June 2026 submission was rejected under **Store policy 10.1.2.10
(Functionality)** with *"Unusable Feature: Working offline"*: the tester
disconnected the network, tried to download a video, and saw it fail.
Downloading is inherently online, so the fix (shipped in 1.7.4) was to
make the offline state clear and graceful rather than a cryptic error; the
note tells the reviewer that up front so they don't file the same finding.

```
Testing notes:

VideoKidnapper's download feature fetches video from online services such as YouTube, Reddit, and Instagram, so it requires an active internet connection by design.

When offline, attempting a download immediately shows: "No internet connection. Connect to the internet to download videos. You can still open a local file to trim, caption, and export." The app does not retry, hang, or show a technical DNS error.

All editing works offline. The app is three steps across the top: Import, Edit, Export. In Import, use Browse files (Ctrl+O) to open a local video, or Start recording under Record your screen; a file can also be dropped on the Edit preview. Then trim and add captions or images in Edit, and make a GIF, MP4 or MP3 in Export, all while disconnected.

To verify the previous policy 10.1.2.10 issue is resolved:
1. Launch VideoKidnapper and disconnect LAN or Wi-Fi.
2. In Import, paste a URL into Paste a link, click Download, and confirm the clear offline message appears immediately.
3. Click Browse files and open a local video. In Edit, add a caption with + Text on the timeline.
4. In Export, click Export and confirm it completes without a network connection.

The only feature that requires a connection is downloading media from an online URL.
```

---

## Quick reference: what to paste where

| Store field | Source |
|---|---|
| Description (body) | `docs/STORE_LISTING.md` > "Description (Store field)" |
| Product features | `docs/STORE_LISTING.md` > "Product features" |
| What's new | `docs/STORE_LISTING.md` > "What's new in this version" |
| Screenshots | `assets/store/01…06-*.png` |
| Box / poster art | `assets/branding/store-boxart-*`, `store-poster-*` |
| Package | `VideoKidnapper.msix` from the MSIX CI run |
| Notes for certification | "Certification notes" block above (always include) |
