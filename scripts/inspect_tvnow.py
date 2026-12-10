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
    print(text[:18000])

if __name__ == "__main__":
    main()
