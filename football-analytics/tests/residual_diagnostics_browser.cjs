/* Real-artifact read QA plus optional synthetic-only writes on an isolated local DB. */
'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8017';
  const cover = process.env.TEST_COVER_RATIO === '1';
  const run = cover ? '20260921-cover-ratio-v1' : '20260919-residual-crossfit-v1';
  const output = process.env.BROWSER_OUTPUT || 'var/residual-browser-qa/screenshots';
  const timeout = Number(process.env.BROWSER_TIMEOUT_MS || 30000);
  assert.ok(Number.isFinite(timeout) && timeout >= 1000 && timeout <= 120000);
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  const results = [];
  try {
    for (const viewport of [{width:1440, height:1000}, {width:390, height:844}]) {
      const page = await browser.newPage({ viewport });
      page.setDefaultTimeout(timeout); page.setDefaultNavigationTimeout(timeout);
      const errors = [];
      page.on('pageerror', e => errors.push(String(e)));
      page.on('console', e => { if (e.type() === 'error') errors.push(e.text()); });
      await page.goto(base+`/research/strong-kinematic-null?lang=zh-CN&residual_run=${run}#residual-diagnostics-workspace`, {waitUntil:'networkidle'});
      await page.locator('#rd-case-workspace').waitFor({state:'visible'});
      assert.equal(await page.locator('#rd-table tr').count(), cover ? 1 : 9);
      if (cover) {
        const endpoint = base+`/api/football/evaluation/residual-diagnostics/${run}/reviews`;
        const first = await (await page.request.get(endpoint+'?reviewer_id=reviewer_1')).json();
        const second = await (await page.request.get(endpoint+'?reviewer_id=reviewer_2')).json();
        assert.equal(new Set([...first.cases, ...second.cases].map(c => c.case_id)).size, 90);
        assert.equal(first.cases.length+second.cases.length, 120);
        assert.equal(await page.locator('#rd-case-select option').count(), first.cases.length);
        assert.match(await page.locator('#rd-comparison-heading').innerText(), /0.62/);
        await page.selectOption('#rd-comparison', 'vs_K_gs_b');
        assert.equal(await page.locator('#rd-table tr').count(), 2);
        assert.equal(await page.locator('#rd-comparison-heading').innerText(), '相对强基线');
        await page.selectOption('#rd-comparison', 'vs_fixed');
      } else assert.equal(await page.locator('#rd-case-select option').count(), 60);
      assert.equal(await page.locator('#tr-summary tr').count(), 3);
      const original = await page.locator('#rd-table').innerText();
      await page.selectOption('#rd-horizon', '1'); assert.notEqual(await page.locator('#rd-table').innerText(), original);
      await page.selectOption('#rd-state', 'box_defense'); assert.equal(await page.locator('#rd-table tr').count(), cover ? 1 : 9);
      await page.selectOption('#rd-horizon', '3'); await page.selectOption('#rd-state', 'all');
      const oldTime = await page.locator('#rd-frame-time').innerText();
      await page.locator('#rd-next').click(); assert.notEqual(await page.locator('#rd-frame-time').innerText(), oldTime);
      await page.locator('#rd-play').click(); await page.waitForTimeout(650); assert.equal(await page.locator('#rd-play').getAttribute('aria-label'), '暂停');
      await page.locator('#rd-play').click(); assert.equal(await page.locator('#rd-play').getAttribute('aria-label'), '播放');
      const ids = await page.locator('#rd-case-select option').evaluateAll(opts => opts.map(o => o.value));
      await page.selectOption('#rd-case-select', ids[1]); await page.waitForFunction(() => !document.querySelector('#rd-case-workspace').hidden);
      await page.selectOption('#rd-reviewer', 'reviewer_2'); await page.waitForFunction(() => !document.querySelector('#rd-case-workspace').hidden);
      assert.equal(await page.locator('#rd-reveal').isVisible(), false);
      assert.match(await page.locator('#rd-review-status').innerText(), /0\/120/);
      const pixelStats = await page.locator('#rd-canvas').evaluate(c => {
        const p = c.getContext('2d').getImageData(0,0,c.width,c.height).data; let colored = 0;
        for (let i=0;i<p.length;i+=4) if (p[i+3] && Math.max(p[i],p[i+1],p[i+2])-Math.min(p[i],p[i+1],p[i+2])>40) colored++;
        return colored;
      });
      assert.ok(pixelStats > 2000);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth+1), false);
      const box = await page.locator('#rd-canvas').boundingBox(); assert.ok(box.width > 280 && box.height > 170);
      await page.locator('#rd-case-workspace').scrollIntoViewIfNeeded();
      await page.screenshot({path:path.join(output,`review-${viewport.width}.png`)});
      await page.locator('#residual-diagnostics-workspace').evaluate(e => e.scrollIntoView({block:'start'}));
      await page.screenshot({path:path.join(output,`results-${viewport.width}.png`)});
      await page.locator('#residual-diagnostics-workspace details').last().locator('summary').click();
      await page.locator('#rd-images').scrollIntoViewIfNeeded();
      await page.waitForFunction(() => [...document.querySelectorAll('#rd-images img')].every(i => i.complete && i.naturalWidth > 500));
      const csv = await page.locator('#rd-downloads a').filter({hasText:/^evaluation.csv$/}).getAttribute('href');
      const response = await page.request.get(base+csv); assert.equal(response.status(), 200); assert.match(await response.text(), /residual_mode/);
      if (cover) {
        await page.selectOption('#rd-run-select', '20260919-residual-crossfit-v1');
        await page.waitForURL(/residual_run=20260919-residual-crossfit-v1/);
        await page.waitForFunction(() => !document.querySelector('#rd-case-workspace').hidden);
        assert.equal(await page.locator('#rd-table tr').count(), 9);
        assert.equal(await page.locator('#rd-case-select option').count(), 60);
      }
      assert.deepEqual(errors, []);
      results.push({viewport, canvasColoredPixels:pixelStats, errors, result:'passed'});
      await page.close();
    }
    if (process.env.TEST_REVIEW_WRITES === '1') {
      assert.match(base, /^http:\/\/127\.0\.0\.1:/);
      const page = await browser.newPage();
      await page.goto(base+'/research/strong-kinematic-null?lang=zh-CN&residual_run=qa-browser-residual#residual-diagnostics-workspace', {waitUntil:'networkidle'});
      await page.locator('#rd-case-workspace').waitFor({state:'visible'});
      await page.selectOption('#rd-relation', 'clear'); await page.selectOption('#rd-opponent', 'A');
      await page.selectOption('#rd-possession', 'supported'); await page.selectOption('#rd-category', 'none');
      await page.selectOption('#rd-overinterpretation', 'uncertain');
      await page.fill('#rd-notes', 'Synthetic browser QA only, not a real expert review.');
      await page.locator('#rd-save').click();
      await page.waitForFunction(() => document.querySelector('#rd-form-status').textContent.includes('已保存'));
      await page.locator('#rd-reveal').click(); await page.locator('#rd-reveal-result').waitFor({state:'visible'});
      assert.match(await page.locator('#rd-reveal-result').innerText(), /算法候选：A/);
      await page.reload({waitUntil:'networkidle'}); await page.locator('#rd-case-workspace').waitFor({state:'visible'});
      assert.equal(await page.locator('#rd-relation').isDisabled(), true);
      await page.selectOption('#rd-reviewer', 'reviewer_2'); await page.waitForFunction(() => !document.querySelector('#rd-case-workspace').hidden);
      assert.equal(await page.locator('#rd-reveal').isVisible(), false);
      assert.equal(await page.locator('#rd-relation').isDisabled(), false);
      results.push({syntheticOnlyReviewPersistence:'passed'});
      await page.close();
    }
    fs.writeFileSync(path.join(output,'result.json'), JSON.stringify({base, timeout, results}, null, 2));
    console.log(JSON.stringify({base, timeout, results}));
  } finally { await browser.close(); }
})().catch(error => { console.error(error.stack); process.exitCode = 1; });
