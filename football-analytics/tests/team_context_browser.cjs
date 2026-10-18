/* Public read-only league controls and native feature-slice browser acceptance. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8032',out=process.env.BROWSER_OUTPUT||'var/team-context-qa';
 fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{
  const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};
 }):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{
  for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
   const page=await browser.newPage({viewport}),errors=[],writes=[];
   await page.context().addCookies(cookies);page.on('pageerror',e=>errors.push(String(e)));
   page.on('console',e=>{if(e.type()==='error')errors.push(e.text());});page.on('request',r=>{if(r.method()!=='GET')writes.push(r.url());});
   await page.goto(base+'/research/team-style?lang=zh-CN',{waitUntil:'networkidle'});
   await page.waitForFunction(()=>document.querySelectorAll('#tc-context-body tr').length===12);
   assert.equal(await page.locator('#tc-league-body tr').count(),18);
   assert.equal(await page.locator('#tc-feature option').count(),12);
   assert.equal(await page.locator('#tc-strength-body tr').count(),34);
   await page.locator('#tc-league summary').click();
   await page.selectOption('#tc-league-metric','shots_against_per_match');
   assert.equal(await page.locator('#tc-league-body tr.tc-team').count(),1);
   await page.locator('#tc-league').screenshot({path:`${out}/league-${viewport.width}.png`});
   await page.locator('#tc-league summary').click();
   const features=await page.locator('#tc-feature option').evaluateAll(a=>a.map(o=>o.value));
   const visited=[];
   for(const feature of features){
    await page.selectOption('#tc-feature',feature);
    assert.equal(await page.locator('#tc-a button').count(),4);assert.equal(await page.locator('#tc-b button').count(),4);
    for(const role of ['a','b']){
     const b=page.locator(`#tc-${role} button`).first(),id=await b.getAttribute('data-case-id');await b.click();
     await page.waitForFunction(id=>document.getElementById('ts-case-sub').textContent.includes(id)&&document.getElementById('ts-loading').hidden,id,{timeout:90000});
     assert.match(await page.locator('#tc-case-reading').innerText(),/./);
     assert.equal(await b.getAttribute('aria-pressed'),'true');
     const count=await page.locator('#ts-chain button').count();assert.ok(count>0);
     if(count>1){const before=await page.locator('#ts-frame-label').innerText();await page.locator('#ts-next').click();assert.notEqual(await page.locator('#ts-frame-label').innerText(),before);}
     visited.push(id);
    }
   }
   await page.selectOption('#tc-feature','wide_entry_pct');await page.locator('#tc-a button').first().click();
   await page.waitForFunction(()=>document.getElementById('tc-case-reading').textContent.includes('终点'));
   const focus=page.locator('#ts-chain button[data-focus="true"]').first();await focus.click();
   const pixels=await page.locator('#ts-pitch').evaluate(c=>{
    const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<d.length;i+=4)s.add(`${d[i]},${d[i+1]},${d[i+2]}`);return s.size;
   });assert.ok(pixels>30);
   await page.locator('#ts-replay').screenshot({path:`${out}/replay-${viewport.width}.png`});
   await page.locator('#ts-frame').fill('0');await page.selectOption('#ts-speed','2');
   const label=await page.locator('#ts-frame-label').innerText();await page.locator('#ts-play').click();
   await page.waitForFunction(label=>document.getElementById('ts-frame-label').textContent!==label,label,{timeout:30000});
   if(await page.locator('#ts-play').innerText()==='Ⅱ')await page.locator('#ts-play').click();
   const url=page.url();await page.reload({waitUntil:'networkidle'});await page.waitForFunction(()=>!document.getElementById('ts-replay').hidden);
   assert.equal(page.url(),url);
   for(const name of ['league_comparison.csv','context_standardization.csv','feature_cases.csv']){
    const download=page.waitForEvent('download');await page.locator(`a[href$="/context/files/${name}"]`).click();const d=await download;
    await d.saveAs(`${out}/${viewport.width}-${name}`);assert.ok(fs.statSync(`${out}/${viewport.width}-${name}`).size>100);
   }
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
   assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
   results.push({viewport,feature_variants:visited.length,visited,pixels,errors,writes});await page.close();
  }
  fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results.map(r=>({...r,visited:undefined}))));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
