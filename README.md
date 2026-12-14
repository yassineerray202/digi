# Digi — Channel Garden and Direct HLS Playlist

Digi includes the static Channel Garden and a GitHub Actions workflow that publishes direct, temporary HLS links. Playlist delivery does not depend on Cloudflare Workers, KV, or Render. The old Worker code is retained in `worker/` but is not used by the public playlists.

## Automatic playlist refresh

The GitHub Actions workflow refreshes the configured source pages every **10 minutes**. It opens each configured public player page in headless Chromium, captures its current HLS playlist requests, validates newly found HLS manifests and media segments, and updates:

- `smarters.m3u` — the IPTV Smarters playlist.
- `result.m3u` — the VLC playlist with source headers where required.
- `health.txt` — the latest HTTP manifest/segment check.
- `result.txt` — the latest extraction report.

The refresh also runs after changes to the source list or extractor scripts. Each run writes newly captured provider HLS URLs directly into both playlists; no Worker proxy URLs are inserted. A failed scheduled run is retried at the next scheduled interval; a refresh does not intentionally publish a newly captured URL unless its HLS manifest and a media segment pass validation.

## Channel Garden website

The GitHub Pages site at https://yassineerray202.github.io/digi/ provides a browser-based channel library and player. The channel configuration dashboard is at https://yassineerray202.github.io/digi/manager.html. It reads every channel in `smarters.m3u`, groups entries by `group-title`, supports search and category filtering, and lets you import an M3U file or try a remote M3U URL (if its host permits browser CORS access). You can select channels and export a smaller M3U file locally.

The website is static. Imported files and selected-channel exports stay in the browser; they are not uploaded or saved back to this repository. Browser playback also depends on provider CORS and stream compatibility.

**The playlist address stays fixed, but the HLS URLs inside it are temporary.** The workflow refreshes those direct URLs every 10 minutes. IPTV Smarters must refresh/reload the playlist to pick up newly published URLs; an already-open channel may stop when its signed URL expires.

## Stable resolver backend

See [`worker/README.md`](worker/README.md) for the one-time Cloudflare Worker + KV deployment steps. The resolver supports `/watch/alfajr1` and `/watch/bn1`, but this initial version can only discover HLS URLs exposed in provider HTML/JavaScript text. It does not execute browser-side player JavaScript. CI runs the Worker unit tests, but CI cannot deploy it to your Cloudflare account or verify live playback. Do not replace the current playlist entries until the Worker is deployed and both channels pass playback tests.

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

The scheduled workflow normally handles refreshes automatically every 10 minutes, so manual runs should not be needed for routine token renewal.

## Source configuration

Edit `extraction-request.txt` to add or remove public source pages. The scheduled job reads this file each time it runs.


## Channel Manager (new)

Open https://yassineerray202.github.io/digi/manager.html to manage `channels.json`. The manager supports adding, editing, and deleting channel source configurations and commits those changes to the repository after GitHub authorization.

### One-time GitHub authorization setup

1. Create a GitHub OAuth App in GitHub Developer settings.
2. Enable **Device Flow** for the OAuth App.
3. Set its homepage URL to `https://yassineerray202.github.io/digi/`.
4. Copy its public Client ID (never a client secret) into `CLIENT_ID` at the top of `manager.html`, replacing `REPLACE_WITH_GITHUB_OAUTH_APP_CLIENT_ID`.
5. Commit that one-line configuration change, open the manager, choose **Connect GitHub**, and authorize the displayed device code.

The manager requests `public_repo` and `workflow` permissions so it can update this public repository's channel configuration and later dispatch its refresh workflow. The access token is held only in the page's memory and is not written to local storage or the repository. Sign out by closing the tab.

**Important:** this first dashboard version saves channel configuration only. It does not yet extract arbitrary new provider players or prove that a channel is playable. A new channel is included in the playlist only when its page yields a direct HLS URL that passes manifest and media-segment validation. A page that hides streams behind unsupported player logic or access controls may not be extractable.
