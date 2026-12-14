#!/usr/bin/env node
import fs from "node:fs";
import { execFileSync } from "node:child_process";

const namespaceId = process.env.CLOUDFLARE_KV_NAMESPACE_ID;
const input = process.argv[2] || "browser-hls.json";
if (!namespaceId) {
  console.error("CLOUDFLARE_KV_NAMESPACE_ID is missing; refusing to publish captured sources.");
  process.exit(2);
}
if (!process.env.CLOUDFLARE_API_TOKEN || !process.env.CLOUDFLARE_ACCOUNT_ID) {
  console.error("Cloudflare credentials are missing; captured source publishing was skipped.");
  process.exit(2);
}
const pages = {
  alfajr1: {
    source: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
    suffixes: [".alfajertv.com"],
    refererNeedle: "channel=fajer1-hd2",
  },
  bn1: {
    source: "https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us",
    suffixes: [".ntv.st", ".cdnlivetv.tv"],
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
  const parsed = new URL(value);
  return parsed.origin + parsed.pathname + (parsed.search ? "?[query-redacted]" : "");
}
async function inspectMaster(item, id) {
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
      console.log(`Candidate for ${id} returned HTTP ${response.status}: ${safeUrl(item.url)}`);
      return null;
    }
    const body = await response.text();
    if (!body.trimStart().startsWith("#EXTM3U")) {
      console.log(`Candidate for ${id} is not an HLS manifest: ${safeUrl(item.url)}`);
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
      variants.push({ bandwidth, uri });
    }
    if (!variants.length) {
      console.log(`Candidate for ${id} is a media playlist, not a master (#EXT-X-STREAM-INF missing): ${safeUrl(item.url)}`);
      return null;
    }
    const maxBandwidth = Math.max(...variants.map(v => v.bandwidth));
    console.log(`Master candidate for ${id}: ${safeUrl(item.url)}; variants: ${variants.map(v => `${v.bandwidth}bps`).join(", ")}; highest=${maxBandwidth}bps`);
    return { item, maxBandwidth, variants };
  } catch (error) {
    console.log(`Could not inspect HLS candidate for ${id}: ${safeUrl(item.url)} (${String(error).slice(0, 160)})`);
    return null;
  }
}
let published = 0;
for (const [id, config] of Object.entries(pages)) {
  const matches = captures.filter(item => item.source === config.source &&
    typeof item.url === "string" && allowed(item.url, config.suffixes) &&
    (!config.refererNeedle || String(item.referer || "").toLowerCase().includes(config.refererNeedle)));
  if (!matches.length) {
    console.log(`No eligible browser-captured HLS URL for ${id}; existing private KV value is retained.`);
    continue;
  }
  const inspected = (await Promise.all(matches.map(item => inspectMaster(item, id)))).filter(Boolean);
  if (!inspected.length) {
    console.log(`No verified master playlist for ${id}; refusing to replace the last-known-good KV source.`);
    continue;
  }
  // Store the master URL, not an audio-only/media variant. The Worker rewrites
  // its variant references and lets the player choose the appropriate rendition.
  inspected.sort((a, b) => b.maxBandwidth - a.maxBandwidth);
  const selected = inspected[0].item;
  console.log(`Selected master for ${id}: ${safeUrl(selected.url)} (max variant bandwidth ${inspected[0].maxBandwidth}bps)`);
  const value = JSON.stringify({
    url: selected.url,
    referer: selected.referer || config.source,
    capturedAt: new Date().toISOString(),
  });
  execFileSync("npx", [
    "wrangler", "kv", "key", "put", `source:${id}`, value,
    "--namespace-id", namespaceId, "--remote",
  ], { stdio: "inherit", env: process.env });
  console.log(`Published verified master source for ${id} from ${new URL(selected.url).hostname}.`);
  published += 1;
}
if (!published) {
  console.log("No new verified master sources were published; last-known-good KV values were not changed.");
}
