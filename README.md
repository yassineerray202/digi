# Digi Stream Manager

Digi is a lightweight website for playing an authorized HLS stream, detecting the HLS requests made by its integrated player, and managing a stable M3U playlist endpoint.

## Publish the website

The frontend is a static page in `index.html`. Publish it directly from the repository branch:

1. Open **Settings → Pages**.
2. Under **Build and deployment → Source**, select **Deploy from a branch**.
3. Select branch **main** and folder **/(root)**.
4. Click **Save**.
5. When GitHub Pages reports the site is published, open `https://yassineerray202.github.io/digi/`.

The repository includes `.nojekyll` to publish the static site without Jekyll processing. An optional GitHub Actions workflow is also included at `.github/workflows/pages.yml`.

## What the site does

- Plays a direct HLS URL that you are authorized to use.
- Detects manifest, variant playlist, and segment URLs requested by the integrated player.
- Shows stable backend URLs for `/stream.m3u8` and `/playlist.m3u`.
- Reports whether the backend has an official provider refresh API configured.

## Backend required for stable playlist and playback

GitHub Pages serves the website files only. It does not run the HLS proxy. Deploy `worker.js` to Cloudflare Workers or another server that can relay streaming responses. Configure that backend, then enter its base URL in the website.

The backend supports:
- HLS nested-playlist and segment URL rewriting.
- Byte-range requests and validated redirects.
- Optional provider-approved User-Agent, Referer, and Origin headers.
- A generic adapter for the stream provider's official HTTPS refresh API.

### Backend configuration

- `UPSTREAM_URL` — authorized static HLS source if no refresh endpoint is available.
- `REFRESH_URL` — provider's official HTTPS refresh endpoint.
- `REFRESH_METHOD` — `GET` or `POST`.
- `REFRESH_HEADERS_JSON` — JSON object of provider-authorized refresh request headers.
- `REFRESH_BODY_JSON` — optional JSON request body.
- `REFRESH_RESPONSE_PATH` — dot path to the fresh HLS URL in the provider's JSON response, default `url`.
- `ALLOWED_HOSTS` — comma-separated exact CDN hostnames used by the authorized playlist.
- `CHANNEL_NAME` — display name in the generated playlist.

Store API credentials and private refresh data as Worker secrets, not in this repository or the webpage.

## Important limits

The detector observes URLs loaded by the integrated player; it cannot inspect the private network traffic of an unrelated cross-origin player. A stable playlist address does not make an expiring token permanent: automatic renewal requires the provider's official refresh API or another authorized renewal mechanism. This project does not bypass DRM, subscriptions, logins, or access controls.

## Repository files

- `index.html` — website, player, HLS detector, and stable-link interface.
- `worker.js` — HLS proxy and official refresh API adapter.
- `wrangler.toml` — Cloudflare Worker configuration.
- `.nojekyll` — tells GitHub Pages not to run Jekyll.
