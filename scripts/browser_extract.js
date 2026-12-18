const { chromium } = require('playwright');
const fs = require('fs');
const input = process.argv[2] || 'extraction-request.txt';
const captureWaitMs = Math.min(30000, Math.max(5000, Number(process.env.BROWSER_EXTRACT_WAIT_MS || 15000)));
const maxPlayerPages = Math.min(10, Math.max(1, Number(process.env.BROWSER_EXTRACT_MAX_PAGES || 8)));
const sources = fs.readFileSync(input, 'utf8').split(/\r?\n/).map(x => x.trim()).filter(x => x && !x.startsWith('#'));
const USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const PLAYER_HINT = /(?:watch|player|live|match|event|channel|stream|play|embed|video|tv)/i;
const PLAY_SELECTORS = [
  'button[aria-label*="play" i]', '[role="button"][aria-label*="play" i]',
  'button[title*="play" i]', '.vjs-big-play-button',
  '.plyr__control--overlaid', '.jw-icon-playback',
  '.jw-display-icon-container', '.video-play-button',
  '[data-testid*="play" i]'
];

(async () => {
  const found = [];
  if (!sources.length) { fs.writeFileSync('browser-hls.json', '[]\n'); return; }
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      userAgent: USER_AGENT,
      ignoreHTTPSErrors: false,
      viewport: { width: 1365, height: 900 }
    });

    for (const source of sources) {
      const sourceFound = new Set();
      const visitedPages = new Set();
      const queue = [{ url: source, referer: source, depth: 0 }];
      let pageCount = 0;

      const record = (url, referer, contentType = '', resourceType = '', status = null) => {
        if (!/^https?:\/\//i.test(url)) return;
        const u = url.toLowerCase();
        const type = String(contentType).toLowerCase();
        // HLS is the playlist target. MIME detection also catches extensionless
        // manifests whose URLs carry signed query strings.
        const isHls = /\.m3u8?(?:$|[?#])/.test(u) ||
          type.includes('mpegurl') || type.includes('vnd.apple');
        if (!isHls || sourceFound.has(url)) return;
        sourceFound.add(url);
        found.push({ source, url, referer: referer || source, contentType, resourceType, status });
        console.log('HLS captured [' + (resourceType || 'resource') + '] ' + url.split('?')[0]);
      };

      while (queue.length && pageCount < maxPlayerPages) {
        const task = queue.shift();
        if (visitedPages.has(task.url)) continue;
        visitedPages.add(task.url);
        pageCount++;
        const page = await context.newPage();
        page.setDefaultTimeout(1800);

        page.on('request', req => {
          try {
            record(req.url(), req.headers()['referer'] || task.referer, '', req.resourceType());
          } catch (_) {}
        });
        page.on('response', res => {
          try {
            const h = res.headers();
            record(res.url(), res.request().headers()['referer'] || task.referer,
              h['content-type'] || '', res.request().resourceType(), res.status());
          } catch (_) {}
        });

        try {
          await page.goto(task.url, { waitUntil: 'domcontentloaded', timeout: 30000 });
          await page.waitForTimeout(1800);

          // Sports-event pages often expose the player only after the user taps
          // the red Arabic "جارية الآن" (Live now) control on a match card.
          // Discover those controls, inspect their card links, then click them
          // like a normal visitor and capture any popup/navigation/player iframe.
          const liveControls = page.getByText(/جارية\\s*الآن|مباشر(?:\\s*الآن)?|live\\s*now/i);
          const liveCount = Math.min(await liveControls.count().catch(() => 0), 8);
          console.log('Live-now controls found: ' + liveCount + ' on ' + task.url.split('?')[0]);
          for (let i = 0; i < liveCount; i++) {
            try {
              const control = liveControls.nth(i);
              if (!(await control.isVisible().catch(() => false))) continue;
              const cardLinks = await control.evaluate(el => {
                let node = el;
                for (let n = 0; n < 6 && node; n++, node = node.parentElement) {
                  const text = (node.innerText || '').trim();
                  if (text.length > 25 && text.length < 1800) {
                    const links = Array.from(node.querySelectorAll('a[href]')).map(a => a.href);
                    if (links.length || node.querySelector('button,[role="button"]')) return links;
                  }
                }
                return [];
              }).catch(() => []);
              for (const href of cardLinks) {
                if (/^https?:/i.test(href) && href !== task.url &&
                    !visitedPages.has(href) && !queue.some(x => x.url === href) &&
                    pageCount + queue.length < maxPlayerPages) {
                  queue.push({ url: href, referer: task.url, depth: task.depth + 1 });
                }
              }

              const popupPromise = page.waitForEvent('popup', { timeout: 1800 }).catch(() => null);
              await control.click({ timeout: 1800 }).catch(() => {});
              const popup = await popupPromise;
              if (popup) {
                popup.setDefaultTimeout(1800);
                popup.on('request', req => {
                  try { record(req.url(), req.headers()['referer'] || task.url, '', req.resourceType()); } catch (_) {}
                });
                popup.on('response', res => {
                  try {
                    const h = res.headers();
                    record(res.url(), res.request().headers()['referer'] || task.url,
                      h['content-type'] || '', res.request().resourceType(), res.status());
                  } catch (_) {}
                });
                await popup.waitForLoadState('domcontentloaded', { timeout: 8000 }).catch(() => {});
                await popup.waitForTimeout(2500);
                const popupUrl = popup.url();
                if (/^https?:/i.test(popupUrl) && popupUrl !== 'about:blank' &&
                    !visitedPages.has(popupUrl) && pageCount + queue.length < maxPlayerPages) {
                  queue.push({ url: popupUrl, referer: task.url, depth: task.depth + 1 });
                }
                await popup.close().catch(() => {});
              } else {
                await page.waitForTimeout(1200);
                if (page.url() !== task.url && /^https?:/i.test(page.url()) &&
                    !visitedPages.has(page.url()) && pageCount + queue.length < maxPlayerPages) {
                  queue.push({ url: page.url(), referer: task.url, depth: task.depth + 1 });
                  await page.goto(task.url, { waitUntil: 'domcontentloaded', timeout: 12000 }).catch(() => {});
                }
              }
            } catch (err) {
              console.log('Live control click note: ' + String(err).slice(0, 140));
            }
          }

          // Collect player/embed destinations from visible links and iframe sources.
          // Only follow same-origin or clearly player-related HTTP(S) links.
          if (task.depth < 2 && queue.length + pageCount < maxPlayerPages) {
            const links = await page.locator('a[href]').evaluateAll(nodes => nodes.map(a => ({
              href: a.href,
              text: (a.innerText || a.getAttribute('aria-label') || a.title || '').trim()
            })).filter(x => x.href && /^https?:/i.test(x.href)));
            const frames = await page.locator('iframe[src]').evaluateAll(nodes =>
              nodes.map(x => x.src).filter(x => /^https?:/i.test(x)));
            const candidates = [];
            for (const item of links) {
              if (PLAYER_HINT.test(item.href) || PLAYER_HINT.test(item.text)) candidates.push(item.href);
            }
            candidates.push(...frames);
            for (const url of [...new Set(candidates)]) {
              if (url === task.url || visitedPages.has(url) || queue.some(x => x.url === url)) continue;
              if (queue.length + pageCount >= maxPlayerPages) break;
              queue.push({ url, referer: task.url, depth: task.depth + 1 });
            }
          }

          // Normal browser-style interaction: click visible play/load controls
          // and ask HTML5 video elements to play muted. No auth, DRM, paywall,
          // CAPTCHA, geo-block, or other access-control bypass is attempted.
          try {
            const loadPrompt = page.getByText(/click to load (?:the )?player|load player|watch now|مشاهدة الآن|شاهد الآن/i).first();
            if (await loadPrompt.count()) await loadPrompt.click({ timeout: 1200 });
          } catch (_) {}

          for (const frame of page.frames().slice(0, 8)) {
            try {
              const video = frame.locator('video').first();
              if (await video.count()) {
                await video.evaluate(v => {
                  v.muted = true;
                  if (v.src || v.currentSrc) window.__digiVideoSrc = v.currentSrc || v.src;
                  v.play().catch(() => {});
                });
              }
            } catch (_) {}
            for (const selector of PLAY_SELECTORS) {
              try {
                const control = frame.locator(selector).first();
                if (await control.count() && await control.isVisible()) {
                  await control.click({ timeout: 900 });
                  break;
                }
              } catch (_) {}
            }
          }

          await page.waitForTimeout(captureWaitMs);
          for (const frame of page.frames().slice(0, 10)) {
            try {
              const snapshot = await frame.evaluate(() => ({
                resources: performance.getEntriesByType('resource').map(x => x.name),
                videos: Array.from(document.querySelectorAll('video,source')).map(v =>
                  v.currentSrc || v.src || v.getAttribute('src')).filter(Boolean),
                mediaSources: Array.from(document.querySelectorAll('source[src]')).map(v => v.src)
              }));
              for (const resource of snapshot.resources) record(resource, frame.url() || task.url);
              for (const mediaUrl of [...snapshot.videos, ...snapshot.mediaSources]) record(mediaUrl, frame.url() || task.url);
            } catch (_) {}
          }
          console.log('Visited player page ' + pageCount + '/' + maxPlayerPages + ': ' + task.url.split('?')[0]);
        } catch (err) {
          console.log('Page capture note for ' + task.url.split('?')[0] + ': ' + String(err).slice(0, 180));
        } finally {
          await page.close().catch(() => {});
        }
      }

      console.log('Source result: ' + sourceFound.size + ' HLS candidate(s) from ' + pageCount + ' page(s): ' + source);
    }
    await context.close();
    fs.writeFileSync('browser-hls.json', JSON.stringify(found, null, 2) + '\n');
    console.log('browser_extract captured ' + found.length + ' HLS request(s) across ' + sources.length + ' source(s).');
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exit(1); });
