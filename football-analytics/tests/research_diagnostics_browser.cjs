/* Browser acceptance: live artifacts read-only; writes use a separate QA database. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');

async function main() {
  const base=process.env.FOOTBALL_TEST_URL || 'http://127.0.0.1:8013';
  const qa=process.env.FOOTBALL_QA_URL;
  const out=path.join('var','diagnostics-browser-20260914');fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({headless:true,channel:'chrome'});
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
  try {
    await page.goto(base+'/research/strong-kinematic-null#diagnostics-workspace');
    await page.waitForFunction(()=>document.querySelectorAll('#diag-case option').length===24);
    await page.waitForFunction(()=>document.getElementById('diag-clock').textContent.includes('→'));
    assert.equal(await page.locator('#diag-directions tr').count(),3);
    await page.selectOption('#diag-source','SkillCorner');assert.equal(await page.locator('#diag-directions tr').count(),10);
    await page.selectOption('#diag-comparison','C_exploratory');assert.equal(await page.locator('#diag-sensitivity tr').count(),20);
    assert.equal(await page.locator('#diag-reveal').isDisabled(),true);
    assert.equal(await page.locator('#diag-case-details').isVisible(),false);
    const old=await page.locator('#diag-clock').innerText();
    await page.click('#diag-next');assert.notEqual(await page.locator('#diag-clock').innerText(),old);
    await page.click('#diag-play');await page.waitForTimeout(1100);await page.click('#diag-play');
    const options=await page.locator('#diag-case option').evaluateAll(opts=>opts.map(o=>o.value));
    await page.selectOption('#diag-case',options[1]);await page.waitForFunction(()=>document.getElementById('diag-time').value==='0');
    const pixels=await page.locator('#diag-case-canvas').evaluate(c=>{
      const a=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<a.length;i+=256)s.add(a.slice(i,i+3).join(','));return s.size;
    });assert.ok(pixels>10,'Nonblank pitch and trajectories');
    await page.locator('#diagnostic-case-section').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'case-desktop.png')});
    await page.setViewportSize({width:390,height:844});
    await page.locator('#diagnostic-case-section').scrollIntoViewIfNeeded();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:path.join(out,'case-mobile.png')});
    await page.locator('#diag-review-form').scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(out,'review-mobile.png')});
    const csv=await page.request.get(new URL(await page.locator('#diag-download-direction').getAttribute('href'),base).href);
    assert.equal(csv.status(),200);assert.match(await csv.text(),/gain_mse_2d/);
    assert.ok(qa,'A separate QA service is required for save verification');
    await page.setViewportSize({width:1440,height:1000});
    await page.goto(qa+'/research/strong-kinematic-null#diagnostic-case-section');
    await page.waitForFunction(()=>document.getElementById('diag-clock').textContent.includes('→'));
    await page.selectOption('#diag-category','undetermined');
    await page.fill('#diag-notes','AUTOMATED UI QA ONLY, not a human research review');
    await page.click('#diag-save');
    await page.waitForFunction(()=>document.getElementById('diag-reveal').disabled===false);
    await page.click('#diag-reveal');await page.waitForFunction(()=>!document.getElementById('diag-case-details').hidden);
    assert.match(await page.locator('#diag-case-context').innerText(),/原规格/);
    await page.screenshot({path:path.join(out,'revealed-qa-only.png')});
    await page.selectOption('#diag-reviewer','reviewer_2');
    await page.waitForFunction(()=>document.getElementById('diag-reveal').disabled===true);
    assert.equal(await page.locator('#diag-case-details').isVisible(),false);
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify({status:'passed',desktop:[1440,1000],mobile:[390,844],console_errors:errors,case_count:24,write_target:'isolated_QA_database_not_human_reviews',base,qa},null,2));
    console.log('Browser passed: 24 cases, filters, stepping, playback, CSV, blind review, QA save, reveal, mobile, no console errors');
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
