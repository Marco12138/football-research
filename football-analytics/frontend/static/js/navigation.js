/* Native disclosure navigation: hover, click, focus, Escape and touch.
 * On narrow or short screens (same query as navigation.css) the groups sit behind one menu button and behave as an in-flow accordion. */
(() => {
  const groups=[...document.querySelectorAll('.nav-group')];
  const topbar=document.querySelector('.topbar'),toggle=document.querySelector('.nav-toggle'),nav=document.getElementById('primary-nav');
  const compact=window.matchMedia('(max-width: 820px), (max-width: 1100px) and (max-height: 500px)');
  let closeTimer,lastNavFocus=null;
  const menuOpen=()=>Boolean(toggle)&&compact.matches&&toggle.getAttribute('aria-expanded')==='true';
  function close(){groups.forEach(g=>{g.querySelector('button').setAttribute('aria-expanded','false');g.querySelector('.nav-panel').hidden=true;});}
  function setMenu(state,keepGroups){if(!toggle)return;toggle.setAttribute('aria-expanded',String(state));topbar.classList.toggle('nav-open',state);
    if(!state&&!keepGroups){close();lastNavFocus=null;}}
  function open(g){clearTimeout(closeTimer);close();if(compact.matches&&!menuOpen())setMenu(true);g.querySelector('button').setAttribute('aria-expanded','true');g.querySelector('.nav-panel').hidden=false;}
  groups.forEach(g=>{
    const button=g.querySelector('button');
    button.addEventListener('click',()=>{
      if(button.getAttribute('aria-expanded')==='true'){close();return;}
      // In the in-flow menu, collapsing a long panel above would push the tapped group off screen: keep it where the finger is.
      const before=menuOpen()?button.getBoundingClientRect().top:null;
      open(g);
      if(before!==null)window.scrollBy(0,button.getBoundingClientRect().top-before);
    });
    g.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'&&!compact.matches)open(g);});
    g.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse'&&!compact.matches)closeTimer=setTimeout(close,180);});
    g.addEventListener('focusin',()=>{if(document.activeElement!==button)open(g);});
    button.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();open(g);g.querySelector('a').focus();}});
  });
  // Escape: an open panel closes first and focus returns to its button; otherwise the compact menu closes and focus returns to the toggle.
  topbar?.addEventListener('keydown',e=>{
    if(e.key!=='Escape')return;
    const g=e.target.closest('.nav-group');
    if(g&&(!menuOpen()||g.querySelector('button').getAttribute('aria-expanded')==='true')){e.preventDefault();close();g.querySelector('button').focus();return;}
    if(menuOpen()&&e.target.closest('#primary-nav,.nav-toggle')){e.preventDefault();setMenu(false);toggle.focus();}
  });
  toggle?.addEventListener('click',()=>setMenu(!menuOpen()));
  // Close before the browser follows the link, so same-page #anchors land at the right offset and bfcache restores a closed menu.
  // Modified or non-primary clicks open a new tab and leave the visitor here, so the menu stays as it is.
  nav?.addEventListener('click',e=>{
    if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    if(menuOpen()&&e.target.closest('a'))setMenu(false);
  });
  // Leaving compact mode resets the menu but keeps an open panel (focus may be in it). Entering it restores focus only when the
  // nav still had it (Chrome blurs a newly display:none element first); otherwise no panel may stay open behind a closed menu.
  function onCompactChange(e){
    if(!e.matches){setMenu(false,true);return;}
    if(lastNavFocus?.isConnected&&(document.activeElement===document.body||nav.contains(document.activeElement))){setMenu(true);lastNavFocus.focus();}
    else close();
  }
  if(compact.addEventListener)compact.addEventListener('change',onCompactChange);else compact.addListener?.(onCompactChange);
  // Outside taps close desktop dropdowns only: collapsing the in-flow menu under a finger would move the page under the tap.
  document.addEventListener('pointerdown',e=>{if(!menuOpen()&&!e.target.closest('.nav-group'))close();if(!e.target.closest('#primary-nav'))lastNavFocus=null;});
  document.addEventListener('focusin',e=>{if(!menuOpen()&&!e.target.closest('.nav-group'))close();lastNavFocus=e.target.closest('#primary-nav')?e.target:null;});
  function links(){document.querySelectorAll('a[href^="/"]:not([href^="/api/"]):not([href^="/static/"])').forEach(a=>{
    const u=new URL(a.getAttribute('href'),location.origin);u.searchParams.set('lang',window.currentLang?.()||'zh-CN');a.href=u.pathname+u.search+u.hash;
    if(a.closest('.nav-panel')&&u.pathname===location.pathname&&!u.hash)a.setAttribute('aria-current','page');
  });}
  document.addEventListener('click',e=>{const a=e.target.closest('a[href^="/"]');if(a&&!a.href.includes('/api/'))links();});
  window.addEventListener('i18n:changed',links);document.addEventListener('DOMContentLoaded',links);links();
})();
