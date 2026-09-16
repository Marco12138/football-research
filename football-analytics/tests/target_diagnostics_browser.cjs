/* Verify research diagnostics against real completed artifacts on desktop and mobile. */
'use strict';
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8015';
  const output = process.env.BROWSER_OUTPUT || 'var/target-diagnostics-browser';
  fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  const results = [];
  try {
    for (const viewport of [{width: 1440, height: 1000}, {width: 390, height: 844}]) {
      const page = await browser.newPage({viewport});
      const errors = [];
      page.on('pageerror', error => errors.push(String(error)));
      page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
      await page.goto(base + '/research/strong-kinematic-null?lang=zh-CN#target-diagnostics-workspace', {waitUntil: 'networkidle'});
      await page.locator('#td-results').waitFor({state: 'visible'});
      assert.equal(await page.locator('#td-training tr').count(), 3);
      assert.equal(await page.locator('#td-recovery tr').count(), 8);
      assert.equal(await page.locator('#td-environment tr').count(), 2);
      assert.match(await page.locator('#td-context').innerText(), /探索性/);
      assert.match(await page.locator('#td-scenarios').innerText(), /405/);
      const threeSeconds = await page.locator('#td-training').innerText();
      await page.selectOption('#td-horizon', '1');
      assert.notEqual(await page.locator('#td-training').innerText(), threeSeconds);
      await page.selectOption('#td-model', 'region');
      assert.equal(await page.locator('#td-training tr').count(), 3);
      await page.selectOption('#td-model', 'multi_anchor');
      await page.selectOption('#td-horizon', '3');
      // Existing workspace and its individual-case navigation remain live.
      assert.equal(await page.locator('#target-case-select option').count(), 12);
      const lastCase = await page.locator('#target-case-select option').last().getAttribute('value');
      await page.selectOption('#target-case-select', lastCase);
      await page.waitForFunction(() => document.getElementById('target-case-caption').textContent.includes('game-3'));
      await page.locator('#target-case-time').fill('75');
      assert.match(await page.locator('#target-case-clock').innerText(), /3.00/);
      await page.locator('#target-diagnostics-workspace details').first().locator('summary').click();
      await page.locator('#td-images img').last().scrollIntoViewIfNeeded();
      await page.waitForFunction(() => [...document.querySelectorAll('#td-images img')].every(i => i.complete && i.naturalWidth > 500));
      const csv = await page.locator('#td-downloads a').filter({hasText: /^training_comparison.csv$/}).getAttribute('href');
      const response = await page.request.get(base+csv);
      assert.equal(response.status(), 200); assert.match(await response.text(), /shared_normalized/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth+1), false);
      await page.locator('#target-diagnostics-workspace').evaluate(section => section.scrollIntoView({block: 'start'}));
      await page.waitForTimeout(200);
      await page.screenshot({path: path.join(output, `diagnostics-${viewport.width}.png`), fullPage: false});
      await page.locator('#td-images img').first().scrollIntoViewIfNeeded();
      await page.screenshot({path: path.join(output, `figures-${viewport.width}.png`), fullPage: false});
      assert.deepEqual(errors, []);
      results.push({viewport, errors, tables: [3, 8, 2], old_cases: 12, result: 'passed'});
      await page.close();
    }
    fs.writeFileSync(path.join(output, 'result.json'), JSON.stringify({base, results}, null, 2));
    console.log(JSON.stringify({base, results}));
  } finally { await browser.close(); }
})().catch(error => { console.error(String(error.message || error).split('\nCall log:')[0]); process.exitCode = 1; });
