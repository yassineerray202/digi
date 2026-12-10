# Digi Stream Manager

Digi is a web player and helper for HLS sources you own or are authorized to access.

## Webpage extraction

The **Webpage HLS extractor** accepts a webpage/player URL and scans the HTML returned by that page for direct `.m3u8` or `.m3u` references. It can recognize absolute and relative playlist URLs, including common escaped slash and ampersand forms. If it finds a candidate, it can create a relay URL for VLC and a matching M3U playlist.

This is HTML inspection, not a universal player sniffer. It does not execute the webpage's JavaScript, inspect private traffic inside unrelated cross-origin iframes, or bypass logins, subscriptions, DRM, or access controls. A page that creates the source dynamically needs a site-specific adapter or the provider's official API.

## Configure the Worker

The static website is published from GitHub Pages. The Worker must be deployed separately to Cloudflare Workers or another compatible server.

Configure these Worker variables:

- `PAGE_ALLOWED_HOSTS` — comma-separated exact hostnames of webpage domains the extractor may fetch, for example `video.example.com,embed.example.com`.
- `ALLOWED_HOSTS` — comma-separated exact hostnames of HLS/CDN hosts that the relay may fetch, for example `cdn.example.com,media.example.net`.
- `CHANNEL_NAME` — display name for the generated M3U playlist.
- `UPSTREAM_URL` — optional authorized fixed HLS source.
- `REFRESH_URL` — optional provider's official HTTPS refresh endpoint.
- `REFRESH_METHOD` — `GET` or `POST`.
- `REFRESH_HEADERS_JSON` — provider-authorized refresh request headers as JSON.
- `REFRESH_BODY_JSON` — optional JSON request body.
- `REFRESH_RESPONSE_PATH` — dot path to the fresh HLS URL in the provider's JSON response, default `url`.

Store credentials and private refresh values as Worker secrets, not in GitHub or the webpage. Set `UPSTREAM_USER_AGENT`, `UPSTREAM_REFERER`, or `UPSTREAM_ORIGIN` only when the provider authorizes those request headers.

## Endpoints

- `/api/status` — backend configuration status.
- `/api/extract?url=ENCODED_PAGE_URL` — inspect an allow-listed webpage's HTML and return HLS candidates.
- `/stream.m3u8?source=ENCODED_HLS_URL` — relay an allow-listed HLS source using a reusable Worker URL.
- `/playlist.m3u?source=ENCODED_HLS_URL` — produce an M3U entry pointing to the relay.
- `/stream.m3u8` and `/playlist.m3u` — use the configured fixed source or official refresh adapter.

The relay URL is a stable address, but it does not make an upstream expiring token permanent. The stream may still stop when the source token expires. Automatic renewal requires the provider's official refresh API or another authorized renewal mechanism.

## GitHub Pages

The frontend is `index.html`. Publish from **Settings → Pages → Deploy from a branch → main → /(root)**. The expected site is `https://yassineerray202.github.io/digi/`.

## Files

- `index.html` — webpage extractor, HLS player, detector, and link controls.
- `worker.js` — page HTML extractor, HLS relay, playlist rewriting, and official refresh adapter.
- `wrangler.toml` — Cloudflare Worker configuration.
- `.nojekyll` — disables Jekyll processing for the static site.
