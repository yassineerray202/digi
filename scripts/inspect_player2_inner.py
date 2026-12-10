#!/usr/bin/env python3
"""Inspect the actual iframe used by DaddyLive Player 2 for channel 92."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
import re, sys
sys.path.insert(0,"scripts")
import extract_hls

URL="https://thedaddy.li/watch/stream-92.php"
REF="https://dlhd.space/albaplayer/stream-92/?serv=2"
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

class Tags(HTMLParser):
 def __init__(self): super().__init__(); self.items=[]
 def handle_starttag(self,t,a):
  d=dict(a)
  for k in ("src","data-src","data-url","href","data-file","data-hls"):
   if d.get(k): self.items.append((t,k,d[k]))
  for k in ("data-player","data-setup","type"):
   if d.get(k) and t in ("video","source","script"): self.items.append((t,k,d[k]))

def main():
 headers={"User-Agent":UA,"Referer":REF,"Origin":"https://dlhd.space","Accept":"text/html,application/xhtml+xml,*/*;q=0.8"}
 op=build_opener(extract_hls.Redirects())
 out=[]; found=[]
 try:
  with op.open(Request(URL,headers=headers),timeout=20) as r:
   body=r.read(4*1024*1024+1)[:4*1024*1024]
   text=body.decode("utf-8",errors="replace")
   final=r.geturl(); ctype=r.headers.get("Content-Type","")
  p=urlsplit(final)
  out.append(f"FETCH {p.netloc}{p.path} type={ctype} bytes={len(body)}")
  parser=Tags();parser.feed(text)
  for tag,key,val in parser.items:
   u=urljoin(final,val)
   pu=urlsplit(u)
   out.append(f"TAG {tag}.{key} => {pu.netloc}{pu.path}"+(" [query redacted]" if pu.query else ""))
   if tag in ("script","iframe") and u.startswith("http"):
    found.append(u)
  for term in ("m3u8","mp4","source","file:","hls","player","iframe","playlist","base64","atob","fetch(","XMLHttpRequest","jwplayer","videojs"):
   matches=[m.start() for m in re.finditer(re.escape(term),text,re.I)][:15]
   for n in matches:
    snip=" ".join(text[max(0,n-180):min(len(text),n+420)].split())
    snip=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\1[redacted]",snip,flags=re.I)
    out.append(f"TERM {term}: {snip[:650]}")
  for m in re.findall(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""",text,re.I):
   found.append(m.rstrip(");,"))
  seen=set()
  for u in found:
   if u in seen:continue
   seen.add(u)
   p=urlsplit(u)
   if p.path.lower().endswith((".m3u8",".m3")):
    ok,reason=extract_hls.validate_hls_candidate(u,REF)
    out.append(f"HLS {p.netloc}{p.path} => {'PASS' if ok else 'FAIL'} {reason}")
  report="\n".join(out)+"\n"
  open("daddylive-player2-inner.txt","w",encoding="utf-8").write(report)
  print(report[:24000])
 except Exception as e:
  report=f"ERROR {type(e).__name__}: {str(e)[:600]}\n"
  open("daddylive-player2-inner.txt","w",encoding="utf-8").write(report)
  print(report)

if __name__=="__main__":main()
