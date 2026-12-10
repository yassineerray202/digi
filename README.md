# Digi — GitHub HLS Extractor

A small GitHub-only helper. It has no Cloudflare Worker, external hosting account, or server to configure.

## What it does

1. Enter a public webpage/player URL (or a direct .m3u8 URL) on the GitHub Pages site.
2. The page copies the URL and opens the GitHub Actions workflow.
3. In GitHub, select Run workflow, paste the URL into page_url, and run it.
4. The workflow fetches the public HTML and linked iframe HTML, looking for directly exposed .m3u8 / .m3 addresses.
5. If it finds safe direct links, it creates result.m3u in this repository.
6. Open this fixed URL in VLC:

https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u

## Important limitations

- GitHub Pages is static hosting; it cannot run an always-on stream proxy.
- GitHub Actions runs a short, one-off extraction job when you start it. It is not a permanent streaming server.
- The extractor scans publicly returned page and iframe HTML only. It does not execute third-party player JavaScript, inspect private browser network traffic, or bypass a login, subscription, DRM, or access control.
- Public GitHub repositories must not contain private access tokens. The workflow refuses to publish playlist URLs with query strings, fragments, or token-like paths. The generated M3U is public.
- The GitHub M3U file is a stable playlist address, not a permanent stream URL. If the source stream expires or changes, run the extraction again. Automatic renewal requires the provider's official refresh API.

## Run the workflow manually

Open Actions → Extract public HLS link → Run workflow:

https://github.com/yassineerray202/digi/actions/workflows/extract-hls.yml

Paste a public webpage URL or direct .m3u8 URL into page_url.

## Files

- index.html — simple GitHub-only interface.
- scripts/extract_hls.py — public HTML scanner and M3U generator.
- .github/workflows/extract-hls.yml — one-off GitHub Actions job.
- result.m3u — stable raw GitHub playlist file.
- result.txt — latest extraction status.