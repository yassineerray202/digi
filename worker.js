const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "Range, If-Range, Content-Type",
  "Access-Control-Expose-Headers": "Accept-Ranges, Content-Length, Content-Range",
};

function headers(extra = {}) {
  const h = new Headers(CORS);
  for (const [k, v] of Object.entries(extra)) {
    if (v !== undefined && v !== null) h.set(k, v);
  }
  return h;
}

function hostSet(env) {
  const out = new Set((env.ALLOWED_HOSTS || "").split(",").map(x => x.trim().toLowerCase()).filter(Boolean));
  if (env.UPSTREAM_URL) {
    try { out.add(new URL(env.UPSTREAM_URL).hostname.toLowerCase()); } catch {}
  }
  return out;
}

function checkedUrl(value, env) {
  let u;
  try { u = new URL(value); } catch { throw new Error("The stream URL is invalid."); }
  if (!["https:", "http:"].includes(u.protocol)) throw new Error("Only HTTP and HTTPS stream URLs are supported.");
  if (u.username || u.password) throw new Error("Do not embed account credentials in a URL.");
  if (!hostSet(env).has(u.hostname.toLowerCase())) {
    throw new Error("Blocked CDN host: " + u.hostname + ". Add this authorized CDN hostname to ALLOWED_HOSTS.");
  }
  return u;
}

function getPath(obj, path) {
  return String(path || "url").split(".").reduce((v, key) => v == null ? undefined : v[key], obj);
}

async function resolveSource(env) {
  if (env.REFRESH_URL) {
    const refreshUrl = new URL(env.REFRESH_URL);
    if (refreshUrl.protocol !== "https:") throw new Error("The provider refresh API must use HTTPS.");
    const method = (env.REFRESH_METHOD || "POST").toUpperCase();
    if (!["GET", "POST"].includes(method)) throw new Error("Refresh method must be GET or POST.");

    let refreshHeaders = {};
    let refreshBody;
    try {
      refreshHeaders = env.REFRESH_HEADERS_JSON ? JSON.parse(env.REFRESH_HEADERS_JSON) : {};
      refreshBody = env.REFRESH_BODY_JSON ? JSON.parse(env.REFRESH_BODY_JSON) : undefined;
    } catch {
      throw new Error("Refresh API headers/body settings must be valid JSON.");
    }

    const requestHeaders = new Headers({ "Accept": "application/json", ...refreshHeaders });
    const response = await fetch(refreshUrl.href, {
      method,
      headers: requestHeaders,
      body: method === "GET" || refreshBody === undefined ? undefined :
        (typeof refreshBody === "string" ? refreshBody : JSON.stringify(refreshBody)),
      redirect: "error",
    });

    if (!response.ok) throw new Error("Provider refresh API returned HTTP " + response.status + ".");
    const payload = await response.json();
    const refreshedUrl = getPath(payload, env.REFRESH_RESPONSE_PATH || "url");
    if (typeof refreshedUrl !== "string" || !refreshedUrl) {
      throw new Error("The refresh API response did not contain a stream URL at REFRESH_RESPONSE_PATH.");
    }
    return checkedUrl(refreshedUrl, env);
  }

  if (!env.UPSTREAM_URL) throw new Error("Configure UPSTREAM_URL or the provider's official REFRESH_URL API.");
  return checkedUrl(env.UPSTREAM_URL, env);
}

function proxyUrl(target, origin) {
  return origin + "/proxy?url=" + encodeURIComponent(target.href);
}

function rewritePlaylist(text, baseUrl, origin) {
  return text.split(/\r?\n/).map(line => {
    const trimmed = line.trim();
    if (!trimmed) return line;

    if (trimmed.startsWith("#")) {
      return line.replace(/URI=(["'])(.*?)\1/gi, (match, quote, uri) => {
        if (/^(data:|skd:)/i.test(uri)) return match;
        try { return "URI=" + quote + proxyUrl(new URL(uri, baseUrl), origin) + quote; }
        catch { return match; }
      });
    }

    try { return proxyUrl(new URL(trimmed, baseUrl), origin); }
    catch { return line; }
  }).join("\n");
}

function isPlaylist(u, type) {
  const ct = (type || "").toLowerCase();
  return /\.m3u8?$/i.test(u.pathname) || ct.includes("mpegurl");
}

async function fetchAllowed(request, target, env) {
  const h = new Headers({ "Accept": request.headers.get("Accept") || "*/*" });
  for (const name of ["Range", "If-Range"]) {
    const value = request.headers.get(name);
    if (value) h.set(name, value);
  }
  if (env.UPSTREAM_USER_AGENT) h.set("User-Agent", env.UPSTREAM_USER_AGENT);
  if (env.UPSTREAM_REFERER) h.set("Referer", env.UPSTREAM_REFERER);
  if (env.UPSTREAM_ORIGIN) h.set("Origin", env.UPSTREAM_ORIGIN);

  for (let count = 0; count <= 5; count++) {
    const res = await fetch(target.href, {
      method: request.method === "HEAD" ? "HEAD" : "GET",
      headers: h,
      redirect: "manual",
    });
    if (![301, 302, 303, 307, 308].includes(res.status)) return { res, finalUrl: target };

    const location = res.headers.get("Location");
    if (!location || count === 5) throw new Error("The stream redirected too many times.");
    target = checkedUrl(new URL(location, target).href, env);
  }
  throw new Error("Unable to follow the stream redirect.");
}

async function relay(request, target, env, origin) {
  const { res, finalUrl } = await fetchAllowed(request, target, env);
  if (!res.ok) {
    return new Response("Upstream returned HTTP " + res.status + ". Check the provider's authorized access and refresh integration.", {
      status: res.status,
      headers: headers({ "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" }),
    });
  }

  const contentType = res.headers.get("Content-Type") || "application/octet-stream";
  if (request.method === "HEAD") {
    return new Response(null, {
      status: res.status,
      headers: headers({
        "Content-Type": contentType,
        "Accept-Ranges": res.headers.get("Accept-Ranges"),
        "Content-Length": res.headers.get("Content-Length"),
        "Content-Range": res.headers.get("Content-Range"),
        "Cache-Control": "no-store",
      }),
    });
  }

  if (isPlaylist(finalUrl, contentType)) {
    const body = await res.text();
    return new Response(rewritePlaylist(body, finalUrl, origin), {
      status: 200,
      headers: headers({
        "Content-Type": "application/vnd.apple.mpegurl; charset=utf-8",
        "Cache-Control": "no-store",
      }),
    });
  }

  return new Response(res.body, {
    status: res.status,
    headers: headers({
      "Content-Type": contentType,
      "Accept-Ranges": res.headers.get("Accept-Ranges"),
      "Content-Length": res.headers.get("Content-Length"),
      "Content-Range": res.headers.get("Content-Range"),
      "Cache-Control": "no-store",
    }),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: headers() });
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response("Method not allowed", { status: 405, headers: headers({ Allow: "GET, HEAD, OPTIONS" }) });
    }

    if (url.pathname === "/api/status") {
      return Response.json({
        ok: true,
        sourceConfigured: Boolean(env.UPSTREAM_URL || env.REFRESH_URL),
        refreshConfigured: Boolean(env.REFRESH_URL),
        channelName: env.CHANNEL_NAME || "My Channel",
        note: env.REFRESH_URL ? "Official refresh API configured" : "Static source configured; no automatic token renewal",
      }, { headers: headers({ "Cache-Control": "no-store" }) });
    }

    if (url.pathname === "/playlist.m3u") {
      const name = (env.CHANNEL_NAME || "My Channel").replace(/[\r\n]/g, " ").trim();
      const body = "#EXTM3U\n#EXTINF:-1," + name + "\n" + url.origin + "/stream.m3u8\n";
      return new Response(request.method === "HEAD" ? null : body, {
        status: 200,
        headers: headers({ "Content-Type": "application/vnd.apple.mpegurl; charset=utf-8", "Cache-Control": "no-store" }),
      });
    }

    try {
      if (url.pathname === "/stream.m3u8") {
        const source = await resolveSource(env);
        return await relay(request, source, env, url.origin);
      }
      if (url.pathname === "/proxy") {
        const raw = url.searchParams.get("url");
        if (!raw) return new Response("Missing url parameter.", { status: 400, headers: headers() });
        return await relay(request, checkedUrl(raw, env), env, url.origin);
      }
      if (env.ASSETS) return env.ASSETS.fetch(request);
      return new Response("Digi Stream Manager API. Open the website frontend separately.", {
        status: 404, headers: headers({ "Content-Type": "text/plain; charset=utf-8" }),
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : "Unexpected proxy error.";
      return new Response(message, {
        status: 502,
        headers: headers({ "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" }),
      });
    }
  },
};
