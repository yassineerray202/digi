# AI Project Handoff — Digi IPTV / Public HLS Playlist

**Prepared:** 2026-12-15  
**Repository:** https://github.com/yassineerray202/digi  
**Branch used by recent commits:** `main` (verify default branch and HEAD before changes)

> Evidence labels: **Verified (repo)** means directly inspected in GitHub source during this handoff. **Verified (history)** means explicitly reported/observed in project conversations but not independently rechecked now. **Needs verification** means the live repository or runtime behavior has not yet established it. Never treat HTTP manifest/segment success as proof of playback in an IPTV app.

## 1. Project overview and objectives

Digi is a GitHub-hosted public HLS extraction and M3U playlist project. It loads configured public player/source pages in headless Chromium, captures HLS playlist requests, validates candidate manifests and media segments, and publishes playlist files to GitHub Pages / raw GitHub.

Primary objectives:
- Maintain a stable playlist URL for IPTV Smarters and VLC.
- Refresh time-limited stream URLs automatically so manual refresh requests are not routinely needed.
- Capture dynamically generated HLS URLs from configured public player pages.
- Validate candidate HLS manifest and a media/variant segment before publishing.
- Exclude demo/test streams, duplicates, unsupported placeholders, and known-unplayable proxy entries.
- Keep deployment GitHub-only: no Render, Cloudflare Worker, or external always-on server.
- Preserve BN Sports 1 NTV source naming as `bn sports 1 (ntv source)` in group `Sports`.

The project cannot guarantee uninterrupted playback. Provider expiry, revocation, geo-restrictions, DRM/access controls, source/player changes, CDN outages, app header handling, and GitHub Actions delays remain outside the playlist's control.

## 2. Repository URL, public links, and structure

- Repository: https://github.com/yassineerray202/digi
- Owner/name: `yassineerray202/digi`
- Main branch in recent work: `main`
- Smarters playlist: https://yassineerray202.github.io/digi/smarters.m3u
- VLC/raw playlist: https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u
- Extraction workflow: https://github.com/yassineerray202/digi/actions/workflows/extract-hls.yml
- GitHub Pages root (previously reported live): https://yassineerray202.github.io/digi/

### Known paths

| Path | Role | Evidence |
|---|---|---|
| `.github/workflows/extract-hls.yml` | Extraction, scheduled refresh, checks, and publishing | Verified (repo) |
| `scripts/browser_extract.js` | Playwright/Chromium network capture | Verified (repo) |
| `scripts/extract_hls.py` | Public URL checks, page/iframe scan, HLS validation, playlist generation | Verified (repo) |
| `scripts/check_playlist.py` | Checks URLs in `result.m3u`; writes `health.txt` | Verified (repo) |
| `scripts/resolve_daddylive.py` | Optional DaddyLive resolver; currently no active channels | Verified (repo) |
| `extraction-request.txt` | Configured source-page list | Verified (repo) |
| `smarters.m3u` | Smarters playlist output | Verified (repo) |
| `result.m3u` | VLC-oriented playlist output | Verified (repo) |
| `result.txt` | Extraction report | Verified (repo) |
| `health.txt` | HTTP manifest/segment health report | Verified (repo) |
| `resolve-report.txt` | Optional resolver report | Verified (repo) |
| `README.md` | User-facing documentation | Verified (repo) |
| `index.html` | Previously described Pages UI/player | Verified (history); not re-read now |

The complete repository tree was not enumerated during this handoff; the table is not guaranteed exhaustive. Enumerate the live tree before restructuring or deleting files.

### Current configured sources (inspected in extraction-request.txt)

```text
# Public source page for Al Fajr 1 HD2
https://tv.alfajertv.com/webos/?channel=fajer1-hd2
# beIN Sports 1 — NTV source
https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us
# Trigger a fresh extraction after detecting expired published tokens.
```

The final line is a comment and is ignored by the parser.

## 3. Technologies, frameworks, architecture

**Verified in current source:**
- GitHub Actions for orchestration and scheduling.
- Python 3.12 for URL safety checks, extraction, HLS validation, playlist generation, and health reports.
- Node.js + Playwright + headless Chromium for player-page network capture.
- Static GitHub Pages for stable public file hosting and the web UI.
- M3U playlist format and HLS streams.

### Data flow
1. Workflow checks out repository and rebases/pulls current `origin/main`.
2. Sets up Python 3.12.
3. Runs precheck against existing `result.m3u`; precheck errors are intended not to block full refresh.
4. Installs Playwright and Chromium.
5. Runs `scripts/browser_extract.js` on `extraction-request.txt` (or a manual workflow-dispatch URL).
6. Browser loads each source in a separate page; records matching HLS request/response URLs and performance resource entries.
7. `scripts/extract_hls.py` consumes captures matching the exact source URL and also scans publicly returned HTML/iframe HTML.
8. Candidate URLs are safety checked and validated for an HLS manifest and a media/variant resource.
9. Valid candidates replace the configured source's previous block. When no new valid candidate exists, prior matching blocks may be retained as last-known-good entries.
10. `scripts/resolve_daddylive.py` runs; current configured channel list is empty.
11. Post-refresh `check_playlist.py` writes `health.txt`.
12. Workflow commits changed playlist/report files.
13. GitHub Pages/raw GitHub serve the committed static files.

### Output differences
- `result.m3u`: VLC-oriented; may contain `#EXTVLCOPT:http-referrer`, `#EXTVLCOPT:http-user-agent`, `#EXTVLCOPT:network-caching`, and `#EXTHTTP`.
- `smarters.m3u`: intentionally simplified to `#EXTINF` plus URL pairs. Current generator removes `#EXTHTTP` and VLC directives for Smarters compatibility. Consequently, required Referer/Origin headers may not be passed to Smarters; this is a known issue for Alfajer.

## 4. Implemented features

### Browser extraction
- Playwright Chromium with desktop Chrome user-agent.
- Separate page per configured source.
- Captures request URLs, response URLs, and resource timing entries ending in `.m3u8` / `.m3`.
- Attempts common play buttons and muted HTML5 video playback.
- `BROWSER_EXTRACT_WAIT_MS` controls capture wait, clamped to 5–30 seconds, default 20 seconds.
- Writes `browser-hls.json`.

### Python extraction / safety / validation
- Allows public HTTP/HTTPS only; rejects embedded credentials and local/private addresses.
- Checks DNS/IP and redirect targets; limits redirects, page count, response size, and request timeouts.
- Scans public HTML and linked iframe HTML.
- Matches browser-captured HLS to configured source.
- Alfajer captures are filtered for a Referer containing `channel=fajer1-hd2`.
- Tests HLS `#EXTM3U` manifest and first media/variant resource; supports nested variant playlists.
- Deduplicates URLs.
- Retains previous source blocks if no new valid candidate appears (last-known-good behavior).
- Excludes Mux demo test stream from generated playlists.
- Normalizes Alfajer metadata and NTV label/group.
- Writes `result.m3u` and `smarters.m3u`.

### Channels / health checks
The last playlist fetched in the prior task contained:
- `Al Fajr 1 HD²` — `LIVE TV`
- `bn sports 1 (ntv source)` — `Sports`

Those URLs contained signed/time-limited query data and must not be copied into documentation or logs. That playlist may now be stale.

`check_playlist.py` parses `result.m3u`, reads VLC Referer directives, validates direct HLS URLs, and writes PASS/FAIL rows to `health.txt`. It explicitly states that PASS only proves HTTP manifest/segment reachability, not playback in VLC/OTTPlayer/Smarters/TV apps. It has a special webpage-only handling for an old `bn sports 2 live` entry; this is not direct HLS playback proof.

### Demo / resolver
- Mux demo test stream filtering was added to `extract_hls.py`.
- `resolve_daddylive.py` currently has `CHANNELS = []`. The former beIN Sports 1 Player 4 proxy entry was disabled after the user reported it did not play in IPTV apps.

## 5. Current status (2026-12-15)

### Verified current configuration
- `.github/workflows/extract-hls.yml` contains cron `2-57/5 * * * *`: minute 2, 7, 12, …, 57, UTC, i.e. a five-minute configured cadence.
- The workflow refreshes configured sources every scheduled run even if old URLs still respond.
- Precheck failure is non-blocking.
- Playlist/report save step has `if: always()`.
- Validation workflow for commit `70c68dcf015c49b599a02395a0ea68fa13ba25d1` completed successfully (run #231).
- Extraction workflow run #88 (ID `49164923350`) was still **pending** at last check; its jobs endpoint returned no jobs.
- Therefore the five-minute cron is committed and source validation passed, but successful end-to-end extraction after the schedule change is **not verified**.
- Last Smarters playlist fetched in prior task had Al Fajr + NTV only; current playback/freshness was not revalidated.
- User reported NTV was the only channel working at that point; Alfajer, Demo, and the old beIN proxy source did not work. Demo and old beIN proxy were removed.

### Not confirmed
- Run #88 completion.
- Repeated schedule execution at five-minute cadence.
- Fresh URLs committed after each expiry/rotation.
- Current GitHub Pages deployment matches the latest M3U commit.
- Alfajer playback in Smarters.
- NTV playback after the currently published signed URL expires.
- Full repository tree/workflow inventory.

GitHub Actions cron is best-effort; scheduled runs may be delayed. A configured five-minute cadence is not a guarantee of exact start times.

## 6. Latest known commits

Full SHAs fetched from GitHub during handoff:

| SHA | Message | Verified change |
|---|---|---|
| `70c68dcf015c49b599a02395a0ea68fa13ba25d1` | Run automatic HLS refresh every five minutes | Changes cron from `17 */2 * * *` to `2-57/5 * * * *`; precheck no longer blocks refresh; save step uses `if: always()` |
| `9dbb0cb8ffdc655439f04979a23a51dec61902d1` | Document automatic five-minute playlist refresh | Updates README with cadence, links, limits, manual workflow instructions |
| `0935d71a37fe1d13b93cdbe6cf02975d935eb750` | Remove demo and unplayable beIN Sports 1 proxy entry from Smarters feed | Removes Mux demo and old beIN proxy from `smarters.m3u` |
| `681ad12db49f3bc28ebb1d9a29b64a1b5158862f` | Stop publishing unplayable beIN Sports 1 proxy URL | Disables old resolver channel by setting `CHANNELS = []` |
| `c059ff8247efc02721b1ff70912b5e3edb6ced7b` | Exclude demo placeholder from generated IPTV playlists | Adds Mux demo filtering in generator |
| `263a77eafbe94d5d4d3c38548422dbad0c12af86` | Trigger immediate playlist refresh | Adds harmless comment to source list to trigger workflow |

Abbreviated older commit IDs mentioned in conversation but not retrievable as full SHAs during handoff: `42e611d`, `f25f7ff`, `afa038c`, `ab82105`, `5f6d7fa`. These are **history-only**, not confirmed current HEAD:
- `42e611d`: reported playback regression fixes, proxy hardening, player fixes; user reported tests passed before push.
- `f25f7ff`: reported HLS rewriter no longer falls back to original upstream URI when rewriting fails, to avoid exposing signed URLs; regression test reportedly covered signed key URI.
- `afa038c`: reported workflow command formatting fix for a literal newline issue; user said refresh no longer needed Yacine secret.
- `ab82105`: CI reportedly green at that point.
- `5f6d7fa`: mentioned as a later main commit in a prior status.
Reconcile these with current Git history before relying on them.

## 7. GitHub Actions workflows and schedules

### Main workflow: `.github/workflows/extract-hls.yml`
Name: `Extract public HLS link`

Triggers inspected:
- Push to `main` for changes to workflow file, `extraction-request.txt`, and listed extraction scripts (`extract_hls.py`, `capture_hls.js`, `browser_extract.js`, `check_playlist.py`, `resolve_daddylive.py`).
- Schedule: `2-57/5 * * * *`.
- Manual `workflow_dispatch` with `page_url`; default is Alfajer player page.

Settings:
- `permissions: contents: write`
- concurrency group `update-vlc-playlist`, `cancel-in-progress: false`
- Job timeout: 20 minutes.

Steps inspected: checkout; pull/rebase latest main; setup Python 3.12; precheck; install Playwright/Chromium; browser capture; Python source scan; DaddyLive resolver; post-refresh check; commit changed M3U/report files.

### Other workflow
GitHub run history shows another workflow named **Validate Digi source**. Its path, triggers, and full test matrix were not fetched in this handoff. Inspect all files in `.github/workflows/`. Do not assume older `build.yml` or Yacine workflows are still active.

### Run history evidence
- User screenshot showed run #84 successful via schedule, around five hours before screenshot.
- Screenshot showed run #85 successful via commit/push, around ten minutes before screenshot.
- Screenshot showed run #83 failed with title “Fix Smarters channel parsing and retain Sports grouping on refresh.”
- After the latest cron change, extraction run #88 was pending at last connector check.
These are distinct events; a push run does not prove scheduled execution.

## 8. API integrations and deployment configuration

### Current integrations
- Alfajer player page: `https://tv.alfajertv.com/webos/?channel=fajer1-hd2`.
- NTV player page: `https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us`.
- Playwright/Chromium network capture (not a provider API).
- GitHub Actions, GitHub Contents, and GitHub Pages.
- DaddyLive resolver base URL in code: `https://chat.cfbu247.sbs/api/resolve-dlstream/`; currently unused because `CHANNELS = []`.

### Deployment model
GitHub-only: Actions runs extraction and commits output; Pages serves static files; raw GitHub serves `result.m3u`. Do not add Render, Cloudflare Worker, or always-on proxy unless owner explicitly changes architecture.

### Legacy Yacine TV API/backend context (not current design)
Prior work discussed:
- `https://github.com/aimadnet/yacinetv-api` as a reference.
- Previous repo `https://github.com/yassineerray202/yacine-tv-web`.
- `PUBLIC_API_URL`, `YACINE_RESPONSE_KEY`, Render, and a `/watch/{id}` backend route.
- A missing Yacine response secret had caused an earlier workflow issue.
- User later selected an approach to remove Render/secret dependency and use GitHub Actions + Pages with public authorized HTTPS streams.
- User later asked to remove Yacine TV channels/API-derived content.
Current inspected extraction workflow does not reference `PUBLIC_API_URL` or `YACINE_RESPONSE_KEY`. Verify repository-wide before claiming all legacy traces are removed. Do not reintroduce this design by default.

### Secrets / environment
No secrets are included in this handoff. Current inspected workflow does not use Yacine secrets. Browser script optionally reads `BROWSER_EXTRACT_WAIT_MS`; workflow dispatch reads `inputs.page_url`. Never print or commit secret values.

## 9. Known bugs and unresolved issues

### P0
1. Five-minute schedule not proven end-to-end: run #88 pending at last check. Observe several `schedule` events and confirm playlist refresh.
2. Alfajer playback in IPTV Smarters unresolved. The Smarters generator strips HTTP header directives; Alfajer may require Referer/Origin/User-Agent.
3. NTV link expiry continuity unresolved. NTV was user-confirmed working previously, but its CDN URL is signed/time-limited.
4. HTTP validation is not real playback validation.

### P1
5. Last-known-good retention can preserve an expired URL if fresh extraction fails. Add an age/expiry policy and clearly report stale retained entries.
6. GitHub schedule queue delays may violate exact timing expectations.
7. Push path filters may omit relevant source/config/test files.
8. Concurrent manual/push/schedule jobs and git push/rebase behavior need verification.
9. Failure #83's exact logs/root cause were not fetched.
10. Reports can remain stale after failed runs.
11. Alfajer browser capture requires Referer containing `channel=fajer1-hd2`; verify real player request retains this value.
12. NTV page/player changes may break generic capture logic.

### P2
13. `resolve_daddylive.py` comments mention Player 4 although channels are disabled.
14. `check_playlist.py` retains old BN Sports 2 webpage-only special case; verify whether needed.
15. README must not claim successful runtime cadence until Actions history proves it.

## 10. Previous solutions and failed attempts

### Useful / retained changes
- NTV browser extraction produced a BN Sports 1 stream the user confirmed working.
- NTV channel label/group normalized to `bn sports 1 (ntv source)` / `Sports`.
- Mux demo removed from Smarters output and filtered from future generated playlists.
- Old beIN Sports 1 Player 4 proxy disabled after app playback failure.
- Health report warns that PASS does not prove IPTV playback.
- Two-hour schedule changed to five-minute cron.
- Precheck failures made non-blocking; save/report step set to `if: always()`.

### Failed / abandoned
- Direct signed URLs expire; static M3U cannot make provider tokens permanent.
- DaddyLive Player 4 proxy passed HTTP checks at one point but user reported it did not play in IPTV apps.
- VLC header directives may not work in Smarters; current Smarters feed removes them.
- HTML-only extraction misses JavaScript-generated streams; Playwright network capture was introduced.
- Demo Mux placeholder was unwanted and removed.
- Two-hour refresh cadence did not meet user's desired renewal frequency.
- Render/backend proxy was abandoned in favor of GitHub-only static playlist generation.
- Missing `YACINE_RESPONSE_KEY` affected legacy design; new workflow should not depend on it.
- Prior workflow had a literal newline/command formatting issue (reported fixed in abbreviated commit `afa038c`).
- Prior CI report mentioned `ModuleNotFoundError` for `scripts/test_playlist_format.py` and a sys.path fix; current tests must be enumerated.
- Render free-tier sleep caused Smarters timeouts in the earlier proxy design.

## 11. Security requirements and restrictions

1. Public repo means public playlist URLs. Never commit credentials, passwords, API keys, private subscription URLs, or private access tokens.
2. Do not copy signed CDN query tokens into documentation, test fixtures, comments, issues, or logs.
3. `extraction-request.txt` must contain public source-page URLs only.
4. Preserve public URL / SSRF protections: HTTP/HTTPS only; reject embedded credentials; reject localhost/local/private IPs; validate DNS and redirect targets; limit redirects, page count, response size, and timeouts.
5. Do not bypass DRM, subscriptions, authentication, geo-restrictions, or other access controls. Use only sources the owner is authorized to access and redistribute.
6. Do not extract or publish private credentials from third-party APKs.
7. Do not publish unvalidated HLS URLs. Validate manifest and media segment first.
8. Last-known-good retention must not be misrepresented as fresh.
9. Do not introduce a proxy that leaks signed upstream URLs or weakens SSRF checks.
10. Redact query strings and token-like parameters in reports/logs.
11. Keep Actions permissions minimal; extraction currently needs `contents: write`.
12. Never claim playback success from HTTP 200 alone.

## 12. Pending tasks, prioritized

### P0 — verify automatic refresh
- [ ] Inspect current default branch HEAD and enumerate all workflows.
- [ ] Inspect extraction run #88 (ID `49164923350`) and latest scheduled runs.
- [ ] Observe at least 3–5 real `schedule` events; do not count push/manual runs.
- [ ] Confirm Playwright opens both configured sources each scheduled run.
- [ ] Confirm token rotation produces a fresh URL and playlist commit when changed.
- [ ] Confirm failed extraction does not publish empty/invalid playlist.
- [ ] Confirm Pages serves the latest committed `smarters.m3u`.

### P1 — playback
- [ ] Confirm target app (IPTV Smarters or VLC); prior conversation asked but no answer was recorded.
- [ ] Diagnose Alfajer Referer/Origin/User-Agent needs and test actual Smarters-supported syntax.
- [ ] Confirm NTV URL refresh and playback after expiry/rotation.
- [ ] Keep old beIN proxy disabled until proven in target app.

### P2 — reliability
- [ ] Add tests for M3U parsing, Sports group preservation, duplicate filtering, demo exclusion, URL redaction, source/capture matching, and last-known-good behavior.
- [ ] Add stale-link age policy and distinguish retained vs refreshed URLs in reports.
- [ ] Redact signed query strings from logs.
- [ ] Add per-source workflow summaries: capture count, validation, URL changed, retained old URL.
- [ ] Review workflow push path filters and CI triggers.
- [ ] Test concurrency and git push conflicts.

### P3 — cleanup/docs
- [ ] Enumerate repository tree and update this handoff.
- [ ] Inspect exact Validate Digi source workflow and test list.
- [ ] Fetch run #83 logs and document actual failure.
- [ ] Clean stale resolver comments/fallbacks only after tests and history review.
- [ ] Align README claims with observed runtime behavior.

## 13. Exact instructions for the next AI developer

1. Connect to GitHub account for `yassineerray202`, repository `yassineerray202/digi`. Verify actual default branch and HEAD first.
2. Enumerate full repository tree and all `.github/workflows/` files.
3. Read current versions of the main workflow, all other workflows, all scripts/tests, `extraction-request.txt`, playlists, reports, README, index, and dependency manifests.
4. Inspect run #88 and current schedule-event history. Check event types and logs. A push run does not prove cron works.
5. Confirm cron remains `2-57/5 * * * *`; verify actual scheduled execution across several cycles.
6. Compare playlist URL fingerprints without logging signed query values. Confirm changed provider tokens are captured and committed.
7. Confirm Pages deployment matches latest playlist commit.
8. Preserve channel labels/groups: Al Fajr 1 HD² / LIVE TV; BN Sports 1 (NTV source) / Sports. Do not restore historical channels just because they appear in old chats.
9. Fix Alfajer based on actual app header support; do not assume `#EXTHTTP` works in Smarters.
10. Do not re-enable DaddyLive Player 4 proxy without real app playback confirmation. Do not re-add Demo Mux.
11. Add regression tests before refactoring; run all Python tests and JS syntax checks.
12. After every push, fetch workflow runs for the exact full SHA. Report code commit, CI, extraction run, playlist publication, HTTP validation, and app playback as separate statuses.
13. Never claim “fixed/working” without verifying the corresponding layer.
14. User prefers concise English and direct implementation. Avoid asking for details already recorded. Ask one focused question only when necessary.

### Suggested verification commands (run in CI or a local clone)
```bash
python -m compileall scripts
python scripts/check_playlist.py
node --check scripts/browser_extract.js
```
These are baseline checks, not a substitute for discovering and running every existing test suite.

## Appendix A — source implementation details

### `scripts/browser_extract.js`
- Reads source list from CLI arg, default `extraction-request.txt`; ignores comments/blank lines.
- Uses Chromium desktop Chrome UA.
- Each source gets its own browser page.
- Navigation: DOM content loaded, 45-second timeout; initial 2.5-second wait.
- Attempts video playback and common play buttons.
- Waits configurable capture period (default 20 seconds; min 5 sec, max 30 sec), scans performance resources, then waits another 12 seconds.
- Records URLs matching HLS extensions and writes `browser-hls.json`.

### `scripts/extract_hls.py`
- Limits: `MAX_BYTES=2 MiB`, `MAX_PAGES=5`, `MAX_REDIRECTS=4`.
- Uses DNS/IP validation and redirect validation.
- HLS validator follows nested variant playlists and probes a segment.
- Source matching has legacy branches for DaddyLive, Alfajer, NTV, MBC/test, and Alwan.
- For live24 source, only first candidate is retained (legacy code).
- Mux demo filtering is implemented.
- Smarters output strips VLC/EXTHTTP headers; known trade-off.

### `scripts/check_playlist.py`
- Reads `result.m3u`, not `smarters.m3u`.
- Uses VLC Referer directive if present.
- Writes `health.txt`.
- Explicitly disclaims app playback validation.

### `scripts/resolve_daddylive.py`
- Resolver API base: `https://chat.cfbu247.sbs/api/resolve-dlstream/`.
- `CHANNELS = []` currently; resolver does not refresh any channel.
- Rejects proxy-only responses and seeks direct M3U8 candidates.
- Old Player 4 source disabled due to user playback report.

## Appendix B — historical channels / sources (not necessarily current)

Earlier chats mentioned Alwan Sports, DaddyLive beIN Sports 1/2/3, MBC channels, live24 sports event feeds, and Yacine TV channels/API content. User later requested removal of Yacine content and some Alwan/BN channels. Do not restore historical channels automatically. Current `extraction-request.txt` and live playlist are authoritative for configured/published state.

## Appendix C — external references
- Repo: https://github.com/yassineerray202/digi
- Workflow: https://github.com/yassineerray202/digi/actions/workflows/extract-hls.yml
- Smarters playlist: https://yassineerray202.github.io/digi/smarters.m3u
- VLC playlist: https://raw.githubusercontent.com/yassineerray202/digi/main/result.m3u
- Historical Yacine API reference: https://github.com/aimadnet/yacinetv-api
- Previous repository: https://github.com/yassineerray202/yacine-tv-web

---
**End of handoff.**
