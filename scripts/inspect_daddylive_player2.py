#!/usr/bin/env python3
"""Inspect DaddyLive ALBA player public markup for Player 1/2 source mapping."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
import re, sys
sys.path.insert(0,"scripts")
import extract_hls

URLS=[
 "https://dlhd.space/albaplayer/stream-92/",
 "https://dlhd.space/albaplayer/stream-92/?serv=2",
 "https://dlhd.space/albaplayer/stream-91/",
]
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

class P(HTMLParser):
 def __init__(self):
  super().__init__(); self.tags=[]; self.inline=[]; self.current_script=False
 def handle_starttag(self,t,a):
  d=dict(a)
  if t=="script":
   self.current_script=True
   if d.get("src"): self.tags.append(("script",d["src"]))
  if t=="iframe":
   self.tags.append(("iframe",d.get("src","")))
  for k in ("data-src","data-player","data-id","onclick","href"):
   if k in d:self.tags.append((t+"."+k,d[k]))
 def handle_endtag(self,t):
  if t=="script":self.current_script=False
 def handle_data(self,d):
  if self.current_script and d.strip():self.inline.append(d)

def safe(v):
 p=urlsplit(v)
 if p.scheme in ("http","https"):
  return p.netloc+p.path+(" [query redacted]" if p.query else "")
 return v[:500]

def main():
 out=[]; checked=set(); queue=[(u,None) for u in URLS]
 while queue and len(checked)<20:
  url,ref=queue.pop(0)
  if url in checked:continue
  checked.add(url)
  try:
   h={"User-Agent":UA,"Accept":"text/html,application/javascript,*/*"}
   if ref:h["Referer"]=ref
   op=build_opener(extract_hls.Redirects())
   with op.open(Request(url,headers=h),timeout=15) as r:
    body=r.read(1500000); final=r.geturl(); ctype=r.headers.get("Content-Type","")
   text=body.decode("utf-8",errors="replace")
   out.append(f"\nFETCH {safe(final)} type={ctype} bytes={len(body)}")
   p=P();p.feed(text)
   for typ,val in p.tags:
    out.append("TAG "+typ+" => "+safe(urljoin(final,val)))
    u=urljoin(final,val)
    if typ.startswith("script") and u.startswith("http") and u not in checked:queue.append((u,final))
    if typ.startswith("iframe") and u.startswith("http") and u not in checked:queue.append((u,final))
   for term in ("PLAYER-1","PLAYER-2","Player 1","Player 2","player2","player-2","player_url","iframe","stream-92"):
    inds=[m.start() for m in re.finditer(re.escape(term),text,re.I)][:15]
    for i in inds:
     s=max(0,i-220);e=min(len(text),i+400)
     snip=" ".join(text[s:e].split())
     snip=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\1[redacted]",snip,flags=re.I)
     out.append(f"TERM {term}: {snip[:650]}")
  except Exception as e:out.append(f"ERROR {safe(url)} {type(e).__name__}: {str(e)[:200]}")
 report="\n".join(out)
 open("daddylive-player2-map.txt","w",encoding="utf-8").write(report+"\n")
 print(report[:25000])

if __name__=="__main__":main()
