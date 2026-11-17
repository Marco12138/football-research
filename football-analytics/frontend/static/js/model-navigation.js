/* Concept-first entry labels follow the same language switch on every existing page. */
(() => {
  const labels={
    '':['概念、公式与阅读路线','Concepts, formulas & reading path'],
    'strong-baseline':['强运动学基线','Strong kinematic baseline'],
    'target-dynamics':['目标动力学','Target dynamics'],
    'parameter-diagnostics':['参数与环境诊断','Parameter & environment diagnostics'],
    'temporal-response':['时间响应实验','Temporal response'],
    'residual-crossfit':['残差与交叉拟合','Residuals & cross-fitting'],
    'directional-errors':['轨迹与方向误差','Trajectory & directional errors'],
    'clock-audit':['数据时钟审计','Data clock audit'],
    'passing-network':['接应网络与逼抢结构','Passing networks & pressing structure']
  };
  function update(){const lang=window.currentLang?.()||'zh-CN';document.querySelectorAll('[data-nav-zh]').forEach(n=>n.textContent=n.dataset[lang==='en'?'navEn':'navZh']);document.querySelectorAll('#nav-model a').forEach(a=>{const url=new URL(a.href),label=url.pathname==='/research/models'?labels[url.searchParams.get('chapter')||'']:null;if(label)(a.querySelector('.nav-title')||a).textContent=label[lang==='en'?1:0];url.searchParams.set('lang',lang);a.href=url.pathname+url.search+url.hash;});}
  window.addEventListener('i18n:changed',update);document.addEventListener('DOMContentLoaded',update);
})();
