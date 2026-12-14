#!/usr/bin/env python3
"""Generate Smarters and VLC playlists from channels.json as the single source of truth."""
import json
from pathlib import Path

BASE = "https://digi-stream-resolver.mayaedawrd.workers.dev"
CONFIG = json.loads(Path("channels.json").read_text(encoding="utf-8"))
channels = CONFIG.get("channels", [])
seen = set()
rows = ["#EXTM3U"]
vlc = ["#EXTM3U"]
for channel in channels:
    cid = str(channel.get("id", "")).strip()
    name = str(channel.get("name", "")).strip()
    group = str(channel.get("group", "LIVE TV")).strip() or "LIVE TV"
    if not cid or not name or cid in seen:
        continue
    seen.add(cid)
    # Stable route convention; resolver must have a published source for this ID.
    url = f"{BASE}/watch/{cid}.m3u8"
    safe_name = name.replace('"', "'")
    safe_group = group.replace('"', "'")
    extinf = f'#EXTINF:-1 tvg-name="{safe_name}" group-title="{safe_group}",{name}'
    rows.extend([extinf, url])
    vlc.extend([extinf, "#EXTVLCOPT:network-caching=5000", url])
Path("smarters.m3u").write_text("\n".join(rows) + "\n", encoding="utf-8")
Path("result.m3u").write_text("\n".join(vlc) + "\n", encoding="utf-8")
print(f"Generated playlists with {len(seen)} configured channel(s).")
