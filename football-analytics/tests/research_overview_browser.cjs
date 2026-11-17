/* Read-only desktop/mobile QA. Never writes practice or review records. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {execFile}=require('node:child_process');
const {promisify}=require('node:util');
const run=promisify(execFile), responses=new Map();
const base=process.env.BASE_URL||'http://127.0.0.1:8075';
const out=process.env.QA_DIR||'/tmp/fia-overview-qa';
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 const result={base,views:[],errors:[],writes:[],externalRequests:[]};
 try{
  for(const width of [1440,390])for(const lang of ['zh-CN','en']){
   const page=await browser.newPage({viewport:{width,height:1000},deviceScaleFactor:1});
   if(process.env.VERCEL_CLI){
    // Exact candidate responses through the caller's existing CLI authentication.
    // No tokens, share URLs or protection-setting changes are needed.
    await page.route(new URL(base).origin+'/**',async route=>{
     const request=route.request();assert.ok(['GET','HEAD'].includes(request.method()));
     if(!responses.has(request.url()))responses.set(request.url(),run(process.env.VERCEL_CLI,
      ['curl',request.url(),'--scope','marco12138s-projects','--','-sS','--max-time','120','-w','\n__FIA_STATUS__%{http_code}\t%{content_type}'],
      {encoding:'buffer',maxBuffer:20*1024*1024,timeout:150000}).then(({stdout})=>{
       const index=stdout.lastIndexOf('\n__FIA_STATUS__');assert.ok(index>=0);
       const [status,contentType]=stdout.subarray(index+15).toString().split('\t');
       return {status:Number(status),contentType:contentType.trim()||'application/octet-stream',body:stdout.subarray(0,index)};
      }));
     await route.fulfill(await responses.get(request.url()));
    });
    result.transport='exact_candidate_via_authenticated_cli';
   }
   page.on('pageerror',e=>result.errors.push(e.message));
   page.on('console',m=>{if(m.type()==='error')result.errors.push(m.text());});
   page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))result.writes.push(r.url());if(new URL(r.url()).origin!==new URL(base).origin)result.externalRequests.push(r.url());});
   await page.goto(base+'/research/overview?lang='+lang,{waitUntil:'networkidle'});
   assert.equal(await page.locator('.ro-map [data-node]').count(),38);
   assert.equal(await page.locator('.ro-map').getAttribute('open')!==null,width>900);
   if(width>900)assert.ok((await page.locator('.ro-branch').first().boundingBox()).width>260,'Tree branches must not inherit the horizontal global nav layout');
   await page.screenshot({path:`${out}/overview-${lang}-${width}.png`,fullPage:true});
   const ids=await page.locator('.ro-map [data-node]').evaluateAll(as=>as.map(a=>a.dataset.node));let formulas=0;
   for(const id of ids){
    // Native disclosure activation preserves normal keyboard/click behaviour.
    await page.locator('.ro-map').evaluate(n=>n.open=true);
    await page.locator(`.ro-map [data-node="${id}"]`).evaluate(n=>n.closest('details').open=true);
    await page.locator(`.ro-map [data-node="${id}"]`).click();
    await page.waitForFunction(id=>document.querySelector('#ro-detail').dataset.node===id,id);
    assert.equal(await page.locator('[aria-current="true"][data-node]').getAttribute('data-node'),id);
    const formula=page.locator('#ro-detail .ro-formula');
    if(await formula.count()){
     await formula.locator('xpath=../..').locator('summary').click();
     await formula.locator('math').waitFor();formulas++;
    }
    await page.locator('#ro-detail details').last().locator('summary').click();
    assert.ok(await page.locator('#ro-detail .ro-links a').count());
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
    assert.equal(overflow,false,id+' overflows at '+width);
    if(lang==='en')assert.equal(/[\u4e00-\u9fff]/u.test(await page.locator('#ro-detail').innerText()),false,id);
    if(id==='lane'||id==='increment')await page.screenshot({path:`${out}/${id}-${lang}-${width}.png`,fullPage:true});
   }
   // Same-node language switch must translate the full body, not just navigation.
   await page.goto(base+'/research/overview?lang='+lang+'#bridge',{waitUntil:'networkidle'});
   await page.locator(`[data-lang="${lang==='en'?'zh-CN':'en'}"]`).click();
   await page.waitForURL(u=>u.searchParams.get('lang')!==(lang));
   await page.waitForFunction(()=>document.querySelector('#ro-detail')?.dataset.node==='bridge');
   assert.equal(new URL(page.url()).hash,'#bridge');
   await page.goBack();
   result.views.push({width,lang,nodes:ids.length,formulas,overflow:false});await page.close();
  }
  assert.deepEqual(result.errors,[]);assert.deepEqual(result.writes,[]);assert.deepEqual(result.externalRequests,[]);
  result.status='passed';
 }finally{fs.writeFileSync(out+'/verification.json',JSON.stringify(result,null,2));await browser.close();}
 console.log(JSON.stringify(result,null,2));
})().catch(e=>{console.error(e);process.exit(1);});
