#!/usr/bin/env node
import fs from "node:fs";
import { execFileSync } from "node:child_process";

const namespaceId = process.env.CLOUDFLARE_KV_NAMESPACE_ID;
const input = process.argv[2] || "browser-hls.json";
if (!namespaceId || !process.env.CLOUDFLARE_API_TOKEN || !process.env.CLOUDFLARE_ACCOUNT_ID) {
  console.error("Cloudflare namespace/API credentials are required; refusing to publish.");
  process.exit(2);
}
const pages = {
  alfajr1: {
    source: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
    suffixes: [".alfajertv.com"],
  },
  bn1: {
    source: "https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us",
    suffixes: [".ntv.st", ".cdnlivetv.tv"],
  },
  live24_bein1: {
    source: "https://livelive24.com/live24tv.html?id=beINAR",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
  live24_bein2: {
    source: "https://livelive24.com/live24tv.html?id=beINAR2",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
  live24_bein3: {
    source: "https://livelive24.com/live24tv.html?id=beINAR3",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
  live24_bein4: {
    source: "https://livelive24.com/live24tv.html?id=beINAR4",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
  live24_bein5: {
    source: "https://livelive24.com/live24tv.html?id=beINAR5",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
  live24_bein6: {
    source: "https://livelive24.com/live24tv.html?id=beINAR6",
    suffixes: [".livelive24.com", ".vpplayer.tech"],
  },
};
const captures = JSON.parse(fs.readFileSync(input, "utf8"));
function allowed(url, suffixes) {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    return ["http:", "https:"].includes(parsed.protocol) &&
      !parsed.username && !parsed.password &&
      parsed.pathname.toLowerCase().endsWith(".m3u8") &&
      suffixes.some(suffix => host === suffix.slice(1) || host.endsWith(suffix));
  } catch { return false; }
}
function safeUrl(value) {
  try {
    const parsed = new URL(value);
    return parsed.origin + parsed.pathname + (parsed.search ? "?[query-redacted]" : "");
  } catch { return "[invalid URL]"; }
}
async function inspectCandidate(item, id) {
  const label = safeUrl(item.url);
  try {
    const response = await fetch(item.url, {
      headers: {
        Referer: item.referer || pages[id].source,
        "User-Agent": "Mozilla/5.0",
        Accept: "application/vnd.apple.mpegurl, application/x-mpegURL, */*",
      },
      redirect: "follow",
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) {
      console.error(`REFUSED ${id}: HTTP ${response.status}; candidate=${label}`);
      return null;
    }
    const body = await response.text();
    if (!body.trimStart().startsWith("#EXTM3U")) {
      console.error(`REFUSED ${id}: response is not an #EXTM3U manifest; candidate=${label}`);
      return null;
    }
    const lines = body.split(/\r?\n/);
    const variants = [];
    for (let i = 0; i < lines.length; i++) {
      const match = lines[i].match(/^#EXT-X-STREAM-INF:(.*)$/i);
      if (!match) continue;
      const attrs = match[1];
      const bandwidth = Number(attrs.match(/(?:^|,)BANDWIDTH=(\d+)/i)?.[1] || 0);
      let uri = "";
      for (let j = i + 1; j < lines.length; j++) {
        if (lines[j].trim() && !lines[j].trim().startsWith("#")) {
          uri = lines[j].trim();
          break;
        }
      }
      if (uri) variants.push({ bandwidth, uri });
    }
    if (variants.length) {
      const maxBandwidth = Math.max(...variants.map(v => v.bandwidth));
      console.log(`Verified master ${id}: candidate=${label}; BANDWIDTH values=${variants.map(v => v.bandwidth).join(", ")}; highest=${maxBandwidth}`);
      return { item, maxBandwidth, isMaster: true, variants };
    }
    // Some providers capture a direct media playlist rather than a master.
    // It is still a valid HLS source and can be proxied by the Worker.
    const isMediaPlaylist = lines.some(line => /^#EXTINF:/i.test(line.trim())) &&
      lines.some(line => /^#EXT-X-(TARGETDURATION|MEDIA-SEQUENCE):/i.test(line.trim()));
    if (isMediaPlaylist) {
      console.log(`Verified direct media playlist ${id}: candidate=${label}; no master BANDWIDTH metadata is available.`);
      return { item, maxBandwidth: 0, isMaster: false, variants: [] };
    }
    console.error(`REFUSED ${id}: valid #EXTM3U but neither master variants nor recognizable media-playlist tags; candidate=${label}`);
    return null;
  } catch (error) {
    const reason = error?.name === "TimeoutError" || error?.name === "AbortError"
      ? "manifest fetch timed out"
      : `manifest fetch failed: ${String(error?.message || error).slice(0, 120)}`;
    console.error(`REFUSED ${id}: ${reason}; candidate=${label}`);
    return null;
  }
}
let published = 0;
const failures = [];
for (const [id, config] of Object.entries(pages)) {
  const channelCaptures = captures.filter(item => item.source === config.source && typeof item.url === "string");
  // A player iframe or redirect can change the Referer from the original
  // channel URL. Captures are already associated with this exact source page;
  // enforce the provider host and .m3u8 path instead of matching query text.
  const matches = channelCaptures.filter(item => allowed(item.url, config.suffixes));
  for (const item of channelCaptures) {
    if (!allowed(item.url, config.suffixes)) {
      let reason = "invalid URL";
      try {
        const parsed = new URL(item.url);
        if (!["http:", "https:"].includes(parsed.protocol)) reason = `unsupported protocol ${parsed.protocol}`;
        else if (parsed.username || parsed.password) reason = "URL contains embedded credentials";
        else if (!parsed.pathname.toLowerCase().endsWith(".m3u8")) reason = `path is not .m3u8 (${parsed.pathname.slice(-60)})`;
        else reason = `host ${parsed.hostname} is not in ${config.suffixes.join(",")}`;
      } catch {}
      console.error(`IGNORED ${id}: ${reason}; candidate=${safeUrl(item.url)}`);
    }
  }
  if (!matches.length) {
    const reason = channelCaptures.length
      ? "captured URLs failed host/path/referer eligibility checks"
      : "no browser-captured HLS URL for configured source";
    console.error(`REFUSED ${id}: ${reason}; last-known-good KV value was not overwritten.`);
    failures.push(id);
    continue;
  }
  const inspected = (await Promise.all(matches.map(item => inspectCandidate(item, id)))).filter(Boolean);
  if (!inspected.length) {
    console.error(`REFUSED ${id}: no verified HLS master or media playlist among ${matches.length} eligible candidate(s); last-known-good KV value was not overwritten.`);
    failures.push(id);
    continue;
  }
  // Prefer the highest-bandwidth master when present; use a direct media
  // playlist only when no verified master was captured.
  inspected.sort((a, b) => Number(b.isMaster) - Number(a.isMaster) || b.maxBandwidth - a.maxBandwidth);
  const selected = inspected[0].item;
  const publishedAt = new Date().toISOString();
  const kind = inspected[0].isMaster ? "master" : "direct media";
  console.log(`Selected ${kind} playlist ${id}: ${safeUrl(selected.url)}; chosen BANDWIDTH=${inspected[0].maxBandwidth || "not advertised"}`);
  const value = JSON.stringify({
    url: selected.url,
    referer: selected.referer || config.source,
    capturedAt: publishedAt,
    publishedAt,
  });
  execFileSync("npx", [
    "wrangler", "kv", "key", "put", `source:${id}`, value,
    "--namespace-id", namespaceId, "--remote",
  ], { stdio: "inherit", env: process.env });
  console.log(`PUBLISHED ${id}: verified ${kind} playlist saved to private KV at ${publishedAt}.`);
  published += 1;
}
if (failures.length) {
  console.error(`Publisher failed: ${failures.length}/${Object.keys(pages).length} channel(s) not refreshed (${failures.join(", ")}). Last-known-good values were preserved, but may become stale.`);
  process.exitCode = 1;
} else if (published !== Object.keys(pages).length) {
  console.error(`Publisher incomplete: published ${published}/${Object.keys(pages).length} channels.`);
  process.exitCode = 1;
} else {
  console.log("All configured channel sources were verified and published.");
}
