/* Real bilingual navigation and diagnostic evidence, no personal writes. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8036',out=process.env.BROWSER_OUTPUT||'var/rare-action-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({channel:'chrome',headless:true}),results=[];
 try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await browser.newPage({viewport}),errors=[],writes=[];await page.context().addCookies(cookies);page.on('pageerror',e=>errors.push(String(e)));page.on('console',e=>{if(e.type()==='error')errors.push(e.text());});page.on('request',r=>{if(r.method()!=='GET')writes.push(r.url());});
  await page.goto(base+'/research/rare-actions?lang=zh-CN',{waitUntil:'networkidle'});await page.waitForFunction(()=>document.querySelectorAll('#eg-case option').length===12);
  const menu=page.locator('[aria-controls="nav-research"]');
  if(viewport.width>600)await menu.hover();else await menu.dispatchEvent('click');
  await page.waitForFunction(()=>!document.getElementById('nav-research').hidden);
  assert.ok(await page.locator('#nav-research a').count()>=5);await menu.press('Escape');assert.equal(await page.locator('#nav-research').isVisible(),false);
  await menu.focus();await menu.press('ArrowDown');assert.equal(await page.locator('#nav-research a').first().evaluate(e=>e===document.activeElement),true);await menu.press('Escape');
  await page.locator('[data-lang="en"]').click();await page.waitForFunction(()=>document.documentElement.lang==='en');await page.waitForTimeout(300);
  assert.match(await page.locator('h1').innerText(),/Rare actions/);
  const ids=await page.locator('#eg-case option').evaluateAll(a=>a.map(e=>e.value));
  for(const id of ids){await page.selectOption('#eg-case',id);await page.waitForFunction(()=>!document.getElementById('eg-reveal').disabled);assert.equal(await page.locator('#eg-outcome').isVisible(),false);
    await page.locator('#eg-reveal').click();await page.waitForFunction(()=>!document.getElementById('eg-outcome').hidden);await page.waitForTimeout(40);
    assert.match(await page.locator('#eg-outcome').innerText(),/Observed record/);
    await page.locator('#eg-chain button').last().click();const before=await page.locator('#eg-frame').inputValue();await page.locator('#eg-prev').click();assert.ok(Number(await page.locator('#eg-frame').inputValue())<=Number(before));
  }
  await page.waitForTimeout(250);const text=await page.locator('main').innerText();assert.ok(!/[\u4e00-\u9fff]/.test(text),'English diagnostic body contains Chinese: '+text.match(/.{0,30}[\u4e00-\u9fff].{0,50}/g));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  await page.screenshot({path:out+'/diagnostic-'+viewport.width+'.png',fullPage:true});
  await page.locator('[data-lang="zh-CN"]').click();await page.waitForTimeout(200);assert.match(await page.locator('h1').innerText(),/少数动作/);
  await page.goto(base+'/research/team-style?lang=en',{waitUntil:'networkidle'});await page.waitForFunction(()=>document.querySelectorAll('#eg-case option').length===16);await page.waitForTimeout(250);
  const chinese=await page.locator('main').evaluate(e=>{const a=[],w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode())if(/[\u4e00-\u9fff]/.test(n.textContent))a.push(n.textContent.trim());return [...new Set(a)];});
  fs.writeFileSync(out+'/translation-remaining-'+viewport.width+'.json',JSON.stringify(chinese,null,2));
  assert.equal(chinese.length,0,'Season body translation incomplete: '+JSON.stringify(chinese.slice(0,8)));
  await page.locator('#eg-experiment').screenshot({path:out+'/season-'+viewport.width+'.png'});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  const download=page.waitForEvent('download');await page.locator('a[href$="/bridge/files/evaluation.csv"]').click();await (await download).saveAs(out+'/scores-'+viewport.width+'.csv');
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);results.push({viewport,cases:12,englishBody:true,keyboard:true,overflow:false,errors,writes});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
