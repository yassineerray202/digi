#!/usr/bin/env python3
"""Import validated direct HLS entries from the public live-events M3U feed."""
import ipaddress, json, socket
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

FEED = "https://livelive24.com/api/sports_data/all_sports.m3u8"
MARKER = "#Digi-Source:live-events-feed"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

def public_url(url):
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("Only public HTTPS URLs without credentials are allowed.")
    host = p.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Private/local host rejected.")
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        ips = [ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(host, p.port or 443)]
    if not ips or any(not ip.is_global for ip in ips):
        raise ValueError("Private/local host rejected.")
    return url

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def download():
    op = build_opener(SafeRedirect())
    req = Request(FEED, headers={"User-Agent": UA, "Accept": "application/vnd.apple.mpegurl,*/*"})
    with op.open(req, timeout=25) as res:
        public_url(res.geturl())
        data = res.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("Feed exceeds 8 MB.")
    text = data.decode("utf-8-sig", errors="replace")
    if "#EXTM3U" not in text[:500]:
        raise ValueError("Source did not return a valid M3U playlist.")
    return text

def parse(text):
    entries, cur, seen = [], None, set()
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            cur = {"extinf": line, "meta": []}
        elif cur is not None and line.startswith(("#EXTHTTP:", "#EXTVLCOPT:")):
            cur["meta"].append(line)
        elif cur is not None and line.startswith("https://"):
            if urlsplit(line).path.lower().endswith((".m3u8", ".m3")) and line not in seen:
                public_url(line)
                cur["url"] = line
                entries.append(cur)
                seen.add(line)
            cur = None
    return entries

def read_blocks(path):
    p = Path(path)
    if not p.exists():
        return []
    blocks, cur = [], None
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.startswith("#EXTINF:"):
            if cur: blocks.append(cur)
            cur = [line]
        elif cur is not None:
            cur.append(line)
    if cur: blocks.append(cur)
    return blocks

def main():
    report_path = Path("live-events-report.txt")
    try:
        from extract_hls import validate_hls_candidate
        entries = parse(download())
        if not entries:
            raise ValueError("No direct HTTPS .m3u8/.m3 entries found.")
        good, rejected = [], []
        for item in entries:
            ref = next((x.split("=",1)[1] for x in item["meta"] if x.startswith("#EXTVLCOPT:http-referrer=")), None)
            ok, reason = validate_hls_candidate(item["url"], ref)
            if ok: good.append(item)
            else: rejected.append((item["extinf"].split(",",1)[-1], reason))
        if not good:
            raise ValueError("No source channels passed HLS validation.")
        # VLC keeps source headers and an importer marker so the next refresh can replace
        # the previous event set. Smarters gets only EXTINF + URL: it treats #EXTHTTP
        # and custom/VLC tags as part of channel titles.
        existing = read_blocks("result.m3u")
        kept = [b for b in existing if MARKER not in b]
        fresh_vlc = []
        fresh_smarters = []
        for item in good:
            extinf = item["extinf"]
            head, sep, label = extinf.partition(",")
            if sep:
                head = __import__("re").sub(r'group-title="[^"]*"', 'group-title="Sports"', head)
                if 'group-title=' not in head:
                    head += ' group-title="Sports"'
                extinf = head + "," + label
            fresh_vlc.append([extinf, MARKER] + item["meta"] + [item["url"]])
            fresh_smarters.append([extinf, item["url"]])
        vlc_lines = ["#EXTM3U"]
        for block in kept + fresh_vlc:
            vlc_lines.extend(block)
        Path("result.m3u").write_text("\n".join(vlc_lines) + "\n", encoding="utf-8")

        smarters_existing = read_blocks("smarters.m3u")
        # Event IDs in this provider's feed use the ic_ prefix. Remove the prior
        # imported event set even though the Smarters-safe file has no custom marker.
        smarters_kept = [b for b in smarters_existing
                         if not any('tvg-id="ic_' in line for line in b)]
        smarters_lines = ["#EXTM3U"]
        for block in smarters_kept + fresh_smarters:
            ext = next((line for line in block if line.startswith("#EXTINF:")), None)
            url = next((line for line in reversed(block) if line.startswith("https://")), None)
            if ext and url:
                smarters_lines.extend([ext, url])
        Path("smarters.m3u").write_text("\n".join(smarters_lines) + "\n", encoding="utf-8")
        msg = f"Live-events import: {len(good)} validated channel(s) published from {len(entries)} source entries."
        if rejected: msg += "\nRejected: " + " | ".join(f"{n}: {r}" for n,r in rejected[:8])
        print(msg)
        report_path.write_text(msg + "\n", encoding="utf-8")
    except Exception as exc:
        msg = f"Live-events import skipped; existing playlists were preserved. {type(exc).__name__}: {exc}"
        print(msg)
        report_path.write_text(msg + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
