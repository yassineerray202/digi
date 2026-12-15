# AI_HANDOFF.md — Digi Project Handoff

> **Purpose:** Give a new AI developer enough verified context to continue work on Digi without relying on prior ChatGPT conversations.
>
> **Prepared:** 2026-12-15 (UTC)
>
> **Repository inspected:** `https://github.com/yassineerray202/digi`, branch `main`
>
> **Evidence policy:** “Verified” means observed in the live GitHub repository or an inspected project conversation/file. “Historical” means a previous decision or event recorded in project conversation history. “Needs verification” means the current repository or an actual target IPTV player must be checked before relying on it. This document deliberately does not include secrets, access tokens, signed stream tokens, or credentials.

---

## 1. Project overview and objectives

**Digi** is a static, GitHub-hosted live-TV channel manager and playlist publisher. Its main goal is to let the owner configure public/authorized channel player pages, extract the direct HLS playback URL used by those pages, validate it, and publish channel entries into two M3U playlists:

- IPTV Smarters: `smarters.m3u`
- VLC / general M3U: `result.m3u`

The project also has a browser-based channel catalogue/player (`index.html`) and a GitHub-backed management page (`manager.html`).

### Core intended flow

1. Owner adds or edits a channel in the manager.
2. Manager writes channel metadata to `channels.json`.
3. Manager dispatches the GitHub Actions workflow.
4. Workflow opens configured source pages in headless Chromium/Playwright and captures HLS requests; Python extraction also scans public HTML and linked iframes.
5. Extracted candidates are validated as HLS manifests and a media segment.
6. Valid direct URLs are written into both playlists; previous working entries should be retained when extraction fails.
7. GitHub Pages serves the website and Smarters playlist; GitHub raw content serves the VLC playlist.

### Important product boundary

Digi currently publishes **direct upstream HLS URLs**. It does not provide a stable proxy/relay endpoint, and it cannot make provider tokens permanent. External players must be able to fetch the upstream URL and any required headers. A static M3U cannot run a playback-time login/session exchange or renew a token while a player is already playing.

---

## 2. GitHub repository and structure

- **Repository:** `https://github.com/yassineerray202/digi`
- **Default branch:** `main`
- **Repository visibility:** Public (verified from repository API metadata).
- **GitHub Pages site:** `https://yassineerray202.github.io/digi/`
- **Manager:** `https://yassineerray202.github.io/digi/manager.html`
- **Smarters playlist:** `https://yassineerray202.github.io/digi/smarters.m3u`
- **VLC/raw playlist:** `https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u`
- **Actions:** `https://github.com/yassineerray202/digi/actions`

### Current repository tree (observed on main)

```text
.github/
  workflows/
    extract-hls.yml
    validate.yml
.gitignore
.nojekyll
README.md
alwan-result.txt
channels.json
extraction-request.txt
health.txt
index.html
manager.html
resolve-report.txt
result.m3u
result.txt
scripts/
  browser_extract.js
  capture_hls.js
  check_playlist.py
  extract_hls.py
  refresh_alwan.py
  resolve_daddylive.py
  test_site.py
tests/
  test_extractor.py
  test_refresh_alwan.py
smarters.m3u
```

The tree above is a point-in-time snapshot; verify it against GitHub before making changes. The previously added `scripts/import_live_events.py` and `live-events-report.txt` were deleted when the live-events feed was removed.

### Key file responsibilities

| Path | Observed responsibility |
|---|---|
| `channels.json` | Authoritative configured channel list and source-page metadata. |
| `manager.html` | Browser UI for GitHub connection, channel CRUD, and Actions dispatch. |
| `index.html` | Static channel garden, playlist importer/exporter, HLS.js browser player. |
| `scripts/browser_extract.js` | Playwright/Chromium network capture of HLS requests from configured pages. |
| `scripts/capture_hls.js` | Earlier/alternate Playwright capture implementation; current workflow calls `browser_extract.js`. |
| `scripts/extract_hls.py` | Public-page/iframe scanning, candidate validation, M3U parsing and publishing. |
| `scripts/check_playlist.py` | Health-checks currently published entries and writes `health.txt`. |
| `scripts/resolve_daddylive.py` | Resolver integration code; currently has no enabled channels (see unresolved issues). |
| `scripts/refresh_alwan.py` | Separate Alwan refresh helper; current workflow does not call it. |
| `scripts/test_site.py` | Static HTML/JavaScript checks for the channel garden. |
| `tests/test_extractor.py` | Unit tests for extraction, URL handling, playlist output, and source matching. |
| `tests/test_refresh_alwan.py` | Unit tests for Alwan-only playlist replacement. |
| `.github/workflows/extract-hls.yml` | Scheduled/manual extraction and playlist refresh/publish. |
| `.github/workflows/validate.yml` | Push/PR syntax checks and unit tests. |
| `health.txt`, `result.txt`, `resolve-report.txt`, `alwan-result.txt` | Runtime reports; contents can become stale after the next run. |

---

## 3. Technologies, frameworks and architecture

### Current verified stack

- Static hosting: GitHub Pages.
- Source control and automation: GitHub repository + GitHub Actions.
- Frontend: plain HTML, CSS and browser JavaScript (no React/Vite build observed in current tree).
- Browser playback: HLS.js loaded from jsDelivr in `index.html`; native HLS playback is also attempted when available.
- Browser automation: Node.js 20 in validation workflow; Playwright + headless Chromium installed dynamically in extraction workflow.
- Backend/extraction scripts: Python 3.12 and standard-library HTTP, URL, HTML parsing and IP validation modules.
- Playlists: standard M3U with `#EXTINF` metadata; VLC-specific options are included in `result.m3u` when required.
- GitHub API: browser manager calls GitHub REST API directly to read/write repository contents and dispatch Actions.

### Architecture

```text
Browser / owner
  ├── index.html (GitHub Pages channel catalogue and browser player)
  └── manager.html (GitHub repository control panel)
          │
          ├── GitHub REST Contents API → channels.json / M3U files
          └── GitHub REST Actions API → workflow_dispatch
                         │
                         ▼
GitHub Actions: extract-hls.yml
  ├── checkout main
  ├── Python 3.12 + site validation
  ├── Playwright + Chromium network capture
  ├── Python page/iframe scan and HLS validation
  ├── optional resolver step (currently no configured resolver channels)
  ├── playlist health check
  └── commit/push generated playlists and reports
                         │
                         ▼
GitHub Pages / raw GitHub
  ├── smarters.m3u
  └── result.m3u
                         │
                         ▼
External IPTV player fetches the direct upstream HLS URL
```

### Historical architecture decisions (superseded)

- The repository was migrated from `mayaedawrd-lang/digi` to `yassineerray202/digi` after the old repository became inaccessible (historical project conversation, 2026-12-10).
- An earlier design included a Cloudflare Worker/Wrangler proxy and a Device Flow/OAuth proxy. These were subsequently removed from the current Digi repository. The current manager uses a manually entered GitHub fine-grained PAT.
- User explicitly asked to remove Cloudflare completely and use direct public HLS links and GitHub Actions. Do not reintroduce Cloudflare/Render or a proxy without a new explicit decision.
- No current Render deployment or backend service is part of the observed repository.

---

## 4. Implemented features

The following are implemented in the current code as inspected; do not interpret this list as proof that every provider/player combination works.

### Channel management

- Add, edit, delete configured channels.
- Store channel ID, name, category/group, source URL, referer and optional allowed-host metadata in `channels.json`.
- Trigger a full refresh after channel changes.
- Individual refresh button dispatches the workflow with the selected source URL.
- Manager displays configured channels and recent Actions runs.
- Manager currently labels entries **Configured**, not **Working/Playable**. “Configured” means registered in configuration only.

### Extraction and validation

- Static HTML scanning for absolute/relative HLS URLs.
- Linked iframe scanning with bounded page count.
- Browser network request/response capture in Chromium, including iframe activity.
- Candidate HLS manifest validation and at least one media-segment request.
- Redirect validation and public-IP checks in the Python extraction path.
- Previous playlist entries can be retained when a source does not yield a newly validated candidate (verify matching logic in the current code before changing it).
- HLS master/child playlist handling is partially supported by the validator; inspect `extract_hls.py` before assuming full HLS feature coverage.

### Playlists and web UI

- Generate `smarters.m3u` and `result.m3u`.
- `index.html` parses M3U entries, filters/searches/sorts channels, plays HLS in browser when CORS and format allow, imports a local M3U file, loads a remote playlist URL, and exports selected/all channels.
- Manager provides direct links to the published playlists and Actions page.
- The Smarters output was deliberately changed to omit unsupported `#EXTHTTP` and `#EXTVLCOPT` lines after the user showed screenshots where Smarters rendered `#EXTHTTP` as part of channel names. The VLC playlist retains VLC header metadata.
- Health report distinguishes HTTP reachability from actual player playback.

### Current configured channels (verified from `channels.json`)

1. **Al Fajr 1 HD²**
   - ID: `alfajr1`
   - Group: `LIVE TV`
   - Source: `https://tv.alfajertv.com/webos/?channel=fajer1-hd2`
   - Referer: same page
   - Allowed host: `.alfajertv.com`

2. **BN Sports 1 (NTV source)**
   - ID: `bn1`
   - Group: `Sports`
   - Source: `https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us`
   - Referer: same page
   - Allowed hosts: `.ntv.st`, `.cdnlivetv.tv`

**BN Sports 2 is intentionally removed.** User explicitly requested its removal from both playlists and its source configuration. Do not restore it unless the user asks.

---

## 5. Current project status (latest observed)

### Verified current playlist health

The current checked-in `health.txt` reports:

- 2 direct HLS entries passed.
- 0 direct HLS entries failed.
- 0 page-only entries.
- Al Fajr 1 HD²: manifest HTTP 200 and media segment HTTP 206.
- BN Sports 1: manifest HTTP 200 and media segment HTTP 200.

This is an HTTP reachability check only. It **does not prove playback** in IPTV Smarters, VLC, OTTPlayer, TiviMate, or any TV device. Actual playback must be tested separately.

### Verified current playlist composition

- Current checked-in Smarters playlist had 2 configured channels at the last inspection: Al Fajr 1 HD² and BN Sports 1.
- Current checked-in VLC playlist had the same 2 channels and VLC-specific referer/user-agent options.
- No BN Sports 2 entry was present in `channels.json` or playlists at the last inspection.
- No live-events-feed event entries were present after the user requested the feed removal.

### Important operational caveats

- The latest observed `main` commit at the time of handoff was `df6ae26bdeea` (full SHA in §6).
- A refresh run had updated the playlists and health report; verify the latest run and playlist contents again before relying on them.
- Provider URLs may contain expiring signed tokens. A successful refresh today does not guarantee a URL will work later.
- GitHub scheduled workflows are best-effort; `*/5 * * * *` does not guarantee execution at exact five-minute intervals.
- IPTV Smarters may cache a playlist. If it shows old entries, force a playlist reload or remove/re-add the playlist URL.

---

## 6. Latest known commits and changes

Latest observed commits on `main` (December 14, 2026):

| Short SHA | Commit message | Significance |
|---|---|---|
| `df6ae26bdeea` | Refresh channels and import live events every five minutes | Latest observed commit; automated playlist/report update after importer removal. Full SHA: `df6ae26bdeea…` (verify via GitHub). |
| `38d5b54fbb3e` | Remove live-events feed importer artifacts | Deleted importer script/report. |
| `54f9bc5aba49` | Remove live-events feed importer artifacts | Related cleanup commit. |
| `4eda45f6e287` | Remove imported live-event entries from Smarters playlist | Removed imported event entries. |
| `12f635d16f8f` | Remove imported live-event entries from VLC playlist | Removed imported event entries. |
| `7b62c4a18d55` | Disable live-events feed importer | Removed importer step and path from workflow. |
| `e23b457e1bef` | Clean Smarters playlist metadata and group live events under Sports | Interim Smarters compatibility cleanup; event entries were later removed. |
| `d096bb0c9033` | Keep Smarters M3U free of unsupported header tags | Changed extractor to keep Smarters output free of unsupported metadata lines. |
| `4b6ae545f188` | Make live-event playlist entries Smarters compatible | Interim importer formatting fix; importer later removed. |
| `ea192f0d925e` | Add validated live-events M3U importer | Added importer; later deleted. |
| `bc9d93d5d94c` | Run live-events import on every scheduled refresh | Added importer workflow step; later removed. |
| `7e2aae9c3415` | Automatic ten-minute direct HLS link refresh | Earlier refresh/publish commit. |
| `b98911e183e1`, `573c039e27b8`, `08e336b09fe9` | Remove BN Sports 2 from VLC / Smarters / source configuration | User-directed BN2 removal. |
| `f7464e575596`, `02d802e1209d` | Use the requested BN Sports 2 direct HLS URL | Temporary BN2 URL change; superseded by later removal. |
| `dd6ff0fb2bc6` | Preserve per-channel HTTP headers for BN Sports 1 and 2 in Smarters | Earlier header handling; Smarters header behavior later simplified. |

**Important:** The full SHA for the latest observed commit is `df6ae26bdeea` plus the repository API returned the complete value `df6ae26bdeea` only in truncated display; verify the exact SHA on GitHub before scripting against it. The latest full SHA may be fetched from the commits API.

Earlier project-history commits include:
- `c8f3c9e`: manager/dashboard work.
- `94dcb14`: OAuth Client ID configuration.
- `3910df5`: Cloudflare Worker GitHub-auth proxy.
These are historical only; current tree no longer contains the Worker files and current manager uses PAT entry.

---

## 7. GitHub Actions workflows and schedules

### `.github/workflows/extract-hls.yml`

**Workflow name:** `Extract public HLS link`

Triggers:
- Push to `main` when selected paths change.
- Scheduled cron: `*/5 * * * *` (every five minutes, best-effort).
- Manual `workflow_dispatch` with optional `page_url` input.

Observed steps:
1. Checkout repository.
2. `git pull --rebase origin main`.
3. Set up Python 3.12.
4. Run `python scripts/test_site.py`.
5. Run playlist precheck (`python scripts/check_playlist.py`); failures do not block full refresh.
6. Install Playwright and Chromium.
7. Generate source request list from `channels.json` or use manual `page_url`.
8. Run `node scripts/browser_extract.js`.
9. Run `python scripts/extract_hls.py` against the configured sources.
10. Run `python scripts/resolve_daddylive.py`.
11. Run `python scripts/check_playlist.py`.
12. Commit and push playlist/report files if changed.

Concurrency group: `update-vlc-playlist`; cancellation disabled.
Permissions: `contents: write`.
Job timeout: 20 minutes.

**Current workflow inconsistencies to fix:**
- The precheck echo still says it is “importing live events every five minutes,” even though the importer was removed.
- Commit message still says “Refresh channels and import live events every five minutes.”
- README and manager UI say refresh every 10 minutes, while workflow cron is every 5 minutes.
- `scripts/refresh_alwan.py` is not called by this workflow.
- Push path list mentions `scripts/generate_configured_playlists.py`, which was not present in the current repository tree.

### `.github/workflows/validate.yml`

Triggers:
- Push to `main`.
- Pull requests targeting `main`.

Permissions: `contents: read`.

Observed checks:
- Python 3.12.
- `python -m py_compile scripts/extract_hls.py`.
- `python -m unittest discover -s tests`.
- Node.js 20.
- Extract inline JS from `index.html` and run `node --check`.
- Extract inline JS from `manager.html` and run `node --check`.

No test in the current workflow was observed for full real-player playback.

---

## 8. API integrations and deployment configuration

### Current integrations

1. **GitHub REST API**
   - Manager uses `https://api.github.com`.
   - Reads/writes repository content (notably `channels.json`, playlist files).
   - Dispatches workflow `extract-hls.yml`.
   - Reads recent workflow runs.
   - Manager expects an authenticated GitHub token with repository-scoped permissions.

2. **Configured channel providers**
   - Al Fajr source page: `tv.alfajertv.com`.
   - BN Sports 1 source page: `ntv.st`; captured direct media URL host observed as `cdnlivetv.tv`.

3. **DaddyLive resolver (currently inactive)**
   - `scripts/resolve_daddylive.py` contains resolver endpoint `https://chat.cfbu247.sbs/api/resolve-dlstream/`.
   - Its current `CHANNELS = []`; no resolver channels are enabled.
   - Treat this integration as dormant until a new authorized use case is approved and tested.

4. **HLS.js**
   - Loaded by the browser site from jsDelivr.

### Deployment

- Frontend and Smarters playlist are served by GitHub Pages.
- VLC playlist is available through raw.githubusercontent.com.
- GitHub Actions runs on GitHub-hosted Ubuntu runners.
- No Render service, Cloudflare Worker, or active custom backend was found in the current repository tree.

### Manager authentication (sensitive operational note)

Current `manager.html` displays a one-time GitHub fine-grained PAT input. The token is held in the JavaScript variable `token` in the active browser tab and is not intentionally written to local storage or repository files. The UI asks for:
- Contents: Read and write.
- Actions: Read and write.
- Metadata: Read-only.

Never ask the user to paste the PAT into ChatGPT. Never commit it, log it, put it in a URL, or include it in this handoff. Disconnect clears the in-memory variable, but browser lifecycle/security behavior should be reviewed.

Historical Device Flow/Cloudflare Worker OAuth implementation was removed; do not assume it still exists.

---

## 9. Known bugs and unresolved issues

### Confirmed or strongly indicated by current source inspection

1. **Status is misleadingly coarse.**
   - Manager shows “Configured” for every saved source.
   - It does not expose a per-channel extraction/playback status.
   - A saved source is not necessarily extractable or playable.

2. **Stale refresh interval text.**
   - Actual workflow cron is every five minutes.
   - README and manager UI still say every ten minutes.
   - Workflow echo and commit message still mention importing live events after that feature was removed.

3. **Stale BN Sports 2 reference.**
   - `scripts/check_playlist.py` still contains a `PLAYER1_PAGE_URLS` mapping for label `bn sports 2 live`.
   - BN Sports 2 was removed from configuration and playlists. Clean this obsolete mapping unless a future explicit requirement reintroduces BN2.

4. **Alwan refresh helper is orphaned and currently failing.**
   - `scripts/refresh_alwan.py` exists and has tests, but the current workflow does not call it.
   - Checked-in `alwan-result.txt` reported an `InvalidURL` because the configured Alwan URL had a newline/control character.
   - User had earlier asked to remove/focus away from Alwan in project history; current `channels.json` includes only AlFajr and BN1. Do not activate Alwan without confirming current user intent.

5. **DaddyLive resolver is dormant.**
   - `resolve_daddylive.py` has `CHANNELS = []`, so it does not refresh any channels.
   - It still performs a no-op workflow step and references an external resolver API. Decide whether to remove it or intentionally re-enable only with explicit authorized sources.

6. **Workflow push/commit behavior needs a careful audit.**
   - Workflow commits playlist/report changes, then removes temporary capture files, resets, fetches, rebases and pushes.
   - Verify the exact git sequence and staged files before modifying; ensure no generated files or temporary captures are accidentally committed.
   - Workflow `push.paths` includes a missing `scripts/generate_configured_playlists.py` path.

7. **Smarters metadata compatibility.**
   - Earlier output inserted `#EXTHTTP` in Smarters entries, and IPTV Smarters Pro displayed literal text such as “#EXTHTTP…” in channel names (user-provided screenshots).
   - Current extractor deliberately keeps Smarters to clean `#EXTINF` + URL pairs. VLC output retains request header options.
   - This means Smarters may not send provider-required Referer/Origin headers. The BN1 URL passed HTTP checks, but actual Smarters playback was not confirmed. Do not re-add unsupported tags without a real compatibility test.

8. **Individual refresh may be semantically wrong.**
   - `manager.html` `refreshOne(id)` dispatches the workflow with only the source URL as `page_url`.
   - Manual `page_url` mode processes one source; verify how the extracted result is associated with the configured channel name/group and how previous entries are matched. Do not assume it behaves identically to a full refresh.

9. **HLS validator coverage is limited.**
   - `health.txt` validates an HLS manifest and one media segment.
   - It does not prove key URI access, all child playlists/audio renditions, multiple consecutive segments, codecs, long-term session validity, DRM status, or playback in the target IPTV app.

10. **README and manager documentation are stale.**
    - README says every 10 minutes.
    - Manager says every 10 minutes.
    - Actual workflow cron is `*/5 * * * *`.

### Historical user-reported playback problems

- BN Sports 1/2 previously failed in IPTV Smarters and sometimes VLC while other channels played.
- A BN Sports 2 URL was found at `cdn.hdm1.net/beINAR2/index.m3u8`; user supplied a specific signed direct URL and said an alternate captured URL did not work. BN2 was later explicitly removed entirely.
- Browser capture for BN2 previously showed actual Referer `https://wideiptv.top/`; BN1 used the NTV source page. Header handling was modified, but actual app playback was never conclusively proven.
- User emphasized that “HTTP 200” or a green GitHub workflow is not enough to claim playback works.
- Token expiry and provider session binding are recurring issues.

---

## 10. Previous solutions and failed attempts

### Architecture/deployment attempts

- Old repository `mayaedawrd-lang/digi` became inaccessible; project moved to `yassineerray202/digi`.
- Cloudflare Worker/Wrangler and OAuth proxy were tried historically, including Worker GitHub-auth proxy commits. User later required Cloudflare to be completely removed; current repository has no Worker.
- A Render backend/public API approach was discussed in other IPTV work, but Digi's current selected architecture is static GitHub Pages + Actions and direct URLs. Do not reintroduce Render.

### Channel extraction/refresh attempts

- Static/direct HLS links were tried, but short-lived tokens expired.
- Playwright browser network capture was added to let page/player JavaScript run and capture actual HLS requests.
- HTML/iframe scanning alone was insufficient for some providers, so browser capture was retained.
- Previous direct link checks sometimes passed HTTP manifest/segment tests but still failed in IPTV apps.
- Resolver-based Player 4 and Player 1 paths were considered; proxy/player-page URLs were rejected when direct HLS was not confirmed or OTT-player compatibility was uncertain.
- Current `resolve_daddylive.py` has its resolver channel list disabled.

### BN Sports 2 lifecycle

- BN2 was added to `channels.json` and attempted through a live player/watch page.
- Several direct HLS candidates were tested; the user supplied a specific preferred `cdn.hdm1.net/beINAR2/index.m3u8?token=...` URL after rejecting another candidate.
- The preferred URL was temporarily inserted into both playlists.
- User then requested BN2 removal; its config and playlist entries were deleted.
- BN2 must remain removed unless explicitly re-requested.

### Live-events feed lifecycle (must remain removed)

- User requested automatic import from `https://livelive24.com/api/sports_data/all_sports.m3u8` on every refresh.
- An importer was added and temporarily imported 17 HLS event entries into both playlists; a report stated “17 validated channel(s)”.
- User screenshots showed Smarters displaying `#EXTHTTP...` literal text in channel labels. Smarters playlist was cleaned to only EXTINF + URL lines and the 17 imported event channels were grouped under Sports.
- User then explicitly requested removal of that source.
- Workflow import step was removed, importer script and report deleted, and imported event entries removed from both playlists.
- Verified after removal: no feed URL reference, no importer reference, and no imported event marker/channel IDs in workflow and playlists.
- **Do not restore the feed or its channels.**

### Alwan

- A separate `refresh_alwan.py` helper was added with its own unit test.
- It is not currently part of the active workflow and its latest report showed an invalid URL due to newline contamination.
- Prior history includes a user request to remove Alwan/focus only on BN channels; current config has Al Fajr 1 and BN1, so verify user intent before making Alwan an active source.

---

## 11. Security requirements and important restrictions

These are hard requirements for future work:

1. Never include PATs, API keys, passwords, cookies, bearer tokens, signed URLs, or other secrets in this document, commits, logs, issues, screenshots, or public files.
2. Never ask the user to paste a GitHub PAT into ChatGPT. The manager accepts it in the browser only.
3. Never commit tokens from HLS query strings as examples. The signed BN2 URL previously supplied by the user is historical and must not be copied into docs or code.
4. Treat all imported URLs and metadata as untrusted.
5. Reject localhost, private, loopback, link-local, metadata-service and other non-public destinations for server-side requests.
6. Revalidate every redirect destination; limit redirect count, response size, timeouts, and number of pages/iframes.
7. Do not bypass DRM, logins, subscriptions, paywalls, CAPTCHA, geographic restrictions, device attestation, app signatures, or provider access controls.
8. Do not impersonate provider apps or reverse-engineer protected credential exchanges.
9. Use only publicly accessible or explicitly authorized source pages/streams and documented provider APIs.
10. Do not expose private upstream stream URLs or credentials by default. Public M3U output should contain only channels the owner is authorized to publish.
11. A stream must not be marked “Working/Online” based only on extraction, HTTP status, or a workflow pass. Use honest labels such as Configured, Extracted, HTTP-check passed, or Player-tested.
12. Do not invent a direct URL or claim playback success without a real test in the named player.
13. Do not store browser cookies or session secrets in public playlist metadata. Preserve only non-sensitive headers when required and permitted.
14. Avoid arbitrary open proxy behavior. Current design is direct HLS publishing, not a general-purpose proxy.

---

## 12. Pending tasks, prioritized

### P0 — Reconcile documentation and workflow truth

- [ ] Update README refresh schedule to five minutes (or change workflow to the user-approved schedule; do not silently choose).
- [ ] Update manager UI refresh schedule text to match the actual cron.
- [ ] Remove stale “import live events” wording from workflow echo and commit message.
- [ ] Confirm latest workflow is still scheduled at `*/5 * * * *`.
- [ ] Remove obsolete BN Sports 2 fallback mapping from `scripts/check_playlist.py`.
- [ ] Remove the missing `scripts/generate_configured_playlists.py` path from workflow push filters, or add the script if intentionally needed.

### P1 — Make channel status truthful and extraction deterministic

- [ ] Add per-channel extraction/validation result in a machine-readable report, keyed by stable channel ID (not only display name).
- [ ] Update manager UI to distinguish Configured, Extracted, HTTP-check passed, Failed, and Player-tested.
- [ ] Fix/verify `refreshOne(id)`: it currently dispatches one source as `page_url`; ensure the output is associated with the right channel ID/name/group and does not overwrite unrelated entries.
- [ ] Add regression tests for adding, editing, deleting and refreshing one channel.
- [ ] Preserve last-known-good entry on extraction/validation failure, and test this explicitly.

### P1 — Improve HLS validation without overclaiming

- [ ] Validate master playlist child variants, media playlists, audio renditions, encryption key URIs when legitimately present, and multiple successive media segments.
- [ ] Validate MIME/content signatures, not only HTTP status.
- [ ] Record token expiration only when reliably parseable.
- [ ] Report failures separately (expired token, HTTP denial, invalid manifest, segment failure, key failure, unsupported format).
- [ ] Keep HTTP validation separate from actual IPTV-player testing.

### P2 — Clean up dormant/obsolete integrations

- [ ] Decide whether `scripts/resolve_daddylive.py` should be removed (currently no channels enabled) or retained with explicit documentation and tests.
- [ ] Decide whether `scripts/refresh_alwan.py`, its tests, and `alwan-result.txt` should be removed or repaired; do not activate automatically without user confirmation.
- [ ] Remove stale historical provider references from scripts and docs where no longer used.
- [ ] Verify no old BN2, Alwan, or live-events-feed entries remain in current files or generated output.

### P2 — Playlist/player compatibility

- [ ] Test current `smarters.m3u` in IPTV Smarters Pro on the user's device.
- [ ] Test `result.m3u` in VLC.
- [ ] If a provider requires Referer/Origin headers, test what each target player supports before deciding where/how to include them.
- [ ] Keep Smarters output clean: the user’s screenshots showed unsupported `#EXTHTTP` metadata appearing as part of the channel name.
- [ ] Document that a playlist refresh in GitHub does not guarantee the IPTV app reloads it automatically.

### P3 — Improve project maintenance

- [ ] Add tests for workflow YAML consistency, expected repository paths, and playlist formatting.
- [ ] Add a safe release/change log or maintain this handoff as decisions change.
- [ ] Ensure runtime reports are refreshed and not stale when displayed.
- [ ] Consider moving workflow action versions to pinned SHAs only if the user wants that maintenance/security hardening and the project can support it.

---

## 13. Exact instructions for the next AI developer

1. **Start by fetching the live repository.** Do not rely on this handoff as a substitute for checking `main`. Inspect the tree, recent commits, `channels.json`, both playlists, health report, workflows, README, manager and extraction scripts.
2. **Preserve the current user decisions:**
   - Keep repository `yassineerray202/digi`.
   - Keep GitHub Pages + GitHub Actions + direct public/authorized HLS URL architecture.
   - Do not reintroduce Cloudflare, Render, Worker proxying, or a backend unless asked.
   - Keep BN Sports 2 removed.
   - Keep the live-events feed `all_sports.m3u8` removed. Do not re-add its channels/importer.
   - Do not automatically restore Alwan; confirm user intent first.
3. **Do not treat a green workflow as playback proof.** Verify extraction, manifest, segment, and then the actual requested IPTV app separately.
4. **Never invent stream URLs or use old signed URLs.** They expire and may be tied to an IP/session. Never copy historical tokenized URLs from old conversations into code/docs.
5. **Before modifying playlists, parse M3U blocks correctly.** Preserve the `#EXTM3U` header, each `#EXTINF` block, and only the required metadata. Avoid duplicate channels. Keep Smarters output free of unsupported header directives unless actual testing proves compatibility.
6. **Use stable channel IDs.** Avoid matching only on display names; names can change and can collide. Ensure one-channel refresh updates only that channel.
7. **Retain last-known-good entries** if extraction fails. Never replace a working playlist entry with a webpage URL, a placeholder, a proxy URL, or an unvalidated candidate.
8. **Run the full validation suite before committing:**
   - `python scripts/test_site.py`
   - `python -m py_compile scripts/extract_hls.py`
   - `python -m unittest discover -s tests`
   - Node syntax checks for inline JS in `index.html` and `manager.html` (as the workflow does)
   - `python scripts/check_playlist.py`
   - Inspect both playlist files and confirm channel counts/labels/URLs.
9. **Inspect the actual GitHub Actions run after a push.** Verify conclusion, relevant steps, generated playlist commit, and health report. A commit being accepted is not proof that the workflow completed.
10. **Do not expose secrets.** Never request or print the manager PAT, cookies, provider tokens, or signed URLs.
11. **Be transparent and concise with the user.** State exactly what changed, what was tested, and what remains unverified. Do not say “fixed” unless the exact reported problem has been reproduced and the correction verified.
12. **Update this file after material architectural decisions or changes** so the next AI has a reliable handoff.

---

## 14. Verification checklist for this handoff

| Item | Evidence/status |
|---|---|
| Repository URL and current tree | Verified against GitHub API on 2026-12-15. |
| Current branch and configured channels | Verified against `main` and `channels.json`. |
| Current workflow cron | Verified: `*/5 * * * *`. |
| Current playlist health | Checked-in `health.txt`: 2 manifest/segment HTTP passes. |
| Actual IPTV Smarters/VLC playback | Not verified by repository checks. |
| BN Sports 2 removal | Verified absent from config/playlists at last inspection; stale check-script mapping remains to clean. |
| Live-events feed removal | Verified importer and report deleted; workflow and playlists contain no feed references/event entries. |
| Cloudflare/Render deployment | Not present in current repository tree; historical designs were removed/superseded. |
| Alwan helper | Present but orphaned; last report showed URL newline error. |
| DaddyLive resolver | Present but dormant (`CHANNELS = []`). |
| README/manager refresh text | Known stale (10-minute text vs 5-minute cron). |
| Exact latest full commit SHA | Retrieve from GitHub commits API; abbreviated SHA observed as `df6ae26bdeea`. |

*End of handoff.*
