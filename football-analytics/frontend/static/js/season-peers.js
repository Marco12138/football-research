/* Fixed-support season comparisons, separated from frozen legacy estimates. */
(()=>{'use strict';
 const root=document.getElementById('sp-content'),api='/api/football/research/team-style/season-peers';
 const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
 const f=x=>x==null?'—':Number(x).toFixed(2),pct=x=>f(100*x)+'%';
 const english={forward_pass:'Forward-pass share',pass_length:'Mean pass length',wide_entry:'Wide third-entry share',high_regain:'High-regain share',regain_height:'Mean regain location',cross_share:'Cross share',provider_success:'Provider pass success',shot_distance:'Mean shot distance'};
 let data,key='forward_pass';
 function render(){
  if(!data)return;const en=window.currentLang?.()==='en',t=(zh,eng)=>en?eng:zh;
  const r=data.comparisons.find(x=>x.metric===key),unit=r.unit==='%'?t('百分点','pp'):t('米','m'),a=r.periods.all;
  root.replaceChildren();root.removeAttribute('role');
  root.append(el('h2',t('赛前同档 · 固定情境对照','Prematch peers · fixed-context comparison')),
    el('p',t('新批次 '+data.run_id+' · IMPECT · 仅2023/24赛季，不是长期或因果画像。','New run '+data.run_id+' · IMPECT · 2023/24 season only, not longitudinal or causal.')));
  const b=data.balance,scope=el('p',t(`本队${b[0].team_matches}场、对照${b[1].team_matches}队场。双方均须在赛前已有至少5场历史、收缩积分率≥1.8；不按最终排名选队。对照为分母加权，不是各队等权。`,`Target ${b[0].team_matches} matches; peers ${b[1].team_matches} team-matches. Both require ≥5 prior games and prematch shrunk points/game ≥1.8. No final-rank selection. Exposure-weighted, not equal-team averages.`));root.append(scope);
  const toolbar=el('div');toolbar.className='sp-toolbar';const label=el('label',t('比较指标 ','Metric ')),select=el('select');select.id='sp-metric';select.setAttribute('aria-label',t('同档比较指标','Peer comparison metric'));
  for(const row of data.comparisons)select.append(new Option(en?english[row.metric]:row.label,row.metric));select.value=key;select.onchange=()=>{key=select.value;render();};label.append(select);toolbar.append(label);root.append(toolbar);
  const formula=el('div');root.append(formula);window.TeamFormula.mount(formula,'impect',key);
  const status=el('p');status.className='sp-status';status.id='sp-status';
  status.textContent=t(`观察差值：${f(a.difference)} ${unit}。参考覆盖${pct(r.reference_coverage)}；${r.cells.length}/6个情境保留。${r.status==='insufficient'?'共同支持不足，不能估计。':r.status==='restricted_support'?'这是受限情境的描述，不代表全部赛季。':'达到预设支持提示，但不构成独特风格证据。'}`,`Observed difference: ${f(a.difference)} ${unit}. Reference coverage ${pct(r.reference_coverage)}; ${r.cells.length}/6 contexts retained. ${r.status==='insufficient'?'Insufficient common support.':r.status==='restricted_support'?'Restricted-context description, not the full season.':'Support rule met, not evidence of unique style.'}`);root.append(status);
  function table(head,rows){const wrap=el('div');wrap.className='table-wrap';const table=el('table'),thead=el('thead'),tr=el('tr'),body=el('tbody');head.forEach(v=>tr.append(el('th',v)));thead.append(tr);rows.forEach(row=>{const tr=el('tr');row.forEach(v=>tr.append(el('td',v)));body.append(tr);});table.append(thead,body);wrap.append(table);return wrap;}
  root.append(table([t('时期','Period'),t('本队','Target'),t('同档对照','Peers'),t('差值','Difference'),t('两臂暴露覆盖','Arm exposure coverage')],
    Object.entries(r.periods).map(([p,v])=>[({all:t('全季合格总体','Eligible season'),early:t('前期','Early'),late:t('后期','Late')})[p],f(v.target),f(v.peer),f(v.difference)+' '+unit,v.exposure_coverage.map(pct).join(' / ')])));
  const q=r.conditional_match_weight_range,o=r.ordinary_bootstrap_audit;
  root.append(el('p',t(`条件95%整场重加权范围：${q?.range.map(f).join(' 至 ')||'不可估计'} ${unit}。${q?.valid||0}/${q?.draws||0}次有效；这是条件敏感性范围，不是经校准的频率学95%置信区间。`,`Conditional 95% match-reweighting range: ${q?.range.map(f).join(' to ')||'unavailable'} ${unit}. ${q?.valid||0}/${q?.draws||0} valid. This is a conditional sensitivity range, not a calibrated frequentist 95% confidence interval.`)),
    el('p',t(`普通整场重采样范围：${o?.range.map(f).join(' 至 ')||'不可估计'} ${unit}；失效率：${o?pct(o.failure_rate):'不可估计'}。两期严格复用同一情境集合与前期权重；正权重不补造稀缺情境。`,`Ordinary match-bootstrap range: ${o?.range.map(f).join(' to ')||'unavailable'} ${unit}; failure rate: ${o?pct(o.failure_rate):'unavailable'}. Both periods reuse the same support and early-period weights; positive weights do not create missing contexts.`)));
  const cross=q&&o&&((q.range[0]<=0&&q.range[1]>=0)!==(o.range[0]<=0&&o.range[1]>=0));
  if(cross)root.append(el('p',t('区间方法敏感：两种范围是否包含零并不一致。不能选取较有利的方法宣布差异成立。','Interval-method sensitivity: the two ranges disagree on inclusion of zero. Do not choose the more favourable method to declare a finding.')));
  root.append(el('p',t(`合成诊断覆盖率：完整支持${pct(data.synthetic_audit[0].empirical_coverage)}、稀疏支持${pct(data.synthetic_audit[1].empirical_coverage)}（各200组）。未据此证明真实比赛95%覆盖率，也未按结果调参。`,`Synthetic coverage diagnostic: complete ${pct(data.synthetic_audit[0].empirical_coverage)}, sparse ${pct(data.synthetic_audit[1].empirical_coverage)} (200 datasets each). This does not establish 95% coverage for real matches; no result-driven tuning.`)));
  const details=el('details'),sum=el('summary',t('共同支持、排除格与估计公式','Support, excluded cells & estimator'));details.append(sum);
  details.append(el('p','Mₐ = Σc∈C w꜀ · s · (Σm nₐ,mc)/(Σm dₐ,mc); Δ = Mₐ − Mᵦ; w꜀ = R꜀/Σc∈C R꜀.'),
    el('p',t('n、d为指标分子分母，s为100或1；R为前期合格对照分母。C只由双方、两期每格至少3场正分母比赛确定。','n/d are metric numerator/denominator; s is 100 or 1. R is early eligible-peer exposure. C requires ≥3 positive-denominator matches in both arms and both periods.')),
    table([t('情境','Context'),t('保留','Included'),t('本队前/后','Target early/late'),t('对照前/后','Peer early/late')],r.support.map(c=>[c.cell,c.included?t('是','Yes'):t('否：至少一组不足3场','No: a group has <3 matches'),`${c.target_early_matches} / ${c.target_late_matches}`,`${c.peer_early_matches} / ${c.peer_late_matches}`])));root.append(details);
  const balance=el('details');balance.append(el('summary',t('剩余差异与同档球队名单','Remaining imbalance & peer teams')),
    el('p',t(`赛前本队积分率均值：${f(b[0].own_prior_mean)} vs ${f(b[1].own_prior_mean)}；对手均值：${f(b[0].opponent_prior_mean)} vs ${f(b[1].opponent_prior_mean)}。同档不等于同实力，本批次没有控制对手强度、红牌与阵容。`,`Own prematch points/game: ${f(b[0].own_prior_mean)} vs ${f(b[1].own_prior_mean)}; opponents: ${f(b[0].opponent_prior_mean)} vs ${f(b[1].opponent_prior_mean)}. Tier matching does not equalize ability; opponent strength, red cards and lineups remain unadjusted.`)),el('p',b[1].teams.join(' · ')));root.append(balance);
  const links=el('div');links.className='entry-actions';for(const [file,title]of [[en?'report.en.md':'report.md',t('新批次报告','New-run report')],['comparisons.csv',t('八项完整结果','All eight comparisons')],['eligibility.csv',t('资格与排除记录','Eligibility & exclusions')],['support.csv',t('支持审计','Support audit')],['protocol.md',t('冻结协议','Frozen protocol')]]){const link=el('a',title);link.href=api+'/files/'+file;links.append(link);}root.append(links);
  root.append(el('p',t('旧结果、反例和逐特征动画均保留；下方StatsBomb切片只解释同类概念，不冒充IMPECT原始证据。八项均为探索性描述，无多重比较确认。','Legacy results, counterexamples and feature animations are retained. StatsBomb clips illustrate concepts, not IMPECT-native evidence. All eight comparisons are exploratory, with no multiplicity-adjusted discoveries.')));
 }
 fetch(api).then(async r=>{if(!r.ok)throw Error('Peer data unavailable: '+r.status);return r.json();}).then(d=>{data=d;render();}).catch(e=>{root.textContent=e.message;});
 addEventListener('i18n:changed',render);
})();
