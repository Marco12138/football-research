/* Rendering only: graph edges and full-graph bridge tests come from the server. */
(() => {
  'use strict';
  const $=id=>document.getElementById('rn-'+id),tr=(zh,en)=>window.PassingStructure.tr(zh,en);
  const short=id=>String(id).replace('Home-','H').replace('Away-','A').replace('Player','');
  let radius=15, selected=null, repaint=()=>{};
  const colors={root:'#c74c26',direct:'#127864',second:'#6b4d91',bridge:'#b66b08',selected:'#192f43'};
  function network(row){return row?.networks?.[String(radius)];}
  function edge(row){const g=network(row);return g?.edges.find(e=>e.id===selected)||g?.edges[0];}
  function reading(row,e){
    if(!e)return null;
    if(e.source===row.carrier_id)return row.ball_lanes.find(l=>l.receiver_id===e.target)||null;
    return e;
  }
  function bounds(row){
    if(!row||row.status!=='ok')return null;
    const nodes=Object.values(row.networks).flatMap(g=>g.nodes),root=nodes.find(p=>p.id===row.carrier_id);
    if(!root)return null;
    const extra=row.nodes.filter(p=>p.id===row.presser_id);
    const xs=[...nodes,...extra].map(p=>p.x),ys=[...nodes,...extra].map(p=>p.y);
    // Share a viewport between radius choices; native positions remain untouched.
    const x0=Math.max(0,Math.min(root.x-22,...xs)-5),x1=Math.min(105,Math.max(root.x+22,...xs)+5);
    const y0=Math.max(0,Math.min(root.y-22,...ys)-5),y1=Math.min(68,Math.max(root.y+22,...ys)+5);
    return {x:x0,y:y0,w:Math.max(36,x1-x0),h:Math.max(30,y1-y0)};
  }
  function stroke(ctx,a,b,color,width,dash=[]){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);}
  function overlay(canvas,projection,row){
    const g=network(row);if(!g||g.status!=='ok'||row.status!=='ok')return;
    const ctx=canvas.getContext('2d'),p=projection.point,root=g.nodes.find(n=>n.hop===0),q=p(root),chosen=edge(row);
    ctx.save();ctx.strokeStyle='#66847b';ctx.lineWidth=1;ctx.setLineDash([4,5]);ctx.beginPath();ctx.arc(q.x,q.y,radius*projection.scale,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);
    for(const e of g.edges){
      const a=p({x:e.start[0],y:e.start[1]}),b=p({x:e.end[0],y:e.end[1]});
      if(e.id===chosen?.id)stroke(ctx,a,b,'rgba(255,255,255,.95)',7);
      stroke(ctx,a,b,e.is_bridge?colors.bridge:e.source===row.carrier_id?colors.direct:colors.second,e.is_bridge?3.5:e.id===chosen?.id?3:1.5);
      if(e.is_bridge){const m={x:(a.x+b.x)/2,y:(a.y+b.y)/2};ctx.fillStyle=colors.bridge;ctx.fillRect(m.x-4,m.y-4,8,8);}
    }
    const r=reading(row,chosen),near=r?.nearest_opponent;
    if(near){const d=row.nodes.find(n=>n.id===near.defender_id);if(d){
      stroke(ctx,p(d),p({x:near.closest_point[0],y:near.closest_point[1]}),'#bd354e',2,[3,3]);
      const z=p(d);ctx.strokeStyle='#bd354e';ctx.lineWidth=2;ctx.strokeRect(z.x-9,z.y-9,18,18);
    }}
    for(const n of g.nodes){const z=p(n);ctx.beginPath();ctx.arc(z.x,z.y,n.hop===0?11:7,0,Math.PI*2);ctx.fillStyle=n.hop===0?colors.root:n.hop===1?colors.direct:'#fff';ctx.fill();ctx.strokeStyle=n.hop===2?colors.second:'#fff';ctx.lineWidth=n.hop===2?3:2;ctx.stroke();}
    if(row.ball){const z=p({x:row.ball[0],y:row.ball[1]});ctx.beginPath();ctx.arc(z.x,z.y,3.5,0,Math.PI*2);ctx.fillStyle='#14291f';ctx.fill();ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.stroke();}
    // Position small labels away from existing carrier/presser annotations and one another.
    const w=canvas.getBoundingClientRect().width,h=canvas.getBoundingClientRect().height,placed=[];
    const rootPoint=p(root),presser=row.nodes.find(n=>n.id===row.presser_id);
    placed.push({x:Math.max(2,rootPoint.x-120),y:rootPoint.y-42,w:150,h:24});
    if(presser){const a=p(presser);placed.push({x:a.x+10,y:a.y+10,w:150,h:30});}
    ctx.font='600 12px system-ui';
    for(const n of g.nodes.filter(n=>n.hop>0)){
      const z=p(n),label=short(n.id),lw=ctx.measureText(label).width+10;
      const candidates=[[11,-22],[11,8],[-lw-11,-22],[-lw-11,8],[11,28],[-lw/2,-39]];
      let box;
      for(const [dx,dy] of candidates){const b={x:Math.max(3,Math.min(w-lw-3,z.x+dx)),y:Math.max(3,Math.min(h-22,z.y+dy)),w:lw,h:20};
        box=b;if(!placed.some(a=>b.x<a.x+a.w&&b.x+b.w>a.x&&b.y<a.y+a.h&&b.y+b.h>a.y))break;}
      placed.push(box);ctx.fillStyle='rgba(255,255,255,.96)';ctx.fillRect(box.x,box.y,box.w,box.h);ctx.fillStyle=n.hop===1?colors.direct:colors.second;ctx.fillText(label,box.x+5,box.y+14);
    }
    ctx.restore();
  }
  function render(row,active,preferredReceiver){
    if(!$('panel'))return;
    $('panel').hidden=!active;$('controls').hidden=!active;$('legend').hidden=!active;
    if(!active)return;
    for(const b of document.querySelectorAll('[data-rn-radius]'))b.setAttribute('aria-pressed',String(Number(b.dataset.rnRadius)===radius));
    const g=network(row),usable=row?.status==='ok'&&g?.status==='ok';
    $('context').textContent=row?`${row.timestamp.toFixed(2)} s · ${short(row.carrier_id)} · R = ${radius} m`:tr('当前帧加载中…','Loading current frame…');
    $('status').textContent=usable?tr('连接只由当前队友距离决定；对手邻近不删除连接。','Connections use current teammate distances; opponent proximity does not delete edges.'):tr('本帧网络不可用：','Network unavailable: ')+(row?.status||'loading');
    $('counts').textContent=usable?tr(`直接 ${g.direct_ids.length} 人 · 第二层 ${g.second_ids.length} 人 · 可见桥 ${g.bridge_count} 条`,`Direct ${g.direct_ids.length} · Second hop ${g.second_ids.length} · Displayed bridges ${g.bridge_count}`):'—';
    $('members').textContent=usable?tr(`直接：${g.direct_ids.map(short).join('、')||'无'}；第二层：${g.second_ids.map(short).join('、')||'无'}`,`Direct: ${g.direct_ids.map(short).join(', ')||'none'}; Second hop: ${g.second_ids.map(short).join(', ')||'none'}`):'';
    const edges=usable?g.edges:[];
    if(!edges.some(e=>e.id===selected))selected=edges.find(e=>e.source===row.carrier_id&&e.target===preferredReceiver)?.id||edges[0]?.id||null;
    const signature=edges.map(e=>e.id+e.is_bridge).join(';')+document.documentElement.lang;
    if($('edge').dataset.signature!==signature){$('edge').replaceChildren(...edges.map(e=>new Option(`${short(e.source)} ↔ ${short(e.target)}${e.is_bridge?tr(' · 桥',' · bridge'):''}`,e.id)));$('edge').dataset.signature=signature;}
    $('edge').value=selected||'';$('edge').disabled=!edges.length;
    $('bridges').replaceChildren(...edges.filter(e=>e.is_bridge).map(e=>{
      const button=document.createElement('button');button.type='button';button.className='rn-bridge';button.setAttribute('aria-pressed',String(e.id===selected));
      button.textContent=`${short(e.source)} ↔ ${short(e.target)} · `+tr(`断开后 ${e.cut_off_ids.length} 人与中心失联`,`disconnects ${e.cut_off_ids.length} from centre`);
      button.title=e.cut_off_ids.map(short).join(', ');button.onclick=()=>{selected=e.id;repaint();};return button;
    }));
    if(usable&&!g.bridge_count)$('bridges').textContent=tr('当前显示的连接没有桥；存在其他连接路径。','No displayed edge is a bridge; alternate paths exist.');
    const e=edge(row),r=reading(row,e),near=r?.nearest_opponent;
    $('length').textContent=e?`${e.distance_m.toFixed(2)} m`:'—';
    $('kind').textContent=e?.source===row?.carrier_id?tr('防守读数：球 → 接应点（需近球代理有效）','Defender reading: ball → receiver (requires control proxy)'):tr('防守读数：队友中心之间的假设连线','Defender reading: hypothetical teammate-centre segment');
    $('distance').textContent=near?`${short(near.defender_id)} · ${near.distance_m.toFixed(2)} m`:tr('不可计算','Unavailable');
    const region={start_endpoint:['起点端附近，不是内部垂足','Near start endpoint, not an interior projection'],end_endpoint:['终点端附近，不是内部垂足','Near end endpoint, not an interior projection'],interior:['垂足位于线段内部，仍不代表封堵成功','Projection inside segment; not proof of a successful block']};
    $('region').textContent=near?tr(...region[near.region]):tr('近球关系无效或位置缺失，不补猜。','Control proxy invalid or positions missing; no guessing.');
    $('cut').textContent=e?.is_bridge?tr(`移除此连接：${e.cut_off_ids.map(short).join('、')} 与中心断开（含画面外节点）。`,`Removing this connection disconnects ${e.cut_off_ids.map(short).join(', ')} from the centre (including off-screen nodes).`):e?tr('此连接不是桥。移除它不切断中心所在连通分量。','Not a bridge. Removing it does not disconnect the centre component.'):'';
    $('quality').textContent=usable?tr(`全图观测同队 ${g.full_node_count}/11 人；两层外仍可达 ${g.outside_two_hops_count} 人。${row.quality.observed_subgraph_only?'缺人：桥仅对观测子图成立。':''}${row.local_status!=='ok'?'原持球者近球关系无效：当前为球员中心网络，不代表正在持球。':''}`,`Observed teammates ${g.full_node_count}/11; ${g.outside_two_hops_count} reachable beyond two hops. ${row.quality.observed_subgraph_only?'Incomplete coverage: bridges apply only to the observed graph. ':''}${row.local_status!=='ok'?'Original carrier control proxy invalid: player-centred graph, not current possession.':''}`):'';
  }
  function init(callback){repaint=callback;document.querySelectorAll('[data-rn-radius]').forEach(b=>b.onclick=()=>{radius=Number(b.dataset.rnRadius);repaint();});if($('edge'))$('edge').onchange=()=>{selected=$('edge').value;repaint();};}
  function reset(){radius=15;selected=null;render(null,false);}
  window.ReceptionNetwork={init,reset,render,overlay,bounds,get radius(){return radius;},get selected(){return selected;}};
})();
