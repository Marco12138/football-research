/* Replay every frozen example, on desktop and mobile, without opinion writes. */
const {chromium}=require("playwright"),assert=require("node:assert/strict"),fs=require("node:fs");
(async()=>{
 const base=process.env.TEST_BASE_URL||"http://127.0.0.1:8035",out=process.env.BROWSER_OUTPUT||"var/event-geometry-qa";fs.mkdirSync(out,{recursive:true});
 const cookies=process.env.TEST_COOKIE_JAR?fs.readFileSync(process.env.TEST_COOKIE_JAR,"utf8").split("\n").filter(l=>l&&(!l.startsWith("#")||l.startsWith("#HttpOnly_"))).map(l=>{const [domain,,path,secure,expires,name,value]=l.replace(/^#HttpOnly_/,"").split("\t");return {domain,path,secure:secure==="TRUE",expires:Number(expires)||-1,name,value};}):[];
 const browser=await chromium.launch({headless:true,channel:"chrome"}),results=[];
 try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await browser.newPage({viewport}),errors=[],writes=[];await page.context().addCookies(cookies);
  page.on("pageerror",e=>errors.push(String(e)));page.on("console",e=>{if(e.type()==="error")errors.push(e.text());});page.on("request",r=>{if(r.method()!=="GET")writes.push(r.url());});
  await page.goto(base+"/research/team-style?lang=zh-CN#eg-experiment",{waitUntil:"networkidle"});
  await page.waitForFunction(()=>document.querySelectorAll("#eg-case option").length===16);
  assert.match(await page.locator("#eg-status").innerText(),/v1a/);assert.equal(await page.locator("#eg-scores tr").count(),4);
  const ids=await page.locator("#eg-case option").evaluateAll(a=>a.map(o=>o.value));
  for(const id of ids){
   const response=page.waitForResponse(r=>r.url().endsWith("/bridge/cases/"+id)&&r.status()===200);
   await page.selectOption("#eg-case",id);const origin=await (await response).json();await page.waitForFunction(()=>!document.getElementById("eg-reveal").disabled);
   assert.equal(await page.locator("#eg-outcome").isVisible(),false);assert.equal(await page.locator("#eg-chain").isVisible(),false);assert.equal(origin.reveal,undefined);
   const rows=await page.locator("#eg-probabilities tr").allTextContents();assert.match(rows[0],/向前传球/);assert.match(rows[1],/横传或回传/);assert.match(rows[2],/射门或过人/);assert.match(rows[3],/窗口内无/);
   const r=page.waitForResponse(r=>r.url().endsWith("/"+id+"/reveal")&&r.status()===200);await page.locator("#eg-reveal").click();const reveal=await (await r).json();
   await page.waitForFunction(()=>document.getElementById("eg-reveal").textContent==="已揭晓");
   assert.equal(await page.locator("#eg-chain button").count(),reveal.chain.length);
   const before=await page.locator("#eg-frame").inputValue();await page.locator("#eg-next").click();
   assert.equal(Number(await page.locator("#eg-frame").inputValue()),Math.min(Number(before)+1,reveal.chain.length-1));
   await page.locator("#eg-chain button").last().click();assert.equal(Number(await page.locator("#eg-frame").inputValue()),reveal.chain.length-1);
   await page.selectOption("#eg-speed","2");await page.locator("#eg-play").click();
   await page.waitForFunction(()=>document.getElementById("eg-frame").value==="0",{},{timeout:5000});
   await page.locator("#eg-play").click();
   const pixels=await page.locator("#eg-pitch").evaluate(c=>{const d=c.getContext("2d").getImageData(0,0,c.width,c.height).data,s=new Set();for(let i=0;i<d.length;i+=16)s.add(d.slice(i,i+3).join(","));return s.size;});assert.ok(pixels>25);
  }
  await page.selectOption("#eg-scheme","forward_time");assert.equal(await page.locator("#eg-folds tr").count(),10);assert.match(await page.locator("#eg-class-warning").innerText(),/2.6%/);
  await page.selectOption("#eg-scheme","leave_match_out");assert.equal(await page.locator("#eg-folds tr").count(),31);
  const download=page.waitForEvent("download");await page.locator('a[href$="/bridge/files/evaluation.csv"]').click();const file=await download;await file.saveAs(out+"/evaluation-"+viewport.width+".csv");assert.ok(fs.statSync(out+"/evaluation-"+viewport.width+".csv").size>1000);
  await page.locator("#eg-experiment").screenshot({path:out+"/bridge-"+viewport.width+".png"});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  assert.equal(await page.locator("#eg-error").isVisible(),false);assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
  results.push({viewport,cases:ids.length,schemes:2,errors,writes,overflow:false});await page.close();
 }}finally{await browser.close();}
 fs.writeFileSync(out+"/result.json",JSON.stringify({base,results},null,2));console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
