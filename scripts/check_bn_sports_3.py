#!/usr/bin/env python3
"""Trace the public Player 2 route for DaddyLive watch.php?id=93."""
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,build_opener
import re
import sys
sys.path.insert(0,"scripts")
import extract_hls

STARTS=["https://daddylivetv.top/watch.php?id=93","https://daddylivetv.top/embed/stream-93.php"]
UA="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
MAX_PAGES=18

class Parser(HTMLParser):
 def __init__(self):
  super().__init__(); self.frames=[]; self.scripts=[]; self.anchors=[]; self.buttons=[]; self.a=None; self.button=None
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if tag=="a": self.a={"href":d.get("href",""),"text":"","class":d.get("class","")}
  if tag=="iframe" and d.get("src"): self.frames.append(d["src"])
  if tag=="script" and d.get("src"): self.scripts.append(d["src"])
 def handle_data(self,data):
  if self.a is not None: self.a["text"]+=data
  if self.button is not None: self.button["text"]+=data
 def handle_endtag(self,tag):
  if tag=="a" and self.a is not None: self.anchors.append(self.a); self.a=None
  if tag=="button" and self.button is not None: self.buttons.append(self.button); self.button=None

def safe(u):
 p=urlsplit(u); return p.netloc+p.path+(" [query present]" if p.query else "")

def main():
 q=[(u,None,"start") for u in STARTS]; seen=set(); out=[]; candidates=[]
 op=build_opener(extract_hls.Redirects())
 while q and len(seen)<MAX_PAGES:
  url,ref,kind=q.pop(0)
  if url in seen: continue
  seen.add(url)
  try:
   headers={"User-Agent":UA,"Accept":"text/html,application/xhtml+xml,application/javascript,*/*;q=0.8","Accept-Language":"en-US,en;q=0.9"}
   if ref: headers["Referer"]=ref
   with op.open(Request(url,headers=headers),timeout=18) as r:
    body=r.read(2*1024*1024+1)[:2*1024*1024]; final=r.geturl(); ct=r.headers.get("Content-Type","")
   text=body.decode("utf-8",errors="replace"); p=urlsplit(final)
   out.append(f"\nFETCH {kind} {safe(final)} HTTP OK content-type={ct} bytes={len(body)}")
   if kind=="script":
    for term in ("player","serv","iframe","m3u8","stream","embed","source"):
     for match in list(re.finditer(re.escape(term),text,re.I))[:8]:
      snippet=" ".join(text[max(0,match.start()-140):min(len(text),match.start()+260)].split())
      snippet=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\1[redacted]",snippet,flags=re.I)
      out.append(f"JS {term}: {snippet[:450]}")
    for raw in re.findall(r"""["']([^"' ]{2,400})["']""",text):
     if any(term in raw.lower() for term in ("player","stream","embed","serv=","iframe","m3u8")):
      target=urljoin(final,raw)
      tp=urlsplit(target)
      if tp.scheme in ("http","https") and tp.hostname and target not in seen and len(seen)+len(q)<MAX_PAGES:
       out.append(f"JS ROUTE => {safe(target)}")
       q.append((target,final,"js-route"))
   if kind=="start":
    for term in ("player-btn","player 1","player 2","data-src","data-player","watch__playerFrame"):
     for match in list(re.finditer(re.escape(term),text,re.I))[:8]:
      snippet=" ".join(text[max(0,match.start()-320):min(len(text),match.start()+1000)].split())
      out.append(f"HTML {term}: {snippet[:1250]}")
   if kind=="script":
    for match in list(re.finditer(r"Watch page: Player 1",text,re.I))[:2]:
     snippet=" ".join(text[match.start():min(len(text),match.start()+2600)].split())
     out.append(f"PLAYER BUTTON LOGIC: {snippet[:2600]}")
   parser=Parser(); parser.feed(text)
   for b in parser.buttons:
    label=" ".join(b["text"].split())
    out.append(f"BUTTON {label[:40]} ATTRS={b['attrs']}")
    if "player 2" in label.lower():
     src=b["attrs"].get("data-src") or b["attrs"].get("data-url")
     if src:
      target=urljoin(final,src)
      q.insert(0,(target,final,"player2"))
   for a in parser.anchors:
    label=" ".join(a["text"].split())
    href=urljoin(final,a["href"])
    if "player" in label.lower():
     out.append(f"PLAYER {label[:30]} => {safe(href)}")
     if label.lower().replace("-","").replace(" ","")=="player2" and href.startswith("http"):
      q.insert(0,(href,final,"player2"))
   for raw in parser.frames:
    target=urljoin(final,raw)
    out.append(f"IFRAME => {safe(target)}")
    if target.startswith("http") and target not in seen and len(seen)+len(q)<MAX_PAGES:
     q.append((target,final,"iframe"))
   for raw in parser.scripts:
    # Do not fetch third-party ad scripts; player bundles only if hosted on the player page's own domain.
    target=urljoin(final,raw)
    if urlsplit(target).hostname==p.hostname and target not in seen and len(seen)+len(q)<MAX_PAGES:
     q.append((target,final,"script"))
   for h in re.findall(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""",text,re.I):
    target=h.rstrip(");,")
    if target not in [x[0] for x in candidates]: candidates.append((target,final))
   for rel in re.findall(r"""["']([^"' ]*(?:serv=2|player-2)[^"' ]*)["']""",text,re.I):
    target=urljoin(final,rel)
    out.append(f"PLAYER2_REFERENCE => {safe(target)}")
  except Exception as e:
   out.append(f"ERROR {kind} {safe(url)} {type(e).__name__}: {str(e)[:160]}")
 for u,ref in candidates:
  ok,reason=extract_hls.validate_hls_candidate(u,ref)
  out.append(f"HLS {safe(u)} => {'PASS' if ok else 'FAIL'}: {reason}")
 out.append(f"\nVisited {len(seen)} pages; found {len(candidates)} static HLS candidate(s).")
 report="\n".join(out)+"\n"
 with open("bn-sports-3-player2-check.txt","w",encoding="utf-8") as f:f.write(report)
 print(report[:18000])

if __name__=="__main__":main()
