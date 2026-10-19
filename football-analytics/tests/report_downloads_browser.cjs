/* Public read-only download QA; never submit personal feedback or practice answers. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8038',out=process.env.BROWSER_OUTPUT||'var/report-downloads-qa';
const routes=['strong-kinematic-null','team-style','wide-pressure','pressing-lab','marking-network'];
const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
fs.mkdirSync(out,{recursive:true});const results=[];
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  for(const width of [1440,390]){
   const context=await browser.newContext({viewport:{width,height:width===390?844:1000},hasTouch:width===390,acceptDownloads:true});await context.addCookies(cookies);
   const page=await context.newPage(),errors=[],writes=[];page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(r.method()!=='GET')writes.push(r.method()+' '+r.url());});
   const catalogResponse=await context.request.get(base+'/api/football/research/reports');assert.equal(catalogResponse.status(),200);const catalog=await catalogResponse.json();assert.equal(catalog.reports.length,19);
   for(const r of catalog.reports)for(const lang of ['en','zh-CN']){
    const response=await context.request.get(base+r.downloads[lang]);assert.equal(response.status(),200,r.id);
    assert.equal(sha(await response.body()),lang==='en'?r.english_sha256:r.source_sha256);
    assert.equal(response.headers()['content-language'],lang);
   }
   for(const route of routes){
    await page.goto(base+'/research/'+route+'?lang=en',{waitUntil:'networkidle'});await page.waitForFunction(()=>document.documentElement.dataset.reportDownloads==='ready');
    if(route==='strong-kinematic-null'){
     await page.locator('#historical-report-downloads summary').click();assert.equal(await page.locator('#report-library a[data-report-format="markdown"]').count(),19);
     const first=page.locator('#report-library a').first();const pending=page.waitForEvent('download');await first.click();const download=await pending;
     assert.equal(download.suggestedFilename(),'target-feasibility.en.md');await download.saveAs(`${out}/target-feasibility-${width}.en.md`);
     assert.equal(sha(fs.readFileSync(`${out}/target-feasibility-${width}.en.md`)),catalog.reports[0].english_sha256);
     await page.locator('#historical-report-downloads').scrollIntoViewIfNeeded();await page.screenshot({path:`${out}/downloads-${width}.png`});
     // Changing a run creates late links; language must follow the newly selected run.
     const runs=await page.locator('#rd-run-select option').evaluateAll(a=>a.map(e=>e.value));
     for(const run of runs){await page.goto(base+'/research/'+route+'?lang=en&residual_run='+run,{waitUntil:'networkidle'});await page.waitForFunction(()=>document.documentElement.dataset.reportDownloads==='ready');await page.waitForFunction(()=>document.getElementById('rd-report')?.href.includes('/research/reports/'));assert.match(await page.locator('#rd-report').getAttribute('href'),/lang=en/);}
    }
    await page.evaluate(()=>setLang('zh-CN'));await page.waitForTimeout(100);
    assert.ok((await page.locator('a[data-report-id]').evaluateAll(a=>a.map(e=>e.href))).every(h=>h.includes('lang=zh-CN')));
    if(route==='strong-kinematic-null'){
     await page.locator('#historical-report-downloads').evaluate(e=>e.open=true);
     const pending=page.waitForEvent('download');await page.locator('#report-library a').first().click();const d=await pending;assert.equal(d.suggestedFilename(),'target-feasibility.zh-CN.md');await d.saveAs(`${out}/target-feasibility-${width}.zh-CN.md`);
     assert.equal(sha(fs.readFileSync(`${out}/target-feasibility-${width}.zh-CN.md`)),catalog.reports[0].source_sha256);
    }
    await page.evaluate(()=>setLang('en'));await page.waitForTimeout(150);
    assert.ok((await page.locator('a[data-report-id]').evaluateAll(a=>a.map(e=>e.href))).every(h=>h.includes('lang=en')));
    const untranslatedLinks=await page.locator('a[href]').evaluateAll(a=>a.filter(e=>/\/(report|method)\.md(?:\?|$)/.test(e.getAttribute('href'))).map(e=>e.getAttribute('href')));
    assert.deepEqual(untranslatedLinks,[],route+' original report link left behind');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,route+' overflow');
    results.push({route,width,english:true,chinese:true,overflow:false});
   }
   assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);await context.close();
  }
 }finally{await browser.close();fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));}
 console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
