/* Read-only desktop/mobile acceptance; no personal or formal review writes. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8030';
 const out=process.env.BROWSER_OUTPUT||'var/team-style-qa';
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n')
  .filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{
   const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');
   return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};
  }):[];
 try{
  for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
   const page=await browser.newPage({viewport}),errors=[],writes=[];
   await page.context().addCookies(cookies);
   page.on('pageerror',e=>errors.push(String(e)));
   page.on('console',e=>{if(e.type()==='error')errors.push(e.text());});
   page.on('request',r=>{if(r.method()!=='GET')writes.push(r.url());});
   await page.goto(base+'/research/team-style?lang=zh-CN',{waitUntil:'networkidle'});
   await page.waitForFunction(()=>document.querySelectorAll('#ts-validation-body tr').length===12);
   assert.equal(await page.locator('#ts-match option').count(),34);
   assert.equal(await page.locator('#ts-style .ts-metric').count(),6);
   assert.equal(await page.locator('#ts-efficiency .ts-metric').count(),6);
   assert.equal(await page.locator('#ts-positive button').count(),8);
   assert.equal(await page.locator('#ts-negative button').count(),8);
   await page.selectOption('#ts-context','score:trailing');
   assert.match(await page.locator('#ts-style').innerText(),/分母/);
   await page.selectOption('#ts-context','all');
   await page.selectOption('#ts-metric','high_pressure_pct');
   await page.screenshot({path:`${out}/profile-${viewport.width}.png`,fullPage:true});
   for(const theme of ['long_sequence','wide_entry','high_pressure']){
    await page.selectOption('#ts-theme',theme);
    const button=page.locator('#ts-negative button').first(),id=await button.getAttribute('data-case-id');
    await button.click();
    await page.waitForFunction(id=>document.getElementById('ts-case-sub').textContent.includes(id)
      && document.getElementById('ts-frame-label').textContent.startsWith('1 / ')
      && document.getElementById('ts-loading').hidden,id);
    const label=await page.locator('#ts-frame-label').innerText();
    await page.locator('#ts-next').click();
    assert.notEqual(await page.locator('#ts-frame-label').innerText(),label);
    await page.locator('#ts-prev').click();
    await page.locator('#ts-play').click();
    assert.equal(await page.locator('#ts-play').innerText(),'Ⅱ');
    await page.waitForFunction(label=>document.getElementById('ts-frame-label').textContent!==label,label,{timeout:30000});
    if(await page.locator('#ts-play').innerText()==='Ⅱ')await page.locator('#ts-play').click();
    await page.locator('#ts-chain button').last().click();
    assert.equal((await page.locator('#ts-frame-label').innerText()).split(' / ')[0],String(await page.locator('#ts-chain button').count()));
   }
   const pixels=await page.locator('#ts-pitch').evaluate(c=>{
    const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();
    for(let i=0;i<d.length;i+=4)s.add(`${d[i]},${d[i+1]},${d[i+2]}`);
    return s.size;
   });
   assert.ok(pixels>20);
   await page.screenshot({path:`${out}/evidence-${viewport.width}.png`,fullPage:true});
   await page.locator('#ts-replay').screenshot({path:`${out}/replay-${viewport.width}.png`});
   await page.locator('#ts-evidence details summary').click();
   const filtered=page.waitForResponse(r=>r.url().includes('/episodes?')&&r.url().includes('outcome=no_shot'));
   await page.selectOption('#ts-outcome','no_shot');await filtered;
   await page.waitForFunction(()=>[...document.querySelectorAll('#ts-index button')].every(b=>b.textContent.includes('未形成射门')));
   const before=await page.locator('#ts-page-label').innerText();
   await page.locator('#ts-page-next').click();
   await page.waitForFunction(before=>document.getElementById('ts-page-label').textContent!==before,before);
   const downloadPromise=page.waitForEvent('download');
   await page.locator('a[href$="/stability.csv"]').click();
   const d=await downloadPromise;await d.saveAs(`${out}/stability-${viewport.width}.csv`);
   assert.ok(fs.readFileSync(`${out}/stability-${viewport.width}.csv`,'utf8').includes('temporal_holdout'));
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
   results.push({viewport,metrics:12,matches:34,examples:48,pixels,errors,writes});
   await page.close();
  }
  console.log(JSON.stringify(results));
  fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
