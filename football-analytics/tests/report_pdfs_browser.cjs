/* Read-only browser checks for bilingual PDF and Markdown downloads. */
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto'),{chromium}=require('playwright');
const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8039',out=process.env.BROWSER_OUTPUT||'var/report-pdfs-qa';
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const[domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true}),results=[];
 try{
  for(const width of [1440,390]){
   const context=await browser.newContext({viewport:{width,height:width===390?844:1000},acceptDownloads:true,hasTouch:width===390});await context.addCookies(cookies);
   const page=await context.newPage(),errors=[],writes=[];page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(r.method()!=='GET')writes.push(r.method());});
   const response=await context.request.get(base+'/api/football/research/reports');assert.equal(response.status(),200);const catalog=await response.json();
   for(const item of catalog.reports)for(const lang of ['en','zh-CN']){
    const pdf=await context.request.get(base+item.pdf_downloads[lang]);assert.equal(pdf.status(),200,item.id);
    assert.equal(pdf.headers()['content-type'],'application/pdf');assert.equal(sha(await pdf.body()),item.pdf_metadata[lang].sha256);
   }
   for(const route of ['strong-kinematic-null','team-style','pressing-lab']){
    await page.goto(base+'/research/'+route+'?lang=en',{waitUntil:'networkidle'});await page.waitForFunction(()=>document.documentElement.dataset.reportDownloads==='ready');
    for(const lang of ['en','zh-CN']){
     await page.evaluate(l=>setLang(l),lang);await page.waitForTimeout(100);
     const links=await page.locator('a.report-pdf-download').evaluateAll(a=>a.map(e=>e.href));assert.ok(links.length);assert.ok(links.every(h=>h.includes('lang='+lang)&&h.includes('format=pdf')));
     if(route==='strong-kinematic-null'){
      await page.locator('#historical-report-downloads').evaluate(e=>e.open=true);assert.equal(await page.locator('#report-library .report-pdf-download').count(),19);
      const pending=page.waitForEvent('download');await page.locator('#report-library .report-pdf-download').first().click();const d=await pending;
      assert.equal(d.suggestedFilename(),'target-feasibility.'+lang+'.pdf');const p=out+'/download-'+width+'.'+lang+'.pdf';await d.saveAs(p);assert.equal(sha(fs.readFileSync(p)),catalog.reports[0].pdf_metadata[lang].sha256);
      await page.locator('#historical-report-downloads').scrollIntoViewIfNeeded();await page.screenshot({path:out+'/downloads-'+width+'.'+lang+'.png'});
     }
     assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
    }
    results.push({route,width,languages:['en','zh-CN'],overflow:false});
   }
   assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);await context.close();
  }
 }finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results,pdf_hash_checks:76,actual_downloads:4,errors:[],private_writes:0},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
