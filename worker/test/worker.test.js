import test from "node:test";
import assert from "node:assert/strict";
import { allowedHost, extractCandidates, rewritePlaylist } from "../src/index.js";

const env = { ALLOWED_UPSTREAM_HOSTS: ".alfajertv.com,.ntv.st,.cdnlivetv.tv" };

test("allowlist accepts provider subdomains and rejects lookalikes", () => {
  assert.equal(allowedHost("live.alfajertv.com", env), true);
  assert.equal(allowedHost("cdnlivetv.tv", env), true);
  assert.equal(allowedHost("alfajertv.com.evil.test", env), false);
  assert.equal(allowedHost("example.com", env), false);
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
