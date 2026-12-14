#!/usr/bin/env python3
"""Replace volatile provider URLs with the verified Digi Worker channel endpoints."""
from pathlib import Path
from urllib.parse import urlsplit

# Pin the exact deployed Worker origin. Do not let a stale Actions variable
# overwrite working playlist links with an old/misspelled hostname.
BASE = "https://digi-stream-resolver.mayaedawrd.workers.dev"
parsed = urlsplit(BASE)
if parsed.scheme != "https" or not parsed.netloc or parsed.query or parsed.fragment:
    raise SystemExit("Invalid Digi Worker base URL.")

CHANNELS = {
    "alfajr1": ("al fajr 1 hd", "/watch/alfajr1.m3u8"),
    "bn1": ("bn sports 1 (ntv source)", "/watch/bn1.m3u8"),
    "live24_bein1": ("bein sports 1 (live 24 source)", "/watch/live24_bein1.m3u8"),
    "live24_bein2": ("bein sports 2 (live 24 source)", "/watch/live24_bein2.m3u8"),
    "live24_bein3": ("bein sports 3 (live 24 source)", "/watch/live24_bein3.m3u8"),
    "live24_bein4": ("bein sports 4 (live 24 source)", "/watch/live24_bein4.m3u8"),
    "live24_bein5": ("bein sports 5 (live 24 source)", "/watch/live24_bein5.m3u8"),
    "live24_bein6": ("bein sports 6 (live 24 source)", "/watch/live24_bein6.m3u8"),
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
    print(f"{path}: replaced {changed} provider URL(s) with {BASE} channel endpoints.")

for playlist in ("smarters.m3u", "result.m3u"):
    rewrite(playlist)
