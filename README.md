# Digi Stream Manager

Digi is a web player and helper for HLS sources you own or are authorized to access.

## Publish the website

GitHub Pages serves the frontend only. The expected website is `https://yassineerray202.github.io/digi/`.

## Deploy the backend (required)

The Worker is a separate service. GitHub Pages cannot run `worker.js`.

1. Open the Cloudflare dashboard and go to **Workers & Pages**.
2. Choose **Create application → Create Worker** and deploy a new Worker.
3. Open that Worker and choose **Edit code**.
4. Open this repository's `worker.js`, copy its complete contents, and replace the starter Worker code with it.
5. Click **Deploy**.
6. Copy the Worker's `workers.dev` address. It should be a root URL such as `https://digi-stream-manager.YOUR-SUBDOMAIN.workers.dev`.
7. Open Digi and paste that address into **Cloudflare Worker base URL**. Do not paste the Alfajer/channel webpage into this field.

### Worker variables

In the Worker settings, open **Settings → Variables and Secrets** and add:

- `PAGE_ALLOWED_HOSTS` = `tv.alfajertv.com` (allows the extractor to fetch the supplied Alfajer webpage).
- `ALLOWED_HOSTS` = add the exact hostname of the HLS media/CDN URL after an authorized direct HLS address is identified.
- `CHANNEL_NAME` = `Alfajer TV` (optional display name).

Do not put the webpage URL in `ALLOWED_HOSTS`. Do not put a channel-page URL in the Digi Worker URL field. The two allowlists have different purposes.

## Webpage extraction

The **Webpage HLS extractor** scans the HTML returned by an allow-listed page for direct `.m3u8` or `.m3u` references. It can recognize absolute and relative playlist URLs and common escaped slash and ampersand forms. When an allowed HLS candidate is found, it offers a Worker relay URL for VLC and an M3U playlist URL.

This is HTML inspection, not a universal player sniffer. It does not run the webpage's JavaScript, inspect private traffic inside unrelated cross-origin iframes, or bypass logins, subscriptions, DRM, or access controls. A page that creates the source dynamically needs a site-specific integration or the provider's official API. If extraction returns no candidate for the Alfajer WebOS page, its stream may be loaded dynamically by the player and will need an authorized provider integration.

## Endpoints

- `/api/status` — backend configuration status.
- `/api/extract?url=ENCODED_PAGE_URL` — inspect an allow-listed webpage's HTML and return HLS candidates.
- `/stream.m3u8?source=ENCODED_HLS_URL` — relay an allow-listed HLS source through the Worker.
- `/playlist.m3u?source=ENCODED_HLS_URL` — create an M3U entry pointing to the relay.
- `/stream.m3u8` and `/playlist.m3u` — use the configured fixed source or official refresh adapter.

The relay address can remain the same, but it does not make an upstream expiring token permanent. Automatic renewal requires the provider's official refresh API or another authorized renewal mechanism.

## Worker configuration options

- `UPSTREAM_URL` — optional authorized fixed HLS source.
- `REFRESH_URL` — optional provider's official HTTPS refresh endpoint.
- `REFRESH_METHOD` — `GET` or `POST`.
- `REFRESH_HEADERS_JSON` — provider-authorized refresh headers as JSON.
- `REFRESH_BODY_JSON` — optional JSON request body.
- `REFRESH_RESPONSE_PATH` — dot path to the fresh HLS URL in provider JSON, default `url`.
- `UPSTREAM_USER_AGENT`, `UPSTREAM_REFERER`, `UPSTREAM_ORIGIN` — only use headers the provider authorizes.

Store credentials and private refresh values as Worker secrets, never in GitHub or the webpage.

## Files

- `index.html` — webpage extractor, HLS player, detector, and link controls.
- `worker.js` — page HTML extractor, HLS relay, playlist rewriting, and official refresh adapter.
- `wrangler.toml` — Cloudflare Worker configuration.
- `.nojekyll` — disables Jekyll processing for GitHub Pages.