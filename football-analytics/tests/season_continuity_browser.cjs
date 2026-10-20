/* Real-page read-only QA: three seasons, six metrics, timeline and bilingual exports. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base=process.env.TEST_BASE_URL||'http://127.0.0.1:8044',out=process.env.BROWSER_OUTPUT||'var/season-continuity-qa';fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,'utf8').split('\n').filter(l=>l&&(!l.startsWith('#')||l.startsWith('#HttpOnly_'))).map(l=>{const[domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,'').split('\t');return{domain,path,secure:secure==='TRUE',expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const width of [1440,390])for(const lang of ['zh-CN','en']){
  const page=await browser.newPage({viewport:{width,height:width===390?844:1000}}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('request',r=>{if(!['GET','HEAD'].includes(r.method()))writes.push(r.url());});
  await page.goto(base+'/research/team-style?lang='+lang+'#sc-continuity',{waitUntil:'domcontentloaded',timeout:90000});
  await page.waitForSelector('#sc-chart',{timeout:90000});assert.equal(await page.locator('#sc-content [data-sc-index]').count(),34);
  assert.match(await page.locator('#sc-content .sc-overview').innerText(),/19\/12\/3/);
  const before=await page.locator('#sc-selected').innerText();await page.locator('#sc-next').click();assert.notEqual(await page.locator('#sc-selected').innerText(),before);
  for(const metric of ['goals_for','goals_against','goal_difference','points','win_pct','clean_sheet_pct'])await page.locator('#sc-metric').selectOption(metric);
  await page.locator('#sc-prior').uncheck();await page.locator('#sc-prior').check();
  await page.locator('#sc-content [data-season="2025/26"]').click();assert.match(await page.locator('#sc-content .sc-overview').innerText(),/17\/8\/9/);assert.equal(await page.locator('#sc-event-link').count(),0);
  await page.locator('#sc-content [data-season="all"]').click();assert.equal(await page.locator('#sc-content [data-sc-index]').count(),102);
  await page.locator('#sc-metric').selectOption('goals_for');
  const pixels=await page.locator('#sc-chart').evaluate(c=>{const d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;for(let i=0;i<d.length;i+=4)if(d[i]<180&&d[i+1]<180)n++;return n;});assert.ok(pixels>500);
  await page.locator('#sc-continuity').screenshot({path:`${out}/timeline-${width}-${lang}.png`});
  for(const d of await page.locator('#sc-content details').all())await d.locator('summary').click();
  assert.match(await page.locator('#sc-content').innerText(),/294\/306/);
  if(lang==='en')assert.equal(await page.locator('#sc-content').evaluate(n=>/[\u3400-\u9fff]/.test(n.innerText)),false);
  for(const a of await page.locator('#sc-downloads a').all()){const r=await page.request.get(base+await a.getAttribute('href'));assert.equal(r.status(),200);assert.ok((await r.body()).length>50);}
  assert.ok((await page.locator('#sc-downloads a').first().getAttribute('href')).endsWith(lang==='en'?'report.en.md':'report.md'));
  await page.locator('#sc-content [data-season="2023/24"]').click();await page.waitForFunction(()=>document.querySelector('#ts-match')?.options.length===34,{timeout:90000});
  await page.locator('#sc-event-link').click();assert.ok(await page.locator('#ts-match').inputValue());assert.equal(await page.locator('#ts-match').isVisible(),true);
  await page.locator('#sc-nav').click();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  await page.locator(`button[data-lang="${lang==='en'?'zh-CN':'en'}"]`).click();
  assert.ok((await page.locator('#sc-downloads a').first().getAttribute('href')).endsWith(lang==='en'?'report.md':'report.en.md'));
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);results.push({width,lang,seasons:3,matches:102,metrics:6,downloads:6,pixels,legacyLink:true,overflow:false,errors,writes});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+'/result.json',JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
