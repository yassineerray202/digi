#!/usr/bin/env python3
"""Refresh the isolated Match Event Only playlist from its live M3U source."""
# Manual all-playlists refresh trigger: keep this workflow independently runnable.
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from pathlib import Path
import re
import sys
import time

SOURCE = "https://livelive24.com/api/sports_data/all_sports.m3u8"  # manual refresh trigger
OUTPUT = Path("match-event-only.m3u")
REPORT = Path("match-event-only.txt")
MAX_BYTES = 20 * 1024 * 1024
FETCH_ATTEMPTS = 4
FETCH_TIMEOUT = 60
BLOCKED = re.compile(
    r"(?:alfajr|fajer1-hd2|ntv\.cx|ntv\.st|vip[-_ ]?bein[-_ ]?sports[-_ ]?1|"
    r"(?:bein|bn)[ ._-]*sports[ ._-]*1(?:\b|$))",
    re.IGNORECASE,
)

def main():
    request = Request(SOURCE, headers={
        "User-Agent": "Mozilla/5.0 (compatible; Digi-Match-Playlist/1.0)",
        "Accept": "application/vnd.apple.mpegurl,application/x-mpegURL,*/*",
        "Cache-Control": "no-cache",
    })
    text = None
    last_error = None
    for attempt in range(1, FETCH_ATTEMPTS + 1):
        try:
            with urlopen(request, timeout=FETCH_TIMEOUT) as response:
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError("Source playlist exceeded 20 MB.")
                text = body.decode("utf-8-sig", errors="replace")
            break
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            last_error = exc
            print(f"Source fetch attempt {attempt}/{FETCH_ATTEMPTS} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            if attempt < FETCH_ATTEMPTS:
                time.sleep(min(8, 2 ** (attempt - 1)))
    if text is None:
        REPORT.write_text(
            f"Refresh failed after {FETCH_ATTEMPTS} attempts: {type(last_error).__name__}: {last_error}\\n",
            encoding="utf-8",
        )
        print(REPORT.read_text(encoding="utf-8"), file=sys.stderr)
        # Preserve the last known-good playlist when the source is unavailable.
        return 1

    lines = [line.rstrip("\r") for line in text.splitlines()]
    if not lines or not any(line.strip().upper() == "#EXTM3U" for line in lines[:5]):
        REPORT.write_text("Refresh failed: source did not return a valid M3U playlist.\n", encoding="utf-8")
        print(REPORT.read_text(encoding="utf-8"), file=sys.stderr)
        return 1

    blocks = []
    current = []
    for line in lines:
        if line.strip().upper() == "#EXTM3U":
            continue
        if line.startswith("#EXTINF:"):
            if current:
                blocks.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        blocks.append(current)

    kept = []
    removed = 0
    for block in blocks:
        joined = "\n".join(block)
        if BLOCKED.search(joined):
            removed += 1
            continue
        urls = [line.strip() for line in block if line.strip() and not line.lstrip().startswith("#")]
        if not urls or not all(re.match(r"^https?://", u, re.I) for u in urls):
            continue
        kept.append(block)

    if not kept:
        REPORT.write_text(
            "Refresh rejected: source contained no eligible channel entries. "
            "The last known-good playlist was preserved.\n",
            encoding="utf-8",
        )
        print(REPORT.read_text(encoding="utf-8"), file=sys.stderr)
        return 1

    # OTTPlayer/IPTV Smarters-friendly M3U: keep EXTINF metadata and stream URLs,
    # but remove VLC-only directives such as #EXTVLCOPT.
    output = ["#EXTM3U"]
    for block in kept:
        output.extend(line for line in block if not line.startswith("#EXTVLCOPT:"))
    playlist_text = "\n".join(output) + "\n"
    OUTPUT.write_text(playlist_text, encoding="utf-8")
    Path("match-event-only-smarters.m3u").write_text(playlist_text, encoding="utf-8")
    REPORT.write_text(
        f"Source: {SOURCE}\n"
        f"Published channels: {len(kept)}\n"
        f"Excluded Alfajr/NTV beIN SPORTS 1 entries: {removed}\n",
        encoding="utf-8",
    )
    print(REPORT.read_text(encoding="utf-8"))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
