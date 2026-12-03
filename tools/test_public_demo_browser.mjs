// SPDX-License-Identifier: AGPL-3.0-only
// Real browser acceptance; no mocked responses or aborted requests.
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { readFile, mkdir, writeFile, stat } from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';

const args = new Map();
for (let i = 2; i < process.argv.length; i += 2) args.set(process.argv[i], process.argv[i + 1]);
const artifact = path.resolve(args.get('--site') || args.get('--artifact') || '');
const evidence = path.resolve(args.get('--evidence') || '');
assert(args.get('--evidence') && (args.get('--site') || args.get('--artifact')), 'Pass artifact and evidence paths');
await mkdir(evidence, { recursive: true });
const manifest = JSON.parse(await readFile(path.join(artifact, 'asset-manifest.json')));
const info = JSON.parse(await readFile(path.join(artifact, 'demo-info.json')));
const data = JSON.parse(await readFile(path.join(artifact, 'replay-data.json')));
assert.equal(info.sourceCommit, args.get('--source'));
const expected = new Map(manifest.files.map(row => [row.path, row.sha256]));
let server;
let origin = args.get('--url');
if (!origin) {
  server = createServer(async (req, res) => {
    try {
      const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
      assert(!pathname.includes('..') && !pathname.includes('\\'));
      let file = path.join(artifact, pathname);
      if ((await stat(file)).isDirectory()) file = path.join(file, 'index.html');
      const body = await readFile(file);
      const mime = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml' }[path.extname(file)] || 'text/plain';
      res.writeHead(200, { 'Content-Type': mime + '; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(body);
    } catch { res.writeHead(404); res.end('Not found'); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  origin = 'http://127.0.0.1:' + server.address().port + '/';
}
origin = new URL(origin).origin;
const modulePath = process.env.PLAYWRIGHT_MODULE;
assert(modulePath, 'Set PLAYWRIGHT_MODULE to the existing pinned Playwright module');
const { chromium } = await import(pathToFileURL(modulePath).href);
const browser = await chromium.launch({ headless: true,
  ...(process.env.BROWSER_EXECUTABLE ? { executablePath: process.env.BROWSER_EXECUTABLE } : {}),
  args: ['--disable-background-networking', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const report = { source: info.sourceCommit, url: origin, artifact: info, scenarios: [], ok: false };
const checks = [
  ['desktop',1440,1000,false,'light',true,'/'],
  ['phone',390,844,true,'light',true,'/'],
  ['narrow',320,740,true,'light',true,'/'],
  ['landscape',844,390,true,'light',true,'/'],
  ['dark',390,844,true,'dark',true,'/'],
  ['no-js-zh',390,844,true,'light',false,'/'],
  ['no-js-en',390,844,true,'light',false,'/replay/en/']
];
try {
  for (const [name,width,height,touch,colorScheme,javaScriptEnabled,route] of checks) {
    const row = { name, viewport: {width,height}, errors: [], responseErrors: [], externalRequests: [], checks: [], pass: false };
    report.scenarios.push(row);
    const context = await browser.newContext({ viewport:{width,height}, isMobile:touch, hasTouch:touch, colorScheme, javaScriptEnabled, locale:'zh-CN' });
    const page = await context.newPage();
    const pending = new Set();
    page.on('pageerror', error => row.errors.push(String(error)));
    page.on('console', message => { if (message.type() === 'error') row.errors.push(message.text()); });
    page.on('request', request => { if (new URL(request.url()).origin !== origin) row.externalRequests.push(request.url()); });
    page.on('requestfailed', request => row.responseErrors.push({url:request.url(),error:request.failure()?.errorText}));
    page.on('response', response => {
      const task = (async () => {
        const url = new URL(response.url());
        let relative = decodeURIComponent(url.pathname).slice(1);
        if (!relative || relative.endsWith('/')) relative += 'index.html';
        assert.equal(url.origin, origin, 'Unexpected external request');
        assert.equal(response.status(),200,'Non-200 asset response');
        assert(expected.has(relative),'Unlisted response: '+relative);
        const digest = createHash('sha256').update(await response.body()).digest('hex');
        assert.equal(digest,expected.get(relative),'Actual response differs from artifact: '+relative);
      })().catch(error => row.responseErrors.push(String(error)));
      pending.add(task); task.finally(() => pending.delete(task));
    });
    try {
      await page.goto(origin+route,{waitUntil:'networkidle',timeout:30000});
      if (javaScriptEnabled) {
        await page.waitForFunction(() => document.documentElement.classList.contains('js'));
        assert.equal(await page.locator('.controls').evaluate(el=>getComputedStyle(el).display),'flex');
        assert.equal(await page.locator('.scenario.is-active .timeline').evaluate(el=>getComputedStyle(el).display),'grid');
        for (const scenario of data.scenarios) {
          await page.locator('[data-select-scenario="'+scenario.id+'"]').click();
          await page.waitForFunction(id => document.documentElement.dataset.scenario === id, scenario.id);
          for (const step of scenario.steps) {
            await page.locator('.scenario.is-active [data-select-step="'+step.id+'"]').click();
            const active = page.locator('.scenario.is-active .step.is-active');
            assert.equal(await active.count(),1);
            assert.equal(await active.locator('.message').count(),step.messages.length);
            assert.equal(await active.locator('.result').count(),step.results.length);
            for (const [i,message] of step.messages.entries()) assert.equal(await active.locator('.message').nth(i).innerText(),message);
            assert.equal(await active.locator('.stat strong').allTextContents().then(x=>x.join(',')),[step.counts.pass,step.counts.fail,step.counts.unknown,step.counts.firing].join(','));
          }
        }
        row.checks.push('all 4 scenarios / 21 exact Python-result steps');
        await page.locator('[data-select-scenario="integrity"]').click();
        await page.locator('#next').click();
        assert.equal(await page.locator('html').getAttribute('data-step'),'1');
        await page.locator('#previous').click();
        assert.equal(await page.locator('html').getAttribute('data-step'),'0');
        await page.locator('#play').click();
        await page.waitForFunction(() => Number(document.documentElement.dataset.step) >= 1);
        await page.locator('#play').click();
        const paused = await page.locator('html').getAttribute('data-step');
        await page.waitForTimeout(1600);
        assert.equal(await page.locator('html').getAttribute('data-step'),paused);
        await page.locator('#reset').click();
        assert.equal(await page.locator('html').getAttribute('data-step'),'0');
        assert.equal(await page.locator('html').getAttribute('data-playing'),'false');
        row.checks.push('previous/next/play/pause/reset');
        await page.locator('#language').click();
        assert.equal(await page.locator('html').getAttribute('lang'),'en');
        assert.equal(await page.locator('#docs-link').getAttribute('href'),'https://docs.cbnv.me/astrbot-resource-monitor/en/docs/');
        assert(await page.locator('h1 .en').isVisible());
        await page.locator('#language').click();
        await page.locator('.scenario.is-active [data-select-step="2"]').click();
        await page.locator('.scenario.is-active .step.is-active .audit').first().locator('summary').click();
        assert(await page.locator('.scenario.is-active .step.is-active .audit').first().locator('pre').isVisible());
        row.checks.push('language without losing state / inspect input');
      } else {
        assert.equal(await page.locator('.step:visible').count(),21);
        assert.equal(await page.locator('.scenario:visible').count(),4);
        assert.equal(await page.locator('.js-only:visible').count(),0);
        assert(await page.locator('noscript').innerText().then(x=>x.includes('JavaScript')));
        row.checks.push('all 21 steps readable without JavaScript');
      }
      const dims = await page.evaluate(() => ({width:innerWidth,scroll:document.documentElement.scrollWidth}));
      assert(dims.scroll <= dims.width + 1, 'Horizontal overflow '+JSON.stringify(dims));
      row.dimensions=dims;
      await page.screenshot({path:path.join(evidence,name+'.png'),fullPage:javaScriptEnabled});
      await page.waitForLoadState('networkidle',{timeout:5000});
      await Promise.allSettled([...pending]);
    } catch (error) { row.failure=String(error); }
    finally {
      await context.close();
      await Promise.allSettled([...pending]);
      row.pass=!row.failure && row.errors.length===0 && row.responseErrors.length===0 && row.externalRequests.length===0;
    }
  }
  report.ok=report.scenarios.every(row=>row.pass);
} finally {
  await browser.close();
  if (server) await new Promise(resolve=>server.close(resolve));
  await writeFile(path.join(evidence,'report.json'),JSON.stringify(report,null,2)+'\n');
}
console.log(JSON.stringify({ok:report.ok,scenarios:report.scenarios.map(({name,pass,failure,errors,responseErrors})=>({name,pass,failure,errors,responseErrors}))},null,2));
if (!report.ok) process.exitCode=1;
