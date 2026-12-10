#!/usr/bin/env python3
"""Resolve DaddyLive 91/92 through the public resolver used by their embedded player."""
from __future__ import annotations

import json
import sys
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

sys.path.insert(0, "scripts")
import extract_hls

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
API = "https://chat.cfbu247.sbs/api/resolve-dlstream/"
# Only channel 91 is refreshed through this TVNow resolver.
# Channel 92's actual DaddyLive Player 2 is served by a browser-ticketed embed,
# so do not substitute the separate TVNow "r2" resolver output for it.
CHANNELS = [
    ("91", "Bn sports 1 live", "https://tvnow247.top/embed/bein-sports-1-arabic"),
]


def request_json(channel_id, referer):
    url = API + channel_id + "?src=r2"
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer,
        "Origin": "https://tvnow247.top",
    }
    request = Request(url, headers=headers)
    opener = extract_hls.build_opener(extract_hls.Redirects())
    with opener.open(request, timeout=18) as response:
        if response.status != 200:
            raise RuntimeError(f"Resolver returned HTTP {response.status}.")
        payload = response.read(1024 * 1024 + 1)
    if len(payload) > 1024 * 1024:
        raise ValueError("Resolver response is too large.")
    data = json.loads(payload.decode("utf-8", errors="replace"))
    candidates = []
    for key in ("proxyPlaylistUrl", "m3u8"):
        candidate = data.get(key)
        if isinstance(candidate, str) and candidate.startswith(("https://", "http://")) and candidate not in candidates:
            candidates.append(candidate)
    if not candidates:
        raise ValueError("Resolver returned no proxyPlaylistUrl or m3u8.")
    return candidates


def get_current_blocks(path):
    try:
        with open(path, "r", encoding="utf-8") as stream:
            text = stream.read()
    except FileNotFoundError:
        text = "#EXTM3U\n"
    return extract_hls.parse_m3u_blocks(text)


def block_url(block):
    return next(
        (line.strip() for line in reversed(block)
         if line.strip().startswith(("https://", "http://"))),
        None,
    )


def is_channel_block(block, channel_id):
    text = "\n".join(block).lower()
    if channel_id == "91" and (
        "bn sports 1 live" in text or "daddylive 91" in text
    ):
        return True
    if channel_id == "92" and (
        "bn sports 2 live" in text or "alwan live" in text
    ):
        return True
    return (
        f"dady{channel_id}" in text
        or f"stream={channel_id}" in text
        or f"/{channel_id}/index.m3u8" in text
    )


def make_block(label, url, referer):
    lines = [f"#EXTINF:-1,{label}"]
    if referer:
        lines.append("#EXTVLCOPT:http-referrer=" + referer)
    lines.append("#EXTVLCOPT:http-user-agent=" + UA)
    lines.append(url)
    return lines


def main():
    blocks = get_current_blocks("result.m3u")
    report = []
    replacements = {}

    for channel_id, label, referer in CHANNELS:
        try:
            candidates = request_json(channel_id, referer)
            checked = []
            selected = None
            selected_referrer = None
            for candidate in candidates:
                ok, reason = extract_hls.validate_hls_candidate(candidate, None)
                checked.append(f"{urlsplit(candidate).hostname}{urlsplit(candidate).path}: no-referrer {reason}")
                if ok:
                    selected = candidate
                    selected_referrer = None
                    break
                ok, reason = extract_hls.validate_hls_candidate(candidate, referer)
                checked.append(f"{urlsplit(candidate).hostname}{urlsplit(candidate).path}: page-referrer {reason}")
                if ok:
                    selected = candidate
                    selected_referrer = referer
                    break
            if not selected:
                raise RuntimeError("No resolver candidate passed HLS manifest and segment validation. " + " | ".join(checked))
            replacements[channel_id] = make_block(label, selected, selected_referrer)
            report.append(
                f"PASS {label}: fresh public resolver URL validated with its HLS manifest and first media segment. "
                f"Header requirement: {'page Referer' if selected_referrer else 'none'}."
            )
        except Exception as exc:
            report.append(f"KEEP {label}: refresh failed; previous playlist entry is retained. {type(exc).__name__}: {str(exc)[:350]}")

    output = []
    found = set()
    for block in blocks:
        matched = None
        for channel_id, label, _ in CHANNELS:
            if is_channel_block(block, channel_id):
                matched = channel_id
                break
        if matched and matched in replacements:
            if matched not in found:
                output.append(replacements[matched])
                found.add(matched)
        else:
            output.append(block)

    # If a configured channel did not already exist, append the newly validated entry.
    for channel_id, _, _ in CHANNELS:
        if channel_id in replacements and channel_id not in found:
            output.append(replacements[channel_id])

    # Keep channel 92's existing entry unchanged until a provider-authorized
    # direct M3U source for the website's Player 2 is available.
    report.append("KEEP Bn sports 2 live: actual DaddyLive Player 2 is browser-ticketed; the separate TVNow r2 endpoint is not used as a substitute.")
    count = extract_hls.save_playlist_blocks(output)
    with open("resolve-report.txt", "w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(report) + f"\n\nPlaylist entries after resolver: {count}\n")
    print("\n".join(report))
    print(f"Playlist entries after resolver: {count}")


if __name__ == "__main__":
    main()
