/** Exercise the public catalog with real APIs without creating duplicate jobs. */
const assert = require('node:assert/strict');
const {chromium} = require('playwright');

async function main() {
  const base = process.env.BASE_URL || 'http://127.0.0.1:8012';
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  const errors = [];
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(base + '/datasets?lang=zh-CN');
    await page.locator('.catalog-file-list a').first().waitFor();
    await page.locator('.catalog-sources [data-source="skillcorner"]').click();
    assert.equal(await page.locator('.catalog-row:visible').count(), 10);
    await page.locator('#catalog-search').fill('1899585');
    assert.equal(await page.locator('.catalog-row:visible').count(), 1);
    await page.waitForFunction(() => document.querySelector('.catalog-preview h2').textContent.includes('Wellington'));
    await page.waitForFunction(() => document.querySelectorAll('.catalog-file-list a').length === 4);
    await page.screenshot({path: '/tmp/catalog-desktop.png', fullPage: true});
    await page.locator('#catalog-search').fill('no-such-match');
    assert.equal(await page.locator('.catalog-row:visible').count(), 0);
    assert(await page.locator('#catalog-empty').isVisible());
    await page.locator('#github-match-url').fill('https://github.com/metrica-sports/sample-data/blob/master/data/Sample_Game_3/Sample_Game_3_events.json');
    await page.locator('#github-match-form button').click();
    await page.waitForFunction(() => document.querySelector('.catalog-row[aria-pressed="true"]')?.dataset.datasetId === 'metrica-sample-game-3');
    await page.waitForFunction(() => document.querySelectorAll('.catalog-file-list a').length === 3);
    assert.equal(await page.locator('.catalog-row:visible').count(), 3);
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('.catalog-sources [data-source="skillcorner"]').click();
    await page.locator('.catalog-row[data-dataset-id="skillcorner-match-1899585"]').click();
    await page.waitForTimeout(700);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path: '/tmp/catalog-mobile.png', fullPage: true});
    await page.goto(base + '/upload?lang=zh-CN');
    assert(await page.locator('a[href="/datasets"]').count() > 0);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({base, status: 'passed', checks: ['source filters', 'search', 'empty state', 'GitHub resolution', 'complete bundles', 'mobile overflow', 'upload entry'], page_errors: errors}));
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
