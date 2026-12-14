# Digi — Direct HLS Playlist Manager

Digi manages public channel player pages and publishes their **direct HLS (.m3u8) links** to IPTV playlists. There is no proxy or stream relay in the playback path.

## Add a channel

Open the manager:

https://yassineerray202.github.io/digi/manager.html

Connect your GitHub account using a fine-grained Personal Access Token restricted to this repository:
- Contents: Read and write
- Actions: Read and write
- Metadata: Read-only

Then enter the channel name, category, and public player webpage URL. The manager saves the channel to `channels.json` and starts the extraction workflow.

The workflow opens the webpage in headless Chromium, captures HLS playlist requests made by the player, validates the HLS manifest and a media segment, and writes the direct HLS URL beside the channel name in both playlists:
- `smarters.m3u` — IPTV Smarters.
- `result.m3u` — VLC (includes request headers where available).

If a new source cannot be extracted or validated, its last known playlist entry is retained rather than publishing a broken URL. Channels are matched by their configured name when refreshed. Deleting a channel removes it from the configuration and both playlists.

## Automatic refresh

GitHub Actions runs every 10 minutes and refreshes every configured webpage. The playlist address remains fixed, while provider HLS URLs may expire and be replaced during each successful run. GitHub schedules are best-effort and may start later than the requested time. IPTV Smarters may need to reload its playlist to receive updated URLs.

## Playlist addresses

**IPTV Smarters**

https://yassineerray202.github.io/digi/smarters.m3u

**VLC / raw playlist**

https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u

## Important limitations

- The extractor supports public HTTP(S) pages and direct public HLS URLs. It does not bypass logins, subscriptions, DRM, CAPTCHAs, geographic restrictions, or other access controls.
- Some players hide their HLS URLs or create them through unsupported JavaScript flows. Those sources may not be extractable automatically.
- A successful HTTP check of a manifest and segment does not guarantee playback in every IPTV app.
- Never put passwords, private credentials, or private subscription tokens in public repository files.

## Manual refresh and status

Open the GitHub Actions page:

https://github.com/yassineerray202/digi/actions

Select **Extract public HLS link** to inspect scheduled runs or start a manual refresh. The manager also shows recent workflow status.
