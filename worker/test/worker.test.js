import test from "node:test";
import assert from "node:assert/strict";
import worker, { allowedHost, extractCandidates, rewritePlaylist } from "../src/index.js";

const env = { ALLOWED_UPSTREAM_HOSTS: ".alfajertv.com,.ntv.st,.cdnlivetv.tv,.livelive24.com,.vpplayer.tech" };
const envForWorker = env;

test("allowlist accepts provider subdomains and rejects lookalikes", () => {
  assert.equal(allowedHost("live.alfajertv.com", env), true);
  assert.equal(allowedHost("cdnlivetv.tv", env), true);
  assert.equal(allowedHost("alfajertv.com.evil.test", env), false);
  assert.equal(allowedHost("example.com", env), false);
  assert.equal(allowedHost("cdn.vpplayer.tech", env), true);
  assert.equal(allowedHost("livelive24.com", env), true);
});

test("extracts only allowlisted HLS URLs and decodes escaped separators", () => {
  const found = extractCandidates(
    'const src = "https:\\/\\/live.alfajertv.com\\/hls\\/index.m3u8?token=abc\\u0026x=1";',
    "https://tv.alfajertv.com/",
    env,
  );
  assert.equal(found.length, 1);
  assert.match(found[0], /^https:\/\/live\.alfajertv\.com\/hls\/index\.m3u8\?token=abc&x=1$/);
});

test("rewrites variant, key and segment URLs to opaque proxy references", async () => {
  const stored = [];
  const fakeEnv = {
    ...env,
    STREAMS: { put: async (id, value) => stored.push({ id, value }) },
  };
  const playlist = [
    "#EXTM3U",
    "#EXT-X-KEY:METHOD=AES-128,URI=\"keys/key.bin\"",
    "#EXT-X-MAP:URI=\"init.mp4\"",
    "#EXTINF:6,",
    "segments/001.ts",
  ].join("\n");
  const output = await rewritePlaylist(playlist, "https://live.alfajertv.com/path/master.m3u8", "https://tv.alfajertv.com/", fakeEnv);
  assert.equal(stored.length, 3);
  assert.match(output, /#EXT-X-KEY:METHOD=AES-128,URI="\/p\//);
  assert.match(output, /#EXT-X-MAP:URI="\/p\//);
  assert.match(output, /^\/p\//m);
  assert.doesNotMatch(output, /alfajertv\.com|key\.bin|init\.mp4|001\.ts/);
});

test("rejects a manifest URI outside the allowlist", async () => {
  const fakeEnv = { ...env, STREAMS: { put: async () => {} } };
  await assert.rejects(
    rewritePlaylist("https://evil.example/segment.ts", "https://live.alfajertv.com/master.m3u8", "", fakeEnv),
  );
});

test("stable watch endpoint uses latest private KV source without exposing it", async () => {
  const writes = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response("#EXTM3U\n#EXTINF:6,\nsegment.ts\n", {
    status: 200,
    headers: { "Content-Type": "application/vnd.apple.mpegurl" },
  });
  try {
    const env = {
      ...envForWorker,
      STREAMS: {
        get: async (key) => key === "source:alfajr1"
          ? JSON.stringify({ url: "https://live.alfajertv.com/hls/master.m3u8?token=private", referer: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2", publishedAt: new Date().toISOString() })
          : null,
        put: async (key, value) => writes.push({ key, value }),
      },
    };
    const result = await worker.fetch(new Request("https://digi.example/watch/alfajr1.m3u8"), env);
    const body = await result.text();
    assert.equal(result.status, 200);
    assert.ok(body.includes("/p/"));
    assert.ok(body.includes("/p/"));
    assert.doesNotMatch(body, /live\.alfajertv\.com|private/);
    assert.equal(writes.length, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
test("stale or undated cached source fails closed with an explicit stale header", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response("#EXTM3U\\n#EXTINF:6,\\nsegment.ts\\n", {
    status: 200,
    headers: { "Content-Type": "application/vnd.apple.mpegurl" },
  });
  try {
    const env = {
      ...envForWorker,
      STREAMS: {
        get: async () => JSON.stringify({
          url: "https://live.alfajertv.com/hls/master.m3u8?token=private",
          referer: "https://tv.alfajertv.com/webos/?channel=fajer1-hd2",
          publishedAt: "2020-01-01T00:00:00.000Z",
        }),
        put: async () => {},
      },
    };
    const result = await worker.fetch(new Request("https://digi.example/watch/alfajr1"), env);
    assert.equal(result.status, 502);
    assert.equal(result.headers.get("X-Digi-Source-Status"), "stale");
    assert.ok(Number(result.headers.get("X-Digi-Source-Age-Seconds")) > 600);
    assert.match(await result.text(), /Cached source is stale/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
