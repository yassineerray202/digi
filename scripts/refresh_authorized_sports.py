#!/usr/bin/env python3
"""Refresh the published sports M3U from an authorized JSON feed.

Expected feed:
{"channels":[{"id":"sports-1","name":"Channel 1","group":"Sports",
"url":"https://host/live.m3u8","fallbacks":["https://backup/live.m3u8"],
"logo":"https://host/logo.png"}]}

The feed URL and optional bearer token are supplied as GitHub Actions secrets.
No undocumented API decoding or protected-stream extraction is performed.
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

FEED_URL = os.getenv("YACINE_SPORTS_FEED_URL", "").strip()
FEED_TOKEN = os.getenv("YACINE_SPORTS_FEED_TOKEN", "").strip()
OUTPUT = Path("smarters.m3u")
REPORT = Path("sports-refresh-report.txt")
TIMEOUT = 12
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SportsPlaylistHealth/1.0)"}


def is_http_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def validate_hls(url: str) -> tuple[bool, str]:
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
        if response.status_code != 200:
            return False, f"HTTP {response.status_code}"
        sample = next(response.iter_lines(), b"").decode("utf-8", "ignore")
        response.close()
        if not sample.startswith("#EXTM3U"):
            return False, "Response is not an HLS manifest"
        # Confirm at least one media/variant reference exists.
        body = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        body.raise_for_status()
        lines = [line.strip() for line in body.text.splitlines() if line.strip()]
        body.close()
        refs = [line for line in lines if not line.startswith("#")]
        if not refs:
            return False, "Manifest contains no media references"
        first = refs[0]
        if first.startswith("http://") or first.startswith("https://"):
            segment_url = first
        else:
            from urllib.parse import urljoin
            segment_url = urljoin(url, first)
        seg = requests.get(segment_url, headers=HEADERS, timeout=TIMEOUT, stream=True)
        ok = seg.status_code == 200
        seg.close()
        return (ok, "Manifest and first media reference reachable" if ok else f"First media reference HTTP {seg.status_code}")
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def main() -> int:
    if not FEED_URL:
        REPORT.write_text(
            "NOT CONFIGURED: add the YACINE_SPORTS_FEED_URL GitHub Actions secret "
            "with an authorized JSON sports feed. Existing smarters.m3u was preserved.\n",
            encoding="utf-8",
        )
        print(REPORT.read_text(encoding="utf-8"))
        return 0

    headers = dict(HEADERS)
    if FEED_TOKEN:
        headers["Authorization"] = f"Bearer {FEED_TOKEN}"
    try:
        response = requests.get(FEED_URL, headers=headers, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        REPORT.write_text(f"FEED ERROR: {type(exc).__name__}: {exc}\nExisting playlist preserved.\n", encoding="utf-8")
        print(REPORT.read_text(encoding="utf-8"))
        return 0

    channels = payload.get("channels", []) if isinstance(payload, dict) else []
    if not isinstance(channels, list) or not channels:
        REPORT.write_text("EMPTY FEED: no channels supplied. Existing playlist preserved.\n", encoding="utf-8")
        print(REPORT.read_text(encoding="utf-8"))
        return 0

    output = ["#EXTM3U"]
    rows = []
    passed = failed = 0
    for channel in channels:
        if not isinstance(channel, dict):
            continue
        name = str(channel.get("name", "")).strip()
        url_candidates = [channel.get("url", "")] + list(channel.get("fallbacks", []) or [])
        if not name:
            continue
        # Keep the feed sports-only: every entry must explicitly identify itself as sports.
        group = str(channel.get("group", "")).strip()
        if group.lower() not in {"sports", "sport", "رياضة", "رياضة"}:
            rows.append(f"SKIP | {name} | Not explicitly categorized as Sports")
            continue

        chosen = None
        reasons = []
        for candidate in url_candidates:
            if not isinstance(candidate, str) or not is_http_url(candidate):
                continue
            ok, reason = validate_hls(candidate)
            reasons.append(reason)
            if ok:
                chosen = candidate
                break
        if not chosen:
            failed += 1
            rows.append(f"FAIL | {name} | " + ("; ".join(reasons) if reasons else "No valid URL candidates"))
            continue

        passed += 1
        attrs = [f'tvg-name="{name.replace(chr(34), "")}"', f'group-title="Sports"']
        channel_id = str(channel.get("id", "")).strip()
        logo = str(channel.get("logo", "")).strip()
        if channel_id:
            attrs.insert(0, f'tvg-id="{channel_id.replace(chr(34), "")}"')
        if is_http_url(logo):
            attrs.append(f'tvg-logo="{logo}"')
        output.append(f"#EXTINF:-1 {' '.join(attrs)},{name}")
        output.append(chosen)
        rows.append(f"PASS | {name} | {reasons[-1] if reasons else 'Validated'}")

    if passed:
        OUTPUT.write_text("\n".join(output) + "\n", encoding="utf-8")
        status = f"UPDATED | {passed} working sports channels published; {failed} channels had no working primary/fallback."
    else:
        status = f"NO UPDATE | 0 working sports channels; {failed} failed. Existing playlist preserved."
    # Publish a website-readable channel catalogue alongside the M3U.
    web_channels = []
    if passed:
        for channel in channels:
            if not isinstance(channel, dict):
                continue
            name = str(channel.get("name", "")).strip()
            group = str(channel.get("group", "")).strip()
            if not name or group.lower() not in {"sports", "sport", "رياضة"}:
                continue
            candidates = [channel.get("url", "")] + list(channel.get("fallbacks", []) or [])
            for candidate in candidates:
                if isinstance(candidate, str) and is_http_url(candidate):
                    ok, _ = validate_hls(candidate)
                    if ok:
                        web_channels.append({
                            "id": str(channel.get("id", name)),
                            "name": name,
                            "group": "Sports",
                            "logo": channel.get("logo", ""),
                            "url": candidate
                        })
                        break
    from datetime import datetime, timezone
    Path("channels.json").write_text(
        json.dumps({"updated_at": datetime.now(timezone.utc).isoformat(), "channels": web_channels}, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    REPORT.write_text(status + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(REPORT.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
