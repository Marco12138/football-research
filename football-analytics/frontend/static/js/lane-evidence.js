/* All future receiver labels stay behind the existing lock/reveal boundary. */
(() => {
  'use strict';
  const en=()=>new URLSearchParams(location.search).get('lang')==='en',t=(a,b)=>en()?b:a;
  const root='/api/football/research/passing-network',el=id=>document.getElementById('le-'+id);
  const f=n=>Number.isFinite(n)?n.toFixed(2):'—';
  const reasons={comparable:['可比较 · 待人工复核','Comparable · awaiting review'],ok:['有效','Available'],incomplete_positions:['位置不完整','Incomplete positions'],unknown_receiver:['接球者未知','Unknown receiver'],receiver_unavailable:['接球者位置不可用','Receiver unavailable'],carrier_separated:['球已离开起点球员','Ball separated from origin player'],ambiguous_control:['近球归属不明','Ambiguous near-ball control'],missing_ball:['球缺测','Missing ball'],ball_jump:['球坐标跳点','Ball-coordinate jump'],pre_action_gap:['动作前缺口超限','Excessive pre-event gap'],event_alignment_unconfirmed:['事件对齐未确认','Event alignment unconfirmed'],no_pass_in_frozen_evidence:['冻结证据中无传球，保留案例','No pass in frozen evidence; case retained']};
  const reason=s=>reasons[s]?t(...reasons[s]):s||'—';
  const flag=s=>({event_alignment_or_semantic_ambiguity:t('事件对齐或语义存在歧义','Event alignment or semantic ambiguity'),possession_proxy_interrupted:t('近球持球代理中断','Near-ball control proxy interrupted'),simultaneous_action_conflict:t('同时动作标签冲突','Simultaneous action-label conflict')})[s]||s;
  async function get(url,options){const r=await fetch(url,options),v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?v.detail:'Request failed');return v;}
  function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
  if(document.getElementById('pn-cases')){
    let data;
    function render(){const filter=document.getElementById('pn-filter').value;
      const cases=data.cases.filter(c=>filter==='all'||(filter==='counter'?c.comparisons.some(r=>r.counterexample_candidate):c.comparisons.some(r=>r.status!=='comparable')));
      document.getElementById('pn-cases').replaceChildren(...cases.map(c=>{const tr=node('tr','');
        const pass=c.comparisons.filter(r=>r.event_id).length,good=c.comparisons.filter(r=>r.status==='comparable').length,examples=c.comparisons.filter(r=>r.counterexample_candidate).length;
        for(const text of [`${c.match_id} · ${f(c.timestamp)}s · ${c.carrier_id}`,String(pass),String(good),String(examples)])tr.append(node('td',text));
        const td=node('td',''),a=node('a',t('回看片段','Open replay'));a.href=`/research/pressing-lab?lang=${en()?'en':'zh-CN'}&case_id=${c.case_id}&structure=1&lane=1`;td.append(a);tr.append(td);return tr;}));}
    get(root+'/artifacts/summary.json').then(v=>{data=v;document.getElementById('pn-summary').textContent=t(`${v.case_count}例 / ${v.match_count}场 · ${v.pass_evidence_count}条传球证据 · ${v.status_counts.comparable||0}条前帧可比较 · ${v.counterexample_candidates}条候选反例 · 全部待人工复核`,`${v.case_count} clips / ${v.match_count} games · ${v.pass_evidence_count} pass records · ${v.status_counts.comparable||0} comparable pre-event readings · ${v.counterexample_candidates} counterexample candidates · all pending review`);render();}).catch(e=>document.getElementById('pn-summary').textContent=e.message);
    document.getElementById('pn-filter').addEventListener('change',render);
  }
  let value,context,serial=0,reviewTick=0;
  const selected=()=>value?.comparisons.find(r=>r.comparison_id===el('event').value);
  const url=()=>`${root}/${context.run}/cases/${context.caseId}`;
  function reset(){serial++;reviewTick++;value=null;context=null;if(el('panel')){el('panel').hidden=true;el('review').reset();el('review-status').textContent=t('待人工复核','Awaiting human review');}}
  function render(){const r=selected();if(!r)return;reviewTick++;el('review').reset();el('save').disabled=false;el('review-status').textContent=t('待人工复核','Awaiting human review');
    el('context').textContent=`${value.match_id} · ${value.case_id} · revision ${value.revision} · ${value.version} · ${value.comparison_sha256.slice(0,12)}`;
    el('status').textContent=reason(r.status)+(r.counterexample_candidate?t(' · 存在邻近且记录传出的候选反例，并非已证实封堵失败',' · Proximity-plus-recorded-pass candidate, not proven failed defending'):'');
    const cards=[];
    for(const [key,zh,eng] of [['origin','起点读数','Origin reading'],['pre_action','严格传球前帧','Strictly pre-pass frame']]){const a=r[key],l=a?.lane,n=node('div','');n.append(node('h3',t(zh,eng)),node('strong',l?f(l.clearance_m)+' m':'—'),node('p',l?t(`线路净空 · 接应点净空 ${f(l.receiver_clearance_m)}m`,`Lane clearance · receiver clearance ${f(l.receiver_clearance_m)}m`):reason(a?.status||r.status)),node('p',a?`${f(a.timestamp)}s · ${reason(a.status)}`:'—'));cards.push(n);}
    const actual=node('div','');actual.append(node('h3',t('原始事件记录','Provider event')),node('strong',r.event_type==='PASS'?t('传球','PASS'):r.event_type||'—'),node('p',r.event_id?`${r.event_id} · ${f(r.event_time)}s → ${r.receiver_id||t('未知','unknown')}`:reason(r.status)),node('p',t('结果：','Outcome: ')+(r.outcome&&r.outcome!=='unknown'?r.outcome:t('未知','unknown'))));cards.push(actual);el('readings').replaceChildren(...cards);
    el('jumps').replaceChildren();for(const [time,zh,eng] of [[r.origin?.timestamp,'起点','Origin'],[r.pre_action?.timestamp,'传球前一帧','Pre-pass frame'],[r.event_time,'动作时刻','Event time']]){if(!Number.isFinite(time))continue;const b=node('button',t(zh,eng));b.type='button';b.addEventListener('click',()=>context.jump(time,r.receiver_id));el('jumps').append(b);}
    const action=({pass:t('传球','pass'),carry:t('推进代理','carry proxy'),other:t('其他动作','other'),unknown:t('无法判断','unknown'),no_action:t('无动作','no action')})[value.original_label.action]||value.original_label.action;
    el('origin-note').textContent=t(`动作前帧差 ${f(r.pre_action_lag_seconds)}秒。原第一动作标签：${action}；${value.original_label.reasons?.map(flag).join(' / ')||'无附加歧义'}。事件落点不等于意图落点，无同步视频。`,`Pre-event lag ${f(r.pre_action_lag_seconds)}s. Original first-action label: ${action}; ${value.original_label.reasons?.map(flag).join(' / ')||'no additional flags'}. Event endpoints are not intended targets; no synchronized video.`);
    el('time').min=context.frames[0].timestamp;el('time').max=context.frames.at(-1).timestamp;el('time').value=r.event_time??value.origin_time;
    el('review').hidden=value.read_only;el('public').hidden=!value.read_only;
  }
  async function load(c){reset();context=c;const s=serial;el('panel').hidden=false;el('status').textContent=t('正在读取传球对照…','Loading pass evidence…');
    try{const v=await get(`${url()}/comparison?judgment_id=${c.receipt}`);if(s!==serial)return;value=v;el('event').replaceChildren(...v.comparisons.map(r=>new Option(r.event_id?`${f(r.event_time)}s · ${r.event_type} → ${r.receiver_id||'?'}`:reason(r.status),r.comparison_id)));render();}
    catch(e){if(s===serial)el('status').textContent=e.message;}}
  async function status(){if(!value||value.read_only||!el('reviewer').value)return;const s=serial,check=++reviewTick,reviewer=el('reviewer').value,id=selected().comparison_id;
    try{const r=await get(`${url()}/reviews?judgment_id=${context.receipt}&reviewer_id=${encodeURIComponent(reviewer)}`);if(s!==serial||check!==reviewTick||reviewer!==el('reviewer').value||selected().comparison_id!==id)return;const own=r.own_reviews.find(v=>v.comparison_id===id);el('save').disabled=!!own;el('review-status').textContent=own?t('此事件初次意见已保存，不覆盖','First review saved for this event; not overwritten'):t('待人工复核','Awaiting human review');}catch(e){if(s===serial&&check===reviewTick)el('review-status').textContent=e.message;}}
  if(el('panel')){el('event').addEventListener('change',render);el('reviewer').addEventListener('change',status);el('review').addEventListener('submit',async e=>{e.preventDefault();if(!value)return;const s=serial;reviewTick++;el('save').disabled=true;
    try{await get(url()+'/reviews',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({judgment_id:context.receipt,comparison_sha256:value.comparison_sha256,comparison_id:selected().comparison_id,reviewer_id:el('reviewer').value,alignment_clear:el('alignment').value,proximity_useful:el('useful').value,counterexample:el('counter').value,evidence_time:Number(el('time').value),notes:el('notes').value})});if(s===serial)el('review-status').textContent=t('已保存，仅本地；未改变旧模型门槛','Saved locally only; previous model gates unchanged');}catch(error){if(s===serial){el('save').disabled=false;el('review-status').textContent=error.message;}}});}
  window.LaneEvidence={load,reset};
  window.addEventListener('i18n:changed',()=>location.reload());
})();
