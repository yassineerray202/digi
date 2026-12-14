#!/usr/bin/env python3
"""Read public HTML and linked iframes for directly exposed HLS URLs only."""
import html
import ipaddress
import json
import re
import socket
import sys
from collections import deque
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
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

    browser_candidates = []
    try:
        with open("browser-hls.json", encoding="utf-8") as stream:
            captured = json.load(stream)
        for item in captured:
            if item.get("source") == source and item.get("url"):
                candidate = item["url"]
                candidate_referer = item.get("referer") or source
                # For Alfajer, only accept the player request tied to the exact
                # selected channel. Ignore requests from the site's generic home page.
                if "alfajertv.com" in source.lower():
                    referer_lower = candidate_referer.lower()
                    if "channel=fajer1-hd2" not in referer_lower:
                        continue
                public_url(candidate)
                browser_candidates.append((candidate, candidate_referer))
    except (FileNotFoundError, json.JSONDecodeError, ValueError, TypeError):
        pass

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

    for candidate in browser_candidates:
        if not any(existing[0] == candidate[0] for existing in found):
            found.append(candidate)
    if found:
        origin = "browser network capture" if browser_candidates else "page HTML/iframe scan"
        return found, f"Found {len(found)} HLS candidate(s) using {origin}."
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



def request_hls_resource(opener, url, referer, limit, byte_range=None):
    """Fetch a public HLS resource with the same browser headers used by VLC."""
    public_url(url)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "application/vnd.apple.mpegurl,application/x-mpegURL,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
        p = urlsplit(referer)
        headers["Origin"] = f"{p.scheme}://{p.netloc}"
    if byte_range:
        headers["Range"] = byte_range
    request = Request(url, headers=headers)
    with opener.open(request, timeout=15) as response:
        final_url = public_url(response.geturl())
        body = response.read(limit + 1)
        if len(body) > limit:
            if byte_range:
                body = body[:limit]
            else:
                raise ValueError("HLS response exceeded the allowed size.")
        return response.status, (response.headers.get("Content-Type") or "").lower(), final_url, body


def next_hls_media_uri(manifest_text, manifest_url):
    """Prefer a variant playlist for master manifests, otherwise test the newest segment."""
    variant_pending = False
    variants = []
    segments = []
    for raw_line in manifest_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-STREAM-INF:"):
            variant_pending = True
            continue
        if line.startswith("#"):
            continue
        absolute = urljoin(manifest_url, line)
        public_url(absolute)
        if variant_pending:
            variants.append(absolute)
            variant_pending = False
        else:
            segments.append(absolute)
    if variants:
        return variants[0]
    if segments:
        return segments[-1]
    return None


def validate_hls_candidate(url, referer):
    """Return (True, message) only after an HLS manifest and a media segment respond."""
    opener = build_opener(Redirects())
    current = url
    visited = set()
    for _ in range(5):
        if current in visited:
            return False, "Nested HLS playlists contain a loop."
        visited.add(current)
        try:
            status, content_type, final_url, body = request_hls_resource(
                opener, current, referer, MAX_BYTES
            )
        except Exception as exc:
            detail = str(exc)
            if hasattr(exc, "read"):
                try:
                    detail += " | " + exc.read(500).decode("utf-8", errors="replace")
                except Exception:
                    pass
            return False, f"Playlist request failed: {type(exc).__name__}: {detail[:300]}"
        if status != 200:
            return False, f"Playlist returned HTTP {status}."
        text_body = body.lstrip(b"\xef\xbb\xbf \t\r\n")
        if not text_body.startswith(b"#EXTM3U"):
            return False, "Candidate did not return an HLS #EXTM3U manifest."
        if content_type.startswith("text/html"):
            return False, "Candidate returned HTML instead of an HLS manifest."
        manifest_text = body.decode("utf-8", errors="replace")
        media_uri = next_hls_media_uri(manifest_text, final_url)
        if not media_uri:
            return False, "HLS manifest contained no media or variant URI."
        path = urlsplit(media_uri).path.lower()
        if path.endswith(".m3u8") or path.endswith(".m3"):
            current = media_uri
            continue
        try:
            seg_status, seg_type, _, seg_body = request_hls_resource(
                opener, media_uri, referer, 4096, byte_range="bytes=0-2047"
            )
        except Exception as exc:
            detail = str(exc)
            if hasattr(exc, "read"):
                try:
                    detail += " | " + exc.read(500).decode("utf-8", errors="replace")
                except Exception:
                    pass
            return False, f"First media segment request failed: {type(exc).__name__}: {detail[:300]}"
        if seg_status not in (200, 206):
            return False, f"First media segment returned HTTP {seg_status}."
        if len(seg_body) < 16:
            return False, "First media segment response was empty or too short."
        if seg_type.startswith(("text/html", "application/json")):
            return False, "First media segment returned text/JSON instead of media data."
        if seg_body.lstrip().lower().startswith((b"<!doctype html", b"<html", b"{")):
            return False, "First media segment response was an error page, not media data."
        return True, f"Validated HLS manifest (HTTP 200) and media segment (HTTP {seg_status})."
    return False, "Too many nested HLS playlists."


def parse_m3u_blocks(content):
    blocks = []
    current = None
    for line in content.splitlines():
        if line.startswith("#EXTINF:"):
            if current:
                blocks.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def previous_blocks_for_source(source, blocks, channel_name=None):
    """Find the last known playlist items belonging to a source page."""
    lower = source.lower()
    if "stream-91.php" in lower:
        marker = "stream=dady91"
    elif "stream-92.php" in lower:
        marker = "stream=dady92"
    elif "alfajertv.com" in lower:
        marker = "tv.alfajertv.com"
    elif "ntv.st/channel/titan/vip-bein-sports-1-fhd-ksa" in lower:
        marker = "bn sports 1 (ntv source)"
    elif "eishha.com/2026/04/mbc-3.html" in lower:
        marker = "test"
    elif "alwanlive.stream" in lower:
        live_id = parse_qs(urlsplit(source).query).get("live", [""])[0]
        marker = f"alwan sports {live_id}"
    else:
        marker = None
    matches = []
    for index, block in enumerate(blocks):
        block_text = "\n".join(block).lower()
        if marker and marker in block_text:
            matches.append(index)
            continue
        if channel_name:
            extinf = next((line for line in block if line.startswith("#EXTINF:")), "")
            label = extinf.split(",", 1)[-1].strip().lower()
            if label == channel_name.strip().lower():
                matches.append(index)
    return matches


def playlist_block(url, referer, label, group=None):
    if group:
        lines = [f'#EXTINF:-1 tvg-name="{label}" group-title="{group}",{label}']
    elif "ntv source" in label.lower():
        lines = [f'#EXTINF:-1 tvg-name="{label}" group-title="Sports",{label}']
    else:
        lines = [f"#EXTINF:-1,{label}"]
    if referer:
        lines.append("#EXTVLCOPT:http-referrer=" + referer)
    lines.append("#EXTVLCOPT:http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    lines.append(url)
    return lines

def save_playlist_blocks(blocks):
    """Write the VLC playlist and a header-aware M3U copy for compatible apps."""
    def with_http_headers(block):
        cleaned = [line for line in block if not line.startswith("#EXTHTTP:")]
        referrer_line = next(
            (line for line in cleaned if line.startswith("#EXTVLCOPT:http-referrer=")),
            None,
        )
        if not referrer_line:
            return cleaned

        referer = referrer_line.split("=", 1)[1].strip()
        user_agent_line = next(
            (line for line in cleaned if line.startswith("#EXTVLCOPT:http-user-agent=")),
            None,
        )
        user_agent = (
            user_agent_line.split("=", 1)[1].strip()
            if user_agent_line
            else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        origin_parts = urlsplit(referer)
        headers = {
            "User-Agent": user_agent,
            "Referer": referer,
        }
        if origin_parts.scheme and origin_parts.netloc:
            headers["Origin"] = f"{origin_parts.scheme}://{origin_parts.netloc}"

        extinf_index = next(
            (i for i, line in enumerate(cleaned) if line.startswith("#EXTINF:")),
            -1,
        )
        if extinf_index >= 0:
            cleaned.insert(
                extinf_index + 1,
                "#EXTHTTP:" + json.dumps(headers, separators=(",", ":")),
            )
        return cleaned

    output = ["#EXTM3U"]
    smarters_output = ["#EXTM3U"]
    seen_urls = set()
    for block in blocks:
        url = next(
            (line.strip() for line in reversed(block)
             if line.strip().startswith(("http://", "https://"))),
            None,
        )
        if not url or url in seen_urls:
            continue
        # Never publish the public Mux demo as a real channel.
        if "test-streams.mux.dev" in url.lower() or "demo-mux-test" in "\n".join(block).lower():
            continue
        seen_urls.add(url)
        normalized = with_http_headers(block)
        # Keep NTV in Sports and avoid #EXTHTTP being misread as a channel by Smarters.
        if "cdnlivetv.tv/secure/api/" in url.lower():
            normalized = [
                '#EXTINF:-1 tvg-name="bn sports 1 (ntv source)" group-title="Sports",bn sports 1 (ntv source)'
                if line.startswith("#EXTINF:") else line
                for line in normalized if not line.startswith("#EXTHTTP:")
            ]
        # Normalize the Alfajer display name and add explicit EPG/app metadata.
        if "live.alfajertv.com" in url.lower():
            normalized = [
                '#EXTINF:-1 tvg-id="alfajr1hd2" tvg-name="Al Fajr 1 HD²" group-title="LIVE TV",Al Fajr 1 HD²'
                if line.startswith("#EXTINF:") else line
                for line in normalized
            ]
        # Give VLC a larger live network buffer to smooth short CDN/network jitter.
        # This is a VLC-specific option; other IPTV apps must use their own buffer setting.
        if not any(line.startswith("#EXTVLCOPT:network-caching=") for line in normalized):
            url_index = next(
                (i for i, line in enumerate(normalized)
                 if line.strip().startswith(("http://", "https://"))),
                len(normalized),
            )
            normalized.insert(url_index, "#EXTVLCOPT:network-caching=5000")
        output.extend(normalized)

        channel = next(
            (line for line in normalized if line.startswith("#EXTINF:")),
            None,
        )
        if channel:
            # Smarters misreads #EXTHTTP and #EXTVLCOPT as extra channel titles.
            # Keep its feed to clean EXTINF + URL pairs; VLC headers stay in result.m3u.
            smarters_channel = channel
            if "live.alfajertv.com" in url.lower():
                smarters_channel = '#EXTINF:-1 tvg-id="alfajr1hd2" tvg-name="Al Fajr 1 HD²" group-title="LIVE TV",Al Fajr 1 HD²'
            elif "cdnlivetv.tv/secure/api/" in url.lower():
                smarters_channel = '#EXTINF:-1 tvg-name="bn sports 1 (ntv source)" group-title="Sports",bn sports 1 (ntv source)'
            smarters_output.append(smarters_channel)
            # BN Sports 2 is served with hotlink protection: its captured HLS
            # request requires the player-site Referer. Keep this header in the
            # Smarters feed as well as the VLC feed, otherwise Smarters receives
            # a blank/blocked response despite the manifest passing CI checks.
            if "cdn.hdm1.net/beinar2/" in url.lower():
                referrer_line = next(
                    (line for line in normalized if line.startswith("#EXTVLCOPT:http-referrer=")),
                    None,
                )
                user_agent_line = next(
                    (line for line in normalized if line.startswith("#EXTVLCOPT:http-user-agent=")),
                    None,
                )
                if referrer_line:
                    # Keep the player-origin headers in a format understood by
                    # IPTV apps that support per-entry HTTP headers.
                    referer = referrer_line.split("=", 1)[1].strip()
                    user_agent = (
                        user_agent_line.split("=", 1)[1].strip()
                        if user_agent_line else
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    )
                    origin_parts = urlsplit(referer)
                    header_values = {"User-Agent": user_agent, "Referer": referer}
                    if origin_parts.scheme and origin_parts.netloc:
                        header_values["Origin"] = f"{origin_parts.scheme}://{origin_parts.netloc}"
                    smarters_output.append("#EXTHTTP:" + json.dumps(header_values, separators=(",", ":")))
                    smarters_output.append(referrer_line)
                if user_agent_line:
                    smarters_output.append(user_agent_line)
            smarters_output.append(url)

    # Keep the public demo stream first on every generated playlist refresh.
    def is_demo(block):
        return any("demo-mux-test" in line.lower() or "test-streams.mux.dev/x36xhzz" in line.lower() for line in block)
    demo_blocks = [block for block in output[1:] if is_demo(block)]
    if demo_blocks:
        output = ["#EXTM3U"] + demo_blocks + [block for block in output[1:] if not is_demo(block)]
        smarters_demo = [block for block in smarters_output[1:] if is_demo(block)]
        smarters_rest = [block for block in smarters_output[1:] if not is_demo(block)]
        smarters_output = ["#EXTM3U"] + smarters_demo + smarters_rest

    if seen_urls:
        with open("result.m3u", "w", encoding="utf-8", newline="\n") as stream:
            stream.write("\n".join(output) + "\n")
        with open("smarters.m3u", "w", encoding="utf-8", newline="\n") as stream:
            stream.write("\n".join(smarters_output) + "\n")
    return len(seen_urls)

def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--file":
        request_file = sys.argv[2]
        with open(request_file, encoding="utf-8") as stream:
            sources = [line.strip() for line in stream if line.strip() and not line.lstrip().startswith("#")]
    else:
        sources = [value.strip() for value in sys.argv[1:] if value.strip()]

    if not sources:
        print("No webpage URLs were provided; existing playlist was left unchanged.")
        return

    try:
        with open("result.m3u", encoding="utf-8") as stream:
            previous_text = stream.read()
    except FileNotFoundError:
        previous_text = "#EXTM3U\n"
    previous_blocks = parse_m3u_blocks(previous_text)
    used_previous = set()
    output_blocks = []
    reports = []
    validated_count = 0
    preserved_count = 0

    try:
        configured = json.loads(open("channels.json", encoding="utf-8").read()).get("channels", [])
    except (FileNotFoundError, json.JSONDecodeError):
        configured = []
    config_by_source = {item.get("source", "").strip(): item for item in configured if item.get("source")}

    for source in sources:
        channel_config = config_by_source.get(source, {})
        channel_name = channel_config.get("name")
        channel_group = channel_config.get("group")
        candidates, extraction_message = extract_source(source)
        valid = []
        candidate_notes = []
        for url, page_referrer in candidates:
            referer = page_referrer or None
            ok, reason = validate_hls_candidate(url, referer)
            candidate_notes.append(f"{url}\n  {reason}")
            if ok:
                valid.append((url, referer))

        matched_indices = previous_blocks_for_source(source, previous_blocks, channel_name)
        used_previous.update(matched_indices)

        if valid:
            alwan_id = parse_qs(urlsplit(source).query).get("live", [""])[0] if "alwanlive.stream" in source.lower() else ""
            # The browser sees both the master playlist and its audio rendition;
            # publish only the master as one channel in IPTV apps.
            if "livelive24.com/live24tv.html" in source.lower() or channel_name == "BN Sports 2":
                valid = valid[:1]
            for index, (url, referer) in enumerate(valid, 1):
                if "eishha.com/2026/04/mbc-3.html" in source.lower():
                    label = "test" if index == 1 else f"test — Backup {index}"
                elif "alfajertv.com" in source.lower():
                    label = "Al Fajr 1 HD²" if index == 1 else f"Al Fajr 1 HD² — Backup {index}"
                elif "ntv.st/channel/titan/vip-bein-sports-1-fhd-ksa" in source.lower():
                    label = "bn sports 1 (ntv source)" if index == 1 else f"bn sports 1 (ntv source) — Backup {index}"
                elif alwan_id in ("1", "2", "3", "4"):
                    label = f"Alwan Sports {alwan_id}" if index == 1 else f"Alwan Sports {alwan_id} — Backup {index}"
                elif "livelive24.com/live24tv.html" in source.lower():
                    label = "BN Sports 2"
                else:
                    label = f"{urlsplit(url).hostname or 'HLS'} — Stream {index}"
                if channel_name and index == 1:
                    label = channel_name
                output_blocks.append(playlist_block(url, referer, label, channel_group))
            validated_count += len(valid)
            reports.append(
                f"{source}\n{extraction_message}\n"
                f"Published {len(valid)} validated link(s).\n" + "\n".join(candidate_notes)
            )
        else:
            if matched_indices and "eishha.com/2026/04/mbc-3.html" not in source.lower():
                for index in matched_indices:
                    block = previous_blocks[index]
                    output_blocks.append(block)
                preserved_count += len(matched_indices)
                reports.append(
                    f"{source}\nNo new working candidate was found. "
                    f"Kept {len(matched_indices)} previous playlist entr(y/ies).\n"
                    + (extraction_message + "\n" if extraction_message else "")
                    + "\n".join(candidate_notes)
                )
            elif matched_indices:
                reports.append(
                    f"{source}\nNo validated HLS URL was captured; removed the webpage-only placeholder.\n"
                    + extraction_message + "\n" + "\n".join(candidate_notes)
                )
            else:
                reports.append(
                    f"{source}\nNo valid candidate found and no previous entry was available. "
                    f"Existing unrelated entries were retained.\n{extraction_message}\n"
                    + "\n".join(candidate_notes)
                )

    # Keep any entries that do not belong to the configured source pages.
    for index, block in enumerate(previous_blocks):
        if index not in used_previous:
            output_blocks.append(block)

    # If the whole refresh fails, never replace the public playlist with an empty file.
    final_count = save_playlist_blocks(output_blocks)
    summary = (
        f"Checked {len(sources)} source page(s); validated {validated_count} new link(s); "
        f"kept {preserved_count} previous link(s); playlist now has {final_count} entr(y/ies)."
    )
    report = "\n\n".join(reports) + "\n\n" + summary
    with open("result.txt", "w", encoding="utf-8", newline="\n") as stream:
        stream.write(report + "\n")
    print(summary)
    for item in reports:
        print(item)


if __name__ == "__main__":
    main()
