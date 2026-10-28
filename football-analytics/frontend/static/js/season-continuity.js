/* A read-only result timeline; never fills absent match statistics. */
(() => {
  const root=document.getElementById('sc-content'); if(!root)return;
  const api='/api/football/research/team-style/continuity';
  let data,season='2024/25',metric='goals_for',selected=0,showPrior=true,points=[];
  const en=()=>window.currentLang?.()==='en';
  const t=(zh,eng)=>en()?eng:zh;
  const labels={goals_for:['进球','Goals for'],goals_against:['失球','Goals against'],goal_difference:['净胜球','Goal difference'],points:['比赛积分','Result points'],win_pct:['胜率','Win rate'],clean_sheet_pct:['零封率','Clean-sheet rate']};
  const missing={shots:['射门','Shots'],shots_against:['被射门','Shots against'],shots_on_target:['射正','Shots on target'],possession_pct:['控球率','Possession'],pass_completion_pct:['传球成功率','Pass completion'],crosses:['传中','Crosses'],xg:['预期进球','xG'],xg_against:['预期失球','xG against'],pressures:['压迫','Pressures'],recoveries:['夺回','Recoveries']};
  const label=k=>(labels[k]||missing[k]||[k,k])[en()?1:0];
  const fmt=v=>v===null||v===undefined?'—':Number(v).toFixed(2);
  const rows=()=>data.matches.filter(r=>season==='all'||r.season===season);
  function el(tag,text,parent=root,attrs={}){const n=document.createElement(tag);if(text!==null)n.textContent=text;for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);parent.append(n);return n;}
  function link(text,href,parent){return el('a',text,parent,{href});}
  function table(parent,heads,records){const wrap=el('div',null,parent,{class:'table-wrap'}),tab=el('table',null,wrap),hr=el('tr',null,el('thead',null,tab));heads.forEach(h=>el('th',h,hr,{scope:'col'}));const body=el('tbody',null,tab);records.forEach(r=>{const tr=el('tr',null,body);r.forEach(v=>el('td',String(v??'—'),tr));});return body;}
  function detail(title,parent=root){const d=el('details',null,parent);el('summary',title,d);return d;}
  function render(){
    if(!data)return;root.replaceChildren();
    document.getElementById('sc-nav').textContent=t('连续三季 · 基础结果','Three seasons · Results');
    el('h2',t('勒沃库森 · 连续三季结果','Leverkusen · Three-season results'));
    el('p',t('102场同来源赛果已接通。射门、控球、传球等逐场数据尚缺；这里展示结果变化，不据此认定打法或进攻效率。','102 same-source match results connected. Match-level shots, possession and passing remain unavailable. These are outcome trends, not evidence of playing style or attacking efficiency.'),root,{class:'sc-scope',id:'sc-status'});
    const tabs=el('div',null,root,{class:'sc-seasons',role:'group','aria-label':t('赛季','Season')});
    ['2023/24','2024/25','2025/26','all'].forEach(s=>{const b=el('button',s==='all'?t('三季','All seasons'):s,tabs,{'aria-pressed':String(season===s),'data-season':s});b.onclick=()=>{season=s;selected=0;render();};});
    const chosen=data.seasons.filter(s=>season==='all'||s.season===season),overview=el('div',null,root,{class:'sc-overview'});
    [[chosen.reduce((n,r)=>n+r.scored,0)+' / '+chosen.reduce((n,r)=>n+r.fixtures,0),t('有效比赛','Valid matches')],
     [chosen.map(r=>`${r.wins}/${r.draws}/${r.losses}`).join(' · '),t('胜 / 平 / 负（逐季）','W / D / L (by season)')],
     [chosen.map(r=>`${r.goals_for_total}:${r.goals_against_total}`).join(' · '),t('进球 : 失球（逐季）','GF : GA (by season)')],
     [chosen.map(r=>r.result_points_total).join(' · '),t('比赛积分（逐季）','Result points (by season)')]].forEach(([v,l])=>{const d=el('div',null,overview);el('strong',v,d);el('span',l,d);});
    const tools=el('div',null,root,{class:'sc-toolbar'}),lab=el('label',t('指标 ','Metric '),tools),sel=el('select',null,lab,{id:'sc-metric'});
    Object.keys(labels).forEach(k=>{const o=el('option',label(k),sel,{value:k});o.selected=k===metric;});sel.onchange=()=>{metric=sel.value;render();};
    const checklabel=el('label',null,tools),check=el('input',null,checklabel,{type:'checkbox',id:'sc-prior'});check.checked=showPrior;el('span',t('显示此前5场（不含本场）','Show prior 5 matches (excludes current)'),checklabel);check.onchange=()=>{showPrior=check.checked;draw();};
    const legend=el('div',null,root,{class:'sc-legend'});[[t('逐场','Match value'),'sc-dot'],[t('含本场5场均值','5-match mean including current'),''],[t('此前5场均值','Prior 5-match mean'),'sc-prior']].forEach(([l,c])=>{const s=el('span',null,legend);el('i',null,s,{class:c});el('span',l,s);});
    const canvas=el('canvas',null,root,{id:'sc-chart','aria-label':t('连续赛季逐场和滚动结果图','Match and rolling outcomes across seasons')});
    canvas.onclick=e=>{const x=e.clientX-canvas.getBoundingClientRect().left;selected=points.reduce((best,p,i)=>Math.abs(p.x-x)<Math.abs(points[best].x-x)?i:best,0);updateSelection();};
    el('p',t('横轴按比赛顺序等距排列。5场窗口不跨赛季；缺一场即不计算。此前线只使用更早日期，排除同日赛果。历史归档不能证明数据在当时已可获取。','Matches are equally spaced in chronological order. Five-match windows reset each season and require all five results. Prior values use earlier dates only, excluding same-day results. The archive does not prove historical availability.'),root,{class:'sc-boundary'});
    const controls=el('div',null,root,{class:'sc-controls'});
    const prev=el('button','‹',controls,{id:'sc-prev','aria-label':t('上一场','Previous match'),title:t('上一场','Previous match')});
    const slider=el('input',null,controls,{type:'range',id:'sc-match-range',min:0,max:rows().length-1,value:selected,'aria-label':t('比赛时间轴','Match timeline')});
    const next=el('button','›',controls,{id:'sc-next','aria-label':t('下一场','Next match'),title:t('下一场','Next match')});
    prev.onclick=()=>{selected=Math.max(0,selected-1);updateSelection();};next.onclick=()=>{selected=Math.min(rows().length-1,selected+1);updateSelection();};slider.oninput=()=>{selected=Number(slider.value);updateSelection();};
    el('div',null,root,{class:'sc-match',id:'sc-selected'});
    const formula=detail(t('指标公式与分母','Metric formula and denominator'));
    const expressions={goals_for:t('单场值＝本队进球数','Match value = team goals scored'),goals_against:t('单场值＝本队失球数','Match value = goals conceded'),goal_difference:t('净胜球＝进球数－失球数','Goal difference = goals scored minus goals conceded'),points:t('单场积分：胜3分，平1分，负0分','Match points: win 3, draw 1, loss 0'),win_pct:t('单场胜利记100%，否则记0%；再对有效比赛取平均','Record 100% for a win, otherwise 0%; average over valid matches'),clean_sheet_pct:t('单场没有失球记100%，否则记0%；再对有效比赛取平均','Record 100% for a clean sheet, otherwise 0%; average over valid matches')};
    el('p',expressions[metric],formula,{class:'sc-formula'});el('p','Rᵢ = (zᵢ + zᵢ₋₁ + zᵢ₋₂ + zᵢ₋₃ + zᵢ₋₄) / 5',formula,{class:'sc-formula'});
    el('p',t('GF/GA为本队进球/失球；𝟙为条件成立时取1。赛季均值 = Σzᵢ / 有效比赛数。胜率与零封率单位为%；其余滚动值分别为球/场或分/场。比赛积分不处理纪律扣分，不是官方积分榜。','GF/GA are team goals for/against; 𝟙 is an indicator. Season mean = Σzᵢ / valid matches. Win and clean-sheet rates use %; other rolling values use goals/match or points/match. Result points exclude disciplinary deductions and are not an official table.'),formula);
    const fixture=detail(t('逐场清单 · 保留失利、平局和零进球','Match ledger · Losses, draws and scoreless games retained'));
    const body=table(fixture,[t('日期','Date'),t('赛季','Season'),t('对手','Opponent'),t('主/客','Venue'),t('本队比分','Team score'),t('结果','Result')],[]);
    rows().forEach((r,i)=>{const tr=el('tr',null,body,{'data-sc-index':i});const td=el('td',null,tr),b=el('button',r.date,td,{class:'sc-row-button'});b.onclick=()=>{selected=i;updateSelection();document.getElementById('sc-chart').scrollIntoView({block:'center'});};[r.season,r.opponent,r.venue==='home'?t('主','Home'):t('客','Away'),`${r.goals_for} : ${r.goals_against}`,({W:t('胜','Win'),D:t('平','Draw'),L:t('负','Loss')})[r.result]||t('未知','Unknown')].forEach(v=>el('td',v,tr));});
    const cov=detail(t('字段覆盖与同来源联赛参照','Field coverage and same-source league reference'));
    table(cov,[t('字段','Field'),...data.seasons.map(r=>r.season)],[...Object.keys(labels),...Object.keys(missing)].map(k=>[label(k),...data.seasons.map(s=>`${data.field_coverage.find(f=>f.season===s.season&&f.field===k).valid_matches}/34`)]));
    el('p',t('缺失字段是未知，不是零。赛季官方总量不分摊成逐场记录。结果与打法分开；原事件指标、情境校正、反例均保留在下方。','Missing fields mean unknown, not zero. Official season totals are never spread over matches. Outcomes and style remain separate; existing event metrics, context adjustments and counterexamples are preserved below.'),cov);
    table(cov,[t('赛季','Season'),t('本队均值','Team mean'),t('其余17队均值','Other 17 teams mean'),t('联赛比分覆盖','League score coverage')],data.seasons.map(s=>[s.season,fmt(s.metrics[metric]),fmt(s.league_reference[metric]),`${s.league_coverage.valid_results}/306`]));
    el('p',t('联赛均值未经实力、比分或赛程调整，不是独有风格证据。2025/26有12条比分简写尚未核实，保留为空，因此不计算该季联赛均值或完整排名；不影响本队34场。','League averages are unadjusted for strength, score or schedule and do not establish distinctive style. Twelve 2025/26 shorthand scores remain unverified and null, so that season has no league reference or full ranking. All 34 Leverkusen scores are explicit.'),cov);
    const source=detail(t('来源、许可与尚缺的数据','Source, permission and remaining gaps'));
    el('p',`OpenFootball · CC0-1.0 · ${data.source_commit.slice(0,12)} · ${data.run_id}`,source);
    link(t('固定版本与许可','Pinned source and licence'),data.source_url+'/tree/'+data.source_commit,source);
    el('p',t('社区维护的历史赛程/比分，不是连续tracking或事件数据。供应商回修历史、原始发布时间和时区未知。德甲官方统计的自动化使用未获授权；football-data.org统计附加包的历史覆盖和账户权限也未确认。本轮未采购、未采集受限统计、未上传个人记录。','Community-maintained fixture/results archive, not tracking or event data. Revision history, initial publication times and timezone are unknown. Automated use of Bundesliga statistics is not authorised; historical coverage and entitlement for football-data.org statistics are unverified. No purchase, restricted-stat collection or personal-record upload was performed.'),source);
    const downloads=el('div',null,root,{class:'entry-actions',id:'sc-downloads'});
    [[en()?'report.en.md':'report.md',t('连续赛季报告','Continuity report')],['match_records.csv',t('102场 CSV','102 matches CSV')],['field_coverage.csv',t('字段覆盖','Field coverage')],['failures.csv',t('歧义记录','Ambiguity ledger')],['sources.json',t('许可与来源','Permission and sources')],['protocol.md',t('计算协议','Calculation protocol')]].forEach(([f,l])=>link(l,api+'/files/'+f,downloads));
    updateSelection();
  }
  function updateSelection(){
    const list=rows();selected=Math.min(selected,list.length-1);const r=list[selected],box=document.getElementById('sc-selected');box.replaceChildren();
    document.getElementById('sc-match-range').value=selected;document.getElementById('sc-prev').disabled=selected===0;document.getElementById('sc-next').disabled=selected===list.length-1;
    el('h3',`${r.date} · ${r.season} · ${r.venue==='home'?t('主场','Home'):t('客场','Away')} · ${r.opponent}`,box);
    el('p',`${t('本队','Leverkusen')} ${r.goals_for} : ${r.goals_against} · ${label(metric)} ${fmt(r[metric])} · ${t('含本场5场','Current 5')} ${fmt(r.rolling[metric])} · ${t('此前5场','Prior 5')} ${fmt(r.prior[metric])}`,box);
    link(t('原始结果出处','Original result source'),r.source_url,box);
    if(r.detail_match_id){const b=el('button',t('查看这场的旧事件片段','Open existing event evidence'),box,{id:'sc-event-link',class:'button secondary'});b.onclick=()=>{const s=document.getElementById('ts-match');if(![...s.options].some(o=>o.value===String(r.detail_match_id))){b.textContent=t('旧片段尚在加载，请稍后重试','Event evidence still loading; retry shortly');return;}s.value=String(r.detail_match_id);for(let p=s.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;s.dispatchEvent(new Event('change'));s.scrollIntoView({block:'center',behavior:'smooth'});};
      el('p',t('StatsBomb独立来源，只作片段导航，不并入上方结果指标。','Separately sourced StatsBomb evidence: navigation only, not merged into these metrics.'),box,{class:'sc-boundary'});
    }else el('p',t('该赛季无已接入事件坐标，不能提供真实事件切片动画。','No event coordinates connected for this season; a genuine event replay is unavailable.'),box,{class:'sc-boundary'});
    root.querySelectorAll('[data-sc-index]').forEach(n=>n.classList.toggle('sc-selected',Number(n.dataset.scIndex)===selected));draw();
  }
  function draw(){
    const c=document.getElementById('sc-chart');if(!c||!data)return;const list=rows(),w=c.clientWidth,h=c.clientHeight,dpr=devicePixelRatio||1;
    c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);const ctx=c.getContext('2d');ctx.scale(dpr,dpr);ctx.fillStyle='#fbfdfc';ctx.fillRect(0,0,w,h);
    const left=44,right=w-16,top=25,bottom=h-40,all=list.flatMap(r=>[r[metric],r.rolling[metric],showPrior?r.prior[metric]:null]).filter(v=>v!==null);
    const min=Math.min(0,...all),max=Math.max(1,...all),range=max-min||1;
    const x=i=>left+(right-left)*i/Math.max(1,list.length-1),y=v=>bottom-(v-min)/range*(bottom-top);
    ctx.font='12px system-ui';ctx.fillStyle='#556360';ctx.textAlign='right';
    for(let i=0;i<=4;i++){const v=min+range*i/4;ctx.strokeStyle='#e1e7e5';ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();ctx.fillText(v.toFixed(range>10?0:1),left-8,y(v)+4);}
    ctx.textAlign='left';ctx.fillText(metric.endsWith('pct')?'%':metric==='points'?t('分/场','points/match'):t('球/场','goals/match'),left,14);
    points=list.map((r,i)=>({x:x(i),y:y(r[metric])}));
    list.forEach((r,i)=>{if(i===0||r.season!==list[i-1].season){if(i){ctx.setLineDash([3,4]);ctx.strokeStyle='#7e8d89';ctx.beginPath();ctx.moveTo(x(i)-3,top);ctx.lineTo(x(i)-3,bottom);ctx.stroke();ctx.setLineDash([]);}ctx.fillStyle='#556360';ctx.fillText(r.season,Math.min(x(i),right-54),bottom+23);}});
    [['rolling','#9b3655',[]],...(showPrior?[['prior','#177d76',[5,3]]]:[])].forEach(([key,color,dash])=>{ctx.strokeStyle=color;ctx.lineWidth=2;ctx.setLineDash(dash);ctx.beginPath();let previous=null;list.forEach((r,i)=>{const v=r[key][metric];if(v===null){previous=null;return;}if(previous===r.season)ctx.lineTo(x(i),y(v));else ctx.moveTo(x(i),y(v));previous=r.season;});ctx.stroke();ctx.setLineDash([]);});
    points.forEach((p,i)=>{ctx.fillStyle=i===selected?'#12675f':'#87928f';ctx.beginPath();ctx.arc(p.x,p.y,i===selected?6:3,0,Math.PI*2);ctx.fill();});
    ctx.strokeStyle='#12675f';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(selected),top);ctx.lineTo(x(selected),bottom);ctx.stroke();
  }
  window.addEventListener('resize',draw);window.addEventListener('i18n:changed',render);
  fetch(api).then(r=>{if(!r.ok)throw Error(String(r.status));return r.json();}).then(d=>{data=d;render();}).catch(()=>{root.textContent=t('连续赛季数据暂不可用，原研究结果不受影响。','Season results unavailable; existing research remains unchanged.');});
})();
