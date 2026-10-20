/* Read-only bilingual desktop/mobile admission checks plus legacy navigation. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8043',out=process.env.BROWSER_OUTPUT||'var/source-readiness-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const[domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const width of [1440,390])for(const lang of ['zh-CN','en']){
  const page=await browser.newPage({viewport:{width,height:width===390?844:1000}}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  await page.goto(base+'/research/team-style?lang='+lang+'#sr-sources',{waitUntil:'domcontentloaded',timeout:90000});
  await page.waitForSelector('#sr-status',{timeout:90000});assert.match(await page.locator('#sr-status').innerText(),lang==='en'?/blocked/:/阻断/);
  assert.equal(await page.locator('#sr-content details[data-source]').count(),9);
  assert.equal(await page.locator('#sr-content .sr-counts').innerText().then(t=>t.replace(/[^0-9]/g,'')),'100');
  for(const detail of await page.locator('#sr-content details').all()){await detail.locator('summary').click();assert.equal(await detail.getAttribute('open'),'');}
  if(lang==='en')assert.equal(await page.locator('#sr-content').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false);
  assert.match(await page.locator('#sr-content').innerText(),/V3/);assert.match(await page.locator('#sr-content').innerText(),/V5/);
  for(const a of await page.locator('#sr-content .entry-actions a').all()){const r=await page.request.get(base+await a.getAttribute('href'));assert.equal(r.status(),200);assert.ok((await r.body()).length>50);}
  const report=await page.locator('#sr-content .entry-actions a').first().getAttribute('href');assert.ok(report.endsWith(lang==='en'?'report.en.md':'report.md'));
  await page.locator('#sr-sources').screenshot({path:`${out}/expanded-${width}-${lang}.png`});
  for(const detail of await page.locator('#sr-content details').all())if(await detail.getAttribute('open')!==null)await detail.locator('summary').click();
  await page.locator('#sr-sources').screenshot({path:`${out}/overview-${width}-${lang}.png`});
  await page.waitForFunction(()=>document.querySelectorAll('#cs-metric option').length===12&&document.querySelectorAll('#sp-metric option').length===8);
  assert.equal(await page.locator('#cs-content [data-cross-case]').count(),4);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  await page.locator(`button[data-lang="${lang==='en'?'zh-CN':'en'}"]`).click();
  assert.match(await page.locator('#sr-status').innerText(),lang==='en'?/阻断/:/blocked/);
  assert.ok((await page.locator('#sr-content .entry-actions a').first().getAttribute('href')).endsWith(lang==='en'?'report.md':'report.en.md'));
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);results.push({width,lang,sources:9,downloads:6,legacyMetrics:20,overflow:false,errors,writes});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
