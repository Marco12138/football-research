/* Read-only browser QA for real audit artifacts, old navigation and downloads. */
'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8019';
  const output = process.env.BROWSER_OUTPUT || 'var/clock-audit-qa/browser';
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, channel: 'chrome' });
  const results = [];
  try {
    for (const viewport of [{width:1440, height:1000}, {width:390, height:844}]) {
      const page = await browser.newPage({viewport, acceptDownloads:true});
      page.setDefaultTimeout(60000);
      const errors = [];
      page.on('pageerror', e => errors.push(String(e)));
      page.on('console', e => { if (e.type() === 'error') errors.push(e.text()); });
      await page.goto(base+'/research/strong-kinematic-null?lang=zh-CN&residual_run=20260921-cover-ratio-v1#clock-audit-workspace', {waitUntil:'networkidle', timeout:120000});
      await page.locator('#ca-results').waitFor({state:'visible'});
      assert.equal(await page.locator('#ca-clocks tr').count(), 10);
      assert.equal(await page.locator('#ca-denominators tr').count(), 3);
      assert.match(await page.locator('#ca-events').innerText(), /8,911/);
      assert.match(await page.locator('#ca-physical').innerText(), /2,950/);
      assert.match(await page.locator('#ca-risk').innerText(), /19,130/);
      assert.match(await page.locator('#ca-context').innerText(), /默认模型未变/);
      const section = page.locator('#clock-audit-workspace');
      await section.locator('summary').first().click();
      assert.equal(await page.locator('#ca-phases tr').count(), 10);
      assert.equal(await page.locator('#ca-phases').isVisible(), true);
      await section.locator('summary').first().click();
      await section.locator('summary').nth(1).click();
      assert.equal(await page.locator('#ca-grid tr').count(), 6);
      assert.match(await page.locator('#ca-grid-note').innerText(), /0.041319/);
      await section.locator('summary').nth(1).click();
      await page.locator('#ca-denominator-figure').scrollIntoViewIfNeeded();
      await page.waitForFunction(() => {const i=document.querySelector('#ca-denominator-figure');return i.complete && i.naturalWidth>1000;});
      const pixels = await page.locator('#ca-denominator-figure').evaluate(i => {
        const c=document.createElement('canvas');c.width=i.naturalWidth;c.height=i.naturalHeight;
        const ctx=c.getContext('2d');ctx.drawImage(i,0,0);const data=ctx.getImageData(0,0,c.width,c.height).data;let n=0;
        for(let j=0;j<data.length;j+=4) if(Math.max(data[j],data[j+1],data[j+2])-Math.min(data[j],data[j+1],data[j+2])>40)n++;
        return n;
      });
      assert.ok(pixels > 10000);
      await page.screenshot({path:path.join(output,`denominators-${viewport.width}.png`)});
      const downloadEvent = page.waitForEvent('download');
      await page.locator('#ca-downloads a').filter({hasText:'S1分母表'}).click();
      const download = await downloadEvent;
      assert.equal(download.suggestedFilename(), 'offball_denominators.csv');
      const csvPath=path.join(output,`download-${viewport.width}.csv`);await download.saveAs(csvPath);
      assert.match(fs.readFileSync(csvPath,'utf8'), /same_over_eligible/);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth+1), false);
      await section.evaluate(e => e.scrollIntoView({block:'start'}));
      await page.screenshot({path:path.join(output,`audit-${viewport.width}.png`)});
      await page.locator('nav.research-tabs a[href="#residual-diagnostics-workspace"]').click();
      await page.locator('#rd-case-workspace').waitFor({state:'visible'});
      assert.match(await page.locator('#rd-review-status').innerText(), /0\/120/);
      const oldTime=await page.locator('#rd-frame-time').innerText();
      await page.locator('#rd-next').click();
      assert.notEqual(await page.locator('#rd-frame-time').innerText(), oldTime);
      assert.deepEqual(errors, []);
      results.push({viewport, clockRows:10, denominatorRows:3, innerGridRows:6, coloredFigurePixels:pixels, download:'passed', oldReviewNavigation:'passed', errors, result:'passed'});
      await page.close();
    }
    fs.writeFileSync(path.join(output,'result.json'), JSON.stringify({base,results},null,2));
    console.log(JSON.stringify({base,results}));
  } finally {await browser.close();}
})().catch(e => {console.error(e.stack);process.exitCode=1;});
