# Purrallax Community Wallpapers

Public, moderated catalog for [Purrallax](https://github.com/rezhox/purrallax-wallpapers) — **$0 hosting, zero tokens inside the app, zero repo bloat**.

## How Submissions Work
1. Open a new issue using the **Submit Wallpaper** form.
2. Attach your wallpaper image/video (and optional grayscale `.pgm` depth map for **Parallax**).
3. A maintainer reviews the submission and adds the `approved` label.
4. GitHub Actions validates the file (real magic bytes, size limit, no executables), generates a small `thumb.jpg` preview, uploads the full media to the `wallpapers` GitHub Release, and updates `index.json`.

## Client Feed URL
- Raw catalog: `https://raw.githubusercontent.com/<owner>/<repo>/main/index.json`
- CDN (optional for high traffic): `https://cdn.jsdelivr.net/gh/<owner>/<repo>@main/index.json`

## Removal Requests
Submissions must be original, openly licensed (CC0/CC-BY), or shared with the creator's permission. If you own the rights to any listed wallpaper and want it removed, open an issue with the wallpaper ID and it will be removed promptly.
