/* Language QA uses public reads and browser-only practice; never sends review opinions. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8037',out=process.env.BROWSER_OUTPUT||'var/research-i18n-qa';
const routes=(process.env.TEST_ROUTES||'strong-kinematic-null,marking-network,wide-pressure,pressing-lab,player-view,decision-game').split(',');
const missing={},results=[];fs.mkdirSync(out,{recursive:true});
const publicFlow=process.env.TEST_PUBLIC_READ_ONLY==='1';
const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
async function capture(page,key){
 await page.waitForTimeout(180);const values=await page.evaluate(()=>{const a=new Set(),w=document.createTreeWalker(document.querySelector('main'),NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode())if(!n.parentElement.closest('script,style,textarea,input,code,pre,[data-user-content]')&&/[\u4e00-\u9fff]/.test(n.textContent))a.add(n.textContent.trim());for(const e of document.querySelectorAll('main [alt],main [title],main [aria-label],main [placeholder]'))for(const key of ['alt','title','aria-label','placeholder']){const v=e.getAttribute(key);if(v&&/[\u4e00-\u9fff]/.test(v))a.add(v);}return[...a];});
 missing[key]=[...new Set([...(missing[key]||[]),...values])];
}
async function options(page,id,key){const values=await page.locator(id+' option').evaluateAll(a=>a.map(e=>e.value));for(const value of values){await page.locator(id).selectOption(value,{force:true});await capture(page,key);}}
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true});
 try{for(const width of [1440,390])for(const route of routes){
  const page=await browser.newPage({viewport:{width,height:width===390?844:1000},hasTouch:width===390}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(r.method()==='POST')writes.push({url:r.url(),data:r.postDataJSON()});});
  await page.addInitScript(()=>{window.__chartLabels=[];const original=CanvasRenderingContext2D.prototype.fillText;CanvasRenderingContext2D.prototype.fillText=function(text,...args){window.__chartLabels.push(String(text));return original.call(this,text,...args);};});
  // Exercise the public practice flow locally too, without writing a practice answer.
  await page.route('**/api/football/research/decision-game',async r=>{const response=await r.fetch(),body=await response.json();body.storage='browser_only';await r.fulfill({response,json:body});});
  await page.goto(base+'/research/'+route+'?lang=en',{waitUntil:'networkidle'});await page.waitForTimeout(1300);await capture(page,route);
  if(route==='strong-kinematic-null'){
   for(const id of ['#strong-source','#strong-horizon','#strong-factor','#strong-position','#target-closeout-source','#target-horizon','#target-case-model','#td-horizon','#td-model','#tr-horizon','#tr-state','#rd-horizon','#rd-state','#rd-comparison','#diag-source','#diag-comparison'])await options(page,id,route);
   const canReview=await page.locator('#rd-notes').isEnabled();
   if(canReview)await page.locator('#rd-notes').fill('私人意见不翻译 QA');
   await page.evaluate(()=>setLang('zh-CN'));await page.evaluate(()=>setLang('en'));await capture(page,route);
   if(canReview)assert.equal(await page.locator('#rd-notes').inputValue(),'私人意见不翻译 QA');
   for(const run of await page.locator('#rd-run-select option').evaluateAll(a=>a.map(e=>e.value))){await page.goto(base+'/research/'+route+'?lang=en&residual_run='+run,{waitUntil:'networkidle'});await page.waitForTimeout(800);await capture(page,route);}
  }
  if(route==='wide-pressure'){
   const values=await page.locator('#wp-case-select option').evaluateAll(a=>a.map(e=>e.value));
   for(const value of values){await page.selectOption('#wp-case-select',value);await page.waitForTimeout(160);await page.locator('#wp-read-end').click();await capture(page,route);}
   const time=await page.locator('#wp-timeline').inputValue();await page.evaluate(()=>setLang('zh-CN'));await page.evaluate(()=>setLang('en'));assert.equal(await page.locator('#wp-timeline').inputValue(),time);
  }
  if(route==='pressing-lab'){
   for(const value of await page.locator('#pl-case option').evaluateAll(a=>a.map(e=>e.value))){await page.selectOption('#pl-case',value);await page.waitForTimeout(200);await capture(page,route);}
   await page.locator('[data-scenario="left"]').click();await capture(page,route);await page.locator('[data-scenario="right"]').click();await capture(page,route);
   if(publicFlow){
    const ids=await page.locator('#pl-case option').evaluateAll(a=>a.map(e=>e.value));
    for(const value of [ids[0],ids[8],ids.at(-1)]){await page.selectOption('#pl-case',value);await page.waitForTimeout(350);await page.locator('#pl-lock').click();await page.waitForFunction(()=>!document.getElementById('pl-reveal').disabled);await page.locator('#pl-reveal').click();await page.waitForFunction(()=>!document.getElementById('pl-play').disabled);
     for(const button of await page.locator('#pl-keyframes button').all()){await button.click();await capture(page,route);}
     await options(page,'#pl-dynamic-scenario',route);
    }
   }
  }
  if(route==='player-view'){
   await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.renderer);
   for(const source of ['Metrica','SkillCorner']){
    await page.selectOption('#pv-source',source);await page.waitForTimeout(300);
    for(const id of await page.locator('#pv-case option').evaluateAll(a=>a.map(e=>e.value))){await page.selectOption('#pv-case',id);await page.waitForFunction(id=>window.__PLAYER_VIEW_QA__?.caseId===id,id);await page.locator('#pv-pause-point').click();await capture(page,route);}
    if(publicFlow){await page.fill('#pv-reviewer','qa_browser_only');await page.fill('#pv-choice','私人意见不翻译 QA');await page.fill('#pv-reason','Browser-only language QA');await page.locator('#pv-lock').click();await page.waitForFunction(()=>!document.getElementById('pv-unlock').disabled);await page.locator('#pv-unlock').click();await page.waitForFunction(()=>!document.getElementById('pv-reveal').disabled);await capture(page,route);await page.locator('#pv-reveal').click();await page.waitForFunction(()=>__PLAYER_VIEW_QA__.phase==='revealed');
     for(const button of await page.locator('#pv-keyframes button').all()){await button.click();await capture(page,route);}
     const observers=await page.locator('#pv-observer option').evaluateAll(a=>a.map(e=>e.value));for(const id of [observers[0],observers.at(-1)]){await page.selectOption('#pv-observer',id);await capture(page,route);}
    }
   }
   const before=await page.evaluate(()=>({id:__PLAYER_VIEW_QA__.caseId,t:__PLAYER_VIEW_QA__.timestamp,hash:__PLAYER_VIEW_QA__.inputHash}));
   await page.evaluate(()=>setLang('zh-CN'));await page.evaluate(()=>setLang('en'));await capture(page,route);assert.deepEqual(await page.evaluate(()=>({id:__PLAYER_VIEW_QA__.caseId,t:__PLAYER_VIEW_QA__.timestamp,hash:__PLAYER_VIEW_QA__.inputHash})),before);
   const diversity=await page.locator('#pv-scene>canvas').first().evaluate(c=>{const x=document.createElement('canvas');x.width=80;x.height=50;const ctx=x.getContext('2d');ctx.drawImage(c,0,0,80,50);return new Set(Array.from(ctx.getImageData(0,0,80,50).data)).size;});assert.ok(diversity>20);
  }
  if(route==='decision-game'){
   await page.waitForFunction(()=>!document.getElementById('dg-aid').disabled);const frame=page.frameLocator('#dg-scene');await frame.locator('#pv-pause-point').click();await page.locator('#dg-options button').first().click();await page.waitForFunction(()=>!document.getElementById('dg-submit').disabled);
   await page.fill('#dg-reason','私人练习不上传 QA');await page.locator('#dg-submit').click();await page.waitForFunction(()=>!document.getElementById('dg-result').hidden);await capture(page,route);
   const child=page.frames().find(f=>f.url().includes('game=1'));const before=await child.evaluate(()=>__PLAYER_VIEW_QA__.index);await page.evaluate(()=>setLang('zh-CN'));await page.waitForTimeout(150);assert.equal(await child.evaluate(()=>currentLang()),'zh-CN');await page.evaluate(()=>setLang('en'));await page.waitForTimeout(150);assert.equal(await child.evaluate(()=>currentLang()),'en');assert.equal(await child.evaluate(()=>__PLAYER_VIEW_QA__.index),before);await capture(child,route+'-embedded');
  }
  await capture(page,route);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,route+' horizontal overflow');
  const canvasChinese=await page.evaluate(()=>__chartLabels.filter(s=>/[\u4e00-\u9fff]/.test(s)));
  // Earlier deliberate Chinese round-trips may have rendered Chinese charts; redraw in English for final checks.
  await page.evaluate(()=>{__chartLabels=[];dispatchEvent(new Event('resize'));dispatchEvent(new CustomEvent('i18n:changed',{detail:{lang:'en'}}));});await page.waitForTimeout(200);
  const finalLabels=await page.evaluate(()=>__chartLabels.filter(s=>/[\u4e00-\u9fff]/.test(s)));missing[route+'-canvas']=[...new Set([...(missing[route+'-canvas']||[]),...finalLabels])];
  for(const img of await page.locator('main img[src]:not([src=""])').all()){await img.evaluate(e=>e.loading='eager');}
  await page.waitForFunction(()=>[...document.querySelectorAll('main img[src]:not([src=""])')].every(e=>e.complete));
  assert.deepEqual(await page.locator('main img[src]:not([src=""])').evaluateAll(a=>a.filter(e=>!e.naturalWidth).map(e=>e.src)),[]);
  await page.screenshot({path:`${out}/${route}-${width}.png`,fullPage:route!=='strong-kinematic-null'});
  if(route==='strong-kinematic-null')await page.locator('#strong-baseline-chart').screenshot({path:`${out}/baseline-chart-${width}.png`});
  assert.deepEqual(errors,[],route+' browser errors');assert.ok(writes.every(r=>
   (r.url.endsWith('/reveal')&&Object.keys(r.data).length===1&&r.data.input_sha256)||
   (publicFlow&&r.url.endsWith('/lock')&&Object.keys(r.data).every(k=>['input_sha256','packet_sha256','observer_id','assisted'].includes(k)))
  ),'Unexpected personal write');
  results.push({route,width,errors,overflow:false,privateWrites:0});await page.close();
 }}finally{await browser.close();fs.writeFileSync(out+'/dynamic-missing.json',JSON.stringify(missing,null,2));fs.writeFileSync(out+'/browser-result.json',JSON.stringify({base,results},null,2));}
 assert.equal(Object.values(missing).flat().length,0,'Untranslated research text: '+JSON.stringify(missing));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
