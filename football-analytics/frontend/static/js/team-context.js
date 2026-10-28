/* Additive, source-separated comparisons. Shared playback remains in team-style.js. */
(()=>{'use strict';
 const $=id=>document.getElementById(id), api='/api/football/research/team-style/context';
 const tiers={unknown:'历史不足',lower:'较低',middle:'中间',higher:'较高'};
 const splits={development:'前22场',temporal_holdout:'后12场'};
 const f=(x,n=2)=>x==null?'不可估计':Number(x).toFixed(n);
 const pct=x=>f(x*100,1)+'%';
 const el=(tag,text,cls)=>{const v=document.createElement(tag);if(text!=null)v.textContent=text;if(cls)v.className=cls;return v;};
 const interpretations={
  forward_pass_pct:'看传球的纵向推进量；横传与回传保留，不把向前自动当作好选择。',
  passes_per_possession:'看整段回合如何连续传递，以及短回合怎样结束。',
  wide_entry_pct:'看进入进攻三区的落点在边路还是中路；淡色区域为边路参照。',
  high_pressure_pct:'看压力事件发生在前场还是中后场，不等同整队压迫高度。',
  defensive_height:'看被记录的压迫、拦截或抢断位置，不推断所有队员防线。',
  pressures_per_100_opp_passes:'看对手传递回合中有哪些本队压力事件；没有记录不等于没有逼抢。',
  shots_per_100_possessions:'看一次传递回合是否以射门推进；无射门回合也完整保留。',
  xg_per_100_possessions:'看回合射门累积的供应商xG，与没有射门的回合对照。',
  xg_per_shot:'看供应商对这次射门的xG估计；0.1仅是案例分组界线。',
  completed_pass_pct:'看相同事件坐标语言下，成功和失败传球怎样发生。',
  shots_conceded_per_100_opp_possessions:'看对手传递怎样形成射门；另保留没有形成射门的回合。',
  xg_conceded_per_100_opp_possessions:'看对手回合的射门机会量；没有射门也作为零xG对照保留。'
 };
 let data;
 function league(){
  const metric=$('tc-league-metric').value,body=$('tc-league-body');body.replaceChildren();
  window.TeamFormula?.mount($('tc-league-formula'),'football_data',metric);
  for(const r of data.league.filter(r=>r.metric===metric)){
   const tr=el('tr');if(r.team===data.team)tr.className='tc-team';
   [r.team,f(r.raw_a),f(r.standardized_a),f(r.standardized_b),pct(r.reference_coverage)].forEach(v=>tr.append(el('td',v)));body.append(tr);
  }
 }
 function examples(){
  const key=$('tc-feature').value,feature=data.features.find(r=>r.metric===key);
  $('tc-feature-note').textContent=interpretations[key];
  for(const [role,title] of [['a',feature.roles[0]],['b',feature.roles[1]]]){
   $('tc-'+role+'-title').textContent=title;
   const box=$('tc-'+role);box.replaceChildren();
   const rows=data.examples.filter(r=>r.metric===key&&r.role===role);
   for(const c of rows){
    const b=el('button',null,'ts-case');b.dataset.caseId=c.case_id;b.dataset.feature=key;b.dataset.role=role;b.setAttribute('aria-pressed','false');
    b.append(el('strong',`${c.minute}:${String(c.second).padStart(2,'0')} · ${c.player||'回合起点'}`),
     el('small',`${c.match.date} · ${c.opponent_strength.team} · ${splits[c.match.split]}`),
     el('small',c.measurement),el('small',`赛前对手：${tiers[c.opponent_strength.tier]} · 依据${c.opponent_strength.prior_games}场历史`));
    b.onclick=()=>dispatchEvent(new CustomEvent('teamstyle:feature',{detail:{caseId:c.case_id}}));box.append(b);
   }
   if(!rows.length)box.append(el('p','当前层没有合格片段，不补造案例。'));
  }
 }
 let pendingFeature=null;
 function selectFeature(key){if(!data){pendingFeature=key;return;}if(!data.features.some(f=>f.metric===key))return;$('tc-feature').value=key;examples();window.ResearchSections.reveal('tc-features');$('tc-features').scrollIntoView({block:'start',behavior:'smooth'});}
 addEventListener('teamstyle:select-feature',e=>selectFeature(e.detail.metric));
 async function init(){
  const r=await fetch(api);if(!r.ok)throw Error('情境比较加载失败：'+r.status);data=await r.json();
  const cov=data.coverage;
  $('tc-coverage').textContent=`${cov.league_matches}场联赛 · ${cov.league_teams}队 · ${cov.joined_scores}/34比分连接一致 · ${cov.examples}个案例位置 / ${cov.unique_slices}段不同切片`;
  const crossing=data.context.filter(r=>r.interval&&r.interval[0]<=0&&r.interval[1]>=0).length;
  $('tc-conclusion').textContent=`${crossing}/12项变化区间包含零：目前无法区分真实前后变化与比赛波动，也不能据此证明打法相同。两个来源射门数仅${cov.same_shot_count}/34场一致，联赛参照与事件分析分开计算。`;
  for(const r of data.league.filter(r=>r.team===data.team)){
   $('tc-league-metric').append(new Option(r.label,r.metric));
   const v=el('div',null,'tc-stat');v.append(el('span',r.label),el('strong',f(r.standardized_a)),el('small',`其余17队 ${f(r.standardized_b)} ${r.unit}`),el('small',`差值 ${f(r.difference)}；95%区间 ${r.interval?.map(x=>f(x)).join(' 至 ')||'不可估计'}`),el('small',`参考覆盖${pct(r.reference_coverage)} · 有效抽样${r.valid_bootstrap}/1000`));window.TeamFormula?.mount(v,'football_data',r.metric);$('tc-highlights').append(v);
  }
  for(const r of data.context){
   const tr=el('tr'),td=el('td'),unit=r.unit==='%'?'百分点':r.unit,a=el('a',`${r.label} · ${unit} ↗`);a.href='#tc-features';a.onclick=e=>{e.preventDefault();selectFeature(r.metric);};td.append(a);tr.append(td);
   [f(r.raw_a==null||r.raw_b==null?null:r.raw_a-r.raw_b),f(r.difference),r.interval?.map(x=>f(x)).join(' 至 ')||'不可估计',pct(r.reference_coverage),`${r.valid_bootstrap}/1000`].forEach(v=>tr.append(el('td',v)));$('tc-context-body').append(tr);
  }
  for(const r of data.strengths){const tr=el('tr');[`${r.date} · ${r.team}`,r.prior_games,f(r.shrunk_ppg,3),tiers[r.tier],r.latest_input_date||'无历史'].forEach(v=>tr.append(el('td',v)));$('tc-strength-body').append(tr);}
  for(const f of data.features)$('tc-feature').append(new Option(f.label,f.metric));
  league();examples();$('tc-league-metric').onchange=league;$('tc-feature').onchange=examples;
  const requested=pendingFeature||$('tc-feature').dataset.requestedMetric;
  if(requested){selectFeature(requested);pendingFeature=null;delete $('tc-feature').dataset.requestedMetric;}
  const id=new URLSearchParams(location.search).get('feature_case'),chosen=data.examples.find(c=>c.case_id===id);
  if(chosen){$('tc-feature').value=chosen.metric;examples();}
 }
 init().catch(e=>{$('tc-coverage').textContent=e.message;$('tc-coverage').setAttribute('role','alert');});
})();
