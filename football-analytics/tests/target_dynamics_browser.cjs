/* End-to-end checks against actual local or deployed research artifacts. */
'use strict';
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const base = process.env.TEST_BASE_URL || 'http://127.0.0.1:8015';
  const output = process.env.BROWSER_OUTPUT || 'var/target-dynamics-browser';
  fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  const results = [];
  try {
    for (const viewport of [{width: 1440, height: 1000}, {width: 390, height: 844}]) {
      const page = await browser.newPage({viewport});
      if (process.env.FOOTBALL_TEST_COOKIE_JAR) {
        const cookies = fs.readFileSync(process.env.FOOTBALL_TEST_COOKIE_JAR, 'utf8').split('\n')
          .filter(line => line.startsWith('#HttpOnly_') || (line && !line.startsWith('#')))
          .map(line => {
            const [domain, , cookiePath, secure, , name, value] = line.replace('#HttpOnly_', '').split('\t');
            return {domain, path: cookiePath, secure: secure === 'TRUE', httpOnly: line.startsWith('#HttpOnly_'), name, value};
          });
        await page.context().addCookies(cookies);
      }
      const errors = [];
      page.on('pageerror', error => errors.push(String(error)));
      page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
      await page.goto(base + '/research/strong-kinematic-null?lang=zh-CN#target-dynamics-workspace', {waitUntil: 'networkidle'});
      await page.locator('#target-case-select option').last().waitFor({state: 'attached'});
      assert.equal(await page.locator('#target-case-select option').count(), 12);
      assert.equal(await page.locator('#target-closeout-table tr').count(), 5);
      assert.match(await page.locator('#target-investment').innerText(), /未达到/);
      await page.selectOption('#target-closeout-source', 'SkillCorner');
      assert.match(await page.locator('#target-closeout-table').innerText(), /0.442/);
      await page.selectOption('#target-horizon', '1');
      assert.match(await page.locator('#target-investment').innerText(), /1秒/);
      await page.selectOption('#target-horizon', '3');
      const selected = await page.locator('#target-case-select option').last().getAttribute('value');
      await page.selectOption('#target-case-select', selected);
      await page.waitForFunction(() => document.getElementById('target-case-caption').textContent.includes('game-3'));
      await page.selectOption('#target-case-model', 'region');
      await page.locator('#target-case-time').fill('75');
      assert.match(await page.locator('#target-case-clock').innerText(), /3.00/);
      const pixels = await page.locator('#target-case-canvas').evaluate(canvas => {
        const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
        let dark = 0, blue = 0;
        for (let i = 0; i < data.length; i += 4) {
          if (data[i] < 70 && data[i+1] < 90 && data[i+2] < 100) dark++;
          if (data[i+2] > data[i] * 2 && data[i] < 60) blue++;
        }
        return {dark, blue};
      });
      assert.ok(pixels.dark > 50 && pixels.blue > 50, JSON.stringify(pixels));
      await page.locator('#target-case-play').click();
      await page.waitForFunction(() => document.getElementById('target-case-time').value !== '75');
      await page.locator('#target-case-play').click();
      await page.locator('#target-case-time').fill('75');
      const download = await page.request.get(base + '/api/football/evaluation/target-dynamics/20260915-target-feasibility-v1/files/target_evaluation.csv', {timeout: 120000});
      assert.equal(download.status(), 200); assert.match(await download.text(), /held_out/);
      const horizontal = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
      assert.equal(horizontal, false, 'Page has horizontal overflow');
      await page.locator('#target-case-canvas').scrollIntoViewIfNeeded();
      await page.screenshot({path: path.join(output, `target-${viewport.width}.png`), fullPage: false});
      assert.deepEqual(errors, []);
      results.push({viewport, pixels, cases: 12, errors, result: 'passed'});
      await page.close();
    }
    fs.writeFileSync(path.join(output, 'result.json'), JSON.stringify({base, results}, null, 2));
    console.log(JSON.stringify({base, results}));
  } finally { await browser.close(); }
})().catch(error => {
  // Playwright request logs can contain protected-deployment authentication cookies.
  console.error(String(error.message || error).split('\nCall log:')[0]);
  process.exitCode = 1;
});
