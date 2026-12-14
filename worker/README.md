# Digi stable stream resolver (Cloudflare Workers)

This service is intended to keep the IPTV playlist entries stable:

- `/watch/alfajr1`
- `/watch/bn1`

The scheduled GitHub workflow opens configured provider pages in Chromium and captures their current HLS requests. When Cloudflare secrets are configured, it publishes the latest captured URL and Referer privately into KV under `source:alfajr1` and `source:bn1`. The Worker reads that private source record whenever a player opens a stable channel endpoint, then proxies the manifest and every referenced resource. This lets the scheduled job refresh the private source mapping without changing the M3U channel URLs. It rewrites variant playlists, media segments, `EXT-X-KEY`, and `EXT-X-MAP` URI references. Temporary upstream URLs are stored in Cloudflare KV and replaced in playlists with opaque `/p/{id}` references; they are not written into the public M3U.

## Important source limitation

The Worker itself does not run Chromium. For JavaScript-driven players, the scheduled GitHub workflow runs the browser capture, then publishes the captured HLS URL privately to KV. The Worker reads that private KV record on each playback request. If no captured source has ever been published, it falls back to scanning the provider page's HTML/JavaScript text and returns a clear 503 if no direct HLS URL is exposed. It does not bypass DRM, logins, paywalls, or anti-bot controls. Such a source needs a provider-supported endpoint or an authorized browser-capable resolver.

## Deploy once

1. In Cloudflare, create a KV namespace named `STREAMS`.
2. In GitHub repository Settings → Secrets and variables → Actions, add secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_KV_NAMESPACE_ID` (the ID of the namespace you created). The API token needs permission to edit Workers Scripts and Workers KV for this account.
3. Open GitHub Actions → **Deploy Digi stream resolver** → **Run workflow**. The workflow runs the unit tests, configures the namespace ID from the secret, installs Wrangler, and deploys the Worker.
4. Set the Actions variable `DIGI_WORKER_BASE_URL` to the deployed Worker origin, for example `https://digi-stream-resolver.YOUR-SUBDOMAIN.workers.dev`.
5. Test `https://YOUR-WORKER.workers.dev/health`, then test each `/watch/{channel}` URL in a player. Once deployed, set `DIGI_WORKER_BASE_URL` as a repository Actions variable; the scheduled workflow will then write stable Worker URLs into both playlists and publish captured source URLs to KV.

You can also deploy manually from this directory with `npm install` and `npx wrangler deploy` after authenticating. No Render service is used. A custom domain is optional; the default `workers.dev` hostname can be used.

## Automatic source updates and stable playlists

The five-minute extraction workflow continues to inspect the provider pages, but it no longer needs to change the public playlist URLs after `DIGI_WORKER_BASE_URL` is set. It publishes fresh captured source URLs to KV, then rewrites the Al Fajr and BN Sports 1 playlist entries to the stable Worker routes. If a provider capture fails, the last-known-good KV value is retained. Playback can still fail if the provider invalidates that URL before a later capture succeeds.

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
