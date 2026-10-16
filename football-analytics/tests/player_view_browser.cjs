/* End-to-end QA. Local submissions are allowed only on the isolated QA port. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8025',publicMode=process.env.TEST_PUBLIC_READ_ONLY==='1',output=process.env.BROWSER_OUTPUT||'var/player-view-qa/screenshots';
 if(!publicMode)assert.equal(base,'http://127.0.0.1:8025','Never submit QA opinions to the formal review server');
 fs.mkdirSync(output,{recursive:true});const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(r=>r.split('\t').length===7).map(r=>{const [host,,p,secure,expires,name,value]=r.split('\t');return{domain:host.replace('#HttpOnly_',''),path:p,secure:secure==='TRUE',httpOnly:host.startsWith('#HttpOnly_'),expires:Number(expires)||-1,name,value};}):[];
 async function newPage(options){const page=await browser.newPage(options);if(cookies.length)await page.context().addCookies(cookies);return page;}
 try{
 for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await newPage({viewport,hasTouch:viewport.width<600}),errors=[],requests=[];
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>requests.push(r.url()));
  await page.goto(base+'/research/player-view?lang=zh-CN&case_id=bfa5b3a3011d532e4575',{waitUntil:'networkidle'});
  await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.caseId==='bfa5b3a3011d532e4575');
  assert.equal(await page.locator('#pv-case option').count(),24);assert.equal(await page.locator('#pv-reveal').isDisabled(),true);
  assert.equal(requests.some(u=>u.includes('/reveal')||u.includes('/frames?')||u.includes('/rules?')),false);
  assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.renderer),true);
  assert.equal(await page.evaluate(()=>{const q=__PLAYER_VIEW_QA__;return q.meshPositions.every(p=>{const raw=q.nativePositions.find(r=>r.id===p.id);return Math.abs(p.x-raw.x)<1e-8&&Math.abs(p.y-raw.y)<1e-8;})&&Math.abs(q.camera.x-q.nativePositions.find(p=>p.id===q.observer).x)<1e-8&&q.camera.height===1.7;}),true);
  const canvas=page.locator('#pv-scene > canvas').first();
  const pixel=()=>canvas.evaluate(c=>c.toDataURL());const original=await pixel();
  const diversity=await canvas.evaluate(c=>{const out=document.createElement('canvas');out.width=100;out.height=70;const ctx=out.getContext('2d');ctx.drawImage(c,0,0,100,70);const a=ctx.getImageData(0,0,100,70).data;let colors=new Set();for(let i=0;i<a.length;i+=4)colors.add([a[i],a[i+1],a[i+2]].join(','));return colors.size;});assert.ok(diversity>50);
  const box=await canvas.boundingBox();await page.mouse.move(box.x+box.width*.5,box.y+box.height*.5);await page.mouse.down();await page.mouse.move(box.x+box.width*.72,box.y+box.height*.52,{steps:8});await page.mouse.up();assert.notEqual(await pixel(),original);
  if(viewport.width<600){const before=await pixel(),cdp=await page.context().newCDPSession(page);await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:box.x+box.width*.5,y:box.y+box.height*.5}]});await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:box.x+box.width*.65,y:box.y+box.height*.53}]});await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});assert.notEqual(await pixel(),before);await cdp.detach();}
  const time=await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp),ids=await page.locator('#pv-observer option').evaluateAll(a=>a.map(x=>x.value));
  await page.selectOption('#pv-observer',ids[1]);assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp),time);
  await page.selectOption('#pv-observer','Home-9');await page.locator('#pv-direction').click();
  await page.locator('#pv-pause-point').click();await page.screenshot({path:path.join(output,`origin-${viewport.width}.png`),fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  await page.fill('#pv-reviewer','qa_browser_only');await page.fill('#pv-choice','无法判断');await page.fill('#pv-reason','隔离浏览器验证，不是专家意见。');
  await page.locator('#pv-lock').click();await page.waitForFunction(()=>!document.querySelector('#pv-unlock').disabled);
  assert.equal(requests.some(u=>u.includes('/reveal')||u.includes('/frames?')),false);
  await page.locator('#pv-unlock').click();await page.waitForFunction(()=>!document.querySelector('#pv-reveal').disabled);
  await page.locator('#pv-reveal').click();await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.phase==='revealed',{timeout:30000});
  assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.frameCount),126);
  const before=await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp);await page.locator('#pv-next').click();assert.ok(await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp)>before);
  await page.locator('#pv-interpolate').check();await page.locator('#pv-play').click();await page.waitForTimeout(350);await page.locator('#pv-play').click();
  await page.locator('#pv-keyframes button').last().click();await page.screenshot({path:path.join(output,`revealed-${viewport.width}.png`),fullPage:true});
  const frozenTime=await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp);await page.selectOption('#pv-observer',ids.at(-1));assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.timestamp),frozenTime);
  await page.selectOption('#pv-source','SkillCorner');await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.caseId==='sc-8_10');assert.equal(await page.locator('#pv-case option').count(),8);
  assert.equal(await page.locator('#pv-reveal').isDisabled(),true);assert.equal(await page.locator('#pv-saved').isVisible(),false);
  await page.locator('#pv-assist').check();assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.assisted),true);assert.equal(await page.locator('#pv-assist').isDisabled(),true);
  await page.locator('#pv-pause-point').click();await page.screenshot({path:path.join(output,`skillcorner-${viewport.width}.png`),fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);assert.deepEqual(errors,[]);
  results.push({viewport,pixel_colors:diversity,errors,future_fence:true,all_native_frames:true,observer_same_time:true,local_review_isolated:!publicMode,public_browser_only:publicMode});await page.close();
 }
 const page=await newPage({viewport:{width:1000,height:800}});await page.goto(base+'/research/player-view?no_webgl=1');await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.caseId);assert.equal(await page.evaluate(()=>__PLAYER_VIEW_QA__.renderer),false);assert.equal(await page.locator('#pv-fallback').isVisible(),true);await page.screenshot({path:path.join(output,'fallback.png')});await page.close();
 const all=await newPage({viewport:{width:1200,height:900}}),allErrors=[];all.on('pageerror',e=>allErrors.push(String(e)));
 await all.goto(base+'/research/player-view');await all.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.caseId);
 let cases=0,observers=0;
 for(const source of ['Metrica','SkillCorner']){
  await all.selectOption('#pv-source',source);await all.waitForFunction(s=>document.querySelector('#pv-context').textContent.startsWith(s),source);
  const ids=await all.locator('#pv-case option').evaluateAll(o=>o.map(x=>x.value));
  for(const id of ids){await all.selectOption('#pv-case',id);await all.waitForFunction(id=>window.__PLAYER_VIEW_QA__?.caseId===id,id);const options=await all.locator('#pv-observer option').evaluateAll(o=>o.map(x=>x.value));const t=await all.evaluate(()=>__PLAYER_VIEW_QA__.timestamp);
    for(const pid of options){await all.selectOption('#pv-observer',pid);assert.equal(await all.evaluate(()=>__PLAYER_VIEW_QA__.timestamp),t);observers++;}cases++;
  }
 }
 assert.deepEqual(allErrors,[]);assert.equal(cases,32);results.push({cases,observer_switches:observers,errors:allErrors,fallback:true});
 fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({base,results},null,2));console.log(JSON.stringify({base,results}));await all.close();
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
