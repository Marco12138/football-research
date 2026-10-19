/* Provider-specific mathematical definitions. No remote rendering dependency. */
(()=>{'use strict';
 const e=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;return n;};
 const definitions={
 statsbomb:{
 forward_pass_pct:['100','Σ 1(Δx ≥ 5)','Nₚ,xy','有效起终点传球；120×80供应商坐标，5不是米。失败传球保留。','Passes with valid endpoints; 120×80 provider units, not metres. Failed passes retained.'],
 passes_per_possession:['','Nₚ','Nᵤ','本队传球数除以本队控球回合数，单位次/回合。','Team passes per team possession, passes/possession.'],
 wide_entry_pct:['100','Nₑ,wide','Nₑ','成功传球/带球从x<80进入x≥80；边路y<80/3或y>160/3。','Completed pass/carry entries from x<80 to x≥80; wide y<80/3 or y>160/3.'],
 high_pressure_pct:['100','Σ 1(xpressure ≥ 80)','Npressure,xy','有位置的压力事件；不是整队防线高度。','Located pressure events; not team defensive-line height.'],
 defensive_height:['','Σ xdefensive','Ndefensive,xy','压迫、拦截与抢断动作的平均纵向位置，供应商坐标单位。','Mean x of pressure, interception and tackle events, in provider units.'],
 pressures_per_100_opp_passes:['100','Npressure','Nₚ,opp','每100次对手传球记录的压力事件数。','Recorded pressures per 100 opponent passes.'],
 shots_per_100_possessions:['100','Nshot','Nᵤ','本队射门/本队回合；次/100回合。','Team shots per 100 team possessions.'],
 xg_per_100_possessions:['100','Σ xGknown','Nᵤ','供应商已知xG之和；缺失xG不猜测，分母仍保留回合。','Sum of known provider xG; missing xG is not imputed, possessions remain in denominator.'],
 xg_per_shot:['','Σ xGknown','Nshot,known-xG','只对具有供应商xG的射门求均值。','Mean over shots with known provider xG only.'],
 completed_pass_pct:['100','Nₚ,complete','Nₚ','StatsBomb传球outcome为空计完成；失败传球保留在分母。','StatsBomb missing pass outcome denotes completion; failed passes remain in denominator.'],
 shots_conceded_per_100_opp_possessions:['100','Nshot,opp','Nᵤ,opp','被射门数/对手回合；不是因果防守评价。','Opponent shots per 100 opponent possessions; not causal defensive quality.'],
 xg_conceded_per_100_opp_possessions:['100','Σ xGknown,opp','Nᵤ,opp','对手已知xG/对手回合；不填补缺失xG。','Known opponent xG per 100 opponent possessions; missing xG not imputed.']},
 impect:{
 forward_pass:['100','Σ 1(x₁ > x₀)','Nₚ,xy','有效起终点PASS；失败传球保留。坐标105×68米，进攻向+x。','PASS events with valid endpoints, failures retained. 105×68 metres, attack towards +x.'],
 pass_length:['','Σ √[(x₁−x₀)²+(y₁−y₀)²]','Nₚ,xy','直线长度，米；不是逐帧球飞行距离。','Straight-line length in metres, not frame-by-frame ball travel.'],
 wide_entry:['100','Σ 1(x₀<17.5≤x₁ ∧ |y₁|≥20.4)','Σ 1(x₀<17.5≤x₁)','中心原点；进攻三区传球中外侧20%宽度的比例。','Centred origin; outer 20% bands among pass entries into the attacking third.'],
 high_regain:['100','Σ 1(xregain≥17.5)','Nregain','INTERCEPTION、LOOSE_BALL_REGAIN、GROUND_DUEL；不等同压力事件。','INTERCEPTION, LOOSE_BALL_REGAIN and GROUND_DUEL; not pressure events.'],
 regain_height:['','Σ (xregain+52.5)','Nregain','距本方底线的纵向位置，米；不是整队防线。','Longitudinal distance from own goal line, metres; not the team line.'],
 cross_share:['100','NLOW_CROSS + NHIGH_CROSS','Nₚ','供应商传中分类/所有PASS。','Provider cross classifications divided by all PASS events.'],
 provider_success:['100','Nresult=SUCCESS','Nₚ','IMPECT SUCCESS要求传至压力低于80的队友；NEUTRAL不计成功，不能与StatsBomb完成率混用。','IMPECT SUCCESS requires a recipient under pressure 80; NEUTRAL is not success. Not StatsBomb completion.'],
 shot_distance:['','Σ √[(52.5−xshot)²+yshot²]','Nshot,xy','射门点到球门中心的平均距离，米；不等同xG。','Mean shot distance to goal centre, metres; not xG.']},
 football_data:{
 shots_per_match:['','Nshot','Nmatch','每场射门，来源Football-Data比赛汇总。','Shots per match from Football-Data match totals.'],
 shots_against_per_match:['','Nshot,opp','Nmatch','每场被射门，不能与另一供应商事件数拼接。','Shots conceded per match; do not splice other-provider counts.'],
 on_target_pct:['100','Nshot,on-target','Nshot','射正占射门比例，不是进球概率。','Shots on target as a share of shots, not goal probability.'],
 goals_per_100_shots:['100','Ngoal','Nshot','每100次射门进球，不作反事实效率解释。','Goals per 100 shots, not counterfactual efficiency.']}
 };
 function mount(parent,source,key){
  if(!parent)return;parent.querySelectorAll(':scope > .metric-formula').forEach(n=>n.remove());
  const d=definitions[source]?.[key];if(!d)return;
  const en=window.currentLang?.()==='en', box=e('details');box.className='metric-formula';box.dataset.source=source;box.dataset.metric=key;
  box.append(e('summary',en?'Formula & denominator':'公式与分母'));
  const ns='http://www.w3.org/1998/Math/MathML',math=document.createElementNS(ns,'math');math.setAttribute('display','block');
  function node(tag,text){const n=document.createElementNS(ns,tag);if(text)n.textContent=text;return n;}
  if(d[0])math.append(node('mn',d[0]),node('mo','×'));
  const frac=node('mfrac');frac.append(node('mtext',d[1]),node('mtext',d[2]));math.append(frac);box.append(math);
  box.append(e('p',d[en?4:3]),e('small',en?'N denotes a count; Σ sums over the selected population. A zero denominator is unavailable, never zero.':'N表示计数，Σ对所选总体求和；分母为零标记不可用，不当作零值。'));
  parent.append(box);
 }
 window.TeamFormula={mount,definitions};
 addEventListener('i18n:changed',()=>document.querySelectorAll('.metric-formula').forEach(n=>{const p=n.parentNode,s=n.dataset.source,k=n.dataset.metric;mount(p,s,k);}));
})();
