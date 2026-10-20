/* Real read-only playback QA: no private opinion submissions. */
'use strict';
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
  const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8045',output=process.env.BROWSER_OUTPUT||'/private/tmp/fia-structure-browser';
  fs.mkdirSync(output,{recursive:true});const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
  try{for(const viewport of [{width:1440,height:1050},{width:390,height:844}])for(const lang of ['zh-CN','en']){
    const page=await browser.newPage({viewport}),errors=[],writes=[];
    page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
    page.on('request',r=>{if(r.method()!=='GET'&&r.method()!=='HEAD')writes.push(r.url());});
    await page.goto(base+'/research/pressing-lab?lang='+lang+'&structure=1&case_id=bfa5b3a3011d532e4575',{waitUntil:'networkidle'});
    await page.locator('#pl-workspace').waitFor({state:'visible'});assert.equal(await page.locator('#pl-case option').count(),24);
    assert.equal(await page.locator('#pl-after').isVisible(),false);
    await page.locator('#pl-lock').click();await page.waitForFunction(()=>!document.querySelector('#pl-reveal').disabled);
    await page.locator('#pl-reveal').click();await page.waitForFunction(()=>document.querySelector('#ps-mode').value==='mst',{timeout:60000});
    await page.waitForFunction(()=>document.querySelector('#pl-replay').dataset.structureMode==='mst');
    assert.equal(await page.locator('#ps-reading').isVisible(),true);
    assert.match(await page.locator('#ps-context').innerText(),/passing-structure-v1/);
    assert.match(await page.locator('#ps-quality').innerText(),lang==='en'?/unknown/:/未知/);
    const pixels=()=>page.locator('#pl-replay').evaluate(c=>{const ctx=c.getContext('2d'),data=ctx.getImageData(0,0,c.width,c.height).data;let distinct=new Set();for(let i=0;i<data.length;i+=256)distinct.add([data[i],data[i+1],data[i+2]].join(','));return {colors:distinct.size,image:c.toDataURL()};});
    const mst=await pixels();assert.ok(mst.colors>10);
    const metrics=await page.locator('#ps-metrics').innerText();
    await page.selectOption('#ps-mode','radius');await page.locator('#ps-radius').fill('10');await page.locator('#ps-radius').dispatchEvent('input');
    const low=await pixels();await page.locator('#ps-radius').fill('40');await page.locator('#ps-radius').dispatchEvent('input');
    assert.notEqual((await pixels()).image,low.image);assert.equal(await page.locator('#ps-metrics').innerText(),metrics);
    await page.selectOption('#ps-mode','local');await page.selectOption('#pl-dynamic-receiver','Home-6');
    assert.match(await page.locator('#ps-local').innerText(),/H6/);
    const local=(await pixels()).image;assert.notEqual(local,mst.image);
    const time=await page.locator('#pl-replay').getAttribute('data-structure-time');await page.locator('#pl-next').click();
    assert.notEqual(await page.locator('#pl-replay').getAttribute('data-structure-time'),time);
    await page.locator('#pl-keyframes button').last().click();
    assert.match(await page.locator('#ps-local').innerText(),lang==='en'?/paused|unavailable|Missing/:/暂停|不可用|缺失/);
    await page.locator('#pl-keyframes button').first().click();
    await page.selectOption('#ps-mode','mst');await page.locator('#pl-after').screenshot({path:path.join(output,`${lang}-${viewport.width}-mst.png`)});
    await page.selectOption('#ps-mode','local');await page.locator('#pl-after').screenshot({path:path.join(output,`${lang}-${viewport.width}-local.png`)});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    await page.selectOption('#ps-mode','off');assert.equal(await page.locator('#ps-reading').isVisible(),false);
    assert.equal(await page.locator('#pl-dynamic-scenario').isDisabled(),false);
    await page.selectOption('#pl-dynamic-scenario','left');assert.equal(await page.locator('#pl-replay').getAttribute('data-scenario'),'left');
    await page.locator('#ps-audit summary').click();const report=await page.locator('#ps-report').getAttribute('href');
    assert.ok(report.endsWith(lang==='en'?'report.en.md':'report.md'));assert.equal((await page.request.get(base+report)).status(),200);
    const ids=await page.locator('#pl-case option').evaluateAll(o=>o.map(x=>x.value));await page.selectOption('#pl-case',ids[0]);
    await page.waitForFunction(id=>new URL(location.href).searchParams.get('case_id')===id,ids[0]);
    assert.equal(await page.locator('#ps-mode').inputValue(),'off');assert.equal(await page.locator('#pl-after').isVisible(),false);
    assert.deepEqual(errors,[]);assert.ok(writes.every(u=>u.endsWith('/lock')));
    results.push({viewport,lang,canvas_nonblank:true,mode_switching:true,live_clock:true,radius_does_not_change_metrics:true,missing_lanes_retained:true,case_reset:true,old_scenario_restored:true,private_review_writes:0,errors});await page.close();
  }
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({base,results},null,2));console.log(JSON.stringify({base,results}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
