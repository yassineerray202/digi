# Digi stable stream resolver (Cloudflare Workers)

This service is intended to keep the IPTV playlist entries stable:

- `/watch/alfajr1`
- `/watch/bn1`

The Worker fetches the configured provider page when a player opens a channel, looks for a direct HLS manifest in the returned HTML/JavaScript, then proxies the manifest and every referenced resource. It rewrites variant playlists, media segments, `EXT-X-KEY`, and `EXT-X-MAP` URI references. Temporary upstream URLs are stored in Cloudflare KV and replaced in playlists with opaque `/p/{id}` references; they are not written into the public M3U.

## Important source limitation

This first resolver uses ordinary server-side HTTP fetch and HTML/JavaScript text scanning. It does **not** run Chromium or execute a site's player JavaScript. If NTV/Alfajer only creates the HLS URL after browser-side JavaScript, this Worker will return a clear 503 instead of inventing a stream URL or publishing a broken playlist. It does not bypass DRM, logins, paywalls, or anti-bot controls. Such a source needs a provider-supported endpoint or an authorized browser-capable resolver.

## Deploy once

1. In Cloudflare, create a KV namespace named `STREAMS`.
2. Replace the placeholder `id` in `wrangler.toml` with that namespace ID.
3. In GitHub repository Settings → Secrets and variables → Actions, add secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. The API token needs permission to edit Workers Scripts and Workers KV for this account.
4. Open GitHub Actions → **Deploy Digi stream resolver** → **Run workflow**. The workflow runs the unit tests, installs Wrangler, and deploys the Worker.
5. Test `https://YOUR-WORKER.workers.dev/health`, then test each `/watch/{channel}` URL in a player.

You can also deploy manually from this directory with `npm install` and `npx wrangler deploy` after authenticating. No Render service is used. A custom domain is optional; the default `workers.dev` hostname can be used.

## Configure the playlist only after deployment

Replace each channel URL in the public M3U with the actual deployed Worker URL:

```m3u
#EXTINF:-1 tvg-id="alfajr1hd2" tvg-name="Al Fajr 1 HD²" group-title="LIVE TV",Al Fajr 1 HD²
https://YOUR-WORKER.workers.dev/watch/alfajr1
#EXTINF:-1 tvg-name="bn sports 1 (ntv source)" group-title="Sports",bn sports 1 (ntv source)
https://YOUR-WORKER.workers.dev/watch/bn1
```

Do not replace the current working playlist entries with these placeholders until the Worker has been deployed and playback has been verified. The public playlist URL itself remains the same.

## Security and operations

- The Worker is a restricted proxy, not an open proxy. It only fetches configured provider host suffixes.
- Set `ALLOWED_UPSTREAM_HOSTS` to the smallest host allowlist required by the actual provider responses.
- KV references expire after two hours; opening `/watch/{channel}` resolves a fresh stream and creates fresh references.
- Provider outages, expired source authorization, changed player code, and network restrictions can still interrupt playback. Stable endpoints cannot guarantee provider uptime.
- Never put provider account credentials or private subscription secrets in this repository.
