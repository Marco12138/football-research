/* Read-only bilingual/mobile verification; no production opinion writes. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8041',out=process.env.BROWSER_OUTPUT||'var/season-peers-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const width of [1440,390])for(const lang of ['zh-CN','en']){
  const page=await browser.newPage({viewport:{width,height:width===390?844:1000}}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  await page.goto(base+'/research/team-style?lang='+lang,{waitUntil:'domcontentloaded',timeout:90000});
  await page.waitForFunction(()=>document.querySelectorAll('#sp-metric option').length===8&&document.querySelectorAll('#ts-profile .metric-formula').length===12,{},{timeout:90000});
  assert.match(await page.locator('h1').innerText(),/2023\/24/);
  assert.equal(await page.locator('#ts-profile .metric-formula math').count(),12);
  for(const metric of await page.locator('#sp-metric option').evaluateAll(a=>a.map(x=>x.value))){
   await page.selectOption('#sp-metric',metric);const formula=page.locator('#sp-content .metric-formula');await formula.locator('summary').click();assert.equal(await formula.getAttribute('open'),'');assert.ok((await formula.locator('math').textContent()).length>6);
   assert.equal(await page.locator('#sp-content > .table-wrap tbody tr').count(),3);
   await page.selectOption('#le-metric',metric);assert.equal(await page.locator('#le-teams tr').count(),18);assert.equal(await page.locator('#le-formula math').count(),1);
  }
  await page.locator('#tc-league > details > summary').click();
  for(const metric of await page.locator('#tc-league-metric option').evaluateAll(a=>a.map(x=>x.value))){await page.selectOption('#tc-league-metric',metric);assert.equal(await page.locator('#tc-league-formula math').count(),1);}
  await page.selectOption('#sp-metric','high_regain');
  assert.match(await page.locator('#sp-content').innerText(),lang==='en'?/disagree on inclusion of zero/:/是否包含零并不一致/);
  assert.match(await page.locator('#sp-content').innerText(),/92.50%/);
  assert.match(await page.locator('#le-uncertainty').innerText(),lang==='en'?/not an established unconditional/:/不能当作已验证/);
  if(lang==='en')assert.equal(await page.locator('#sp-content').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false);
  const href=await page.locator('#sp-content a').first().getAttribute('href');assert.ok(href.endsWith(lang==='en'?'report.en.md':'report.md'));
  const response=await page.request.get(base+href);assert.equal(response.status(),200);assert.ok((await response.body()).length>1000);
  await page.locator('#sp-peers').screenshot({path:`${out}/peers-${width}-${lang}.png`});
  await page.locator('#ts-profile .metric-formula summary').first().click();
  await page.locator('#ts-profile').screenshot({path:`${out}/formulas-${width}-${lang}.png`});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
  results.push({width,lang,metrics:8,profileFormulas:12,errors,writes,overflow:false});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
