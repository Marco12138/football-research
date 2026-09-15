/* Read-only browser acceptance; never creates an analysis or writes model results. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

async function main() {
  const base = process.env.FOOTBALL_TEST_URL || 'http://127.0.0.1:8012';
  const out = process.env.FOOTBALL_SCREENSHOT_DIR || path.join('var', 'ui-review-20260912');
  fs.mkdirSync(out, {recursive: true});
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
  page.setDefaultTimeout(120000);
  page.setDefaultNavigationTimeout(120000);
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
  const failedResponses = [];
  page.on('response', response => { if (response.status() >= 400) failedResponses.push({url: response.url(), status: response.status()}); });
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  try {
    await page.goto(`${base}/research/strong-kinematic-null`);
    await page.waitForFunction(() => document.querySelectorAll('#comparison-correction-summary tr').length === 6);
    assert.match(await page.locator('#strong-null-release').innerText(), /原规格/);
    assert.match(await page.locator('#strong-null-release').innerText(), /不是已完成的 P3/);
    assert.equal(await page.locator('#comparison-correction-rows tr').count(), 195);
    await page.screenshot({path: path.join(out, 'correction-desktop.png')});
    await page.setViewportSize({width: 390, height: 844});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.screenshot({path: path.join(out, 'correction-mobile.png')});
    await page.setViewportSize({width: 1440, height: 1000});
    const list = await (await page.request.get(`${base}/api/football/analyses`)).json();
    const tracking = list.analyses.find(a => String(a.source).includes('skillcorner'));
    const metrica = list.analyses.find(a => String(a.source).includes('metrica'));
    const events = list.analyses.find(a => String(a.source).includes('statsbomb'));
    assert.ok(tracking && metrica, 'Local SkillCorner and Metrica analyses required');
    await page.goto(`${base}/analyses/${tracking.analysis_id}?lang=zh-CN&view=research`);
    await page.waitForFunction(() => document.getElementById('frame-clock')?.textContent.includes(':'), null, {timeout: 120000});
    await page.waitForFunction(() => document.getElementById('analysis-context')?.textContent.includes('30×20'));
    assert.match(await page.locator('#analysis-context').innerText(), /不适用：场值不是轨迹/);
    await page.screenshot({path: path.join(out, 'context-desktop.png')});
    await page.locator('details.advanced-controls > summary').click();
    await page.selectOption('#display-mode', 'scalar_vector');
    await page.check('#layer-vector');
    assert.equal(await page.locator('#animation-vector-legend').isVisible(), true);
    assert.match(await page.locator('#animation-vector-legend').innerText(), /对数长度/);
    const before = await page.evaluate(() => ({index: globalFrameIndex(), time: currentFrame().timestamp}));
    await page.click('#next-frame');
    await page.waitForFunction(old => globalFrameIndex() === old.index + 1, before);
    assert.ok(await page.evaluate(old => currentFrame().timestamp > old.time, before));
    await page.selectOption('#team-view', 'home');
    assert.match(await page.locator('#animation-color-legend').innerText(), /模型控制概率/);
    await page.selectOption('#team-view', 'difference');
    const pixels = await page.locator('#interaction-animation').evaluate(canvas => {
      const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
      const colors = new Set();
      for (let i = 0; i < data.length; i += 1024) colors.add(`${data[i]},${data[i + 1]},${data[i + 2]}`);
      return colors.size;
    });
    assert.ok(pixels > 20, 'Field must not be blank');
    const smoothing = await page.evaluate(() => {
      const canvas = document.getElementById('interaction-animation');
      const ctx = canvas.getContext('2d'), original = ctx.drawImage;
      let observed = null;
      ctx.drawImage = function (...args) { observed = this.imageSmoothingEnabled; return original.apply(this, args); };
      drawScalarField(ctx, canvas, currentFrame());
      ctx.drawImage = original;
      renderAnimationFrame();
      return observed;
    });
    assert.equal(smoothing, false);
    await page.locator('#interaction-animation').scrollIntoViewIfNeeded();
    await page.screenshot({path: path.join(out, 'field-desktop.png')});
    await page.setViewportSize({width: 390, height: 844});
    await page.evaluate(() => scrollTo(0, 0));
    await page.screenshot({path: path.join(out, 'context-mobile.png')});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Mobile page must not overflow');
    await page.locator('#interaction-animation').scrollIntoViewIfNeeded();
    await page.screenshot({path: path.join(out, 'field-mobile.png')});
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto(`${base}/analyses/${metrica.analysis_id}?lang=zh-CN&view=research`);
    await page.waitForFunction(() => document.getElementById('defensive-model-context')?.textContent.includes('未声明'));
    assert.match(await page.locator('#configured-comparison-status').innerText(), /未提供/);
    const configured = await page.evaluate(() => {
      const canvas = document.getElementById('defensive-interaction-canvas');
      const payload = {analysis_id: analysisId, revision: defensiveState.revision, coordinate_system: 'display_120x80', horizon_seconds: 1,
        model_context: {model_config_id: 'synthetic-ui-test-not-research', comparison_code: 'C', comparison_definition: 'synthetic', baseline_name: 'synthetic baseline'},
        baseline_end: {x: 20, y: 20}, model_end: {x: 21, y: 22}, actual_end: {x: 22, y: 24},
        component_unit: 'test-unit', component_scale: 1, components: [{name: 'synthetic', x: -.3, y: .4}]};
      renderConfiguredDiagnostics(canvas.getContext('2d'), canvas, payload);
      const shown = document.getElementById('configured-component-bars').children.length;
      renderConfiguredDiagnostics(canvas.getContext('2d'), canvas, {...payload, revision: -1});
      const mismatch = document.getElementById('configured-comparison-status').textContent;
      renderDefensiveFrame();
      return {shown, mismatch};
    });
    assert.equal(configured.shown, 1);
    assert.match(configured.mismatch, /不符/);
    await page.locator('#defensive-model-context').scrollIntoViewIfNeeded();
    await page.screenshot({path: path.join(out, 'defensive-context-desktop.png')});
    if (events) {
      await page.goto(`${base}/analyses/${events.analysis_id}?lang=zh-CN&view=research`);
      await page.waitForFunction(() => analysisResult?.metrics?.key_moments?.length);
      await page.evaluate(async () => {
        const moment = analysisResult.metrics.key_moments.find(m => m.event_type === 'Shot') || analysisResult.metrics.key_moments[0];
        await openPitchControl(moment);
      });
      await page.waitForFunction(() => pitchControlState.payload?.available);
      await page.selectOption('#pitch-control-model', 'v1');
      await page.waitForFunction(() => pitchControlState.payload?.model_version === 'v1');
      await page.selectOption('#pitch-control-view', 'home');
      assert.match(await page.locator('#pitch-control-color-legend').innerText(), /高斯影响叠加/);
      await page.selectOption('#pitch-control-model', 'v2');
      await page.waitForFunction(() => pitchControlState.payload?.model_version === 'v2');
      assert.match(await page.locator('#pitch-control-color-legend').innerText(), /模型控制概率/);
      await page.locator('#pitch-control-panel').scrollIntoViewIfNeeded();
      await page.screenshot({path: path.join(out, 'keyframe-v2-desktop.png')});
    }
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({urls: [tracking.links.detail_page, metrica.links.detail_page, events?.links.detail_page], pixels, errors, out}));
  } catch (error) {
    await page.screenshot({path: path.join(out, 'failure.png')}).catch(() => {});
    console.error(JSON.stringify({url: page.url(), errors, failedResponses, pitchControlStatus: await page.locator('#pitch-control-status').textContent().catch(() => null)}));
    throw error;
  } finally { await browser.close(); }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
