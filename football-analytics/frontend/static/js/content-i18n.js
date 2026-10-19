/* Explicit legacy-content catalog. Text nodes only; no HTML rewriting or remote translation. */
(() => {
  const catalog=Object.entries(window.I18N_BOOTSTRAP||{}).filter(([k])=>k.startsWith('literal.')).map(([,v])=>v);
  const exact=new Map(catalog.map(v=>[v['zh-CN'].trim(),v.en.trim()]));
  const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  const patterns=catalog.filter(v=>v['zh-CN'].includes('{')).sort((a,b)=>b['zh-CN'].replace(/\{\w+\}/g,'').length-a['zh-CN'].replace(/\{\w+\}/g,'').length).map(v=>{
    const names=[];const unitOnly=/^\{value\}(米\/秒|米|秒)$/.test(v['zh-CN']);
    const parts=v['zh-CN'].trim().split(/(\{\w+\})/g).map(s=>{if(!/^\{\w+\}$/.test(s))return escape(s);const name=s.slice(1,-1);names.push(name);return ['n','matches','teams','events','positive','failures','valid','scores','examples','slices','period','distance'].includes(name)||(name==='value'&&unitOnly)?'([-+0-9.,/]+|未知|不可用|未观测|—)':'([\\s\\S]*?)';});
    return {regex:new RegExp('^'+parts.join('')+'$'),names,en:v.en};
  });
  const original=new WeakMap(),attributes=new WeakMap();let scheduled=false;
  const excluded='script,style,textarea,input,code,pre,[data-i18n],[data-user-content],[contenteditable="true"]';
  const cache=new Map();
  function translate(value,depth=0){
    const source=String(value??'');if(window.currentLang?.()!=='en')return source;
    if(depth>8)return source;
    if(cache.has(source))return cache.get(source);
    const s=source.trim();let target=exact.get(s);
    if(target===undefined)for(const p of patterns){const m=s.match(p.regex);if(m){target=p.en; p.names.forEach((n,i)=>{target=target.replaceAll('{'+n+'}',m[i+1]===s?m[i+1]:translate(m[i+1],depth+1));});break;}}
    const result=target===undefined?source:source.slice(0,source.indexOf(s))+target+source.slice(source.indexOf(s)+s.length);
    if(cache.size>20000)cache.clear();cache.set(source,result);return result;
  }
  function node(n){
    if(!n.parentElement||n.parentElement.closest(excluded))return;
    const old=original.get(n);let source=n.nodeValue;
    if(old&&source===old.rendered)source=old.source;
    const rendered=translate(source);original.set(n,{source,rendered});if(n.nodeValue!==rendered)n.nodeValue=rendered;
  }
  function scan(root=document.body){
    if(!root)return;if(root.nodeType===Node.TEXT_NODE){node(root);return;}
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let n;while((n=walker.nextNode()))node(n);
    const selector='[title],[aria-label],[placeholder],[alt]';
    if(root.querySelectorAll)[...(root.matches?.(selector)?[root]:[]),...root.querySelectorAll(selector)].forEach(e=>{
      if(e.closest('[data-user-content]'))return;
      const record=attributes.get(e)||{};
      ['title','aria-label','placeholder','alt'].forEach(key=>{if(!e.hasAttribute(key)||e.hasAttribute('data-i18n-'+key))return;
        const value=e.getAttribute(key),old=record[key],source=old&&value===old.rendered?old.source:value,rendered=translate(source);
        record[key]={source,rendered};if(value!==rendered)e.setAttribute(key,rendered);});attributes.set(e,record);
    });
  }
  const pending=new Set();
  const observer=new MutationObserver(records=>{
    for(const r of records){if(r.type==='characterData'||r.type==='attributes')pending.add(r.target);else r.addedNodes.forEach(n=>pending.add(n));}
    if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{scheduled=false;const roots=[...pending];pending.clear();observer.disconnect();roots.forEach(scan);observe();});
  });
  function observe(){observer.observe(document.body,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['title','aria-label','placeholder','alt']});}
  function refresh(){observer.disconnect();scan();if(!document.body.dataset.i18nTitleKey){const title=document.querySelector('title');if(title)scan(title);}observe();}
  window.uiText=translate;window.refreshContentLanguage=refresh;
  window.addEventListener('i18n:changed',refresh);
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',refresh);else refresh();
})();
