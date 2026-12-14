# Digi — GitHub HLS Extractor

A GitHub-only helper. It does not require Render, a Cloudflare Worker, or a separate hosting account.

## Automatic playlist refresh

The GitHub Actions workflow refreshes the configured source pages every **5 minutes**. It opens each configured public player page in headless Chromium, captures its current HLS playlist requests, validates newly found HLS manifests and media segments, and updates:

- `smarters.m3u` — the IPTV Smarters playlist.
- `result.m3u` — the VLC playlist with source headers where required.
- `health.txt` — the latest HTTP manifest/segment check.
- `result.txt` — the latest extraction report.

The refresh also runs after changes to the source list or extractor scripts. A failed scheduled run is retried at the next scheduled interval; a refresh does not intentionally publish a newly captured URL unless its HLS manifest and a media segment pass validation.

## Channel Garden website

The GitHub Pages site at https://yassineerray202.github.io/digi/ provides a browser-based channel library and player. It reads every channel in `smarters.m3u`, groups entries by `group-title`, supports search and category filtering, and lets you import an M3U file or try a remote M3U URL (if its host permits browser CORS access). You can select channels and export a smaller M3U file locally.

The website is static. Imported files and selected-channel exports stay in the browser; they are not uploaded or saved back to this repository. Browser playback also depends on provider CORS and stream compatibility.

**Stable playlist address is not the same as stable channel playback.** The Smarters URL stays fixed, but the channel URLs inside it can still expire. GitHub Pages cannot run a live `/watch/{channel}` resolver or proxy video requests. A permanent per-channel URL requires an always-on server-side resolver/proxy or a provider-supported stable URL. The existing GitHub Actions workflow refreshes direct URLs periodically; it does not turn them into permanent stream URLs.

## Playlist links

IPTV Smarters:

https://yassineerray202.github.io/digi/smarters.m3u

VLC / raw playlist:

https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u

## Important limitations

- The playlist URL is stable, but each provider's underlying stream URL may expire, be revoked, or stop working independently.
- GitHub Actions schedules are best-effort: GitHub may delay or drop scheduled runs during periods of high load. The workflow uses the minimum supported five-minute interval and is offset from the top of the hour to reduce scheduling contention.
- GitHub Pages is static hosting; it is not an always-on stream proxy. A source that is down, changes its player, or blocks GitHub's runner cannot be made available by refreshing.
- HTTP validation confirms that the HLS manifest and a media segment respond. It does not prove playback in every IPTV app or network.
- The repository publishes public playlist URLs. Do not add private credentials, account passwords, or private subscription tokens to the source list.

## Manual refresh

Open Actions → **Extract public HLS link** → **Run workflow**:

https://github.com/yassineerray202/digi/actions/workflows/extract-hls.yml

The scheduled workflow normally handles refreshes automatically, so manual runs should not be needed for routine token renewal.

## Source configuration

Edit `extraction-request.txt` to add or remove public source pages. The scheduled job reads this file each time it runs.
