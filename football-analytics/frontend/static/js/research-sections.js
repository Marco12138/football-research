/* Presentation only: disclosure, deep-link restoration and deferred display modules. */
(() => {
  'use strict';
  const entries=[], sections=new Map();
  const labels={
    'sc-continuity':['连续三季 · 基础结果','Three seasons · match results'],
    'sr-sources':['近四季数据准入','Recent-season data admission'],
    'sp-peers':['赛前同档球队对照','Prematch peer comparison'],
    'cs-season':['历史赛季复核','Historical season comparison']
  };
  const text=(zh,en)=>window.currentLang?.()==='en'?en:zh;
  function wrap(id){
    if(sections.has(id))return sections.get(id);
    const target=document.getElementById(id);if(!target)return null;
    const details=document.createElement('details'),summary=document.createElement('summary');
    details.className='research-disclosure';details.dataset.section=id;
    summary.textContent=labels[id]?text(...labels[id]):target.querySelector('h2')?.textContent||target.getAttribute('aria-label')||id;
    summary.id='section-toggle-'+id;summary.dataset.userContent='';target.setAttribute('aria-labelledby',summary.id);
    target.before(details);details.append(summary,target);sections.set(id,details);
    details.addEventListener('toggle',()=>{if(details.open){ensure(id);requestAnimationFrame(()=>dispatchEvent(new Event('resize')));}});
    return details;
  }
  function run(entry){
    if(entry.promise)return entry.promise;
    const script=document.createElement('script');script.src=entry.src;script.async=false;
    entry.promise=new Promise((resolve,reject)=>{script.onload=()=>resolve();script.onerror=()=>{script.remove();entry.promise=null;reject(Error(text('无法加载展示模块，请重试。','Could not load this display module. Please retry.')));};});
    document.body.append(script);return entry.promise;
  }
  async function ensure(id){
    const owner=sections.get(id),items=entries.filter(e=>e.ids.includes(id));
    try{await Promise.all(items.map(run));owner?.querySelector(':scope > .section-load-error')?.remove();}
    catch(error){if(owner&&!owner.querySelector(':scope > .section-load-error')){const p=document.createElement('p'),button=document.createElement('button');p.className='section-load-error';p.setAttribute('role','alert');p.append(document.createTextNode(error.message+' '));button.type='button';button.textContent=text('重试','Retry');button.onclick=()=>ensure(id);p.append(button);owner.insertBefore(p,owner.children[1]);}}
  }
  async function reveal(id){
    const target=document.getElementById(id);if(!target)return;
    let ancestor=target.closest('details');while(ancestor){ancestor.open=true;ancestor=ancestor.parentElement?.closest('details');}
    await ensure(target.closest('.research-disclosure')?.dataset.section||id);
    requestAnimationFrame(()=>dispatchEvent(new Event('resize')));
  }
  function hashTarget(){try{return decodeURIComponent(location.hash.slice(1));}catch{return '';}}
  function init(){
    document.querySelectorAll('script[data-section-src]').forEach(node=>{const ids=node.dataset.sections.split(' ');entries.push({ids,src:node.dataset.sectionSrc,promise:null});ids.forEach(wrap);});
    if(location.pathname==='/research/team-style'){
      ['le-bridge','ts-evidence','ts-validation','ts-method'].forEach(wrap);
      const query=new URLSearchParams(location.search);
      if(query.has('feature_case'))reveal('tc-features');
      if(query.has('cross_case'))reveal('cs-season');
      if(query.has('case_id'))reveal('ts-evidence');
    }
    document.querySelectorAll('nav.research-tabs').forEach(nav=>{const d=document.createElement('details'),s=document.createElement('summary');d.className='chapter-disclosure page-directory';s.dataset.userContent='';s.textContent=text('本页目录','On this page');nav.before(d);d.append(s,nav);});
    const id=hashTarget();if(id)reveal(id).then(()=>document.getElementById(id)?.scrollIntoView());
    document.querySelectorAll('.chapter-disclosure').forEach(d=>{const mq=matchMedia('(min-width: 821px)');d.open=mq.matches;mq.addEventListener('change',()=>{d.open=mq.matches;});});
  }
  document.addEventListener('click',event=>{
    const a=event.target.closest('a[href]');if(!a||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    const url=new URL(a.href,location.href);if(url.origin!==location.origin||url.pathname!==location.pathname||!url.hash)return;
    let id;try{id=decodeURIComponent(url.hash.slice(1));}catch{return;}
    reveal(id);
  });
  addEventListener('hashchange',()=>reveal(hashTarget()));
  addEventListener('i18n:changed',()=>{for(const [id,d]of sections){const target=document.getElementById(id);d.querySelector('summary').textContent=labels[id]?text(...labels[id]):target.querySelector('h2')?.textContent||target.getAttribute('aria-label')||id;}document.querySelectorAll('.page-directory > summary').forEach(s=>s.textContent=text('本页目录','On this page'));});
  window.ResearchSections={reveal,ensure};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
