/* Public QA must prove personal records never leave the browser. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8027',publicMode=process.env.TEST_PUBLIC_READ_ONLY==='1';if(!publicMode)assert.equal(base,'http://127.0.0.1:8027');
 const output=process.env.BROWSER_OUTPUT||'var/decision-game-qa/screenshots';fs.mkdirSync(output,{recursive:true});const browser=await chromium.launch({headless:true,channel:'chrome'});const results=[];
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await browser.newPage({viewport,hasTouch:viewport.width<600}),errors=[],requests=[];
  await page.context().addCookies(cookies);
  const posted=[];page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{requests.push(r.url());if(r.method()!=='GET')posted.push({url:r.url(),body:r.postData()});});
  await page.goto(base+'/research/decision-game?lang=zh-CN',{waitUntil:'networkidle'});
  if(publicMode)assert.match(await page.locator('#dg-privacy').innerText(),/不上传服务器/);
  for(let i=0;i<5;i++){
   await page.waitForFunction(()=>document.querySelectorAll('#dg-options button').length===10);
   const scene=page.frameLocator('#dg-scene');await scene.locator('#pv-pause-point').click();
   await page.waitForFunction(()=>document.querySelector('#dg-phase').textContent.includes('轮到你'));
   assert.equal(await page.locator('#dg-result').isVisible(),false);assert.equal(await page.locator('#dg-submit').isDisabled(),true);
   if(i===0){assert.equal(requests.some(u=>u.includes('/answer')||u.includes('/reveal')||u.includes('/rules?')),false);
    const c=scene.locator('#pv-scene > canvas').first();const n=await c.evaluate(c=>{let o=document.createElement('canvas');o.width=100;o.height=70;let x=o.getContext('2d');x.drawImage(c,0,0,100,70);let a=x.getImageData(0,0,100,70).data,s=new Set();for(let j=0;j<a.length;j+=4)s.add([a[j],a[j+1],a[j+2]].join(','));return s.size;});assert.ok(n>40);
    if(viewport.width<600){const before=await c.evaluate(c=>c.toDataURL()),box=await c.boundingBox(),cdp=await page.context().newCDPSession(page);await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:box.x+box.width*.4,y:box.y+box.height*.6}]});await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:box.x+box.width*.65,y:box.y+box.height*.61}]});await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});assert.notEqual(await c.evaluate(c=>c.toDataURL()),before);await cdp.detach();}
    await page.screenshot({path:`${output}/observe-${viewport.width}.png`,fullPage:true});
   }
   if(i===1){await page.locator('#dg-aid').click();assert.equal(await page.locator('#dg-aid').isDisabled(),true);}
   await page.locator(i===4?'[data-choice="uncertain"]':'#dg-options button').first().click();
   await page.fill('#dg-reason','Isolated browser practice QA, not expert evidence.');
   await page.locator('#dg-submit').click();await page.locator('#dg-result').waitFor({state:'visible'});
   assert.match(await page.locator('#dg-actual').innerText(),/供应商/);
   if(i===0){assert.equal(await scene.locator('#pv-frame').innerText(),'31 / 41');
    await page.locator('#dg-after').click();await page.waitForTimeout(500);const frame=Number((await scene.locator('#pv-frame').innerText()).split('/')[0]);assert.ok(frame>31);
    await page.screenshot({path:`${output}/reveal-${viewport.width}.png`,fullPage:true});
   }
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   assert.equal(await scene.locator('body').evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   await page.locator('#dg-next').click();
  }
  await page.locator('#dg-finish').waitFor({state:'visible'});assert.match(await page.locator('#dg-finish-summary').innerText(),/完成 5 回合；4 次传球选择/);
  const downloadPromise=page.waitForEvent('download');await page.locator('#dg-export').click();const download=await downloadPromise;const target=`${output}/session-${viewport.width}.json`;await download.saveAs(target);const exported=JSON.parse(fs.readFileSync(target));assert.equal(exported.records.length,5);assert.equal(exported.scoreboard.n,4);assert.equal(exported.research_evidence,false);assert.equal(exported.scoreboard.assisted,1);
  await page.screenshot({path:`${output}/finish-${viewport.width}.png`,fullPage:true});await page.locator('#dg-again').click();await page.locator('#dg-pick').waitFor({state:'visible'});assert.equal(await page.locator('#dg-result').isVisible(),false);assert.equal(await page.locator('#dg-score').innerText(),'本局一致 —');
  if(publicMode){assert.equal(posted.length,5);for(const r of posted){assert.match(r.url,/\/reveal$/);assert.deepEqual(Object.keys(JSON.parse(r.body)),['input_sha256']);}assert.equal(requests.some(u=>u.includes('/answer')),false);assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('decision-game-v1')).length),5);await page.locator('.dg-method summary').click();page.once('dialog',d=>d.accept());await page.locator('#dg-clear-history').click();assert.equal(await page.evaluate(()=>localStorage.getItem('decision-game-v1')),null);}
  assert.deepEqual(errors,[]);results.push({viewport,rounds:5,scored:4,export:true,reset:true,future_fence:true,private_payloads_sent:publicMode?0:null,errors});await page.close();
 }
 const page=await browser.newPage();await page.context().addCookies(cookies);await page.goto(base+'/research/decision-game');await page.waitForFunction(()=>document.querySelectorAll('#dg-options button').length===10);const frame=page.frameLocator('#dg-scene');await frame.locator('#pv-pause-point').click();await page.waitForFunction(()=>document.querySelector('#dg-phase').textContent.includes('轮到你'));const src=await page.locator('#dg-scene').getAttribute('src');await page.locator('#dg-scene').evaluate((f,src)=>f.src=src+'&no_webgl=1',src);await frame.locator('#pv-fallback').waitFor({state:'visible'});await page.waitForFunction(()=>document.querySelector('#dg-aid').disabled);await page.close();
 fs.writeFileSync(`${output}/result.json`,JSON.stringify({base,results,fallback:true,formal_review_writes:0},null,2));console.log(JSON.stringify({base,results,fallback:true}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
