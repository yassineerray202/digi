#!/usr/bin/env python3
"""Refresh selected DaddyLive channels using their explicitly chosen public player source."""
from __future__ import annotations

import json
import sys
from urllib.parse import urlsplit
from urllib.request import Request

sys.path.insert(0, "scripts")
import extract_hls

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
API = "https://chat.cfbu247.sbs/api/resolve-dlstream/"
# Refresh Bn Sports 1 direct HLS URL on every scheduled or source-change run.

# (channel id, playlist label, Player 1 page/referrer, resolver source)
# Channel 92 is explicitly set to Player 1 (r1), never Player 2 (r2).
CHANNELS = [
    ("91", "Bn sports 1 live", "https://tvnow247.top/embed/bein-sports-1-arabic", "r2"),
]

PLAYER1_PAGE_FALLBACKS = {}


def request_json(channel_id, referer, source):
    url = API + channel_id + "?src=" + source
    page = urlsplit(referer)
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer,
        "Origin": f"{page.scheme}://{page.netloc}",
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
    for key in ("m3u8",):
        candidate = data.get(key)
        if isinstance(candidate, str) and candidate.startswith(("https://", "http://")) and candidate not in candidates:
            candidates.append(candidate)
    if not candidates:
        raise ValueError("Resolver returned no direct m3u8 URL. Proxy-only playlist URLs are not published because OTT-player compatibility is not confirmed.")
    return candidates


def get_current_blocks(path):
    try:
        with open(path, "r", encoding="utf-8") as stream:
            text = stream.read()
    except FileNotFoundError:
        text = "#EXTM3U\n"
    return extract_hls.parse_m3u_blocks(text)


def is_channel_block(block, channel_id):
    text = "\n".join(block).lower()
    label = {
        "91": "bn sports 1 live",
    }[channel_id]
    if label in text:
        return True
    return f"dady{channel_id}" in text or f"stream={channel_id}" in text or f"/{channel_id}/index.m3u8" in text


def make_block(label, url, referer=None):
    channel_id = "beinsports1" if "1" in label else "beinsports2"
    lines = [f'#EXTINF:-1 tvg-id="{channel_id}" tvg-name="{label}" group-title="Sports",{label}']
    if referer:
        lines.append("#EXTVLCOPT:http-referrer=" + referer)
    lines.append("#EXTVLCOPT:http-user-agent=" + UA)
    lines.append(url)
    return lines



def unwrap_master_playlist(candidate, referer=None):
    """If the resolver returns a proxy master manifest, prefer its actual child HLS variant."""
    current = candidate
    seen = set()
    for _ in range(4):
        if current in seen:
            break
        seen.add(current)
        status, ctype, final_url, body = extract_hls.request_hls_resource(
            extract_hls.build_opener(extract_hls.Redirects()),
            current, referer, extract_hls.MAX_BYTES
        )
        if status != 200 or not body.lstrip().startswith(b"#EXTM3U"):
            break
        child = extract_hls.next_hls_media_uri(
            body.decode("utf-8", errors="replace"), final_url
        )
        if not child:
            break
        child_path = urlsplit(child).path.lower()
        if child_path.endswith(".m3u8") or child_path.endswith(".m3"):
            # Prefer a real .m3u8 path over the generic /api/proxy/playlist endpoint.
            if "/api/proxy/" not in urlsplit(child).path.lower():
                return child
            current = child
            continue
        break
    return candidate


def main():
    blocks = get_current_blocks("result.m3u")
    report = []
    replacements = {}

    for channel_id, label, referer, source in CHANNELS:
        try:
            candidates = request_json(channel_id, referer, source)
            checked = []
            selected = None
            selected_referrer = None
            for candidate in candidates:
                unwrapped = unwrap_master_playlist(candidate, None)
                if unwrapped != candidate:
                    checked.append(
                        f"{urlsplit(candidate).hostname}{urlsplit(candidate).path}: "
                        f"unwrapped to {urlsplit(unwrapped).hostname}{urlsplit(unwrapped).path}"
                    )
                    candidate = unwrapped
                ok, reason = extract_hls.validate_hls_candidate(candidate, None)
                checked.append(f"{urlsplit(candidate).hostname}{urlsplit(candidate).path}: no-referrer {reason}")
                if ok:
                    selected = candidate
                    break
                ok, reason = extract_hls.validate_hls_candidate(candidate, referer)
                checked.append(f"{urlsplit(candidate).hostname}{urlsplit(candidate).path}: Player 1 page-referrer {reason}")
                if ok:
                    selected = candidate
                    selected_referrer = referer
                    break
            if not selected:
                raise RuntimeError("No Player 1 resolver candidate passed HLS manifest and segment validation. " + " | ".join(checked))
            replacements[channel_id] = make_block(label, selected, selected_referrer)
            report.append(
                f"PASS {label}: Player {'1' if channel_id == '92' else 'configured'} direct HLS candidate "
                "validated with its manifest and first media segment."
            )
        except Exception as exc:
            if channel_id in PLAYER1_PAGE_FALLBACKS:
                # Do not retain an old Player 2 URL when Player 1 cannot be resolved.
                replacements[channel_id] = make_block(label, PLAYER1_PAGE_FALLBACKS[channel_id], referer)
                report.append(
                    f"PAGE ONLY {label}: Player 1 webpage route selected; no direct HLS URL was validated. "
                    f"{type(exc).__name__}: {str(exc)[:300]}"
                )
            else:
                report.append(f"KEEP {label}: refresh failed; previous entry retained. {type(exc).__name__}: {str(exc)[:300]}")

    output = []
    found = set()
    for block in blocks:
        block_text = "\n".join(block).lower()
        # User explicitly removed Alfajer; never carry old entries forward.
        if any(marker in block_text for marker in ("alfajertv.com", "al fajr", "alfajr1hd2", "ftv1_720p")):
            continue
        if any(marker in block_text for marker in (
            "alwan sports", "alwanlive.stream", "chanles1/", "chanles2/",
            "chanles4/", "chanles5/", "koflixstreamtv.site/memfs/",
            "bn sports 2 live", "beinsports2", "stream-92", "/92/index.m3u8",
            "bn sports 3 live", "stream-93"
        )):
            continue
        matched = next((channel_id for channel_id, *_ in CHANNELS if is_channel_block(block, channel_id)), None)
        if matched and matched in replacements:
            if matched not in found:
                output.append(replacements[matched])
                found.add(matched)
        else:
            output.append(block)

    for channel_id, _, _, _ in CHANNELS:
        if channel_id in replacements and channel_id not in found:
            output.append(replacements[channel_id])

    count = extract_hls.save_playlist_blocks(output)
    with open("resolve-report.txt", "w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(report) + f"\n\nPlaylist entries after resolver: {count}\n")
    print("\n".join(report))
    print(f"Playlist entries after resolver: {count}")


if __name__ == "__main__":
    main()
