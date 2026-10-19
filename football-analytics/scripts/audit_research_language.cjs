/* Capture actual legacy text without changing research inputs or review records. */
const {chromium}=require('playwright'),fs=require('node:fs');
const routes=['strong-kinematic-null','marking-network','wide-pressure','pressing-lab','player-view','decision-game'];
(async()=>{const browser=await chromium.launch({channel:'chrome',headless:true});const output={};
try{for(const route of routes){const page=await browser.newPage({viewport:{width:1440,height:1000}});
 await page.goto((process.env.TEST_BASE_URL||'http://127.0.0.1:8037')+'/research/'+route+'?lang=en',{waitUntil:'networkidle'});await page.waitForTimeout(1800);
 output[route]=await page.evaluate(()=>{const texts=new Set(),w=document.createTreeWalker(document.querySelector('main'),NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode())if(!n.parentElement.closest('script,style,textarea,input,code,pre,[data-user-content]')&&/[\u4e00-\u9fff]/.test(n.textContent))texts.add(n.textContent.trim());for(const e of document.querySelectorAll('[title],[placeholder],[aria-label]'))for(const a of ['title','placeholder','aria-label']){const v=e.getAttribute(a);if(v&&/[\u4e00-\u9fff]/.test(v))texts.add(v);}return [...texts];});await page.close();}
}finally{await browser.close();}fs.mkdirSync('var/research-i18n-qa',{recursive:true});fs.writeFileSync('var/research-i18n-qa/missing.json',JSON.stringify(output,null,2));console.log(Object.fromEntries(Object.entries(output).map(([k,v])=>[k,v.length])));
})().catch(e=>{console.error(e);process.exitCode=1;});
