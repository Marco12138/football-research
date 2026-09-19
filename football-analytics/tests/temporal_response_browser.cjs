/* Verify new selectors/downloads plus old research panels at desktop and mobile sizes. */
'use strict';
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8016';
  const output = process.env.BROWSER_OUTPUT || 'var/temporal-response-browser';
  fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  const results = [];
  try {
    for (const viewport of [{width:1440,height:1000},{width:390,height:844}]) {
      const page = await browser.newPage({viewport});
      const errors = [];
      page.on('pageerror', e => errors.push(String(e)));
      page.on('console', e => { if(e.type()==='error') errors.push(e.text()); });
      await page.goto(base+'/research/strong-kinematic-null?lang=zh-CN#temporal-response-workspace', {waitUntil:'networkidle'});
      await page.locator('#tr-results').waitFor({state:'visible'});
      assert.equal(await page.locator('#tr-summary tr').count(),3);
      assert.equal(await page.locator('#tr-folds tr').count(),9);
      assert.equal(await page.locator('#tr-offball tr').count(),3);
      assert.match(await page.locator('#tr-context').innerText(), /K_gs,b/);
      const text = await page.locator('#tr-summary').innerText();
      await page.selectOption('#tr-horizon','1');
      assert.notEqual(await page.locator('#tr-summary').innerText(),text);
      await page.selectOption('#tr-state','box_defense');
      assert.equal(await page.locator('#tr-folds tr').count(),9);
      await page.selectOption('#tr-horizon','3'); await page.selectOption('#tr-state','all');
      assert.equal(await page.locator('#target-case-select option').count(),12);
      assert.equal(await page.locator('#td-training tr').count(),3);
      await page.locator('#temporal-response-workspace details').nth(1).locator('summary').click();
      await page.locator('#tr-images img').last().scrollIntoViewIfNeeded();
      await page.waitForFunction(() => [...document.querySelectorAll('#tr-images img')].every(i => i.complete && i.naturalWidth>500));
      const csv = await page.locator('#tr-downloads a').filter({hasText:/^offball_manifest.csv$/}).getAttribute('href');
      const response = await page.request.get(base+csv,{timeout:30000});
      assert.equal(response.status(),200); assert.match(await response.text(),/opponent_id/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth>innerWidth+1),false);
      await page.locator('#temporal-response-workspace').evaluate(s => s.scrollIntoView({block:'start'}));
      await page.waitForTimeout(200);
      await page.screenshot({path:path.join(output,`temporal-${viewport.width}.png`)});
      assert.deepEqual(errors,[]);
      results.push({viewport,errors,result:'passed'}); await page.close();
    }
    fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({base,results},null,2));
    console.log(JSON.stringify({base,results}));
  } finally { await browser.close(); }
})().catch(e => { console.error(String(e)); process.exitCode=1; });
