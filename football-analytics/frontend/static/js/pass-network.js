/* Retrospective overlay only. It never writes a review or modifies origin evidence. */
(() => {
  'use strict';
  const $=id=>document.getElementById('pc-'+id),tr=(a,b)=>window.PassingStructure.tr(a,b);
  const short=id=>String(id).replace('Home-','H').replace('Away-','A').replace('Player','');
  const f=x=>Number.isFinite(x)?x.toFixed(2):'—',yes=x=>x===null||x===undefined?'—':x?tr('是','yes'):tr('否','no');
  const status=s=>({retained:tr('保留','retained'),rule_excluded:tr('规则排除','rule-excluded'),outside_edge_limit:tr('超出长度','outside limit'),missing_pair_identity:tr('身份或位置缺失','identity/position missing')})[s]||s;
  const rule=k=>k==='original'?tr('原图','original'):`≤${k} m`;
  const ids=['81f26dd0c73b35ecfbf8','5ad41431ee0760790fb6','1b40e8895a7d08f3e750'];
  let value=null,context=null,serial=0,redraw=()=>{},latest=null,pathSignature='',renderSignature='';
  const event=()=>value?.comparisons.find(c=>c.evidence.comparison_id===$('event').value);
  function selected(parameters){return event()?.networks.find(n=>n.parameters.grouping===parameters.grouping&&n.parameters.group_radius_m===parameters.group_radius_m&&n.parameters.edge_length_m===parameters.edge_length_m);}
  function reset(){serial++;value=null;context=null;latest=null;pathSignature='';renderSignature='';$('panel').hidden=true;window.PassFormulaReading?.reset();for(const id of ['status','summary','distance','clock','route','review'])$(id).textContent='';for(const id of ['path','table','event','cases'])$(id).replaceChildren();for(const id of ['before','action','event','path'])$(id).disabled=true;}
  function init(repaint){redraw=repaint;window.PassFormulaReading?.init(redraw);$('event').onchange=()=>{pathSignature='';renderSignature='';redraw();};$('path').onchange=redraw;
    $('before').onclick=()=>{const n=event()?.networks[0],target=event()?.evidence.receiver_id;if(Number.isInteger(n?.frame_index))context.jump(n.frame_index,[value.carrier_id,target].sort().join('|'));};
    $('action').onclick=()=>{const t=event()?.evidence.event_time;if(!Number.isFinite(t))return;const i=context.frames.reduce((best,v,i)=>Math.abs(v.timestamp-t)<Math.abs(context.frames[best].timestamp-t)?i:best,0);context.jump(i);};
  }
  async function load(c){reset();context=c;const token=serial;
    try{const r=await fetch(`/api/football/research/passing-network/${c.run}/cases/${c.caseId}/pass-network?judgment_id=${c.receipt}`);const data=await r.json();if(token!==serial)return;if(!r.ok)throw Error(data.detail||'Comparison unavailable');value=data;
      $('event').replaceChildren(...data.comparisons.map(c=>new Option(`${f(c.evidence.event_time)} s → ${short(c.evidence.receiver_id||'?')}`,c.evidence.comparison_id)));$('event').disabled=false;
      $('cases').replaceChildren(...ids.map((id,i)=>{const a=document.createElement('a');a.href=`?lang=${document.documentElement.lang==='en'?'en':'zh-CN'}&case_id=${id}&partition=1&passnet=1`;a.textContent=tr(`第${i+1}例`,`Case ${i+1}`);a.setAttribute('aria-current',String(id===c.caseId));return a;}));redraw();
    }catch(e){if(token===serial){$('status').textContent=e.message;redraw();}}
  }
  function render(frameIndex,active,parameters,variant){
    $('panel').hidden=!active;latest=null;if(!active){window.PassFormulaReading?.reset();return;}
    if(!value){window.PassFormulaReading?.render(null,null,parameters,variant,frameIndex,null,true);if(!$('status').textContent)$('status').textContent=tr('读取揭晓后的传球结构对照…','Loading post-reveal pass comparison…');return;}
    const e=event()?.evidence,n=selected(parameters),v=n?.variants[variant];
    const same=frameIndex===n?.frame_index;
    $('clock').textContent=tr(`统计固定在 ${f(n?.timestamp)} 秒出球前帧；${same?'当前画面与统计同帧。':'当前正在回看其他时刻，替代路径暂不画出。'}`,`Statistics fixed at ${f(n?.timestamp)} s pre-pass; ${same?'canvas and statistics share this frame.':'replay is at another instant; alternative paths are hidden.'}`);
    const signature=JSON.stringify([e?.comparison_id,parameters,variant,document.documentElement.lang]);
    if(signature!==renderSignature){renderSignature=signature;
      $('status').textContent=`${value.match_id} · ${short(value.carrier_id)} → ${short(e?.receiver_id||'?')} · ${f(e?.event_time)} s · ${value.version}`;
      $('before').disabled=!Number.isInteger(n?.frame_index);$('action').disabled=!Number.isFinite(e?.event_time);
      $('summary').textContent=v?tr(`实际连接：${status(v.status)}；桥：${yes(v.is_bridge)}；跨组：${yes(v.crosses_partition)}；当前分区共 ${v.crossing_count??'—'} 条跨组边。`, `Actual pair: ${status(v.status)}; bridge: ${yes(v.is_bridge)}; crossing: ${yes(v.crosses_partition)}; ${v.crossing_count??'—'} total crossing edges.`):tr('对照不可用：','Comparison unavailable: ')+(n?.status||'unknown');
      const near=v?.pair?.nearest_opponent,inside=v?.pair?.nearest_interior,ball=e?.pre_action?.lane;
      const region=r=>({interior:tr('内部垂足','interior'),start_endpoint:tr('持球端外侧','outside passer end'),end_endpoint:tr('接球端外侧','outside receiver end')})[r]||r;
      $('distance').textContent=v?.pair?tr(`球员中心连线 ${f(v.pair.distance_m)} m；最近对手 ${short(near?.defender_id||'?')}，${f(near?.distance_m)} m（${region(near?.region)}）；最近内部对手 ${short(inside?.defender_id||'?')}，${f(inside?.distance_m)} m。原球→接球者线路净空 ${f(ball?.clearance_m)} m，两种线段不同。`,`Player-centre length ${f(v.pair.distance_m)} m; nearest ${short(near?.defender_id||'?')} at ${f(near?.distance_m)} m (${region(near?.region)}); nearest interior ${short(inside?.defender_id||'?')} at ${f(inside?.distance_m)} m. Original ball→receiver clearance ${f(ball?.clearance_m)} m: different segments.`):'';
      const outcome=e?.outcome==='same_team_transfer'?tr('同队转移记录（非人工确认）','same-team transfer record, not manually confirmed'):!e?.outcome||e.outcome==='unknown'?tr('未知','unknown'):e.outcome;
      $('review').textContent=tr('待你判断：贴身压力还是通道限制？事件对齐与接球是否清楚？原动作结果：','Your review: close pressure or lane restriction? Is event/receipt alignment clear? Original outcome: ')+outcome+tr('。没有同步视频；本页没有填写或保存任何人工评价。','; no synchronized video. This panel neither fills nor saves human reviews.');
      const rows=event()?.networks.filter(a=>a.parameters.grouping===parameters.grouping&&a.parameters.group_radius_m===parameters.group_radius_m)||[];
      $('table').replaceChildren(...rows.flatMap(a=>['original','0.5','2'].map(k=>{const x=a.variants[k],row=document.createElement('tr');row.dataset.active=String(a.parameters.edge_length_m===parameters.edge_length_m&&k===variant);
        for(const text of [`${a.parameters.edge_length_m} m`,rule(k),x?status(x.status):a.status,yes(x?.is_bridge),`${yes(x?.crosses_partition)} / ${x?.crossing_count??'—'}`,x?.edge_connectivity??'—',x?.bounded_path_count??'—']){const td=document.createElement('td');td.textContent=text;row.append(td);}return row;})));
    }
    if(pathSignature!==signature){pathSignature=signature;$('path').replaceChildren(new Option(tr('只看实际连接','Actual pair only'),''),...(v?.paths||[]).map((p,i)=>new Option(`${p.node_ids.map(short).join(' → ')} · ${f(p.length_m)} m`,String(i))));$('path').disabled=!v?.paths.length;}
    const chosen=$('path').value===''?null:v?.paths[Number($('path').value)];
    $('route').textContent=v?tr(`移除直连：${v.alternative_exists?'仍可达':'不可达'}；最短替代 ${v.shortest_alternative_hops??'—'} 步；≤3步共 ${v.bounded_path_count} 条${v.paths_truncated?'，仅列前5条':''}。`,`Direct edge removed: ${v.alternative_exists?'still connected':'disconnected'}; shortest alternative ${v.shortest_alternative_hops??'—'} hops; ${v.bounded_path_count} routes ≤3 hops${v.paths_truncated?', first 5 listed':''}.`)+(chosen?tr(' 选中各段：',' Selected legs: ')+chosen.legs.map(l=>`${short(l.source)}↔${short(l.target)} ${f(l.distance_m)}m / ${tr('内部距','interior')} ${f(l.nearest_interior?.distance_m)}m`).join('；'):''):'';
    latest={frameIndex,same,e,n,v,chosen};
    window.PassFormulaReading?.render(value,e?.comparison_id,parameters,variant,frameIndex,$('path').value===''?null:Number($('path').value),true);
  }
  function overlay(canvas,projection,row){
    if(!latest?.v?.pair||!row?.graph)return;
    const {same,v,chosen}=latest,ctx=canvas.getContext('2d'),p=projection.point;
    const nodes=row.graph.nodes,byId=new Map(nodes.map(n=>[n.id,n]));ctx.save();
    const segment=(a,b,color,dash,width)=>{a=p(a);b=p(b);ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);};
    if(same){
      if(chosen)for(const leg of chosen.legs)segment({x:leg.start[0],y:leg.start[1]},{x:leg.end[0],y:leg.end[1]},'#7543a3',[8,5],4);
      const a=byId.get(v.pair.source),b=byId.get(v.pair.target);
      if(a&&b){segment(a,b,'#fff',[],7);segment(a,b,'#c65a17',[],3.5);const u=p(a),q=p(b),angle=Math.atan2(q.y-u.y,q.x-u.x);ctx.fillStyle='#c65a17';ctx.beginPath();ctx.moveTo(q.x,q.y);ctx.lineTo(q.x-12*Math.cos(angle-.4),q.y-12*Math.sin(angle-.4));ctx.lineTo(q.x-12*Math.cos(angle+.4),q.y-12*Math.sin(angle+.4));ctx.fill();}
      const d=row.graph.opponents.find(n=>n.id===v.pair.nearest_opponent?.defender_id),near=v.pair.nearest_opponent;
      if(d&&near){segment(d,{x:near.closest_point[0],y:near.closest_point[1]},'#a53d53',[2,4],2);}
    }
    for(const [id,color] of [[v.pair.source,'#c65a17'],[v.pair.target,'#17659b']]){const n=byId.get(id);if(!n)continue;const q=p(n);ctx.strokeStyle=color;ctx.lineWidth=3;ctx.beginPath();ctx.arc(q.x,q.y,12,0,Math.PI*2);ctx.stroke();}
    ctx.restore();
  }
  window.PassNetwork={init,reset,load,render,overlay,selected};
})();
