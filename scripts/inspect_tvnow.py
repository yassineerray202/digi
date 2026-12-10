#!/usr/bin/env python3
"""Inspect the public TVNow embed bundle referenced by the DaddyLive relay."""
import re
from urllib.parse import urlsplit
from urllib.request import Request
from urllib.error import HTTPError
from urllib.request import build_opener
import sys
sys.path.insert(0,"scripts")
import extract_hls

URLS = [
 "https://tvnow247.top/embed/bein-sports-1-arabic",
 "https://tvnow247.top/assets/embed-DG1awi66-mx3zze6r.js",
 "https://tvnow247.top/assets/embed-legacy-DJAd3F0H-mx3zze6r.js",
]
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

def main():
 lines=[]
 candidates=[]
 for url in URLS:
  try:
   req=Request(url,headers={"User-Agent":UA,"Accept":"*/*","Referer":URLS[0]})
   opener=build_opener(extract_hls.Redirects())
   with opener.open(req,timeout=18) as res:
    body=res.read(2*1024*1024+1)[:2*1024*1024]
    final=res.geturl()
    ctype=res.headers.get("Content-Type","")
   text=body.decode("utf-8",errors="replace")
   p=urlsplit(final)
   lines.append(f"FETCH {p.hostname}{p.path} type={ctype} bytes={len(body)}")
   for match in re.findall(r"""https?://[^\s"'<>\\]+""",text,re.I):
    mp=urlsplit(match.rstrip(");,"))
    lines.append(f"URL {mp.hostname}{mp.path}"+(" [query redacted]" if mp.query else ""))
   for pattern in (r"m3u8",r"fetch\\(",r"axios",r"api/",r"source",r"streamUrl",r"playlist",r"\\.php"):
    hits=list(re.finditer(pattern,text,re.I))
    for hit in hits[:12]:
     start=max(0,hit.start()-160); end=min(len(text),hit.end()+260)
     snippet=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\\1[redacted]",text[start:end],flags=re.I)
     snippet=" ".join(snippet.split())
     lines.append(f"MATCH {pattern}: {snippet[:460]}")
   for hls in re.findall(r"""https?://[^\s"'<>\\]+?\\.(?:m3u8|m3)(?:\\?[^\\s"'<>\\]*)?""",text,re.I):
    candidates.append(hls.rstrip(");,"))
  except Exception as exc:
   lines.append(f"ERROR {url}: {type(exc).__name__}: {str(exc)[:180]}")
 report="\n".join(lines)+f"\nHLS_CANDIDATES={len(candidates)}\n"
 open("tvnow-player-inspection.txt","w",encoding="utf-8").write(report)
 print(report[:18000])

if __name__=="__main__": main()
