#!/usr/bin/env python3
"""Refresh only the Alwan Live M3U entry after checking HLS manifest and one media segment."""
from __future__ import annotations
import re
import sys
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

import extract_hls

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
ALWAN_PAGE = "https://alwanlive.stream/?live=1&server=1"
PLAYLIST_PATH = "result.m3u"
REPORT_PATH = "alwan-result.txt"


def request_bytes(opener, url, referer, accept, limit=1024*1024, byte_range=None):
    extract_hls.public_url(url)
    ref_parts = urlsplit(referer)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer,
        "Origin": f"{ref_parts.scheme}://{ref_parts.netloc}",
    }
    if byte_range:
        headers["Range"] = byte_range
    req = Request(url, headers=headers)
    with opener.open(req, timeout=20) as response:
        final_url = extract_hls.public_url(response.geturl())
        body = response.read(limit + 1)
        if len(body) > limit:
            body = body[:limit]
        return response.status, response.headers.get("Content-Type", ""), final_url, body


def probe_hls(url, referer):
    opener = build_opener(extract_hls.Redirects())
    current = url
    visited = set()
    for depth in range(4):
        if current in visited:
            return False, "Playlist redirects/variants form a loop."
        visited.add(current)
        try:
            status, content_type, final_url, body = request_bytes(
                opener, current, referer,
                "application/vnd.apple.mpegurl,application/x-mpegURL,*/*;q=0.8"
            )
        except Exception as exc:
            detail = str(exc)
            if hasattr(exc, "read"):
                try:
                    body = exc.read(1200).decode("utf-8", errors="replace")
                    body = re.sub(r"\\s+", " ", body).strip()
                    if body:
                        detail += " | response: " + body[:500]
                except Exception:
                    pass
            return False, f"Playlist request failed: {type(exc).__name__}: {detail[:850]}"
        if status != 200:
            return False, f"Playlist returned HTTP {status}."
        stripped = body.lstrip(b"\xef\xbb\xbf \t\r\n")
        if not stripped.startswith(b"#EXTM3U"):
            sample = stripped[:100].decode("utf-8", errors="replace").replace("\n", " ")
            return False, f"URL returned HTTP 200 but not an HLS manifest (Content-Type: {content_type or 'unknown'}; body: {sample[:80]})."
        text = body.decode("utf-8", errors="replace")
        media_uri = None
        for line in text.splitlines():
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            media_uri = urljoin(final_url, value)
            break
        if not media_uri:
            # A valid end-list or empty playlist can still be a legitimate manifest.
            return True, "HLS manifest returned HTTP 200 and is syntactically valid; it contains no media URI to test."
        path = urlsplit(media_uri).path.lower()
        if path.endswith(".m3u8") or path.endswith(".m3"):
            current = media_uri
            continue
        try:
            seg_status, seg_type, seg_final, seg_body = request_bytes(
                opener, media_uri, referer, "*/*", limit=4096, byte_range="bytes=0-1023"
            )
        except Exception as exc:
            detail = str(exc)
            if hasattr(exc, "read"):
                try:
                    body = exc.read(1200).decode("utf-8", errors="replace")
                    body = re.sub(r"\\s+", " ", body).strip()
                    if body:
                        detail += " | response: " + body[:500]
                except Exception:
                    pass
            return False, f"Playlist is valid, but the first media segment request failed: {type(exc).__name__}: {detail[:850]}"
        if seg_status not in (200, 206):
            return False, f"Playlist is valid, but the first media segment returned HTTP {seg_status}."
        if (seg_type or "").lower().startswith("text/html") or seg_body.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            return False, "Playlist is valid, but the first media segment returned an HTML page instead of media data."
        return True, f"HLS manifest and first media segment are reachable (playlist HTTP 200, segment HTTP {seg_status})."
    return False, "Too many nested HLS playlists."


def make_entry(url, referer):
    host = urlsplit(url).hostname or "Alwan Live"
    return [
        f"#EXTINF:-1,Alwan Live ({host})",
        "#EXTVLCOPT:http-referrer=" + referer,
        "#EXTVLCOPT:http-user-agent=" + USER_AGENT,
        url,
    ]


def replace_alwan_entry(existing_text, new_entry):
    lines = existing_text.splitlines()
    header = lines[0] if lines and lines[0].strip() == "#EXTM3U" else "#EXTM3U"
    blocks = []
    current = []
    for line in lines[1:]:
        if line.startswith("#EXTINF:"):
            if current:
                blocks.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        blocks.append(current)

    retained = []
    replaced = False
    for block in blocks:
        block_text = "\n".join(block).lower()
        is_alwan = (
            "alwanlive.stream" in block_text
            or "koflixstreamtv.site" in block_text
            or "alwan live" in block_text
        )
        if is_alwan:
            if not replaced:
                retained.append(new_entry)
                replaced = True
        else:
            retained.append(block)
    if not replaced:
        retained.append(new_entry)

    output = [header]
    for block in retained:
        output.extend(block)
    return "\n".join(output) + "\n"


def main():
    page = ALWAN_PAGE
    if len(sys.argv) > 1:
        page = sys.argv[1].strip()
    try:
        candidates, extraction_message = extract_hls.extract_source(page)
    except Exception as exc:
        candidates, extraction_message = [], f"Extraction failed: {type(exc).__name__}: {str(exc)[:200]}"

    if not candidates:
        message = "Alwan Live was not updated. " + extraction_message
        with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(message + "\n")
        print(message)
        return

    checked = []
    working = []
    for url, page_referrer in candidates:
        referer = page_referrer or page
        ok, reason = probe_hls(url, referer)
        checked.append((url, reason))
        if ok:
            working.append((url, referer, reason))

    if not working:
        message = "No Alwan stream was changed because none of the extracted candidates passed the HLS playlist and segment check.\n"
        message += "\n".join(f"{url}\n{reason}" for url, reason in checked)
        with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(message + "\n")
        print(message)
        return

    # Prefer the first candidate that passed both checks.
    url, referer, reason = working[0]
    try:
        with open(PLAYLIST_PATH, "r", encoding="utf-8") as stream:
            existing = stream.read()
    except FileNotFoundError:
        existing = "#EXTM3U\n"
    updated = replace_alwan_entry(existing, make_entry(url, referer))
    with open(PLAYLIST_PATH, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(updated)

    message = (
        "Alwan Live entry updated after validation. " + reason +
        "\nOther playlist entries were preserved."
    )
    if len(working) > 1:
        message += f"\n{len(working)} candidate(s) passed; the first was selected."
    with open(REPORT_PATH, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(message + "\n")
    print(message)


if __name__ == "__main__":
    main()
