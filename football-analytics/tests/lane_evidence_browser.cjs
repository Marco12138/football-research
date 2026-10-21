/* Public read-only and isolated local review QA. No production opinion writes. */
'use strict';
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
  const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8046',out=process.env.BROWSER_OUTPUT||'/private/tmp/fia-lane-browser';
  fs.mkdirSync(out,{recursive:true});const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
  try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}])for(const lang of ['zh-CN','en']){
    const p=await browser.newPage({viewport}),errors=[],writes=[];
    p.on('pageerror',e=>errors.push(String(e)));p.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
    p.on('request',r=>{if(r.method()==='POST')writes.push(r.url());});
    await p.goto(base+`/research/passing-network?lang=${lang}`,{waitUntil:'networkidle'});
    await p.waitForFunction(()=>document.querySelectorAll('#pn-cases tr').length===24);
    await p.selectOption('#pn-filter','counter');assert.equal(await p.locator('#pn-cases tr').count(),3);
    await p.locator('details summary').first().click();
    await p.screenshot({path:path.join(out,`${lang}-${viewport.width}-direction.png`),fullPage:true});
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    await p.locator('#pn-cases a').first().click();await p.locator('#pl-workspace').waitFor();
    assert.equal(await p.locator('#le-panel').isVisible(),false);
    await p.locator('#pl-lock').click();await p.waitForFunction(()=>!document.querySelector('#pl-reveal').disabled);await p.locator('#pl-reveal').click();
    await p.waitForFunction(()=>document.querySelector('#le-readings').children.length===3);
    await p.waitForFunction(()=>document.querySelector('#ps-mode').value==='mst',{timeout:60000});
    assert.equal(await p.locator('#le-review').isVisible(),false);assert.equal(await p.locator('#le-public').isVisible(),true);
    const context=await p.locator('#le-context').innerText();assert.match(context,/lane-evidence-v1/);
    await p.locator('#le-jumps button').nth(1).click();
    assert.equal(await p.locator('#pl-dynamic-receiver').inputValue(),'Home-8');
    assert.equal(await p.locator('#ps-mode').inputValue(),'local');
    assert.ok(Math.abs(Number(await p.locator('#pl-replay').getAttribute('data-structure-time'))-3841.64)<1e-6);
    assert.match(await p.locator('#le-status').innerText(),lang==='en'?/candidate/:/候选反例/);
    const colors=await p.locator('#pl-replay').evaluate(c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<d.length;i+=128)s.add(`${d[i]},${d[i+1]},${d[i+2]}`);return s.size;});assert.ok(colors>10);
    await p.locator('#le-panel').screenshot({path:path.join(out,`${lang}-${viewport.width}-comparison.png`)});
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    const ids=await p.locator('#pl-case option').evaluateAll(o=>o.map(n=>n.value));await p.selectOption('#pl-case',ids[1]);await p.waitForFunction(()=>document.querySelector('#le-panel').hidden);
    await p.goto(base+`/research/models?chapter=passing-network&lang=${lang}`,{waitUntil:'networkidle'});
    assert.equal((await p.locator('body').innerText()).includes('Internal Server Error'),false);
    assert.match(await p.locator('main').innerText(),lang==='en'?/spanning|connectivity/i:/生成树|连通/);
    assert.equal(await p.locator('.mg-index').evaluate(n=>getComputedStyle(n).whiteSpace),'normal');
    if(viewport.width<760)assert.ok((await p.locator('.mg-index').boundingBox()).y<(await p.locator('#concept').boundingBox()).y);
    await p.screenshot({path:path.join(out,`${lang}-${viewport.width}-concept.png`),fullPage:true});
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    const chapters=await p.locator('.mg-index a').evaluateAll(a=>a.map(n=>n.href));assert.equal(chapters.length,8);
    for(const href of chapters){
      await p.goto(href,{waitUntil:'networkidle'});
      assert.ok((await p.locator('#derivation li').count())>=3);
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
      const report=await p.locator('.mg-evidence a').first().getAttribute('href');
      assert.equal((await p.request.get(base+report)).status(),200);
      const application=await p.locator('.mg-evidence li').last().locator('a').getAttribute('href');
      const appResponse=await p.request.get(base+application);assert.equal(appResponse.status(),200);
      if(application.includes('#'))assert.ok((await appResponse.text()).includes(`id="${application.split('#')[1]}"`));
    }
    const other=lang==='en'?'zh-CN':'en';await p.locator(`[data-lang="${other}"]`).click();
    await p.waitForFunction(l=>document.documentElement?.lang===l&&document.querySelector('.mg-heading h1')?.textContent.includes(l==='en'?'From concepts':'从概念'),other);
    assert.deepEqual(errors,[]);assert.ok(writes.every(u=>u.endsWith('/lock')));
    results.push({viewport,lang,case_count:24,counterexamples:3,pre_event_jump:true,canvas_nonblank:true,case_reset:true,concept_chapters:8,language_switch:true,no_overflow:true,private_writes:0,errors});await p.close();
  }
  fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({base,results},null,2));console.log(JSON.stringify({base,results}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
