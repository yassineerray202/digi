#!/usr/bin/env python3
"""Diagnose public DaddyLive embed pages and linked public player assets."""
import re
from collections import deque
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener

import sys
sys.path.insert(0, "scripts")
import extract_hls

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
SOURCES = [
    "https://daddylivetv.top/embed/stream-91.php",
    "https://daddylivetv.top/embed/stream-92.php",
]
MAX_PAGES = 20
MAX_BYTES = 2 * 1024 * 1024
URL_RE = re.compile(r"""https?://[^\s"'<>\\]+""", re.I)
HLS_RE = re.compile(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""", re.I)

class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ("src", "data-src", "href", "data-url", "data-file"):
            value = attrs.get(key)
            if value and tag.lower() in ("iframe", "script", "source", "video", "embed", "a"):
                self.links.append((tag.lower(), key, value))

def get(url, referer=None):
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/javascript,text/javascript,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
        p = urlsplit(referer)
        headers["Origin"] = f"{p.scheme}://{p.netloc}"
    req = Request(url, headers=headers)
    opener = extract_hls.build_opener(extract_hls.Redirects())
    with opener.open(req, timeout=15) as response:
        body = response.read(MAX_BYTES + 1)
        return response.status, response.headers.get("Content-Type", ""), response.geturl(), body[:MAX_BYTES]

def safe_path(url):
    p=urlsplit(url)
    return f"{p.hostname}{p.path}" + (" [query redacted]" if p.query else "")

def main():
    queue=deque((u,None,"page") for u in SOURCES)
    seen=set()
    candidates=[]
    reports=[]
    while queue and len(seen)<MAX_PAGES:
        url,referer,kind=queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        try:
            status,ctype,final,raw=get(url,referer)
            text=extract_hls.decode(raw.decode("utf-8",errors="replace"))
            reports.append(f"FETCH {kind} {safe_path(final)} HTTP {status} content-type={ctype} bytes={len(raw)}")
        except Exception as exc:
            detail=f"ERROR {kind} {safe_path(url)} {type(exc).__name__}: {str(exc)[:180]}"
            reports.append(detail)
            continue

        for hit in HLS_RE.findall(text):
            absolute=urljoin(final,hit.rstrip("),;"))
            if absolute not in [x[0] for x in candidates]:
                candidates.append((absolute, final))
        if "html" in ctype.lower() or kind in ("page","iframe"):
            parser=Tags()
            try:
                parser.feed(text)
            except Exception:
                pass
            for tag,key,value in parser.links:
                link=urljoin(final,value.strip())
                parsed=urlsplit(link)
                display=safe_path(link)
                if tag in ("iframe","script","source","video","embed"):
                    reports.append(f"TAG {kind} {tag}.{key} => {display}")
                if parsed.scheme in ("http","https") and link not in seen and len(seen)+len(queue)<MAX_PAGES:
                    if tag=="iframe":
                        queue.append((link,final,"iframe"))
                    elif tag=="script":
                        queue.append((link,final,"script"))
                    elif tag in ("source","video","embed") and parsed.path.lower().endswith((".m3u8",".m3")):
                        candidates.append((link,final))

    reports.append(f"Found {len(candidates)} direct HLS URL candidate(s) in page/iframe/script text.")
    for i,(url,ref) in enumerate(candidates,1):
        ok,reason=extract_hls.validate_hls_candidate(url,ref)
        reports.append(f"CANDIDATE {i} {safe_path(url)} => {'PASS' if ok else 'FAIL'}: {reason}")
    if not candidates:
        reports.append("No direct HLS URL is visible in public HTML/iframe/script text. A browser-generated player session or provider-side endpoint may be required.")
    report="\n".join(reports)+"\n"
    open("daddylive-diagnostic.txt","w",encoding="utf-8").write(report)
    print(report)

if __name__=="__main__":
    main()
