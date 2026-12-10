#!/usr/bin/env python3
"""Read public HTML and linked iframes for directly exposed HLS URLs only."""
import html
import ipaddress
import re
import socket
import sys
from collections import deque
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

MAX_BYTES=2*1024*1024
MAX_PAGES=5
MAX_REDIRECTS=4
ABS=re.compile(r"""https?://[^\s"'<>\\]+?\.(?:m3u8|m3)(?:\?[^\s"'<>\\]*)?""",re.I)
QUOTED=re.compile(r"""["']([^"'<> \t\r\n]{1,8192}?\.(?:m3u8|m3)(?:\?[^"'<> \t\r\n]*)?)["']""",re.I)
IFRAME=re.compile(r"""<iframe\b[^>]*?\bsrc\s*=\s*(["'])(.*?)\1""",re.I|re.S)
SUSPICIOUS=re.compile(r"/(?:token|auth|signature|jwt|session|ticket)/|/[A-Za-z0-9_-]{80,}(?:/|$)",re.I)

def public_url(url):
    p=urlsplit(url)
    if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:
        raise ValueError("Only public HTTP/HTTPS URLs without embedded credentials are supported.")
    host=p.hostname.rstrip(".").lower()
    if host=="localhost" or host.endswith((".localhost",".local",".internal")):
        raise ValueError("Local/private addresses are not allowed.")
    try:
        ips=[ipaddress.ip_address(host)]
    except ValueError:
        try:
            ips=[ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(host,p.port or (443 if p.scheme=="https" else 80))]
        except socket.gaierror as e:
            raise ValueError("Could not resolve webpage hostname.") from e
    if not ips or any(not ip.is_global for ip in ips):
        raise ValueError("Local/private addresses are not allowed.")
    return url

class Redirects(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        public_url(newurl)
        n=getattr(req,"_digi_redirects",0)
        if n>=MAX_REDIRECTS: raise ValueError("Too many redirects.")
        r=super().redirect_request(req,fp,code,msg,headers,newurl)
        if r is not None: r._digi_redirects=n+1
        return r

class Frames(HTMLParser):
    def __init__(self): super().__init__(); self.urls=[]
    def handle_starttag(self,tag,attrs):
        if tag.lower()=="iframe" and len(self.urls)<10:
            for k,v in attrs:
                if k.lower()=="src" and v: self.urls.append(v); break

def decode(text):
    text=html.unescape(text).replace(r"\/","/")
    for a,b in [(r"\\u0026","&"),(r"\\x26","&"),(r"\\u003a",":")]:
        text=re.sub(a,b,text,flags=re.I)
    return text

def fetch(url,opener):
    public_url(url)
    req=Request(url,headers={"User-Agent":"Digi-GitHub-Extractor/1.0","Accept":"text/html,application/xhtml+xml,text/plain;q=0.8,*/*;q=0.5"})
    with opener.open(req,timeout=20) as res:
        final=public_url(res.geturl())
        ctype=(res.headers.get("Content-Type") or "").lower()
        if ctype and not any(k in ctype for k in ("text/html","application/xhtml+xml","text/plain")):
            raise ValueError("URL did not return an HTML page.")
        raw=res.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise ValueError("HTML is larger than 2 MB.")
        return decode(raw.decode(res.headers.get_content_charset() or "utf-8",errors="replace")),final

def scan(text,base):
    vals=[m.group(0) for m in ABS.finditer(text)]+[m.group(1) for m in QUOTED.finditer(text)]
    found=[]
    for raw in vals:
        u=urljoin(base,raw.strip().rstrip("),;"))
        p=urlsplit(u)
        if p.scheme in ("http","https") and p.hostname and (p.path.lower().endswith(".m3u8") or p.path.lower().endswith(".m3")) and u not in found:
            found.append(u)
        if len(found)>=20: break
    parser=Frames(); parser.feed(text)
    frames=[]
    for raw in parser.urls:
        u=urljoin(base,raw.strip()); p=urlsplit(u)
        if p.scheme in ("http","https") and p.hostname and u not in frames: frames.append(u)
    return found,frames

def write(urls,msg):
    lines=["#EXTM3U"]
    for n,u in enumerate(urls,1):
        lines += [f"#EXTINF:-1,{urlsplit(u).hostname} — Stream {n}",u]
    if not urls: lines.append("# "+msg.replace("\n"," "))
    open("result.m3u","w",encoding="utf-8").write("\n".join(lines)+"\n")
    open("result.txt","w",encoding="utf-8").write(msg+"\n")

def main():
    source=sys.argv[1].strip() if len(sys.argv)>1 else ""
    if not source: print("Missing URL."); sys.exit(2)
    try: public_url(source)
    except ValueError as e: write([],"Input rejected: "+str(e)); return
    source_path=urlsplit(source).path.lower()
    if source_path.endswith(".m3u8") or source_path.endswith(".m3"):
        found=[source]
        errors=[]
    else:
        q=deque([source]); seen=set(); found=[]; errors=[]; opener=build_opener(Redirects())
        while q and len(seen)<MAX_PAGES and len(found)<20:
            current=q.popleft()
            if current in seen: continue
            seen.add(current)
            try:
                text,base=fetch(current,opener)
                urls,frames=scan(text,base)
                for u in urls:
                    if u not in found: found.append(u)
                for frame in frames:
                    if frame not in seen and len(seen)+len(q)<MAX_PAGES: q.append(frame)
            except (HTTPError,URLError,TimeoutError,ValueError,OSError) as e:
                errors.append(f"{urlsplit(current).hostname}: {str(e)[:140]}")
            current=q.popleft()
        if current in seen: continue
        seen.add(current)
        try:
            text,base=fetch(current,opener)
            urls,frames=scan(text,base)
            for u in urls:
                if u not in found: found.append(u)
            for frame in frames:
                if frame not in seen and len(seen)+len(q)<MAX_PAGES: q.append(frame)
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as e:
            errors.append(f"{urlsplit(current).hostname}: {str(e)[:140]}")
    # Never put query-bearing or token-like URLs in this public repository.
    safe=[u for u in found if not urlsplit(u).query and not urlsplit(u).fragment and not SUSPICIOUS.search(urlsplit(u).path)]
    withheld=len(found)-len(safe)
    if safe:
        msg=f"Found {len(found)} candidate(s); published {len(safe)} URL(s) without query strings."
        if withheld: msg+=f" Withheld {withheld} URL(s) that may contain tokens."
    elif found:
        msg=f"Found {len(found)} HLS candidate(s), but withheld all of them because they contain query strings, fragments, or token-like paths. This repository is public."
    else:
        msg="No direct HLS URL was exposed in the page HTML or linked iframe HTML. The page may create its stream dynamically with JavaScript or require a provider-specific integration."
        if errors: msg+=" Fetch notes: "+" | ".join(errors[:3])
    write(safe,msg); print(msg)

if __name__=="__main__": main()
