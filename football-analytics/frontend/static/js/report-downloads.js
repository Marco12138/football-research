/* Language-specific report editions; never modify datasets, reviews, or model state. */
(() => {
  if (!location.pathname.startsWith('/research/')) return;
  const base='/api/football/research/reports', english=()=>window.currentLang?.()==='en';
  let reports=[], aliases=new Map(), scheduled=false;
  const identify=path=>aliases.get(path)||reports.find(r=>path===`${base}/${r.id}`);
  function links(root=document){
    const nodes=[...(root.matches?.('a[href]')?[root]:[]),...(root.querySelectorAll?.('a[href]')||[])];
    for(const a of nodes){
      let url;try{url=new URL(a.href,location.origin);}catch{continue;}
      if(url.origin!==location.origin)continue;
      const item=identify(url.pathname);if(!item)continue;
      const lang=english()?'en':'zh-CN', pdf=a.dataset.reportFormat==='pdf'||url.searchParams.get('format')==='pdf';
      const href=`${base}/${item.id}?lang=${lang}${pdf?'&format=pdf':''}`;
      if(a.getAttribute('href')!==href)a.setAttribute('href',href);
      a.hreflang=lang;a.dataset.reportId=item.id;
      a.dataset.reportFormat=pdf?'pdf':'markdown';
      a.title=(english()?item.title_en:item.title_zh)+' · '+(pdf?'PDF':'Markdown');
      if(!pdf&&item.pdf_downloads?.[lang]){
        let download=a.nextElementSibling;
        if(!download?.classList.contains('report-pdf-download')){
          download=document.createElement('a');download.className='report-pdf-download';a.after(download);
        }
        download.dataset.reportFormat='pdf';download.dataset.reportId=item.id;download.hreflang=lang;
        if(download.getAttribute('href')!==item.pdf_downloads[lang])download.setAttribute('href',item.pdf_downloads[lang]);
        if(download.textContent!=='PDF')download.textContent='PDF';
        download.title=english()?`Download PDF: ${item.title_en}`:`下载PDF：${item.title_zh}`;
        download.setAttribute('aria-label',download.title);
      }
    }
  }
  function library(){
    const host=document.getElementById('report-library');if(!host)return;
    document.getElementById('report-library-title').textContent=english()?'Historical research reports · downloads':'历史研究报告 · 下载';
    document.getElementById('report-library-note').textContent=english()
      ?'English editions preserve historical results. Original Chinese reports and frozen protocols remain unchanged.'
      :'英文版保留历史结果；原始中文报告与冻结协议保持不变。';
    const list=document.createElement('ul');list.className='report-download-list';
    for(const item of reports){
      const row=document.createElement('li'),a=document.createElement('a');
      a.href=`${base}/${item.id}?lang=${english()?'en':'zh-CN'}`;
      a.textContent=(english()?item.title_en:item.title_zh)+(english()?' · English (.md)':' · 中文 (.md)');
      row.append(a);list.append(row);
    }
    host.replaceChildren(list);
  }
  function refresh(){library();links();}
  window.addEventListener('i18n:changed',refresh);
  async function start(){
    try{
      const response=await fetch(base,{cache:'no-cache'});if(!response.ok)throw new Error('Report catalog unavailable');
      reports=(await response.json()).reports;aliases=new Map(reports.flatMap(r=>r.aliases.map(p=>[p,r])));
      refresh();
      new MutationObserver(records=>{
        if(scheduled||!records.some(r=>r.type==='attributes'||r.addedNodes.length))return;
        scheduled=true;requestAnimationFrame(()=>{scheduled=false;links();});
      }).observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['href']});
      document.documentElement.dataset.reportDownloads='ready';
    }catch{
      const host=document.getElementById('report-library');
      if(host)host.textContent=english()?'Report catalog unavailable. Existing original download links remain available.':'报告目录暂不可用，原始下载链接仍保留。';
      document.documentElement.dataset.reportDownloads='unavailable';
    }
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
