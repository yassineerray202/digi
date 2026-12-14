#!/usr/bin/env python3
"""Replace volatile provider URLs with stable Digi Worker channel endpoints."""
import os
from pathlib import Path
from urllib.parse import urlsplit

BASE = os.environ.get("DIGI_WORKER_BASE_URL", "").strip().rstrip("/")
if not BASE:
    raise SystemExit("DIGI_WORKER_BASE_URL is not set; keeping the existing playlist URLs.")
parsed = urlsplit(BASE)
if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
    raise SystemExit("DIGI_WORKER_BASE_URL must be an HTTPS origin/base URL without query or fragment.")

CHANNELS = {
    "alfajr1": ("al fajr 1 hd", "/watch/alfajr1"),
    "bn1": ("bn sports 1 (ntv source)", "/watch/bn1"),
}

def rewrite(path):
    file = Path(path)
    if not file.exists():
        return
    lines = file.read_text(encoding="utf-8").splitlines()
    output = []
    current_channel = None
    changed = 0
    for line in lines:
        if line.startswith("#EXTINF:"):
            label = line.split(",", 1)[-1].strip().lower()
            metadata = line.lower()
            current_channel = None
            for key, (needle, _) in CHANNELS.items():
                if needle in label or (key == "alfajr1" and "alfajr1hd2" in metadata):
                    current_channel = key
                    break
            output.append(line)
            continue
        if current_channel and line.startswith(("#EXTHTTP:", "#EXTVLCOPT:http-referrer=", "#EXTVLCOPT:http-user-agent=")):
            continue
        if current_channel and line.strip().startswith(("http://", "https://")):
            _, suffix = CHANNELS[current_channel]
            output.append(BASE + suffix)
            current_channel = None
            changed += 1
        else:
            output.append(line)
    file.write_text("\n".join(output) + "\n", encoding="utf-8")
    print(f"{path}: replaced {changed} provider URL(s) with stable Digi endpoints.")

for playlist in ("smarters.m3u", "result.m3u"):
    rewrite(playlist)
