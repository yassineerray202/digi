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
      (parsed.pathname.toLowerCase().endsWith(".m3u8") || parsed.pathname.toLowerCase().endsWith(".m3")) &&
      suffixes.some(suffix => host === suffix.slice(1) || host.endsWith(suffix));
  } catch { return false; }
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
  // The last unique HLS request is generally the most recently observed request
  // after player interaction; use it as the fresh source candidate.
  const selected = matches.find(item => /playlist\\.m3u8(?:$|[?#])/i.test(item.url)) || matches[0];
  const value = JSON.stringify({
    url: selected.url,
    referer: selected.referer || config.source,
    capturedAt: new Date().toISOString(),
  });
  execFileSync("npx", [
    "wrangler", "kv", "key", "put", `source:${id}`, value,
    "--namespace-id", namespaceId, "--remote",
  ], { stdio: "inherit", env: process.env });
  console.log(`Published a fresh private source for ${id} from ${new URL(selected.url).hostname}.`);
  published += 1;
}
if (!published) {
  console.log("No new channel sources were published; last-known-good KV values were not changed.");
}
