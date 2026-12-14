const CHANNELS = {
  alfajr1: {
    name: "Al Fajr 1 HD²",
    page: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
    referer: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
  },
  bn1: {
    name: "BN Sports 1 (NTV source)",
    page: "https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us",
    referer: "https://ntv.st/channel/titan/VIP-beIN-SPORTS-1-FHD-KSA?code=us",
  },
  "bn-sports-2": {
    name: "BN Sports 2",
    page: "https://livelive24.com/live24tv.html?id=beINAR2",
    referer: "https://livelive24.com/live24tv.html?id=beINAR2",
  },
};

const DEFAULT_ALLOWED_SUFFIXES = [".alfajertv.com", ".ntv.st", ".cdnlivetv.tv", ".livelive24.com", ".vpplayer.tech"];
const USER_AGENT =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";
const TOKEN_TTL_SECONDS = 2 * 60 * 60;
const DEFAULT_SOURCE_MAX_AGE_SECONDS = 10 * 60;

function allowedHost(hostname, env) {
  const host = String(hostname || "").toLowerCase().replace(/\.$/, "");
  const configured = String(env.ALLOWED_UPSTREAM_HOSTS || "")
    .split(",").map((v) => v.trim().toLowerCase()).filter(Boolean);
  const suffixes = configured.length ? configured : DEFAULT_ALLOWED_SUFFIXES;
  return suffixes.some((entry) => {
    const rule = entry.replace(/^\*\./, ".");
    return rule.startsWith(".")
      ? (host === rule.slice(1) || (host.endsWith(rule) && host.length > rule.length))
      : host === rule;
  });
}

function assertAllowedUrl(value, env) {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password ||
      !allowedHost(url.hostname, env)) {
    throw new Error("Upstream URL is not on the configured allowlist.");
  }
  return url;
}

function normalizeSourceText(text) {
  return text.replace(/\\\//g, "/")
    .replace(/\\u0026/gi, "&")
    .replace(/\\x26/gi, "&")
    .replace(/&amp;/gi, "&");
}

export function extractCandidates(text, baseUrl, env = {}) {
  const body = normalizeSourceText(text);
  const matches = body.match(/(?:https?:)?[^\s"'<>\\]+?\.m3u8(?:\?[^\s"'<>\\]*)?/gi) || [];
  const results = [];
  for (let raw of matches) {
    raw = raw.replace(/^[=:([\s]+/, "").replace(/[),;\]}]+$/, "");
    try {
      const url = new URL(raw, baseUrl);
      assertAllowedUrl(url.href, env);
      if (!results.includes(url.href)) results.push(url.href);
    } catch { /* Ignore malformed or disallowed candidates. */ }
    if (results.length >= 12) break;
  }
  return results;
}

async function resolveChannel(channelId, channel, env) {
  if (env.STREAMS) {
    let cached = null;
    try {
      cached = await env.STREAMS.get(`source:${channelId}`);
    } catch (error) {
      // Free-tier KV throttling must not take down channels that can still
      // resolve directly from their provider page.
      console.warn("KV source lookup failed; attempting provider-page fallback:", String(error?.message || error));
    }
    if (cached) {
      try {
        const source = JSON.parse(cached);
        const publishedAt = Date.parse(source.publishedAt || source.capturedAt || "");
        const maxAgeSeconds = Math.max(60, Number(env.SOURCE_MAX_AGE_SECONDS) || DEFAULT_SOURCE_MAX_AGE_SECONDS);
        const ageSeconds = Number.isFinite(publishedAt) ? (Date.now() - publishedAt) / 1000 : Infinity;
        if (ageSeconds >= 0 && ageSeconds <= maxAgeSeconds) {
          const target = assertAllowedUrl(source.url, env);
          return { url: target.href, referer: source.referer || channel.referer };
        }
        console.warn("KV source is stale; attempting provider-page fallback.");
      } catch (error) {
        console.warn("KV source is invalid; attempting provider-page fallback:", String(error?.message || error));
      }
    }
  }
  const page = assertAllowedUrl(channel.page, env);
  const response = await fetch(page.href, {
    headers: {
      "User-Agent": USER_AGENT,
      "Accept": "text/html,application/xhtml+xml,application/javascript,*/*;q=0.8",
      "Referer": channel.referer,
    },
    redirect: "follow",
    signal: AbortSignal.timeout(15000),
  });
  assertAllowedUrl(response.url || page.href, env);
  if (!response.ok) throw new Error(`Provider page returned HTTP ${response.status}.`);
  const body = await response.text();
  const candidates = extractCandidates(body, response.url || page.href, env);
  if (!candidates.length) {
    throw new Error("No direct HLS URL found in provider HTML/JavaScript. This source may require browser-side player execution.");
  }
  return { url: candidates[0], referer: channel.referer };
}

function saveProxyTarget(_env, url, referer) {
  // Stateless proxy URLs avoid one KV write for every HLS segment/key/variant.
  const params = new URLSearchParams({ url, referer: referer || "" });
  return `/proxy?${params.toString()}`;
}

async function rewritePlaylist(text, baseUrl, referer, env) {
  const lines = text.split(/\r?\n/);
  const output = [];
  for (const line of lines) {
    if (!line.trim()) { output.push(line); continue; }
    if (line.startsWith("#")) {
      const rewritten = await replaceUriAttributes(line, baseUrl, referer, env);
      output.push(rewritten);
    } else {
      const absolute = new URL(line.trim(), baseUrl).href;
      output.push(saveProxyTarget(env, assertAllowedUrl(absolute, env).href, referer));
    }
  }
  return output.join("\n");
}

async function replaceUriAttributes(line, baseUrl, referer, env) {
  const pattern = /URI="([^"]+)"/g;
  let result = "";
  let cursor = 0;
  for (const match of line.matchAll(pattern)) {
    const raw = match[1];
    const absolute = new URL(raw, baseUrl).href;
    const proxied = saveProxyTarget(env, assertAllowedUrl(absolute, env).href, referer);
    result += line.slice(cursor, match.index) + `URI="${proxied}"`;
    cursor = match.index + match[0].length;
  }
  return result + line.slice(cursor);
}

function corsHeaders() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Range, Origin, Accept, Content-Type, Authorization, X-GitHub-Api-Version",
    "Access-Control-Expose-Headers": "Content-Length, Content-Range, Accept-Ranges",
  };
}

function response(body, status = 200, headers = {}) {
  return new Response(body, {
    status,
    headers: {
      ...corsHeaders(),
      "Cache-Control": "no-store",
      ...headers,
    },
  });
}

async function proxyResource(request, env, id) {
  let target;
  try {
    if (id === "stateless") {
      const url = new URL(request.url);
      const upstreamUrl = url.searchParams.get("url");
      if (!upstreamUrl) return response("Missing upstream URL.", 400);
      target = { url: upstreamUrl, referer: url.searchParams.get("referer") || "" };
    } else {
      // Backward compatibility for old /p/{KV-id} links; new manifests never create them.
      if (!env.STREAMS) return response("KV binding STREAMS is not configured.", 503);
      const saved = await env.STREAMS.get(id);
      if (!saved) return response("Legacy stream reference expired. Reload the channel to resolve a fresh stream.", 410);
      target = JSON.parse(saved);
    }
    assertAllowedUrl(target.url, env);
  } catch {
    return response("Invalid or disallowed stream reference.", 400);
  }
  const headers = new Headers({
    "User-Agent": USER_AGENT,
    "Accept": request.headers.get("Accept") || "*/*",
    "Referer": target.referer || new URL(target.url).origin + "/",
    "Origin": new URL(target.referer || target.url).origin,
  });
  const range = request.headers.get("Range");
  if (range) headers.set("Range", range);
  let upstream;
  try {
    upstream = await fetch(target.url, {
      method: request.method === "HEAD" ? "HEAD" : "GET",
      headers,
      redirect: "follow",
      signal: AbortSignal.timeout(20000),
    });
    assertAllowedUrl(upstream.url || target.url, env);
  } catch (error) {
    return response(`Upstream fetch failed: ${String(error.message || error).slice(0, 180)}`, 502);
  }
  const contentType = upstream.headers.get("Content-Type") || "";
  const looksLikePlaylist = /\.m3u8(?:$|\?)/i.test(new URL(target.url).href) ||
    contentType.toLowerCase().includes("mpegurl");
  const headersOut = new Headers();
  for (const name of ["Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified"]) {
    const value = upstream.headers.get(name);
    if (value) headersOut.set(name, value);
  }
  if (looksLikePlaylist && upstream.ok && request.method !== "HEAD") {
    const body = await upstream.text();
    if (body.trimStart().startsWith("#EXTM3U")) {
      const rewritten = await rewritePlaylist(body, upstream.url || target.url, target.referer, env);
      headersOut.set("Content-Type", "application/vnd.apple.mpegurl");
      headersOut.delete("Content-Length");
      return response(rewritten, upstream.status, Object.fromEntries(headersOut));
    }
    headersOut.delete("Content-Length");
    return response(body, upstream.status, Object.fromEntries(headersOut));
  }
  return response(request.method === "HEAD" ? null : upstream.body, upstream.status, Object.fromEntries(headersOut));
}

const GITHUB_DEVICE_CLIENT_ID = "Ov23lisO609yh9ZSUnK2";

async function githubDeviceFlow(request, endpoint) {
  if (request.method !== "POST") return response("Method not allowed.", 405);
  let input;
  try { input = await request.json(); } catch { return response("Invalid JSON body.", 400); }
  const fields = new URLSearchParams();
  fields.set("client_id", GITHUB_DEVICE_CLIENT_ID);
  if (endpoint === "code") {
    fields.set("scope", "public_repo workflow");
  } else {
    for (const key of ["device_code", "grant_type"]) {
      if (typeof input[key] !== "string" || !input[key]) return response("Missing " + key + ".", 400);
      fields.set(key, input[key]);
    }
  }
  const upstream = await fetch(endpoint === "code"
    ? "https://github.com/login/device/code"
    : "https://github.com/login/oauth/access_token", {
      method: "POST",
      headers: { "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded" },
      body: fields.toString(),
      signal: AbortSignal.timeout(15000),
    });
  const body = await upstream.text();
  return response(body, upstream.status, { "Content-Type": "application/json; charset=utf-8" });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return response(null, 204);
    if (url.pathname === "/oauth/device/code") return githubDeviceFlow(request, "code");
    if (url.pathname === "/oauth/device/token") return githubDeviceFlow(request, "token");
    if (!["GET", "HEAD"].includes(request.method)) return response("Method not allowed.", 405);
    if (url.pathname === "/health") {
      return response(JSON.stringify({ ok: true, service: "digi-stream-resolver", channels: Object.keys(CHANNELS) }), 200, {
        "Content-Type": "application/json",
      });
    }
    if (url.pathname.startsWith("/p/")) {
      return proxyResource(request, env, url.pathname.slice(3));
    }
    const match = url.pathname.match(/^\/watch\/([a-z0-9_-]+)(?:\.m3u8)?$/i);
    if (!match) return response("Digi stream resolver. Use /watch/alfajr1 or /watch/bn1.", 404);
    const channel = CHANNELS[match[1].toLowerCase()];
    if (!channel) return response("Unknown channel.", 404);
    try {
      const resolved = await resolveChannel(match[1].toLowerCase(), channel, env);
      const target = assertAllowedUrl(resolved.url, env);
      const upstream = await fetch(target.href, {
        headers: { "User-Agent": USER_AGENT, "Referer": resolved.referer, "Origin": new URL(resolved.referer).origin, "Accept": "*/*" },
        redirect: "follow",
        signal: AbortSignal.timeout(20000),
      });
      assertAllowedUrl(upstream.url || target.href, env);
      if (!upstream.ok) return response(`Provider stream returned HTTP ${upstream.status}.`, 502);
      const body = await upstream.text();
      if (!body.trimStart().startsWith("#EXTM3U")) {
        return response("Provider did not return an HLS playlist.", 502);
      }
      const rewritten = await rewritePlaylist(body, upstream.url || target.href, resolved.referer, env);
      return response(rewritten, 200, { "Content-Type": "application/vnd.apple.mpegurl" });
    } catch (error) {
      const status = Number(error.status) || 503;
      const headers = { "Content-Type": "text/plain; charset=utf-8" };
      if (status === 502 && Number.isFinite(error.sourceAgeSeconds)) {
        headers["X-Digi-Source-Status"] = "stale";
        headers["X-Digi-Source-Age-Seconds"] = String(Math.floor(error.sourceAgeSeconds));
      }
      return response(String(error.message || error).slice(0, 300), status, headers);
    }
  },
};

export { allowedHost, rewritePlaylist };
