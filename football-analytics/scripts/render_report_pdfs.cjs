/* Print self-contained, source-bound reports; no network or private API calls. */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {pathToFileURL}=require('node:url'),{chromium}=require('playwright');
const root=path.resolve(__dirname,'..'),work=path.resolve(process.argv[2]||path.join(root,'tmp/pdfs/research-reports'));
const output=path.join(root,'public/report-pdfs');
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
 const inputs=JSON.parse(fs.readFileSync(path.join(work,'inputs.json'))),editions=[];
 fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  for(const entry of inputs.editions){
   const page=await browser.newPage({viewport:{width:666,height:1000}});
   await page.route(/^https?:/,r=>r.abort());
   await page.goto(pathToFileURL(path.join(work,entry.filename+'.html')).href);
   await page.emulateMedia({media:'print'});await page.evaluate(()=>document.fonts.ready);
   const layout=await page.evaluate(()=>{
    for(const image of document.images)if(!image.complete||!image.naturalWidth)throw new Error('Missing figure');
    for(const table of document.querySelectorAll('table')){
     for(const cell of table.querySelectorAll('td')){
      const walker=document.createTreeWalker(cell,NodeFilter.SHOW_TEXT),nodes=[];
      while(walker.nextNode())nodes.push(walker.currentNode);
      for(const node of nodes){
       const fragment=document.createDocumentFragment();let start=0;
       for(const match of node.textContent.matchAll(/[-+−]?\d+\.\d+/g)){
        fragment.append(document.createTextNode(node.textContent.slice(start,match.index)));
        const span=document.createElement('span');span.className='numeric-token';span.textContent=match[0];fragment.append(span);start=match.index+match[0].length;
       }
       fragment.append(document.createTextNode(node.textContent.slice(start)));node.replaceWith(fragment);
      }
     }
     const columns=table.rows[0]?.cells.length||0;
     const longNumbers=[...table.querySelectorAll('td')].some(c=>/\d\.\d{10}/.test(c.textContent));
     if(columns>=7||(columns>=5&&longNumbers)||table.scrollWidth>668){const wrapper=document.createElement('section');wrapper.className='wide-table';table.before(wrapper);wrapper.append(table);wrapper.style.width='994px';}
     if(table.scrollWidth>996)throw new Error('Table overflow');
    }
    if(document.querySelector('.wide-table'))document.body.classList.add('landscape-report');
    const scaled=[];
    for(const item of document.querySelectorAll('.math.display')){
     const math=item.querySelector('math');if(!math)continue;
     let size=14;item.style.fontSize=size+'px';
     while(math.getBoundingClientRect().width>666&&size>10){size-=.25;item.style.fontSize=size+'px';}
     if(math.getBoundingClientRect().width>668)throw new Error('Equation overflow');
     if(size<14)scaled.push(size);
    }
    return {headings:document.querySelectorAll('main h1,main h2,main h3,main h4,main h5,main h6').length,math:document.querySelectorAll('math').length,images:document.images.length,tables:document.querySelectorAll('table').length,wide_tables:document.querySelectorAll('.wide-table').length,scaled_equations:scaled,math_errors:document.querySelectorAll('merror').length};
   });
   if(layout.math_errors||layout.headings!==entry.counts.headings||layout.math!==entry.counts.math||layout.images!==entry.counts.images||layout.tables!==entry.counts.tables)throw new Error('Content mismatch: '+entry.filename);
   const footer='<div style="font-size:8px;color:#63767d;width:100%;padding:0 17mm;display:flex;justify-content:space-between"><span>FIA | '+entry.id+' | '+entry.lang+'</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>';
   const bytes=await page.pdf({preferCSSPageSize:true,printBackground:true,displayHeaderFooter:true,headerTemplate:'<span></span>',footerTemplate:footer,tagged:true,outline:true});
   const digest=sha(bytes),target=path.join(output,digest,entry.filename+'.pdf');
   fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,bytes);
   editions.push({...entry,pdf:'public/report-pdfs/'+digest+'/'+entry.filename+'.pdf',pdf_sha256:digest,bytes:bytes.length,layout});
   await page.close();console.log(entry.filename,bytes.length,JSON.stringify(layout));
  }
 }finally{await browser.close();}
 fs.writeFileSync(path.join(work,'rendered.json'),JSON.stringify({...inputs,editions},null,2)+'\n');
})().catch(e=>{console.error(e);process.exitCode=1;});
