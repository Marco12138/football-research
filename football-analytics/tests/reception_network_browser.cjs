/* Read-only browser QA: frozen machine receipts only, never human opinions. */
'use strict';
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
  const base=process.env.TEST_BASE_URL,out=process.env.BROWSER_OUTPUT;
  assert.ok(base&&out);fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
  try{for(const width of [1440,390])for(const lang of ['zh-CN','en']){
    const p=await browser.newPage({viewport:{width,height:width===390?844:1000}}),errors=[],posts=[];
    p.on('pageerror',e=>errors.push(String(e)));p.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
    p.on('request',r=>{if(r.method()==='POST')posts.push(r.url());});
    await p.goto(base+`/research/pressing-lab?lang=${lang}&case_id=5ad41431ee0760790fb6&network=1`,{waitUntil:'networkidle'});
    await p.locator('#pl-workspace').waitFor();await p.locator('#pl-lock').click();
    await p.waitForFunction(()=>!document.querySelector('#pl-reveal').disabled);await p.locator('#pl-reveal').click();
    await p.waitForFunction(()=>document.querySelector('#rn-context').textContent.includes('850.68')&&document.querySelector('#rn-edge').options.length===7,{timeout:120000});
    await p.waitForFunction(()=>!document.querySelector('#pl-play').disabled,{timeout:120000});
    assert.equal(await p.locator('#ps-mode').inputValue(),'reception');
    assert.equal(await p.locator('[data-rn-radius="15"]').getAttribute('aria-pressed'),'true');
    assert.match(await p.locator('#rn-counts').innerText(),lang==='en'?/Direct 1.*Second hop 3.*bridges 1/:/直接 1.*第二层 3.*桥 1/);
    assert.equal(await p.locator('#pl-review').isVisible(),false);assert.equal(await p.locator('#le-review').isVisible(),false);
    const time=await p.locator('#pl-timeline').inputValue(),selected=await p.locator('#rn-edge').inputValue();
    await p.locator('#pl-replay').scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,`${lang}-${width}-15.png`)});
    await p.locator('[data-rn-radius="20"]').click();
    assert.equal(await p.locator('#pl-timeline').inputValue(),time);assert.equal(await p.locator('#rn-edge').inputValue(),selected);
    assert.match(await p.locator('#rn-counts').innerText(),lang==='en'?/Direct 3.*Second hop 5.*bridges 0/:/直接 3.*第二层 5.*桥 0/);
    assert.equal(await p.locator('#rn-edge option').count(),23);
    await p.locator('#pl-replay').scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,`${lang}-${width}-20.png`)});
    await p.locator('[data-rn-radius="15"]').click();
    const peer=await p.locator('#rn-edge option').evaluateAll(opts=>opts.find(n=>n.textContent.includes('A18')&&n.textContent.includes('A20')).value);
    await p.selectOption('#rn-edge',peer);assert.match(await p.locator('#rn-distance').innerText(),/H10.*0.48/);
    assert.match(await p.locator('#rn-kind').innerText(),lang==='en'?/hypothetical/:/假设/);
    await p.locator('#pl-next').click();assert.equal(Number(await p.locator('#pl-timeline').inputValue()),Number(time)+1);
    await p.locator('#pl-prev').click();assert.equal(await p.locator('#pl-timeline').inputValue(),time);
    await p.selectOption('#pl-speed','0.5');await p.locator('#pl-play').click();
    await p.waitForFunction(t=>Number(document.querySelector('#pl-timeline').value)>t,Number(time));
    if(await p.locator('#pl-play').getAttribute('aria-label')==='暂停')await p.locator('#pl-play').click();
    await p.selectOption('#ps-mode','off');assert.equal(await p.locator('#rn-panel').isVisible(),false);
    assert.equal(await p.locator('#pl-dynamic-receiver').isVisible(),true);
    await p.selectOption('#ps-mode','mst');await p.waitForFunction(()=>!document.querySelector('#ps-reading').hidden);
    await p.selectOption('#ps-mode','reception');assert.equal(await p.locator('#rn-panel').isVisible(),true);
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    const colors=await p.locator('#pl-replay').evaluate(c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<d.length;i+=128)s.add(`${d[i]},${d[i+1]},${d[i+2]}`);return s.size;});assert.ok(colors>15);
    const ids=await p.locator('#pl-case option').evaluateAll(o=>o.map(n=>n.value));await p.selectOption('#pl-case',ids.find(id=>id!=='5ad41431ee0760790fb6'));
    await p.waitForFunction(()=>document.querySelector('#rn-panel').hidden);assert.equal(await p.evaluate(()=>window.ReceptionNetwork.radius),15);
    assert.deepEqual(errors,[]);assert.ok(posts.every(u=>u.endsWith('/lock')));
    results.push({width,lang,radius_toggle_same_frame:true,peer_distance:true,stepping_and_playback:true,old_modes:true,case_reset:true,canvas_colors:colors,no_overflow:true,private_opinion_requests:0,errors});await p.close();
  }
  fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({base,results},null,2));console.log(JSON.stringify({base,results}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
