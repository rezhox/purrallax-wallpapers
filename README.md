# Purrallax Community Wallpapers

Public, moderated catalog for [Purrallax](https://github.com/rezhox/purrallax-wallpapers) — **$0 hosting, zero tokens inside the app, zero repo bloat**.

## How Submissions Work
1. Open a new issue using the **Submit Wallpaper** form.
2. Attach your wallpaper image/video (and optional grayscale `.pgm` depth map for **Parallax**).
3. A maintainer reviews the submission and adds the `approved` label.
4. GitHub Actions validates the file (real magic bytes, size limit, no executables), generates a small `thumb.jpg` preview, uploads the full media to the `wallpapers` GitHub Release, and updates `index.json`.

## Client Feed URLs
- Wallpapers catalog: `https://raw.githubusercontent.com/rezhox/purrallax-wallpapers/main/index.json`
- Widgets catalog: `https://raw.githubusercontent.com/rezhox/purrallax-wallpapers/main/widgets/index.json`
- CDN (optional for high traffic): `https://cdn.jsdelivr.net/gh/rezhox/purrallax-wallpapers@main/index.json`

## Community Widgets (Rainmeter `.rmskin` / `.ini`)

| Preview | Widget | Description | License | Package |
| --- | --- | --- | --- | --- |
| <img src="widgets/previews/purrallax-minimal-clock.png" width="180" alt="Minimal Clock" /> | **Minimal Clock** | Clean digital clock and date widget (`3 measures · 4 meters`). | MIT | [`.rmskin`](widgets/packs/purrallax-minimal-clock.rmskin) |
| <img src="widgets/previews/purrallax-now-playing.png" width="180" alt="Now Playing" /> | **Now Playing** | Live media readout via MPRIS (`4 measures · 5 meters`). | MIT | [`.rmskin`](widgets/packs/purrallax-now-playing.rmskin) |
| <img src="widgets/previews/purrallax-power-net.png" width="180" alt="Power & Network" /> | **Power & Network** | Battery ring meter with live download/upload throughput (`3 measures · 7 meters`). | MIT | [`.rmskin`](widgets/packs/purrallax-power-net.rmskin) |
| <img src="widgets/previews/purrallax-system-stats.png" width="180" alt="System Stats" /> | **System Stats** | Live CPU, memory, disk usage bars, uptime, and sparkline (`4 measures · 13 meters`). | MIT | [`.rmskin`](widgets/packs/purrallax-system-stats.rmskin) |

To submit a widget, open an issue using the **Submit Widget** form with your `.rmskin` or `.ini` file (no executables, DLLs, or copyrighted third-party skins without permission).

## Removal Requests
Submissions must be original, openly licensed (CC0/CC-BY/MIT), or shared with the creator's permission. If you own the rights to any listed wallpaper or widget and want it removed, open an issue with its ID and it will be removed promptly.
