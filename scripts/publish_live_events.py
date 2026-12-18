#!/usr/bin/env python3
import json,sys
from pathlib import Path
sys.path.insert(0,"scripts")
import extract_hls
items=json.loads(Path("live-candidates.json").read_text(encoding="utf-8")) if Path("live-candidates.json").exists() else []
accepted=[]; rejected=[]; seen=set()
for x in items:
 u=(x.get("url") or "").strip(); ref=(x.get("referer") or x.get("eventPage") or "").strip()
 if not u or u in seen: continue
 seen.add(u)
 try:
  extract_hls.public_url(u); ok,msg=extract_hls.validate_hls_candidate(u,ref or None)
 except Exception as e: ok,msg=False,str(e)[:180]
 if ok: accepted.append((x.get("event") or "Live event",u,ref))
 else: rejected.append((u,msg))
lines=["#EXTM3U"]
for i,(event,url,ref) in enumerate(accepted,1):
 lines.append(f'#EXTINF:-1 tvg-name="LIVE {i}" group-title="LIVE",LIVE {i}')
 if ref: lines.append("#EXTVLCOPT:http-referrer="+ref)
 lines.append("#EXTVLCOPT:http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36")
 lines.append(url)
Path("live.m3u").write_text("\\n".join(lines)+"\\n",encoding="utf-8")
Path("live-smarters.m3u").write_text("\\n".join(x for x in lines if not x.startswith("#EXTVLCOPT:"))+"\\n",encoding="utf-8")
report=["LIVE playlist refresh",f"Candidates: {len(items)}",f"Validated direct HLS: {len(accepted)}",f"Rejected: {len(rejected)}","Schedule: every 5 minutes (best-effort)."]
for i,(event,url,ref) in enumerate(accepted,1): report.append(f"LIVE {i}: {event} — {extract_hls.report_url(url)}")
for url,msg in rejected[:10]: report.append(f"Rejected {extract_hls.report_url(url)}: {msg}")
if not accepted: report.append("No validated direct HLS stream captured on this run.")
Path("live.txt").write_text("\\n".join(report)+"\\n",encoding="utf-8");print("\\n".join(report))
