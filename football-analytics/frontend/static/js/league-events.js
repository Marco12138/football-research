/* Read-only, source-isolated league insights. Existing replay remains unchanged. */
(()=>{'use strict';
 const $=id=>document.getElementById(id),f=x=>x==null?'不可估计':Number(x).toFixed(2),pct=x=>f(x*100)+'%';
 const el=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;return e;};
 const definitions={forward_pass:'有效起终点PASS中终点纵坐标大于起点的比例，保留失败传球。',pass_length:'全部有效起终点PASS的平均直线长度，单位米；不是连续球飞行距离。',wide_entry:'进入进攻三区的传球中，终点位于外侧各20%宽度的比例；不是所有推进方式。',high_regain:'拦截、自由球夺回与地面对抗赢球事件中，发生于进攻三区的比例；不是逼抢频率。',regain_height:'夺回事件距本方底线的平均纵向位置；不是整队防线高度。',cross_share:'LOW_CROSS/HIGH_CROSS占PASS比例；供应商事件分类。',provider_success:'IMPECT SUCCESS要求到达压力低于80的队友；NEUTRAL、FAIL和缺失均不计成功，不等同StatsBomb完成率。',shot_distance:'射门起点到球门中心的平均距离；不等同xG或射门决策质量。'};
 let data;
 function render(){
  const r=data.comparisons.find(r=>r.metric===$('le-metric').value), unit=r.unit==='%'?'百分点':r.unit;
  $('le-definition').textContent=definitions[r.metric];
  $('le-reading').textContent=`${r.label}：共同情境中本队${f(r.standardized_a)}${r.unit}，其余17队${f(r.standardized_b)}${r.unit}。${r.direction_status==='descriptive_consistent'?'两个时期方向一致且支持量达到预设展示条件；仍是描述性特征，不等于球队独有。':'时期方向或共同支持量未满足预设条件，暂不标成稳定特征。'}`;
  $('le-comparison').replaceChildren();
  for(const [label,a,b,d,c] of [['全季原始',r.raw_a,r.raw_b,r.raw_a-r.raw_b,null],['全季情境校正',r.standardized_a,r.standardized_b,r.difference,r.reference_coverage],...Object.entries(r.periods).map(([k,v])=>[k==='early'?'前22轮日期段':'后12轮日期段',v.standardized_a,v.standardized_b,v.difference,v.reference_coverage])]){
   const tr=document.createElement('tr');[label,f(a)+r.unit,f(b)+r.unit,f(d)+unit,c==null?'全部':pct(c)].forEach(x=>tr.append(el('td',x)));$('le-comparison').append(tr);
  }
  const en=window.currentLang?.()==='en';
  $('le-uncertainty').textContent=en?`Legacy run: conditional resampling range ${r.interval?.map(f).join(' to ')||'unavailable'} ${r.unit==='%'?'pp':'m'}; ${r.valid_bootstrap}/1000 draws retained. Missing-cell draws were excluded: this is not an established unconditional 95% confidence interval. Early/late support differs (${pct(r.periods.early.reference_coverage)} / ${pct(r.periods.late.reference_coverage)}). Observed differences remain descriptive, not independent team style.`:`历史批次：条件重采样范围 ${r.interval?.map(f).join(' 至 ')||'不可估计'} ${unit}，${r.valid_bootstrap}/1000次保留。缺格抽样被排除，不能当作已验证的无条件95%置信区间。前后期支持不同（${pct(r.periods.early.reference_coverage)} / ${pct(r.periods.late.reference_coverage)}）。观察差异仍保留，不代表独立于实力的球队风格。`;
  window.TeamFormula?.mount($('le-formula'),'impect',r.metric);
  $('le-teams').replaceChildren();
  for(const t of data.teams.filter(t=>t.metric===r.metric)){
   const tr=document.createElement('tr');if(t.team===data.team)tr.className='tc-team';[t.team,f(t.value)+t.unit,f(t.denominator),t.matches].forEach(x=>tr.append(el('td',x)));$('le-teams').append(tr);
  }
 }
 fetch('/api/football/research/team-style/league-events').then(async r=>{if(!r.ok)throw Error('数据暂不可用：'+r.status);return r.json();}).then(d=>{
  data=d;$('le-status').textContent=`已核验 ${d.coverage.matches}场 · ${d.coverage.teams}队各34场 · ${d.coverage.events.toLocaleString()}条事件 · 仅IMPECT口径`;
  for(const r of d.comparisons)$('le-metric').append(new Option(`${r.kind} · ${r.label}`,r.metric));
  for(const s of d.available_sources){const tr=document.createElement('tr');[s.source,s.season,s.matches==null?'本轮未下载':`${s.matches}场 / ${s.complete_teams}队完整`,s.status].forEach(x=>tr.append(el('td',x)));$('le-sources').append(tr);}
  render();$('le-metric').onchange=render;
 }).catch(e=>{$('le-status').textContent=e.message;$('le-status').setAttribute('role','alert');});
 addEventListener('i18n:changed',()=>{if(data)render();});
})();
