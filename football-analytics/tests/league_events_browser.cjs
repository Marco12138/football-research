/* Aggregate comparisons, downloads and retained native-event counterexamples. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8034',out=process.env.BROWSER_OUTPUT||'var/league-events-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return {domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await browser.newPage({viewport}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',e=>{if(e.type()==='error')errors.push(e.text());});page.on('request',r=>{if(r.method()!=='GET')writes.push(r.url());});
  await page.goto(base+'/research/team-style?lang=zh-CN',{waitUntil:'networkidle'});
  await page.waitForFunction(()=>document.querySelectorAll('#le-metric option').length===8);
  assert.match(await page.locator('#le-status').innerText(),/939,200/);
  for(const metric of await page.locator('#le-metric option').evaluateAll(a=>a.map(x=>x.value))){await page.selectOption('#le-metric',metric);assert.equal(await page.locator('#le-teams tr').count(),18);assert.equal(await page.locator('#le-comparison tr').count(),4);assert.match(await page.locator('#le-reading').innerText(),/未满足/);}
  await page.selectOption('#le-metric','high_regain');await page.locator('#le-league').screenshot({path:`${out}/league-${viewport.width}.png`});
  for(const filename of ['league_features.csv','comparisons.csv']){const pending=page.waitForEvent('download');await page.locator(`a[href$="/league-events/files/${filename}"]`).click();const file=await pending;await file.saveAs(`${out}/${viewport.width}-${filename}`);assert.ok(fs.statSync(`${out}/${viewport.width}-${filename}`).size>500);}
  await page.selectOption('#tc-feature','wide_entry_pct');
  for(const role of ['a','b']){await page.locator(`#tc-${role} button`).first().click();await page.waitForFunction(()=>!document.getElementById('ts-loading').hidden===false&&!document.getElementById('ts-replay').hidden,{},{timeout:90000});assert.ok(await page.locator('#ts-chain button').count()>0);}
  const pixels=await page.locator('#ts-pitch').evaluate(c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<d.length;i+=16)s.add(`${d[i]},${d[i+1]},${d[i+2]}`);return s.size;});assert.ok(pixels>30);
  await page.locator('#ts-replay').screenshot({path:`${out}/counterexample-${viewport.width}.png`});
  assert.ok(await page.locator('#le-league img').evaluate(e=>e.complete&&e.naturalWidth>0));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
  results.push({viewport,features:8,teams:18,rows:4,pixels,errors,writes});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
