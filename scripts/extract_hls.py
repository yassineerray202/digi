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

def fetch(url,opener,referer=None):
    public_url(url)
    headers={
        "User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language":"en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"]=referer
    req=Request(url,headers=headers)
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


def extract_source(source):
    source=source.strip()
    if not source:
        return [], "Empty input."
    try:
        public_url(source)
    except ValueError as exc:
        return [], "Input rejected: " + str(exc)

    path=urlsplit(source).path.lower()
    if path.endswith(".m3u8") or path.endswith(".m3"):
        return [(source, None)], "Direct HLS URL supplied."

    queue=deque([(source,None)])
    seen=set()
    found=[]
    errors=[]
    opener=build_opener(Redirects())
    while queue and len(seen)<MAX_PAGES and len(found)<20:
        current,parent=queue.popleft()
        if current in seen:
            continue
        seen.add(current)
        try:
            page,base=fetch(current,opener,parent)
            urls,frames=scan(page,base)
            for url in urls:
                if not any(existing[0]==url for existing in found):
                    found.append((url,base))
            for frame in frames:
                if frame not in seen and len(seen)+len(queue)<MAX_PAGES:
                    queue.append((frame,base))
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as exc:
            errors.append(f"{urlsplit(current).hostname}: {str(exc)[:140]}")

    if found:
        return found, f"Found {len(found)} HLS candidate(s)."
    message=(
        "No direct HLS URL was exposed in the page HTML or linked iframe HTML. "
        "The page may create its stream dynamically with JavaScript or require a provider-specific integration."
    )
    if errors:
        message+=" Fetch notes: "+" | ".join(errors[:3])
    return [],message


def write(entries,message,default_referrer=None):
    lines=["#EXTM3U"]
    for n,item in enumerate(entries,1):
        label=None
        if isinstance(item,tuple):
            if len(item)==3:
                url,referrer,label=item
            else:
                url,referrer=item
        else:
            url,referrer=item,default_referrer
        lines.append(f"#EXTINF:-1,{label or (urlsplit(url).hostname + ' — Stream ' + str(n))}")
        if referrer:
            lines.append("#EXTVLCOPT:http-referrer="+referrer)
        lines.append("#EXTVLCOPT:http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
        lines.append(url)
    if not entries:
        lines.append("# "+message.replace("\n"," "))
    with open("result.m3u","w",encoding="utf-8",newline="\n") as stream:
        stream.write("\n".join(lines)+"\n")
    with open("result.txt","w",encoding="utf-8",newline="\n") as stream:
        stream.write(message+"\n")


def main():
    if len(sys.argv)>2 and sys.argv[1]=="--file":
        request_file=sys.argv[2]
        with open(request_file,encoding="utf-8") as stream:
            sources=[line.strip() for line in stream if line.strip() and not line.lstrip().startswith("#")]
    else:
        sources=[value.strip() for value in sys.argv[1:] if value.strip()]

    if not sources:
        write([],"No webpage URLs were provided.")
        print("No webpage URLs were provided.")
        return

    all_entries=[]
    reports=[]
    for source in sources:
        entries,message=extract_source(source)
        # Publish stream-92 as one separate entry with the requested channel name.
        if "stream-92.php" in source.lower() and entries:
            first=entries[0]
            entries=[(first[0],first[1],"ALWAN LIVE")]
        reports.append(f"{source}\n{message}")
        for item in entries:
            if not any(existing[0]==item[0] for existing in all_entries):
                all_entries.append(item)

    summary=f"Checked {len(sources)} page(s). Found {len(all_entries)} unique HLS candidate(s)."
    report="\n\n".join(reports)+"\n\n"+summary
    if all_entries:
        summary+=(
            " Published to result.m3u with VLC Referer and User-Agent options. "
            "Stream URLs, including query tokens, are visible to anyone because this repository is public and may expire."
        )
    write(all_entries,summary)
    with open("result.txt","w",encoding="utf-8",newline="\n") as stream:
        stream.write(report+"\n")
    print(summary)

if __name__=="__main__":
    main()
