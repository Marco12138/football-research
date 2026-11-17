/* Public content only. No data loading, opinion submission or persistent storage. */
(() => {
  'use strict';
  const root=document.querySelector('.ro-page');
  if(!root)return;
  const content=JSON.parse(document.getElementById('ro-content').textContent);
  const nodes=new Map(content.nodes.map(n=>[n.id,n]));
  const en=root.dataset.language==='en', text=(zh,english)=>en?english:zh;
  const panel=document.getElementById('ro-detail'), map=root.querySelector('.ro-map');
  if(matchMedia('(max-width:900px)').matches)map.open=false;
  function el(tag,value,cls){const n=document.createElement(tag);if(value)n.textContent=value;if(cls)n.className=cls;return n;}
  function link(label,url){const a=el('a',label);a.href=url;return a;}
  function section(title,body,cls){const s=el('section',null,cls);s.append(el('h3',title),el('p',body));return s;}
  function disclosure(title){const d=el('details');d.append(el('summary',title));return d;}
  function show(){
    let id=location.hash.slice(1)||'objective';
    try{id=decodeURIComponent(id);}catch(_){id='objective';}
    const n=nodes.get(id)||nodes.get('objective');
    panel.dataset.node=n.id;
    const heading=el('h2',n.title);heading.tabIndex=-1;
    panel.replaceChildren(el('span',n.status_label,'ro-status '+n.status),heading,el('p',n.body));
    panel.append(section(text('用了什么数据','Data used'),n.data));
    if(n.formula){
      const d=disclosure(text('公式与读法','Formula & interpretation')),box=el('div');
      box.append(el('p',n.reading));const formula=el('div',null,'ro-formula');formula.tabIndex=0;formula.setAttribute('aria-label',n.reading);box.append(formula);d.append(box);
      d.addEventListener('toggle',()=>{if(d.open&&!formula.querySelector('math'))window.ReadableMath.ready().then(()=>{window.katex.render(n.formula,formula,{output:'mathml',displayMode:true,throwOnError:true,trust:false,strict:'error'});}).catch(()=>{formula.textContent=text('公式排版暂不可用，上方自然语言定义仍可阅读。','Math typesetting unavailable; the definition above remains available.');});});
      panel.append(d);
    }
    panel.append(section(text('不能据此判断','What this cannot establish'),n.boundary,'ro-limit'));
    const evidence=disclosure(text('数据来源、推导与对应案例','Sources, derivation & linked cases')),body=el('div'),list=el('ul',null,'ro-links');
    if(n.chapter_url){const li=el('li');li.append(link(text('阅读概念、推导与原报告','Read the concept, derivation and original report'),n.chapter_url));list.append(li);}
    if(n.target){const li=el('li');li.append(link(text(['radius','lane','bridge','cuts','routes','replay','api','review'].includes(n.id)?'打开第二例的对应回放':'打开对应数据或结果页面',['radius','lane','bridge','cuts','routes','replay','api','review'].includes(n.id)?'Open the second case in the linked replay':'Open the linked data or results'),n.target));list.append(li);}
    if(['radius','lane','bridge','cuts','routes','replay'].includes(n.id)){
      const li=el('li');li.append(link(text('保留反例：第一例与第三例','Retained counterexamples: first and third cases'),'/research/passing-network?lang='+root.dataset.language));list.append(li);
    }
    const li=el('li');li.append(link(text('对应实现／原始记录','Implementation / original record'),n.source_url),el('p',n.source,'ro-source'));list.append(li);body.append(list);
    if(!n.target&&!n.chapter_url)body.prepend(el('p',text('此节点尚无公开的对应实验或片段，不以相似页面替代验证。','No public experiment or clip is assigned to this node; a similar page is not a substitute for validation.'),'ro-empty'));
    evidence.append(body);panel.append(evidence);
    const related=el('section');related.append(el('h3',text('下一步阅读','Read next')));const links=el('div',null,'ro-related');n.related.forEach(id=>links.append(link(nodes.get(id).title,'#'+id)));related.append(links);panel.append(related);
    root.querySelectorAll('.ro-map [data-node]').forEach(a=>{if(a.dataset.node===n.id){a.setAttribute('aria-current','true');a.closest('.ro-branch').open=true;}else a.removeAttribute('aria-current');});
  }
  root.addEventListener('click',e=>{const a=e.target.closest('a[href^="#"]');if(!a)return;const id=a.getAttribute('href').slice(1);if(!nodes.has(id))return;e.preventDefault();history.pushState(null,'','#'+id);show();if(matchMedia('(max-width:900px)').matches){map.open=false;panel.scrollIntoView({block:'start'});}panel.querySelector('h2').focus({preventScroll:true});});
  addEventListener('hashchange',show);addEventListener('popstate',show);
  addEventListener('i18n:changed',e=>{if(e.detail.lang!==root.dataset.language){const u=new URL(location.href);u.searchParams.set('lang',e.detail.lang);location.replace(u);}});
  show();
})();
