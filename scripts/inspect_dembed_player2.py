#!/usr/bin/env python3
"""Inspect the iframe used by DaddyLive's actual Player 2 (serv=2)."""
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,build_opener
import re,sys
sys.path.insert(0,"scripts")
import extract_hls
URL="https://dembed.st/premiumtv/daddy.php?id=92"
REF="https://thedaddy.li/watch/stream-92.php"
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
class P(HTMLParser):
 def __init__(self):super().__init__();self.items=[];self.data=[];self.ins=False
 def handle_starttag(self,t,a):
  d=dict(a)
  if t=="script":
   self.ins=True
  for k in ("src","data-src","data-url","data-file","data-hls","href"):
   if d.get(k):self.items.append((t,k,d[k]))
  for k in ("data-config","data-setup","data-player","data-video"):
   if d.get(k):self.items.append((t,k,d[k]))
 def handle_endtag(self,t):
  if t=="script":self.ins=False
 def handle_data(self,d):
  if self.ins and d.strip():self.data.append(d)
def main():
 out=[]; seen=set();q=[(URL,REF,"page")];hls=[]
 while q and len(seen)<25:
  u,ref,kind=q.pop(0)
  if u in seen:continue
  seen.add(u)
  try:
   headers={"User-Agent":UA,"Referer":ref,"Accept":"text/html,application/javascript,*/*"}
   p=urlsplit(ref);headers["Origin"]=f"{p.scheme}://{p.netloc}"
   op=build_opener(extract_hls.Redirects())
   with op.open(Request(u,headers=headers),timeout=18) as r:
    raw=r.read(3*1024*1024+1)[:3*1024*1024]; final=r.geturl();ct=r.headers.get("Content-Type","")
   text=raw.decode("utf-8",errors="replace");fp=urlsplit(final)
   out.append(f"\nFETCH {fp.netloc}{fp.path} kind={kind} type={ct} bytes={len(raw)}")
   for term in ("m3u8","mpd","source","file","playlist","player","iframe","fetch(","atob","token"):
    for m in list(re.finditer(re.escape(term),text,re.I))[:10]:
     snip=" ".join(text[max(0,m.start()-150):min(len(text),m.start()+350)].split())
     snip=re.sub(r"""([?&](?:token|key|auth|sig|expires|st|md5)=)[^&"' ]+""",r"\1[redacted]",snip,flags=re.I)
     out.append(f"TERM {term}: {snip[:520]}")
   parser=P();parser.feed(text)
   for tag,key,val in parser.items:
    target=urljoin(final,val);tp=urlsplit(target)
    out.append(f"TAG {tag}.{key} => {tp.netloc}{tp.path}"+(" [query redacted]" if tp.query else ""))
    if target.startswith("http") and target not in seen and len(seen)+len(q)<25:
     if tag=="script":q.append((target,final,"script"))
     if tag=="iframe":q.append((target,final,"iframe"))
    if tp.path.lower().endswith((".m3u8",".m3")):hls.append((target,final))
   for h in re.findall(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""",text,re.I):
    hls.append((h.rstrip(");,"),final))
  except Exception as e:out.append(f"ERROR {kind} {urlsplit(u).netloc}{urlsplit(u).path} {type(e).__name__}: {str(e)[:180]}")
 for u,ref in dict.fromkeys(hls):
  p=urlsplit(u)
  for test_ref in (URL, REF):
   ok,why=extract_hls.validate_hls_candidate(u,test_ref)
   out.append(f"HLS {p.netloc}{p.path} referrer={urlsplit(test_ref).netloc} => {'PASS' if ok else 'FAIL'} {why}")
 report="\n".join(out)+"\n"
 open("player2-embed-inspection.txt","w",encoding="utf-8").write(report)
 print(report[:25000])
if __name__=="__main__":main()
