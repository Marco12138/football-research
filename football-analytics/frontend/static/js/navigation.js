/* Native disclosure navigation: hover, click, focus, Escape and touch. */
(() => {
  const groups=[...document.querySelectorAll('.nav-group')];
  let closeTimer;
  function close(){groups.forEach(g=>{g.querySelector('button').setAttribute('aria-expanded','false');g.querySelector('.nav-panel').hidden=true;});}
  function open(g){clearTimeout(closeTimer);close();g.querySelector('button').setAttribute('aria-expanded','true');g.querySelector('.nav-panel').hidden=false;}
  groups.forEach(g=>{
    const button=g.querySelector('button');
    button.addEventListener('click',()=>button.getAttribute('aria-expanded')==='true'?close():open(g));
    g.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse')open(g);});
    g.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse')closeTimer=setTimeout(close,180);});
    g.addEventListener('focusin',()=>{if(document.activeElement!==button)open(g);});
    button.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();open(g);g.querySelector('a').focus();}});
    g.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();close();button.focus();}});
  });
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('.nav-group'))close();});
  document.addEventListener('focusin',e=>{if(!e.target.closest('.nav-group'))close();});
  function links(){document.querySelectorAll('a[href^="/"]:not([href^="/api/"]):not([href^="/static/"])').forEach(a=>{
    const u=new URL(a.getAttribute('href'),location.origin);u.searchParams.set('lang',window.currentLang?.()||'zh-CN');a.href=u.pathname+u.search+u.hash;
    if(a.closest('.nav-panel')&&u.pathname===location.pathname&&!u.hash)a.setAttribute('aria-current','page');
  });}
  document.addEventListener('click',e=>{const a=e.target.closest('a[href^="/"]');if(a&&!a.href.includes('/api/'))links();});
  window.addEventListener('i18n:changed',links);document.addEventListener('DOMContentLoaded',links);links();
})();
