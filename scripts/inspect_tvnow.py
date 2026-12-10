#!/usr/bin/env python3
"""Inspect the public TVNow embed page and shipped app bundle."""
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
import sys
sys.path.insert(0, "scripts")
import extract_hls

URLS = [
    "https://tvnow247.top/embed/bein-sports-1-arabic",
    "https://tvnow247.top/assets/embed-DG1awi66-mx3zze6r.js",
    "https://tvnow247.top/assets/embed-legacy-DJAd3F0H-mx3zze6r.js",
    "https://tvnow247.top/assets/streamService-lPwQul3E-mx3zze6r.js",
    "https://tvnow247.top/assets/channels-BO0sdlCB-mx3zze6r.js",
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

def main():
    dumped = []
    for url in URLS:
        try:
            request = Request(url, headers={
                "User-Agent": UA, "Accept": "*/*", "Referer": URLS[0]
            })
            opener = build_opener(extract_hls.Redirects())
            with opener.open(request, timeout=18) as response:
                body = response.read(2 * 1024 * 1024 + 1)[:2 * 1024 * 1024]
                final = response.geturl()
                content_type = response.headers.get("Content-Type", "")
            p = urlsplit(final)
            dumped.append(
                f"===== {p.hostname}{p.path} ({content_type}, {len(body)} bytes) =====\n"
                + body.decode("utf-8", errors="replace")
            )
        except Exception as exc:
            dumped.append(f"===== {url} =====\nERROR {type(exc).__name__}: {str(exc)}")
    text = "\n\n".join(dumped)
    with open("tvnow-player-source.txt", "w", encoding="utf-8") as stream:
        stream.write(text + "\n")

    # Test the exact public resolver contract called by the player bundle.
    api_lines = []
    player_referrers = {
        "91": "https://tvnow247.top/embed/bein-sports-1-arabic",
        "92": "https://tvnow247.top/embed/bein-sports-2-arabic",
    }
    for channel_id, referer in player_referrers.items():
        for source_mode in ("cast", "r2", None):
            suffix = f"?src={source_mode}" if source_mode else ""
            api_url = f"https://chat.cfbu247.sbs/api/resolve-dlstream/{channel_id}{suffix}"
            try:
                req = Request(api_url, headers={
                    "User-Agent": UA,
                    "Accept": "application/json, text/plain, */*",
                    "Referer": referer,
                    "Origin": "https://tvnow247.top",
                })
                opener = build_opener(extract_hls.Redirects())
                with opener.open(req, timeout=18) as response:
                    payload = response.read(1024 * 1024).decode("utf-8", errors="replace")
                    status = response.status
                import json
                data = json.loads(payload)
                api_lines.append(
                    f"API channel={channel_id} src={source_mode or 'default'} HTTP={status} keys={','.join(sorted(data.keys()))}"
                )
                candidate = data.get("proxyPlaylistUrl") or data.get("m3u8")
                if candidate:
                    ok, reason = extract_hls.validate_hls_candidate(candidate, referer)
                    from urllib.parse import urlsplit
                    parsed = urlsplit(candidate)
                    api_lines.append(
                        f"  CANDIDATE {parsed.hostname}{parsed.path} => {'PASS' if ok else 'FAIL'}: {reason}"
                    )
                    if ok:
                        api_lines.append("  VALIDATED_URL=" + candidate)
                else:
                    api_lines.append("  No proxyPlaylistUrl or m3u8 field returned.")
            except Exception as exc:
                api_lines.append(
                    f"API channel={channel_id} src={source_mode or 'default'} ERROR {type(exc).__name__}: {str(exc)[:200]}"
                )
    api_report = "\n".join(api_lines) + "\n"
    with open("tvnow-resolver-test.txt", "w", encoding="utf-8") as stream:
        stream.write(api_report)
    print(api_report)
    print(text[:18000])

if __name__ == "__main__":
    main()
