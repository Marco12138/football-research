/* Only the explicitly isolated QA server may accept this synthetic opinion. */
'use strict';
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
  const base=process.env.QA_REVIEW_URL;
  assert.equal(base,'http://127.0.0.1:8047','Refuse writes outside isolated QA port');
  const browser=await chromium.launch({headless:true,channel:'chrome'});
  try{const page=await browser.newPage({viewport:{width:390,height:844}}),errors=[];page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(base+'/research/pressing-lab?lang=zh-CN&case_id=1b40e8895a7d08f3e750&structure=1');
    await page.locator('#pl-workspace').waitFor();await page.locator('#pl-lock').click();await page.waitForFunction(()=>!document.querySelector('#pl-reveal').disabled);await page.locator('#pl-reveal').click();
    await page.locator('#le-review').waitFor({state:'visible'});await page.waitForFunction(()=>document.querySelector('#le-readings').children.length===3);
    const reviewer='qa_browser_'+Date.now();await page.locator('#le-reviewer').fill(reviewer);
    await page.selectOption('#le-alignment','uncertain');await page.selectOption('#le-useful','uncertain');await page.selectOption('#le-counter','uncertain');
    await page.locator('#le-notes').fill('SYNTHETIC BROWSER QA ONLY. Not a real reviewer judgment.');
    await page.locator('#le-save').click();await page.waitForFunction(()=>document.querySelector('#le-review-status').textContent.includes('已保存'));
    assert.equal(await page.locator('#le-save').isDisabled(),true);
    await page.locator('#le-reviewer').dispatchEvent('change');await page.waitForFunction(()=>document.querySelector('#le-review-status').textContent.includes('初次意见'));
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    await page.locator('#le-panel').screenshot({path:'/private/tmp/fia-lane-local-review.png'});assert.deepEqual(errors,[]);
    const result={base,review_saved:true,review_read_back:true,immutable_first_review:true,isolated_database:true,real_opinions:0,errors};
    fs.writeFileSync('/private/tmp/fia-lane-local-review.json',JSON.stringify(result,null,2));console.log(JSON.stringify(result));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
