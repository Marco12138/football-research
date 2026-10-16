/* Practice-only summaries. No inference from a handful of previously seen cases. */
export function personalComparison(evidence,selected){
  const ids=evidence.options.map(o=>o.id);
  if(!ids.includes(selected)&&!['hold','uncertain'].includes(selected))throw Error('选择不属于当前题目。');
  const scored=evidence.status==='comparable'&&ids.includes(selected);
  return {...evidence,selected_id:selected,scored,agreement:scored?selected===evidence.actual_player_id:null};
}
export function roundOrder(ids, seed, size=5){
  const result=[...ids].sort();let x=seed>>>0;
  const random=()=>{x=(Math.imul(1664525,x)+1013904223)>>>0;return x/4294967296;};
  for(let i=result.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[result[i],result[j]]=[result[j],result[i]];}
  return result.slice(0,size);
}
export function scoreboard(records){
  const scored=records.filter(r=>r.result.scored),n=scored.length;
  const rows=[{id:'player',label:'你的选择',value:n?scored.reduce((s,r)=>s+Number(r.result.agreement),0)/n:null}];
  for(const id of ['lane_clearance_m','receiver_clearance_m','distance_m']){
    const data=scored.map(r=>r.result.rules.find(x=>x.id===id));
    rows.push({id,label:data.find(Boolean)?.label||({lane_clearance_m:'线路净空最大',receiver_clearance_m:'接应点净空最大',distance_m:'最近接应人'})[id],value:n&&data.every(r=>r?.agreement_credit!=null)?data.reduce((s,r)=>s+r.agreement_credit,0)/n:null});
  }
  rows.push({id:'random',label:'均匀随机参照',value:n?scored.reduce((s,r)=>s+r.result.random_credit,0)/n:null});
  return {n,rows,completed:records.length,abstained:records.length-n,assisted:records.filter(r=>r.assisted).length,repeated:records.filter(r=>r.seen_before).length};
}
