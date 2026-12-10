#!/usr/bin/env python3
"""Inspect the exact user-supplied DaddyLive embed page and its visible Player 2 route."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener
import re
import sys

sys.path.insert(0,"scripts")
import extract_hls

START="https://daddylivetv.top/embed/stream-92.php"
UA="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
MAX=16

class PageParser(HTMLParser):
 def __init__(self):
  super().__init__(); self.tags=[]; self.links=[]; self.anchor=None; self.inline=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if tag=="a":
   self.anchor={"href":d.get("href",""),"text":"","onclick":d.get("onclick","")}
  if tag in ("iframe","script","source","video"):
   for key in ("src","data-src","data-url","data-file","data-hls"):
    if d.get(key): self.tags.append((tag,key,d[key]))
  for key in ("onclick","data-player","data-id","data-server","data-src","href"):
   if key in d and ("player" in str(d[key]).lower() or "server" in str(d[key]).lower()):
    self.tags.append((tag,key,d[key]))
 def handle_data(self,data):
  if self.anchor is not None:self.anchor["text"]+=data
 def handle_endtag(self,tag):
  if tag=="a" and self.anchor is not None:
   self.links.append(self.anchor); self.anchor=None

def safe(url):
 p=urlsplit(url)
 if p.scheme in ("http","https"):
  return f"{p.netloc}{p.path}"+(" [query present]" if p.query else "")
 return url[:250]

def main():
 q=[(START,None,"start")]; seen=set(); reports=[]; candidates=[]
 opener=build_opener(extract_hls.Redirects())
 while q and len(seen)<MAX:
  url,ref,kind=q.pop(0)
  if url in seen: continue
  seen.add(url)
  try:
   headers={"User-Agent":UA,"Accept":"text/html,application/xhtml+xml,application/javascript,*/*;q=0.8","Accept-Language":"en-US,en;q=0.9"}
   if ref:headers["Referer"]=ref
   with opener.open(Request(url,headers=headers),timeout=18) as resp:
    body=resp.read(2500000+1)[:2500000]; final=resp.geturl(); ctype=resp.headers.get("Content-Type","")
   text=body.decode("utf-8",errors="replace"); p=urlsplit(final)
   reports.append(f"\nFETCH {kind} {safe(final)} HTTP OK ctype={ctype} bytes={len(body)}")
   parser=PageParser(); parser.feed(text)
   for link in parser.links:
    label=" ".join(link["text"].split())
    href=urljoin(final,link["href"])
    if "player" in label.lower() or "player" in link["href"].lower() or "server" in link["href"].lower():
     reports.append(f"PLAYER BUTTON {label[:40]} => {safe(href)} onclick={link['onclick'][:120]}")
     if label.lower().replace("-","").replace(" ","") in ("player2","player-2"):
      q.insert(0,(href,final,"player2"))
   for tag,key,value in parser.tags:
    target=urljoin(final,value)
    reports.append(f"TAG {tag}.{key} => {safe(target)}")
    p2=urlsplit(target)
    if p2.path.lower().endswith((".m3u8",".m3")): candidates.append((target,final))
    elif target.startswith("http") and target not in seen and len(seen)+len(q)<MAX:
     if tag in ("iframe","script"): q.append((target,final,tag))
   for match in re.findall(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""",text,re.I):
    candidates.append((match.rstrip(");,"),final))
   for term in ("PLAYER-2","player2","server=2","serv=2","m3u8","iframe"):
    ms=list(re.finditer(re.escape(term),text,re.I))
    for m in ms[:5]:
     snip=" ".join(text[max(0,m.start()-170):min(len(text),m.start()+340)].split())
     snip=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\1[redacted]",snip,flags=re.I)
     reports.append(f"TEXT {term}: {snip[:560]}")
  except Exception as exc:
   reports.append(f"ERROR {kind} {safe(url)} {type(exc).__name__}: {str(exc)[:180]}")
 for url,ref in dict.fromkeys(candidates):
  p=urlsplit(url)
  ok,reason=extract_hls.validate_hls_candidate(url,ref)
  reports.append(f"HLS {safe(url)} => {'PASS' if ok else 'FAIL'}: {reason}")
 reports.append(f"\nVisited {len(seen)} pages/assets; found {len(candidates)} candidate HLS urls.")
 print("\n".join(reports)[:30000])

if __name__=="__main__":main()
