/* View settings never alter the observed frame, old model, or any human review. */
(() => {
  'use strict';
  const $=id=>document.getElementById('pn-'+id),tr=(zh,en)=>window.PassingStructure.tr(zh,en);
  const short=id=>String(id).replace('Home-','H').replace('Away-','A').replace('Player','');
  const colors={A:'#087a68',B:'#245f9e',cross:'#92600e',excluded:'#bd6473',defender:'#a73c4b',selected:'#20384b'};
  let variant='original',selected=null,repaint=()=>{},reload=()=>{},last=null;
  function parameters(){return {grouping:$('grouping').value,group_radius_m:Number($('radius').value),edge_length_m:Number($('length').value)};}
  function edge(row){return row?.graph?.edges.find(e=>e.id===selected);}
  function bounds(row){
    const full={x:0,y:0,w:105,h:68},g=row?.graph;
    if(!g||$('view').value==='full'||row.parameters.grouping==='goal')return full;
    const ids=new Set(g.edges.filter(e=>e.crosses_partition||$('internal').checked||e.id===selected).flatMap(e=>[e.source,e.target]));ids.add(row.carrier_id);
    const points=g.nodes.filter(n=>ids.has(n.id)),r=row.parameters.group_radius_m;
    const x0=Math.max(0,Math.min(g.centre[0]-r,...points.map(n=>n.x))-6),x1=Math.min(105,Math.max(g.centre[0]+r,...points.map(n=>n.x))+6);
    const y0=Math.max(0,Math.min(g.centre[1]-r,...points.map(n=>n.y))-6),y1=Math.min(68,Math.max(g.centre[1]+r,...points.map(n=>n.y))+6);
    return {x:x0,y:y0,w:Math.max(42,x1-x0),h:Math.max(32,y1-y0)};
  }
  function render(row,active){
    $('controls').hidden=!active;$('reading').hidden=!active;if(!active){last=null;return;}
    const g=row?.graph,v=g?.variants[variant],valid=row?.status==='ok'&&g;
    $('context').textContent=row?`${row.timestamp.toFixed(2)} s · ${short(row.carrier_id)} · R ${row.parameters.group_radius_m} m / L ${row.parameters.edge_length_m} m`:tr('当前帧加载中…','Loading current frame…');
    document.querySelectorAll('[data-pn-variant]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.pnVariant===variant)));
    for(const [key,id] of [['original','original'],['0.5','05'],['2','2']]){
      const a=g?.variants[key];$('count-'+id).textContent=valid&&a.cut_size!==null?tr(`${a.cut_size} 条跨组连接`,`${a.cut_size} crossing edges`):'—';
    }
    $('groups').textContent=valid?tr(`圈内A组 ${g.group_a_ids.length} 人 · 圈外B组 ${g.group_b_ids.length} 人`,`Inside A: ${g.group_a_ids.length} · Outside B: ${g.group_b_ids.length}`):'';
    $('summary').textContent=valid?(v.cut_size===null?tr('一组为空：跨组比较不适用','Empty group: crossing comparison unavailable'):tr(`跨组保留 ${v.cut_size} 条 · 排除 ${v.excluded_crossing_ids.length} 条`,`Crossing retained ${v.cut_size} · Excluded ${v.excluded_crossing_ids.length}`)):'—';
    $('reachable').textContent=valid?tr(`原持球者可达队友 ${v.root_reachable_ids.length} 人；相对原图失联 ${v.lost_reachable_ids.map(short).join('、')||'无'}。`,`Original carrier reaches ${v.root_reachable_ids.length} teammates; lost vs original: ${v.lost_reachable_ids.map(short).join(', ')||'none'}.`):'';
    $('warning').textContent=valid?tr('固定分区的连接计数，不是最小割。规则排除不代表实际封堵。','Fixed-partition counts, not a minimum cut. Rule exclusion is not an observed block.'):
      tr('本帧不可用：','Frame unavailable: ')+(row?.status||'loading');
    const edges=valid?[...g.edges].sort((a,b)=>Number(b.crosses_partition)-Number(a.crosses_partition)||a.id.localeCompare(b.id)):[];
    if(valid&&!edges.some(e=>e.id===selected))selected=edges[0]?.id||null;
    const signature=edges.map(e=>e.id+e.crosses_partition+v.excluded_ids.includes(e.id)).join(';')+document.documentElement.lang;
    if($('edge').dataset.signature!==signature){$('edge').replaceChildren(...edges.map(e=>new Option(`${short(e.source)} ↔ ${short(e.target)} · `+(e.crosses_partition?tr('跨组','cross-group'):tr('组内','within-group'))+(v.excluded_ids.includes(e.id)?tr(' · 排除',' · excluded'):''),e.id)));$('edge').dataset.signature=signature;}
    $('edge').value=selected||'';$('edge').disabled=!edges.length;
    const e=edge(row),near=e?.nearest_opponent,interior=e?.nearest_interior;
    $('edge-state').textContent=e?(v.excluded_ids.includes(e.id)?tr('规则排除；几何线仍保留在画面中。','Rule-excluded; the geometric edge remains visible.'):tr('此规则下保留，不保证可传。','Retained under this rule, not guaranteed passable.')):'';
    $('edge-length').textContent=e?`${e.distance_m.toFixed(2)} m`:'—';
    const region={start_endpoint:tr('起点端','start endpoint'),end_endpoint:tr('终点端','end endpoint'),interior:tr('内部','interior')};
    $('nearest').textContent=near?`${short(near.defender_id)} · ${near.distance_m.toFixed(2)} m · ${region[near.region]}`:tr('不可计算','Unavailable');
    $('interior').textContent=interior?`${short(interior.defender_id)} · ${interior.distance_m.toFixed(2)} m`:e?.assessment_status==='observed_geometry_only'?tr('未见内部垂足','No observed interior projection'):tr('不可计算','Unavailable');
    $('edge-note').textContent=e?tr('读数为两名队友当前位置之间的假设线段；端点压力不会触发本规则排除。','Readings refer to the hypothetical segment between teammate centres; endpoint pressure does not trigger this exclusion.')+(v.bridge_ids.includes(e.id)?tr(' 此边是当前规则图上的桥。',' This edge is a bridge in the current rule graph.'):''):'';
    $('quality').textContent=valid?tr(`观测同队 ${g.nodes.length}/11 · 对手 ${g.opponents.length}/11 · 不补位。${row.local_status==='ok'?'原持球者近球代理有效。':'原持球者近球代理无效：当前仅为球员中心网络。'} 球门分组沿用来源方向：${row.direction_source}。`,`Observed teammates ${g.nodes.length}/11 · opponents ${g.opponents.length}/11 · no imputation. ${row.local_status==='ok'?'Original carrier control proxy eligible.':'Original carrier control proxy ineligible: player-centred geometry only.'} Goal grouping uses source direction: ${row.direction_source}.`):'';
  }
  function line(ctx,a,b,color,width,dash=[]){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);}
  function overlay(canvas,projection,row){
    const ctx=canvas.getContext('2d'),w=canvas.clientWidth,h=canvas.clientHeight,R=window.WidePressureReplay,p=projection.point;
    ctx.save();ctx.clearRect(0,0,w,h);R.pitch(ctx,projection,w,h);last=null;
    if(!row?.graph||row.status!=='ok'){ctx.restore();return;}
    const g=row.graph,v=g.variants[variant],chosen=edge(row),inside=$('internal').checked;
    const corner=p({x:0,y:0}),centre=p({x:g.centre[0],y:g.centre[1]});
    ctx.save();ctx.beginPath();ctx.rect(corner.x,corner.y,105*projection.scale,68*projection.scale);ctx.clip();
    ctx.fillStyle='rgba(8,122,104,.08)';ctx.strokeStyle='#087a68';ctx.lineWidth=1.4;ctx.setLineDash([5,5]);ctx.beginPath();ctx.arc(centre.x,centre.y,row.parameters.group_radius_m*projection.scale,0,2*Math.PI);ctx.fill();ctx.stroke();ctx.setLineDash([]);
    const segments=[];
    for(const e of g.edges){
      if(!e.crosses_partition&&!inside&&e.id!==selected)continue;
      const a=p({x:e.start[0],y:e.start[1]}),b=p({x:e.end[0],y:e.end[1]}),removed=v.excluded_ids.includes(e.id),focus=e.id===selected;
      if(focus)line(ctx,a,b,'rgba(255,255,255,.95)',7);
      line(ctx,a,b,removed?colors.excluded:focus?colors.selected:e.crosses_partition?colors.cross:'#849b91',focus?3:e.crosses_partition?2:1,removed?[5,5]:[]);
      if(v.bridge_ids.includes(e.id)){const x=(a.x+b.x)/2,y=(a.y+b.y)/2;ctx.fillStyle=colors.cross;ctx.beginPath();ctx.moveTo(x,y-4);ctx.lineTo(x+4,y);ctx.lineTo(x,y+4);ctx.lineTo(x-4,y);ctx.closePath();ctx.fill();}
      segments.push({a,b,id:e.id});
    }
    const near=chosen?.nearest_opponent,interior=chosen?.nearest_interior?.distance_m<=2?chosen.nearest_interior:null;
    for(const [reading,color] of [[near,'#ae445c'],[interior,'#653c85']]){
      const d=g.opponents.find(n=>n.id===reading?.defender_id);if(!d)continue;
      line(ctx,p(d),p({x:reading.closest_point[0],y:reading.closest_point[1]}),color,1.8,[2,3]);
    }
    ctx.restore();
    const marked=new Set([row.carrier_id,chosen?.source,chosen?.target,near?.defender_id,interior?.defender_id]);
    const placed=[];ctx.font='600 12px system-ui';
    for(const n of [...g.nodes,...g.opponents]){
      const q=p(n),opponent=n.team!==row.team,root=n.id===row.carrier_id,focus=marked.has(n.id);
      if(q.x<0||q.x>w||q.y<0||q.y>h)continue;
      const r=focus?7:4.5;ctx.beginPath();opponent?ctx.rect(q.x-r,q.y-r,r*2,r*2):ctx.arc(q.x,q.y,r,0,2*Math.PI);
      ctx.fillStyle=opponent?colors.defender:colors[n.group];ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.stroke();
      if(root){ctx.beginPath();ctx.arc(q.x,q.y,11,0,2*Math.PI);ctx.strokeStyle='#d26b27';ctx.lineWidth=3;ctx.stroke();}
      if(opponent&&!focus)continue;
      const label=short(n.id),tw=ctx.measureText(label).width+8;
      const candidates=[[10,-21],[10,7],[-tw-10,-21],[-tw-10,7],[10,-38],[10,24]];
      let box;
      for(const [dx,dy] of candidates){const b={x:Math.max(2,Math.min(w-tw-2,q.x+dx)),y:Math.max(2,Math.min(h-20,q.y+dy)),w:tw,h:18};box=b;if(!placed.some(a=>b.x<a.x+a.w&&b.x+b.w>a.x&&b.y<a.y+a.h&&b.y+b.h>a.y))break;}
      placed.push(box);ctx.fillStyle='rgba(255,255,255,.95)';ctx.fillRect(box.x,box.y,box.w,box.h);ctx.fillStyle=opponent?colors.defender:colors[n.group];ctx.fillText(label,box.x+4,box.y+13);
    }
    if(row.ball){const b=p({x:row.ball[0],y:row.ball[1]});ctx.beginPath();ctx.arc(b.x,b.y,3.5,0,2*Math.PI);ctx.fillStyle='#182b21';ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=1.5;ctx.stroke();}
    ctx.fillStyle='#3c5b4b';ctx.font='12px system-ui';ctx.fillText(tr('进攻方向 →','Attack →'),16,18);
    last={canvas,segments};ctx.restore();
  }
  function init(callback,load){
    repaint=callback;reload=load;
    document.querySelectorAll('[data-pn-variant]').forEach(b=>b.onclick=()=>{variant=b.dataset.pnVariant;repaint();});
    $('grouping').onchange=()=>{const values=$('grouping').value==='local'?[15,20]:[30,40,50];$('radius').replaceChildren(...values.map(v=>new Option(`${v} m`,String(v))));$('radius').value=$('grouping').value==='local'?'15':'40';reload();};
    $('radius').onchange=reload;$('length').onchange=reload;$('internal').onchange=repaint;$('view').onchange=repaint;
    $('edge').onchange=()=>{selected=$('edge').value;repaint();};
    document.getElementById('pl-replay').addEventListener('click',event=>{
      if(!last)return;const r=last.canvas.getBoundingClientRect(),x=event.clientX-r.left,y=event.clientY-r.top;
      const distances=last.segments.map(s=>{const dx=s.b.x-s.a.x,dy=s.b.y-s.a.y,n=dx*dx+dy*dy,u=n?Math.max(0,Math.min(1,((x-s.a.x)*dx+(y-s.a.y)*dy)/n)):0;return {id:s.id,d:Math.hypot(x-s.a.x-u*dx,y-s.a.y-u*dy)};}).sort((a,b)=>a.d-b.d||a.id.localeCompare(b.id));
      if(distances[0]?.d<12){selected=distances[0].id;repaint();}
    });
  }
  function reset(){variant='original';selected=null;last=null;$('grouping').value='local';$('radius').replaceChildren(new Option('15 m','15'),new Option('20 m','20'));$('radius').value='15';$('length').value='20';$('view').value='focus';$('internal').checked=false;$('loading').textContent='';render(null,false);}
  window.PartitionNetwork={init,reset,render,overlay,parameters,bounds,selectEdge(id){selected=id;},get variant(){return variant;},get selected(){return selected;}};
})();
