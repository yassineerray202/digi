const { chromium } = require('playwright');
const fs = require('fs');
const input = process.argv[2] || 'extraction-request.txt';
const captureWaitMs = Math.min(30000, Math.max(3000, Number(process.env.BROWSER_EXTRACT_WAIT_MS || 12000)));
const sources = fs.readFileSync(input, 'utf8').split(/\r?\n/).map(x => x.trim()).filter(x => x && !x.startsWith('#'));
(async () => {
  const found = [];
  if (!sources.length) { fs.writeFileSync('browser-hls.json', '[]\n'); return; }
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' });
    for (const source of sources) {
      // Each source gets its own page so late requests from one site cannot be
      // attributed to the next source in the configured list.
      const page = await context.newPage();
      const seen = new Set();
      const record = (url, referer, contentType = '') => {
        // Some players use extensionless or signed HLS manifest URLs.
        const lowerUrl = url.toLowerCase();
        const lowerType = contentType.toLowerCase();
        const looksLikeHls = lowerUrl.includes('.m3u8') || lowerUrl.includes('.m3') ||
          lowerType.includes('mpegurl');
        const isHttp = url.startsWith('https://') || url.startsWith('http://');
        if (isHttp && looksLikeHls && !seen.has(url)) {
          seen.add(url);
          found.push({ source, url, referer: referer || source, contentType });
          console.log('HLS candidate for ' + source + ': ' + url.split('?')[0]);
        }
      };
      page.on('request', req => { try { record(req.url(), req.headers()['referer'] || source); } catch (_) {} });
      page.on('response', res => {
        try {
          const headers = res.headers();
          record(res.url(), res.request().headers()['referer'] || source, headers['content-type'] || '');
        } catch (_) {}
      });
      try {
        await page.goto(source, { waitUntil: 'domcontentloaded', timeout: 30000 });
        await page.waitForTimeout(2500);
        // DaddyLive asks the viewer to click once to load its player. Do that
        // only when the visible prompt is present; no login or access-control bypass.
        try {
          const loadPrompt = page.getByText(/click to load the player/i).first();
          if (await loadPrompt.count()) {
            await loadPrompt.click({ timeout: 1500 });
            await page.waitForTimeout(1800);
          }
        } catch (_) {}
        // Try normal visible play controls and muted HTML5 playback. No login,
        // DRM, subscription, geo, or other access-control bypass is attempted.
        // Inspect only the top page and a small number of player frames.
        // One play attempt per frame avoids spending minutes clicking ad/control overlays.
        for (const frame of page.frames().slice(0, 4)) {
          try {
            const video = frame.locator('video').first();
            if (await video.count()) {
              await video.evaluate(v => { v.muted = true; v.play().catch(() => {}); });
              continue;
            }
            for (const selector of [
              'button[aria-label*="play" i]',
              '[role="button"][aria-label*="play" i]',
              '.vjs-big-play-button',
              '.plyr__control--overlaid'
            ]) {
              const control = frame.locator(selector).first();
              if (await control.count()) {
                await control.click({ timeout: 600, force: true });
                break;
              }
            }
          } catch (_) {}
        }
        await page.waitForTimeout(captureWaitMs);
        for (const frame of page.frames().slice(0, 6)) {
          try { await frame.locator('video').evaluateAll(videos => videos.forEach(v => { try { v.play().catch(() => {}); } catch (_) {} })); } catch (_) {}
          try {
            const resources = await frame.evaluate(() => performance.getEntriesByType('resource').map(x => x.name));
            for (const resource of resources) record(resource, frame.url() || source);
          } catch (_) {}
        }
        await page.waitForTimeout(1500);
      } catch (err) {
        console.log('Could not fully load ' + source + ': ' + String(err).slice(0, 200));
      } finally {
        await page.close().catch(() => {});
      }
    }
    await context.close();
    fs.writeFileSync('browser-hls.json', JSON.stringify(found, null, 2) + '\n');
    console.log('browser_extract captured ' + found.length + ' HLS request(s) across ' + sources.length + ' source page(s).');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
