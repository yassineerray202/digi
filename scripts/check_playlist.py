#!/usr/bin/env python3
"""Check every currently published M3U entry without changing the playlists."""
from pathlib import Path
import sys

sys.path.insert(0, "scripts")
import extract_hls


PLAYER1_PAGE_URLS = {
    "bn sports 2 live": "https://tvnow247.top/embed/bein-sports-2-arabic",
}


def parse_playlist(path):
    blocks = []
    current = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#EXTINF:"):
            if current:
                blocks.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current:
        blocks.append(current)
    entries = []
    for block in blocks:
        label_line = next((line for line in block if line.startswith("#EXTINF:")), "#EXTINF:-1,Unknown")
        label = label_line.split(",", 1)[-1].strip()
        ref_line = next((line for line in block if line.startswith("#EXTVLCOPT:http-referrer=")), None)
        referer = ref_line.split("=", 1)[-1] if ref_line else None
        url = next((line.strip() for line in reversed(block) if line.strip().startswith(("http://", "https://"))), None)
        if url:
            entries.append((label, url, referer))
    return entries


def main():
    entries = parse_playlist("result.m3u")
    if not entries:
        report = "No playlist entries found; nothing was tested.\n"
        Path("health.txt").write_text(report, encoding="utf-8")
        print(report)
        return

    rows = []
    good = bad = page_only = 0
    for label, url, referer in entries:
        expected_page = PLAYER1_PAGE_URLS.get(label.lower())
        if expected_page and url == expected_page:
            status = "PAGE ONLY"
            reason = "Player 1 webpage route; not a direct HLS URL, so standard IPTV-player playback is not confirmed."
            page_only += 1
        else:
            ok, reason = extract_hls.validate_hls_candidate(url, referer)
            status = "PASS" if ok else "FAIL"
            good += int(ok)
            bad += int(not ok)
        rows.append(f"{status} | {label} | {reason}")
        print(rows[-1])

    report = (
        f"Live playlist check: {good} direct HLS passed; {bad} direct HLS failed; "
        f"{page_only} Player 1 webpage-only; {len(entries)} total.\n"
        + "\n".join(rows)
        + "\n"
        + "NOTE: PASS confirms HTTP manifest/segment reachability only. It does not prove playback in VLC, OTTPlayer, Smarters, or a TV app.\n"
    )
    Path("health.txt").write_text(report, encoding="utf-8")
    print(f"SUMMARY: {good} direct HLS passed; {bad} failed; {page_only} page-only.")


if __name__ == "__main__":
    main()
