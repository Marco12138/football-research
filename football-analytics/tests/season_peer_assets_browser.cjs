/* Verify unchanged 3D vendor bytes and PDF delivery after static packaging. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
(async()=>{
 const base=process.env.TEST_BASE_URL,out=process.env.BROWSER_OUTPUT;fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:900}}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  for(const name of ['three.core.js','three.module.js','LICENSE']){
   const response=await page.request.get(base+'/static/vendor/three/0.180.0/'+name);assert.equal(response.status(),200);
   const bytes=await response.body(),local=fs.readFileSync(path.resolve(__dirname,'../frontend/static/vendor/three/0.180.0',name));assert.ok(bytes.equals(local));
  }
  await page.goto(base+'/research/player-view?lang=en&case_id=sc-8_338',{waitUntil:'domcontentloaded',timeout:90000});
  await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.renderer===true,{},{timeout:90000});
  const pixels=await page.locator('#pv-scene > canvas').first().evaluate(c=>{const s=document.createElement('canvas');s.width=160;s.height=90;const x=s.getContext('2d');x.drawImage(c,0,0,160,90);const a=x.getImageData(0,0,160,90).data;return new Set(Array.from({length:a.length/4},(_,i)=>`${a[i*4]},${a[i*4+1]},${a[i*4+2]}`)).size;});assert.ok(pixels>150);
  await page.locator('#pv-scene').screenshot({path:out+'/unchanged-player-view.png'});
  const reports=await(await page.request.get(base+'/api/football/research/reports')).json(),first=reports.reports[0];
  for(const lang of ['zh-CN','en']){const r=await page.request.get(base+first.pdf_downloads[lang]);assert.equal(r.status(),200);const bytes=await r.body();assert.equal(bytes.subarray(0,5).toString(),'%PDF-');assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),first.pdf_metadata[lang].sha256);}
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);const result={base,vendorHashes:true,canvasPixels:pixels,pdfLanguages:2,errors,writes};fs.writeFileSync(out+'/result.json',JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
