/* Bilingual historical cases and formulas; no opinion or upload writes. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8042',out=process.env.BROWSER_OUTPUT||'var/cross-season-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const width of [1440,390])for(const lang of ['zh-CN','en']){
  const page=await browser.newPage({viewport:{width,height:width===390?844:1000}}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  await page.goto(base+'/research/team-style?lang='+lang+'#cs-season',{waitUntil:'domcontentloaded',timeout:90000});
  await page.waitForFunction(()=>document.querySelectorAll('#cs-metric option').length===12,{},{timeout:90000});
  for(const key of await page.locator('#cs-metric option').evaluateAll(a=>a.map(x=>x.value))){
   await page.selectOption('#cs-metric',key);const formula=page.locator('#cs-content .metric-formula');await formula.locator('summary').click();assert.equal(await formula.locator('math').count(),1);
   assert.equal(await page.locator('#cs-content [data-cross-case]').count(),4);
   assert.match(await page.locator('#cs-status').innerText(),lang==='en'?/Restricted/:/受限/);
   if(lang==='en')assert.equal(await page.locator('#cs-content').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false,key);
  }
  await page.selectOption('#cs-metric','forward_pass_pct');
  await page.locator('#cs-season').screenshot({path:`${out}/historical-${width}-${lang}.png`});
  const downloads=page.locator('#cs-content .entry-actions a');assert.equal(await downloads.count(),7);
  for(const link of await downloads.all()){const response=await page.request.get(base+await link.getAttribute('href'));assert.equal(response.status(),200);assert.ok((await response.body()).length>100);}
  for(const index of [0,3]){
   const target=page.locator('#cs-content [data-cross-case]').nth(index),caseId=await target.getAttribute('data-cross-case');
   await target.click();await page.waitForFunction(id=>!document.querySelector('#ts-replay').hidden&&document.querySelector('#ts-chain button')&&document.querySelector('#ts-case-sub').textContent.includes(id),caseId,{timeout:90000});
   await page.locator('#ts-next').click();
   assert.match(await page.locator('#ts-case-sub').innerText(),index===0?/2015\/16/:/2023\/24/);
   if(lang==='en'){assert.equal(await page.locator('#ts-chain').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false);assert.equal(await page.locator('#ts-now').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false);}
   const canvas=await page.locator('#ts-pitch').evaluate(c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let changes=0;for(let i=0;i<d.length;i+=4)if(d[i]!==d[0]||d[i+1]!==d[1])changes++;return changes;});assert.ok(canvas>1000);
   await page.locator('#ts-replay').screenshot({path:`${out}/case-${index}-${width}-${lang}.png`});
  }
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);results.push({width,lang,metrics:12,casesDisplayed:48,downloads:7,overflow:false,errors,writes});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
